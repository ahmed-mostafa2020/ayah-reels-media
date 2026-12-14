# منصة MSM — مثال الـ API (من أحمد، 14 ديسمبر 2026)

- العنوان: `https://msm.amrbdr.com/api/v1`
- المفتاح: **مش هنا**. بيتحط في `~/.msm_token` (chmod 600) أو `MSM_TOKEN`. ممنوع يتكتب في أي ملف جوه الـ repo لأنه public.
- السكريبت اللي بنستخدمه: `tools/msm_post.py` (بيبني نفس الشكل ده).

```python
import requests

API_TOKEN = "sk_live_..."   # من ~/.msm_token، مش من هنا
BASE_URL = "https://msm.amrbdr.com/api/v1"

headers = {
    "Authorization": f"Bearer {API_TOKEN}",
    "Accept": "application/json",
    "Content-Type": "application/json",
}

# 1. القنوات المتوصلة
channels_resp = requests.get(f"{BASE_URL}/channels", headers=headers)
print("Connected Channels:", channels_resp.json())

# 2. نشر فيديو فوراً أو جدولته
post_data = {
    "brand_id": 1,
    "caption": "...",
    "action": "publish_now",          # أو "schedule"
    # "scheduled_at": "2026-11-15T15:00:00Z",   # UTC، مع schedule بس
    "media_urls": ["https://.../video.mp4"],
    "targets": [
        {
            "channel_id": 1,
            "format": "video",           # يوتيوب عندنا: "short" على قناة 3
            "options": {
                "title": "...",
                "privacy": "public",
                "tags": ["..."],
                "cover_url": "https://.../thumbnail.jpg",   # اختياري
                "made_for_kids": False,
                "contains_synthetic_media": True,
            },
        }
    ],
}

response = requests.post(f"{BASE_URL}/posts", headers=headers, json=post_data)
print("Post Response:", response.status_code, response.json())
```

## ملاحظات من الاستخدام
- قنوات brand 1: فيسبوك=1، انستجرام=2، **يوتيوب «آية لمست قلبي»=3**. قناتي 4 و5 حسابات عمرو الشخصية: ممنوع.
- يوتيوب: `format: "short"`، `made_for_kids: false`، `contains_synthetic_media: false` لريلز الآيات.
- `cover_url` متاح: ممكن نبعت صورة غلاف للشورت.
- فيديو أكبر من ~20MB بيرجّع 500 (memory) بس البوست بيتعمل برضه: اعمل `list` قبل أي إعادة.
- `GET /posts?status=scheduled` بيرجّع المتجدول بس، والمنشور بيختفي منه. `GET /posts/{id}` و`DELETE /posts/{id}` شغالين.
