# gemini-web2api — Image Input Fix (patched single file)

**File:** `gemini_web2api.py` (patched) · **Original:** https://github.com/Sophomoresty/gemini-web2api
**Status:** ✅ Image input verified working — LIVE, against real Gemini servers, anonymously (no cookie)

---

## Kya problem thi (what was broken)

Original repo mein image input **2 problems** the:

### 1. Single-file dependency bug
README bolta hai "single file, zero dependencies", lekin image-upload code alag package se aata tha:

```python
# gemini_web2api.py (original, line ~201)
from gemini_web2api.multimodal import detect_image_mime, fetch_image_bytes, upload_image
```

Agar tumne sirf `gemini_web2api.py` download kiya (jaise Quick Start suggest karta hai),
har image request `ModuleNotFoundError` se crash hoti.

### 2. Galat wire format (asli killer bug) 🔴
StreamGenerate payload mein file ref galat structure mein jata tha:

```python
# ORIGINAL (galat) → Google rejects with BardErrorInfo 1003 "Couldn't complete request"
refs = [[None, None, ref] for ref in file_refs]

# FIXED (sahi) → backend accepts ✅
refs = [[[ref, 1], "image.png"] for ref in file_refs]
```

Live proof: original format → error 1003; fixed format → Gemini ne image dekh ke jawab diya.
Ye fix `one880808/gemini-web2api` fork ke worker.js se confirm hua (wahan comment hai:
"格式来自 gemini_webapi，已实测能被后端接受" = format verified against backend).

---

## Kya patch kiya (changes vs upstream, ~176 diff lines)

1. **Multimodal code inlined** — `detect_image_mime`, `fetch_image_bytes`, `upload_image`
   (Scotty resumable upload → `content-push.googleapis.com`), `_get_page_tokens`,
   `_cached_page_tokens` ab single file ke andar hi hain. Koi package import nahi.
2. **Wire format fix** — dono functions (`gemini_stream_generate` line ~391 aur
   `gemini_stream_generate_iter` line ~482) mein `[[ref, 1], "image.png"]` structure.
3. Chhota cleanup: `upload_image` mein proxy `opener` ab properly defined hai.

## Test results

### Offline test suite (`test_image_support.py`) — 24/24 PASS
MIME sniffing, OpenAI `image_url`/`input_image` parsing, Scotty upload headers,
wire-format assertion, aur full HTTP round-trips (chat + streaming + Google-native `inlineData`).

### LIVE tests (sandbox se, real Google, no cookie)
| Test | Result |
|---|---|
| Upload 2×2 red PNG → generate | **"Red"** |
| Blue PNG | **"Blue"** |
| Yellow PNG | **"Yellow"** |
| `POST /v1/chat/completions` + base64 image (non-stream) | **"Green."** |
| Same, `stream: true` (SSE) | **"Purple"** |
| Text-only chat (regression check) | **"PONG"** ✅ |

Server logs:
```
Upload session started: https://content-push.googleapis.com/upload/?upload_id=AEM5jn...
Image uploaded: image.png -> /contrib_service/ttl_1d/mdobjsp2q6i4fi4frknj7illf2...
```

---

## Kaise use karein (usage)

```bash
python gemini_web2api.py          # server at http://localhost:8081/v1
```

### curl
```bash
curl http://localhost:8081/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"gemini-3.5-flash","messages":[{"role":"user","content":[
        {"type":"text","text":"Describe this image"},
        {"type":"image_url","image_url":{"url":"data:image/png;base64,..."}}]}]}'
```

### OpenAI Python SDK
```python
from openai import OpenAI
client = OpenAI(base_url="http://localhost:8081/v1", api_key="anything")
resp = client.chat.completions.create(
    model="gemini-3.5-flash",
    messages=[{"role": "user", "content": [
        {"type": "text", "text": "Describe this image"},
        {"type": "image_url", "image_url": {"url": "https://example.com/photo.png"}},
    ]}],
)
print(resp.choices[0].message.content)
```

Supported inputs: **base64 data URLs**, **HTTP(S) image URLs**, `input_image` (Responses API),
aur Google-native `inlineData` (`/v1beta/...:generateContent`) — Gemini CLI ke liye.
Formats: PNG, JPEG, GIF, WEBP, BMP, TIFF, AVIF, HEIC (MIME sniffing hoti hai).

## Notes / limitations

- Anonymous (no-cookie) image input **abhi live verified hai**, lekin Google ka
  undocumented format kabhi bhi badal sakta hai (Dec 2025 mein ek baar badla tha).
  Agar phir 1003/13-type errors aayein, wire format dobara check karna.
- Cookie (`cookie.txt`) recommended: reliability + `gemini-3.1-pro` routing.
- Datacenter IPs pe Google kabhi-kabhi challenge karta hai — residential IP best.
- `reference/` folder mein original repo ki package files rakhi hain (diff ke liye).
