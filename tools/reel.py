#!/usr/bin/env python3
"""آية لمست قلبي — reel renderer.
usage: reel.py spec.json   (spec: surah, from, to, reciter, bg, hook, out, [clip_words])
"""
import json, re, subprocess, sys, os, math, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.abspath(__file__))
FONTS = f"{ROOT}/fonts"
W, H = 1080, 1920
QURAN = json.load(open(f"{ROOT}/quran_flat.json"))  # [surah, name, ayah, text]
IDX = {(s, a): (n, t) for s, n, a, t in QURAN}
RECITERS = {
    "dosari": ("Yasser_Ad-Dussary_128kbps", "ياسر الدوسري"),
    "minshawi": ("Minshawy_Murattal_128kbps", "محمد صديق المنشاوي"),
    "muaiqly": ("Maher_AlMuaiqly_64kbps", "ماهر المعيقلي"),
    "qatami": ("Nasser_Alqatami_128kbps", "ناصر القطامي"),
    "abdulbasit": ("Abdul_Basit_Murattal_192kbps", "عبد الباسط عبد الصمد"),
    "alafasy": ("Alafasy_128kbps", "مشاري العفاسي"),
    "minshawi_m": ("Minshawy_Mujawwad_192kbps", "محمد صديق المنشاوي (مجوّد)"),
    "abdulbasit_m": ("Abdul_Basit_Mujawwad_128kbps", "عبد الباسط عبد الصمد (مجوّد)"),
    "husary": ("Husary_128kbps", "محمود خليل الحصري"),
    "abdulbasit": ("Abdul_Basit_Murattal_192kbps", "عبد الباسط عبد الصمد"),
}
AR = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
FIX = str.maketrans({"ٗ": "ࣰ", "ٞ": "ࣱ", "ٖ": "ࣲ"})
WAQF = "ۖۗۘۙۚۛۜ"


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, check=True)


def fetch_audio(rid, s, a, d):
    p = f"{ROOT}/audio/{rid}/{s:03d}{a:03d}.mp3"
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        sh(f"curl -sf -m 60 -o {p} https://everyayah.com/data/{rid}/{s:03d}{a:03d}.mp3")
    return p


def segments(text, maxw=7):
    words = text.split()
    segs, cur = [], []
    for w in words:
        cur.append(w)
        if any(c in w for c in WAQF) and len(cur) >= 2:
            segs.append(cur); cur = []
    if cur:
        if segs and len(cur) <= 1: segs[-1] += cur
        else: segs.append(cur)
    out = []
    for s in segs:
        n = math.ceil(len(s) / maxw)
        k = math.ceil(len(s) / n)
        out += [s[i:i + k] for i in range(0, len(s), k)]
    return [" ".join(s) for s in out]


def silences(audio):
    r = subprocess.run(f"ffmpeg -i {audio} -af silencedetect=noise=-32dB:d=0.18 -f null -", shell=True, capture_output=True, text=True)
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    return [((a + b) / 2) for a, b in zip(st, en)]


def letters(s):
    return len(re.sub(r"[^ء-ي]", "", s)) or 1


def font(name, size):
    return ImageFont.truetype(f"{FONTS}/{name}", size, layout_engine=ImageFont.Layout.RAQM)


def wrap(draw, text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=f, direction="rtl") <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    lines.append(cur)
    return lines


def balanced(d, text, f, maxw):
    lines = wrap(d, text, f, maxw); n = len(lines); w = maxw
    while n > 1 and w > 200:
        t = wrap(d, text, f, w - 20)
        if len(t) > n: break
        lines, w = t, w - 20
    return lines


def plain(w):
    """letters only (no harakat / Quranic marks), for matching a highlighted word"""
    return re.sub(r"[^ء-ي]", "", w.replace("ٱ", "ا"))


def runs_of(line):
    """split a line into (text, small) runs; {...} marks an honorific drawn in a smaller font (Ahmed 23 Dec)"""
    return [(t, i % 2 == 1) for i, t in enumerate(re.split(r"[{}]", line)) if t.strip()]


def draw_small_block(img, text, f, cy, maxw, fill, lh, shadow, box):
    """like draw_block, but runs in {braces} (e.g. «عليه السلام») are drawn at ~60% size, laid out right-to-left by hand"""
    fs = ImageFont.truetype(f.path, int(f.size * 0.6), layout_engine=ImageFont.Layout.RAQM)
    d = ImageDraw.Draw(img)
    lines = wrap(d, text, f, maxw)  # braces stay attached to their words while wrapping
    asc, desc = f.getmetrics(); lineh = int((asc + desc) * lh)
    top = cy - lineh * len(lines) // 2
    sp = d.textlength(" ", font=f)
    def width(l):
        rs = runs_of(l)
        return sum(d.textlength(t.strip(), font=fs if s else f, direction="rtl") for t, s in rs) + sp * (len(rs) - 1)
    if box:
        bw = max(width(l) for l in lines) + 2 * box[0]; bh = lineh * len(lines) + 2 * box[1]
        b = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(b).rounded_rectangle([(W - bw) / 2, top - box[1], (W + bw) / 2, top - box[1] + bh], radius=28, fill=box[2])
        img.alpha_composite(b)
    for layer, col in (("sh", (0, 0, 0, 200)), ("tx", fill)):
        if layer == "sh" and not shadow: continue
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
        for i, l in enumerate(lines):
            x = (W + width(l)) / 2; y = top + i * lineh + lineh / 2
            for t, s in runs_of(l):
                ff = fs if s else f
                ld.text((x, y + (4 if s else 0)), t.strip(), font=ff, fill=col, anchor="rm", direction="rtl")
                x -= d.textlength(t.strip(), font=ff, direction="rtl") + sp
        img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(shadow)) if layer == "sh" else lay)
    return top + lineh * len(lines)


def draw_block(img, text, f, cy, maxw, fill=(255, 255, 255, 255), lh=1.0, shadow=10, box=None, hl=None, hl_fill=None):
    if "{" in text:
        return draw_small_block(img, text, f, cy, maxw, fill, lh, shadow, box)
    d = ImageDraw.Draw(img)
    lines = balanced(d, text, f, maxw)
    asc, desc = f.getmetrics(); lineh = int((asc + desc) * lh)
    top = cy - lineh * len(lines) // 2
    if box:
        ws = [d.textlength(l, font=f, direction="rtl") for l in lines]
        bw = max(ws) + 2 * box[0]; bh = lineh * len(lines) + 2 * box[1]
        b = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(b).rounded_rectangle([(W - bw) / 2, top - box[1], (W + bw) / 2, top - box[1] + bh], radius=28, fill=box[2])
        img.alpha_composite(b)
    sh_ = Image.new("RGBA", img.size, (0, 0, 0, 0)); sd = ImageDraw.Draw(sh_)
    for i, l in enumerate(lines):
        sd.text((W / 2, top + i * lineh + lineh / 2), l, font=f, fill=(0, 0, 0, 200), anchor="mm", direction="rtl")
    if shadow: img.alpha_composite(sh_.filter(ImageFilter.GaussianBlur(shadow)))
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        d.text((W / 2, top + i * lineh + lineh / 2), l, font=f, fill=fill, anchor="mm", direction="rtl")
    if hl:  # recolour one word (the word whose meaning is shown under the ayah), Ahmed 20 Dec
        for i, l in enumerate(lines):
            ws = l.split()
            for j, w in enumerate(ws):
                if plain(hl) not in plain(w):
                    continue
                lw = d.textlength(l, font=f, direction="rtl"); right = (W + lw) / 2
                pre = d.textlength(" ".join(ws[:j] + [""]), font=f, direction="rtl") if j else 0
                ww = d.textlength(w, font=f, direction="rtl")
                x1, x0 = right - pre + 6, right - pre - ww - 6
                lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
                ImageDraw.Draw(lay).text((W / 2, top + i * lineh + lineh / 2), l, font=f, fill=hl_fill, anchor="mm", direction="rtl")
                m = Image.new("L", img.size, 0)
                ImageDraw.Draw(m).rectangle([x0, top + i * lineh, x1, top + (i + 1) * lineh], fill=255)
                img.paste(lay, (0, 0), Image.composite(lay.getchannel("A"), Image.new("L", img.size, 0), m))
                return top + lineh * len(lines)
    return top + lineh * len(lines)


def main(spec):
    S = json.load(open(spec))
    s, a0, a1 = S["surah"], S["from"], S.get("to", S["from"])
    rid, rname = RECITERS[S["reciter"]]
    tmp = tempfile.mkdtemp()
    # audio: concat ayahs
    files = [fetch_audio(rid, s, a, tmp) for a in range(a0, a1 + 1)]
    with open(f"{tmp}/l.txt", "w") as fh:
        for p in files: fh.write(f"file '{p}'\n")
    tail = S.get("tail", 0.5)  # Ahmed 19 Nov: no long silence at the end of any reel (trailing silence is trimmed too)
    sh(f"ffmpeg -y -f concat -safe 0 -i {tmp}/l.txt -af 'silenceremove=start_periods=1:start_threshold=-40dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,adelay=150|150,apad=pad_dur={tail},aresample=44100' -ac 2 {tmp}/a.wav")
    T = float(sh(f"ffprobe -v error -show_entries format=duration -of csv=p=0 {tmp}/a.wav").stdout)
    # text segments with ayah markers
    segs = []
    for a in range(a0, a1 + 1):
        txt = IDX[(s, a)][1].translate(FIX).replace("\u06DE", "").strip()
        sp = S.get("splits", {}).get(str(a))
        if sp:
            w = txt.split(); ss = []; i = 0
            for n in sp: ss.append(" ".join(w[i:i + n])); i += n
            if i < len(w): ss[-1] += " " + " ".join(w[i:])
        else:
            ss = segments(txt, S.get("maxw", 7))
        ss[-1] += f" ﴿{str(a).translate(AR)}﴾"
        segs += ss
    # timing: proportional to letters, snapped to silences
    sil = silences(f"{tmp}/a.wav")
    speech_end = T - tail
    L = [letters(x) for x in segs]; tot = sum(L)
    bounds, acc = [0.0], 0
    for l in L[:-1]:
        acc += l; b = 0.15 + (speech_end - 0.15) * acc / tot
        near = [x for x in sil if abs(x - b) < 1.5 and x > bounds[-1] + 0.8]
        bounds.append(min(near, key=lambda x: abs(x - b)) if near else b)
    bounds.append(T)
    if S.get("cuts"):  # manual inner text boundaries (seconds), from audio dips
        bounds = [0.0] + list(S["cuts"]) + [T]
    surah_name = IDX[(s, a0)][0]
    ref = f"سورة {surah_name} · {str(a0).translate(AR)}" + ((f" و{str(a1).translate(AR)}" if a1 == a0 + 1 else f" إلى {str(a1).translate(AR)}") if a1 != a0 else "")
    # base overlay: grade gradient + hook + footer
    base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = Image.new("L", (1, H))
    for y in range(H):
        v = 0.40 + 0.25 * max(0, (y - H * 0.6) / (H * 0.4)) + 0.2 * max(0, (H * 0.3 - y) / (H * 0.3))
        g.putpixel((0, y), int(255 * min(v, 0.75)))
    base.alpha_composite(Image.merge("RGBA", [Image.new("L", (W, H), 0)] * 3 + [g.resize((W, H))]))
    hook_im = Image.new("RGBA", (W, H), (0, 0, 0, 0))  # hook is its own layer so it can animate in
    draw_block(hook_im, S["hook"], font("IBMPlexSansArabic_700Bold.ttf", 64), 470, 860, lh=1.25, shadow=0,
               box=(44, 30, (255, 255, 255, 38)))
    hook_im.save(f"{tmp}/hook.png")
    draw_block(base, f"{ref}  |  {rname}", font("IBMPlexSansArabic_500Medium.ttf", 32), 1500, 900, fill=(255, 255, 255, 230), shadow=6)
    draw_block(base, "@آية لمست قلبي", font("IBMPlexSansArabic_700Bold.ttf", 30), 1560, 900, fill=(255, 255, 255, 200), shadow=6)
    base.save(f"{tmp}/base.png")
    if S.get("share"):  # in-video share line at the end (PLAYBOOK, YouTube review 14 Nov)
        sh_im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        if isinstance(S["share"], list):  # several lines (e.g. hadith + source), stacked, first line biggest
            ys = S.get("share_y", 1290)
            for j, line in enumerate(S["share"]):
                draw_block(sh_im, line, font("IBMPlexSansArabic_700Bold.ttf" if j == 0 else "IBMPlexSansArabic_500Medium.ttf", 46 if j == 0 else 34),
                           ys + j * 70, 900, lh=1.2, shadow=0, box=(30, 14, (0, 0, 0, 120)))
        else:
            draw_block(sh_im, S["share"], font("IBMPlexSansArabic_700Bold.ttf", 46), 1340, 860, lh=1.2, shadow=0,
                       box=(36, 22, (0, 0, 0, 110)))
        sh_im.save(f"{tmp}/share.png")
    fq = font("AmiriQuran.ttf", S.get("ayah_size", 84))
    for i, t in enumerate(segs):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        g = S.get("gloss", {}).get(str(i))  # unfamiliar word: highlighted in the ayah + its simple meaning under it (Ahmed 20 Dec)
        GOLD = (255, 205, 60, 255)
        bottom = draw_block(im, t, fq, S.get("ayah_y", 830), 880, lh=1.55, shadow=14, hl=g["word"] if g else None, hl_fill=GOLD)
        if g:  # meaning card sits just under the ayah block (1 or 2 lines)
            draw_block(im, f"{g['word']} = {g['meaning']}", font("IBMPlexSansArabic_700Bold.ttf", 56), S.get("gloss_y", int(bottom) + 95), 900,
                       fill=GOLD, lh=1.2, shadow=0, box=(34, 16, (0, 0, 0, 175)))  # bigger + higher ayah: Ahmed 23 Dec
        im.save(f"{tmp}/s{i}.png")
    # ffmpeg
    bg = S.get("bg")
    if "scenes" in S:
        BGD = f"{ROOT}/bg"
        cuts = []  # (clip, dur)
        # optional scene_map: segment index -> scene index (lets one shot span several text segments)
        smap = S.get("scene_map", list(range(len(segs))))
        for i, clips in enumerate(S["scenes"]):
            idx = [k for k, m in enumerate(smap) if m == i]
            a, b = bounds[idx[0]], bounds[idx[-1] + 1]
            n = len(clips)
            for j, c in enumerate(clips):
                cuts.append((f"{BGD}/{c}.mp4", (b - a) / n))
        X = 0.5  # scene crossfade: calm/premium motion personality (motion/MOTION_RULES.md)
        ins, fcb = "", ""
        for k, (c, d) in enumerate(cuts):
            L = d + (X if k < len(cuts) - 1 else 0.05)
            ins += f"-stream_loop -1 -t {L:.3f} -i '{c}' "
            fcb += (f"[{k}:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,"
                    f"setsar=1,format=yuv420p[c{k}];")
        last, acc = "c0", 0.0
        for k in range(1, len(cuts)):
            acc += cuts[k - 1][1]
            fcb += f"[{last}][c{k}]xfade=transition=fade:duration={X}:offset={acc:.3f}[x{k}];"
            last = f"x{k}"
        fcb = fcb.rstrip(";")
        sh(f"ffmpeg -y {ins} -filter_complex \"{fcb}\" -map [{last}] -an -c:v libx264 -preset veryfast -crf 17 -t {T:.2f} {tmp}/bgtrack.mp4")
        bg = f"{tmp}/bgtrack.mp4"
        S["zoom"] = 0
    # Motion rules (motion/MOTION_RULES.md): calm/premium personality, never opacity-only,
    # entrance = ease-out cubic, exit = ease-in and ~2/3 of the entrance, hook leads, ayah follows (stagger).
    IN, OUT, RISE_IN, RISE_OUT = 0.45, 0.30, 28, 14
    HOOK_T = min(S.get("hook_secs", 6.0), T)  # Ahmed 23 Dec: hook stays 6 s by default
    inputs = (f"-stream_loop -1 -i '{bg}' -i {tmp}/a.wav -loop 1 -t {T:.2f} -i {tmp}/base.png "
              f"-loop 1 -t {T:.2f} -i {tmp}/hook.png ")
    fc = (f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,"
          f"colorchannelmixer=rr=0.93:gg=0.85:bb=0.76,eq=saturation=0.9:contrast=1.04,setsar=1,format=yuva420p[bg];[bg][2:v]overlay=0:0[v0];"
          f"[3:v]format=rgba,fade=in:st=0.05:d=0.6:alpha=1,fade=out:st={HOOK_T-0.4:.2f}:d=0.4:alpha=1[hk];"  # hook only first 5 s (Ahmed 23 Dec)
          f"[v0][hk]overlay=0:'22*pow(1-clip((t-0.05)/0.6,0,1),3)':eval=frame[vh];")
    last = "vh"
    for i in range(len(segs)):
        a, b = bounds[i], bounds[i + 1]; d = b - a
        st = 0.2 if i == 0 else 0.0  # first ayah segment enters just after the hook
        inputs += f"-loop 1 -t {d:.2f} -i {tmp}/s{i}.png "
        k = i + 4
        has_out = i < len(segs) - 1
        fo = f",fade=out:st={d-OUT:.2f}:d={OUT}:alpha=1" if has_out else ""
        yin = f"{RISE_IN}*pow(1-clip((t-{a+st:.3f})/{IN},0,1),3)"
        yout = f"-{RISE_OUT}*pow(clip((t-{b-OUT:.3f})/{OUT},0,1),3)" if has_out else ""
        fc += (f"[{k}:v]format=rgba,fade=in:st={st}:d={IN}:alpha=1{fo},setpts=PTS+{a:.2f}/TB[o{i}];"
               f"[{last}][o{i}]overlay=0:'{yin}{yout}':eval=frame:enable='between(t,{a:.2f},{b:.2f})'[v{i+1}];")
        last = f"v{i+1}"
    if S.get("share"):
        k = len(segs) + 4; ss = S["share_at"] if "share_at" in S else max(T - tail - 2.5, bounds[-2] + 0.6, 0.5)  # shown over the last ayah words, not after them
        inputs += f"-loop 1 -t {T:.2f} -i {tmp}/share.png "
        fc += (f"[{k}:v]format=rgba,fade=in:st={ss:.2f}:d={IN}:alpha=1[sh];"
               f"[{last}][sh]overlay=0:'{RISE_IN}*pow(1-clip((t-{ss:.3f})/{IN},0,1),3)':eval=frame[vsh];")
        last = "vsh"
    for n_i, note in enumerate(S.get("notes", [])):  # timed text cards: {"lines": [...], "from": s, "to": s}
        nim = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ys = note.get("y", 1290)
        for j, line in enumerate(note["lines"]):
            draw_block(nim, line, font("IBMPlexSansArabic_700Bold.ttf" if j == 0 else "IBMPlexSansArabic_500Medium.ttf", 44 if j == 0 else 34),
                       ys + j * 72, 900, lh=1.2, shadow=0, box=(30, 14, (0, 0, 0, 120)))
        nim.save(f"{tmp}/note{n_i}.png")
        k = len(segs) + 4 + (1 if S.get("share") else 0) + n_i
        a_, b_ = note["from"], min(note["to"], T); d_ = b_ - a_
        inputs += f"-loop 1 -t {d_:.2f} -i {tmp}/note{n_i}.png "
        fo = f",fade=out:st={d_-OUT:.2f}:d={OUT}:alpha=1" if b_ < T - 0.05 else ""
        fc += (f"[{k}:v]format=rgba,fade=in:st=0:d={IN}:alpha=1{fo},setpts=PTS+{a_:.2f}/TB[n{n_i}];"
               f"[{last}][n{n_i}]overlay=0:'{RISE_IN}*pow(1-clip((t-{a_:.3f})/{IN},0,1),3)':eval=frame:enable='between(t,{a_:.2f},{b_:.2f})'[vn{n_i}];")
        last = f"vn{n_i}"
    fc += f"[{last}]fade=in:st=0:d=0.25,format=yuv420p[vo]"
    out = S["out"]
    sh(f"ffmpeg -y {inputs} -filter_complex \"{fc}\" -map [vo] -map 1:a -t {T:.2f} "
       f"-c:v libx264 -preset veryfast -crf 19 -r 30 -c:a aac -b:a 160k -movflags +faststart '{out}'")
    print(json.dumps({"out": out, "dur": round(T, 2), "segs": segs, "bounds": [round(x, 2) for x in bounds]}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
