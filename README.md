# gemini-web2-api

Convert Google Gemini's web interface into an **OpenAI-compatible API server**.
No API key required — works anonymously out of the box, with an optional cookie
for paid-model routing and better reliability.

> ⚠️ **Experimental.** This project uses undocumented Google web endpoints
> (`StreamGenerate`, Scotty upload, `MODE_CATEGORY` payload fields). Google can
> change or block these at any time. For personal/experimental use only — not a
> stable production API.

---

## How it works

```
OpenAI client ──▶ http://localhost:8081/v1/chat/completions
                        │
                        ▼
              gemini_web2api.py
       (translates OpenAI format ⇄ Gemini web protocol)
                        │
                        ▼
        gemini.google.com/_/BardChatUi/data/.../StreamGenerate
                        │
                        ▼
        OpenAI JSON / SSE stream back to the client
```

The server speaks both OpenAI and Google-native formats, so it works as a
drop-in backend for chat UIs, the OpenAI SDK, Codex CLI, and Gemini CLI.

## Features

- **Zero auth by default** — anonymous Gemini web access, no Google account needed
- **OpenAI-compatible** — `/v1/chat/completions`, `/v1/models`, `/v1/responses`
- **Google-native API** — `/v1beta/models/{model}:generateContent` and
  `:streamGenerateContent` for Gemini CLI compatibility
- **Streaming** — real SSE streaming (`stream: true`) via `httpx`
- **Image input** — base64 data URLs, HTTP(S) image URLs, `input_image`
  (Responses API), and Google `inlineData`; PNG/JPEG/GIF/WEBP/BMP/TIFF/AVIF/HEIC
  detected by file signature
- **Tool calling** — OpenAI-style `tools` / `tool_calls` (prompt-based)
- **Multiple models** — Flash, Thinking, Pro, Auto, Lite (see table below)
- **Thinking depth control** — `@think=N` suffix on the model name
- **Config file, proxy, cookie, retries, optional API keys**
- **Single file** — no package install needed; `httpx` is the only optional dependency

## Requirements

- Python 3.8+
- `httpx` (optional, used for streaming; falls back to stdlib `urllib` without it)

```bash
pip install -r requirements.txt
```

## Quick start

```bash
python gemini_web2api.py
# Listening: http://0.0.0.0:8081
# Base URL:  http://localhost:8081/v1
```

Point any OpenAI-compatible client at it:

| Setting    | Value                          |
| ---------- | ------------------------------ |
| Base URL   | `http://localhost:8081/v1`     |
| API Key    | anything (or leave empty)      |
| Model      | `gemini-3.6-flash`             |

## Configuration

CLI flags override the config file, which overrides defaults:

```bash
python gemini_web2api.py --port 8081 --config config.json \
                         --cookie-file cookie.txt --proxy http://127.0.0.1:7890
```

Config is auto-loaded from `./config.json` or
`~/.config/gemini-web2api/config.json` if present. See
[`config.example.json`](config.example.json) for all options.

| Option               | Default        | Description                                   |
| -------------------- | -------------- | --------------------------------------------- |
| `port`               | `8081`         | HTTP listen port                              |
| `host`               | `0.0.0.0`      | Bind address                                  |
| `default_model`      | `gemini-3.6-flash` | Model used when request omits `model`     |
| `api_keys`           | `[]`           | Empty = no auth; otherwise Bearer/x-api-key   |
| `cookie_file`        | `null`         | Cookie file for real Pro routing + reliability |
| `proxy`              | `null`         | HTTP proxy for upstream requests              |
| `retry_attempts`     | `3`            | Retries on transient upstream errors          |
| `retry_delay_sec`    | `2`            | Delay between retries                         |
| `request_timeout_sec`| `180`          | Upstream request timeout                      |
| `log_requests`       | `true`         | Log requests to stderr                        |
| `temporary_chats`    | `false`        | Gemini "temporary chat" persistence flags     |

> 🔒 **Keep `cookie.txt` and `config.json` out of git** — a `.gitignore` is included.

## API endpoints

| Method | Path                                          | Purpose                        |
| ------ | --------------------------------------------- | ------------------------------ |
| GET    | `/v1/models`                                  | OpenAI model list              |
| POST   | `/v1/chat/completions`                        | Chat completions (+ streaming) |
| POST   | `/v1/responses`                               | Responses API (Codex CLI)      |
| GET    | `/v1beta/models`                              | Google-native model list       |
| POST   | `/v1beta/models/{model}:generateContent`     | Google-native generation       |
| POST   | `/v1beta/models/{model}:streamGenerateContent`| Google-native streaming        |
| GET    | `/`                                           | Health/status                  |

Auth (when `api_keys` is set): `Authorization: Bearer <key>`, `x-api-key`,
`x-goog-api-key`, or `?key=<key>` query param.

## Usage examples

### curl — text

```bash
curl http://localhost:8081/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"gemini-3.6-flash","messages":[{"role":"user","content":"Hello!"}]}'
```

### curl — streaming

```bash
curl -N http://localhost:8081/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"gemini-3.6-flash","stream":true,
       "messages":[{"role":"user","content":"Tell me a short story"}]}'
```

### OpenAI Python SDK

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8081/v1", api_key="anything")
resp = client.chat.completions.create(
    model="gemini-3.6-flash",
    messages=[{"role": "user", "content": "Hello!"}],
)
print(resp.choices[0].message.content)
```

### OpenAI Python SDK — image

```python
resp = client.chat.completions.create(
    model="gemini-3.6-flash",
    messages=[{"role": "user", "content": [
        {"type": "text", "text": "Describe this image"},
        {"type": "image_url", "image_url": {"url": "https://example.com/photo.png"}},
    ]}],
)
```

### Codex CLI / Gemini CLI

Set the base URL to `http://localhost:8081/v1` (Codex uses `/v1/responses`,
Gemini CLI uses `/v1beta`).

### Interactive chat (terminal)

```bash
python chat.py                # Terminal 2, jab tak server Terminal 1 mein chal raha hai
```

Andar commands:

| Command                   | Kaam                                   |
| ------------------------- | -------------------------------------- |
| `/image <url-or-path>`    | Agle message mein image jodo           |
| `/clear`                  | Chat history reset                     |
| `/quit`                   | Band karo                              |

Image ke liye **http(s) URL ya local file path** — dono chalenge. Multi-turn
context (history) bhi maintain hota hai.

## Models

Model choice maps to Gemini's internal `MODE_CATEGORY` field; thinking depth
maps to the thinking field. `@think=N` (0 = deepest, 4 = shallowest) overrides
the default for a single request.

| Model                          | Category        | Default think | Notes                          |
| ------------------------------ | --------------- | ------------- | ------------------------------ |
| `gemini-3.7-flash`             | Flash (1)       | 4             | Latest all-around              |
| `gemini-3.6-flash`             | Flash (1)       | 4             | All-around                     |
| `gemini-3.5-flash`             | Flash (1)       | 4             | Alias for 3.6-flash            |
| `gemini-3.5-flash-thinking`    | Thinking (2)    | 0             | Deep thinking, ~20k char output|
| `gemini-3.1-pro`               | Pro (3)         | 4             | Needs cookie for real routing  |
| `gemini-auto`                  | Auto (4)        | 4             | Automatic selection            |
| `gemini-3.5-flash-thinking-lite`| Dynamic (5)    | 0             | Adaptive thinking depth        |
| `gemini-flash-lite`            | Lite (6)        | 4             | Lightweight/fast               |

## Image input

Images are uploaded through Gemini's Scotty resumable-upload endpoint and
attached to the request as file references.

Supported inputs:

- `{"type":"image_url","image_url":{"url":"data:image/png;base64,..."}}`
- `{"type":"image_url","image_url":{"url":"https://.../photo.jpg"}}`
- `{"type":"input_image","base64":"...","mime_type":"image/png"}` (Responses API)
- `{"inlineData":{"data":"<base64>","mimeType":"image/png"}}` (Google-native)

Formats are detected from the file signature: PNG, JPEG, GIF, WEBP, BMP, TIFF,
AVIF, HEIC. Anonymous upload works but can be rate-limited; a cookie improves
reliability. See [`IMAGE_SUPPORT_NOTES.md`](IMAGE_SUPPORT_NOTES.md) for the
technical details and live-test results.

## Testing

```bash
python test_image_support.py   # 24 offline end-to-end tests (mocked network)
python smoke_test.py           # live test (server chalana zaroori hai)
python smoke_test.py --image path/to/image.png   # live test + image input
python image_test.py path/to/image.png           # sirf image test
```

## Limitations

- **Single-turn only** — every request is an independent Gemini conversation;
  include prior history in the prompt if you need multi-turn context.
- **Undocumented endpoints** — Google may change the payload format or block
  anonymous access; the server auto-refreshes the `bl` build id on HTTP 405.
- **Rate limits / IP challenges** — Google may throttle datacenter IPs;
  a residential IP or cookie is more reliable.
- **Pro routing** — without a cookie, `gemini-3.1-pro` routes like Flash.
- **Token counts** — `usage` numbers are estimates (`len(text) // 4`), not
  real tokenizer counts.
- **Tool calling** — implemented via prompt-injected `tool_call` blocks, so it
  depends on the model following the format.

## Credits

Based on the reverse-engineering work in
[Sophomoresty/gemini-web2api](https://github.com/Sophomoresty/gemini-web2api).
This version inlines the multimodal upload code into a single file and fixes
the image wire format (`[[ref, 1], "image.png"]`) so image input works
anonymously — details in [`IMAGE_SUPPORT_NOTES.md`](IMAGE_SUPPORT_NOTES.md).
