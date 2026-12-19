"""End-to-end tests proving image input works in the patched single-file gemini_web2api.py.

Google/Gemini network calls are mocked — no real network needed. The tests prove:
  1. MIME sniffing from bytes
  2. OpenAI multimodal message parsing (image_url data URLs, http URLs, input_image)
  3. Scotty resumable upload flow produces Gemini file refs (headers verified)
  4. Full HTTP round-trip: /v1/chat/completions (+stream) and /v1beta generateContent
     pass the uploaded file refs into the StreamGenerate payload
"""
import base64
import importlib.util
import json
import struct
import threading
import urllib.request
import zlib

spec = importlib.util.spec_from_file_location("gw2a", "gemini_web2api.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

mod.CONFIG["api_keys"] = []          # auth off for tests
mod.CONFIG["log_requests"] = True

PASS = 0
FAIL = 0

def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {extra}")

# ── a minimal valid PNG (1x1) ────────────────────────────────────────────────
def make_png():
    def chunk(typ, data):
        c = typ + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\x00\x00")
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", idat) + chunk(b"IEND", b""))

PNG = make_png()
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 8          # jpeg signature
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 8

# ── mock the network layer ───────────────────────────────────────────────────
UPLOADED_REF = "/u/0/_/BardChatUi/data/assistant.lamda.BardFrontendService/sync/test/fileid123"
upload_calls = []

class FakeResp:
    def __init__(self, headers=None, body=b""):
        self.headers = headers or {}
        self._body = body
    def read(self):
        return self._body

def fake_urlopen(req, context=None, timeout=None):
    url = req.full_url
    upload_calls.append((url, dict(req.headers)))
    if url == "https://gemini.google.com/app":
        raise Exception("no network (page tokens) -> anonymous defaults expected")
    if url == "https://content-push.googleapis.com/upload/":
        return FakeResp({"X-Goog-Upload-URL": "https://content-push.googleapis.com/upload/session123"})
    if url.startswith("https://content-push.googleapis.com/upload/session123"):
        return FakeResp({}, UPLOADED_REF.encode())
    if url == "https://example.com/test.png":
        return FakeResp({}, PNG)
    if "StreamGenerate" in url:
        stream_calls.append(req.data)
        return FakeResp({}, _fake_raw("MOCKED_OK_SEE_IMAGE").encode())
    raise Exception("unexpected url: " + url)

mod.urllib.request.urlopen = fake_urlopen
stream_calls = []

# ── mock the Gemini StreamGenerate text extraction (captures wire payload) ──
gen_calls = []

def _fake_raw(text):
    """Build a raw StreamGenerate-shaped response that extract_response_text parses."""
    inner = [None, None, None, None, [[None, [text]]]]
    inner_str = json.dumps(inner)
    line = json.dumps([["wrb.fr", None, inner_str, None, "p" * 250]])  # parser needs len(line) >= 200
    return line

def fake_gen(prompt, model_id, think_mode, file_refs=None):
    gen_calls.append({"prompt": prompt, "file_refs": file_refs})
    return _fake_raw("MOCKED_OK_SEE_IMAGE")

def fake_iter(prompt, model_id, think_mode, file_refs=None):
    gen_calls.append({"prompt": prompt, "file_refs": file_refs})
    for w in ["MOCK", "ED_", "STREAM_OK"]:
        yield w

REAL_gen = mod.gemini_stream_generate  # keep the real one for wire checks
mod.gemini_stream_generate = fake_gen
mod.gemini_stream_generate_iter = fake_iter

print("== 1. MIME detection ==")
check("png", mod.detect_image_mime(PNG) == "image/png")
check("jpeg", mod.detect_image_mime(JPEG) == "image/jpeg")
check("webp", mod.detect_image_mime(WEBP) == "image/webp")

print("== 2. OpenAI multimodal message parsing ==")
data_url = "data:image/png;base64," + base64.b64encode(PNG).decode()
msgs = [{"role": "user", "content": [
    {"type": "text", "text": "Describe this image"},
    {"type": "image_url", "image_url": {"url": data_url}},
]}]
prompt, images = mod.messages_to_prompt(msgs)
check("data URL parsed", len(images) == 1 and isinstance(images[0][0], bytes) and images[0][0] == PNG,
      f"images={images}")
check("text kept", "Describe this image" in prompt)

msgs2 = [{"role": "user", "content": [
    {"type": "text", "text": "what is this?"},
    {"type": "image_url", "image_url": {"url": "https://example.com/test.png"}},
]}]
_, images2 = mod.messages_to_prompt(msgs2)
check("http URL parsed", images2 and images2[0][0] == "https://example.com/test.png")

msgs3 = [{"role": "user", "content": [
    {"type": "input_image", "base64": base64.b64encode(PNG).decode(), "mime_type": "image/png"},
    {"type": "input_text", "text": "responses api style"},
]}]
_, images3 = mod.messages_to_prompt(msgs3)
check("input_image (Responses API) parsed", images3 and images3[0][0] == PNG)

print("== 3. Scotty upload flow (mocked) ==")
refs = mod.upload_images(images)
check("upload returns ref", refs == [UPLOADED_REF], f"refs={refs}")
start_headers = {k.lower(): v for k, v in
                 next(h for u, h in upload_calls if u == "https://content-push.googleapis.com/upload/").items()}
check("Push-ID sent", start_headers.get("push-id") == "feeds/mcudyrk2a4khkz",
      str(start_headers))
check("resumable protocol", start_headers.get("x-goog-upload-protocol") == "resumable")
check("content-type header", start_headers.get("x-goog-upload-header-content-type") == "image/png")
finalize = {k.lower(): v for k, v in
            next(h for u, h in upload_calls if u.startswith("https://content-push.googleapis.com/upload/session123")).items()}
check("finalize command", finalize.get("x-goog-upload-command") == "upload, finalize")

print("== 3b. Wire payload structure (the actual fix) ==")
# Call the real payload builder through the mocked StreamGenerate URL and
# verify the file ref is wrapped as [[ref, 1], "image.png"] — the format the
# live backend accepts ([[None, None, ref]] is rejected with error 1003).
REAL_gen("wire check", 1, 4, [UPLOADED_REF])
import urllib.parse as _up
freq = json.loads(_up.parse_qs(stream_calls[-1].decode())["f.req"][0])
inner = json.loads(freq[1])
check("file slot uses [[ref,1], name]", inner[0][3] == [[[UPLOADED_REF, 1], "image.png"]],
      str(inner[0][3]))
check("text prompt in slot 0", inner[0][0] == "wire check")

print("== 4. End-to-end HTTP (in-process server) ==")
from socketserver import ThreadingMixIn
from http.server import HTTPServer

class ThreadedServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

server = ThreadedServer(("127.0.0.1", 18081), mod.GeminiHandler)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE_HOST, BASE_PORT = "127.0.0.1", 18081

import http.client

def post(path, payload):
    conn = http.client.HTTPConnection(BASE_HOST, BASE_PORT, timeout=20)
    conn.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
    r = conn.getresponse()
    body = r.read()
    conn.close()
    return r.status, body

# 4a. chat/completions with base64 image
gen_calls.clear()
status, body = post("/v1/chat/completions", {
    "model": "gemini-3.5-flash",
    "messages": [{"role": "user", "content": [
        {"type": "text", "text": "Describe this image"},
        {"type": "image_url", "image_url": {"url": data_url}},
    ]}],
})
resp = json.loads(body)
check("chat 200", status == 200)
check("mocked answer returned", resp["choices"][0]["message"]["content"] == "MOCKED_OK_SEE_IMAGE")
check("file ref reached payload", gen_calls[0]["file_refs"] == [UPLOADED_REF], str(gen_calls[0]))

# 4b. chat/completions with http image URL
gen_calls.clear()
status, body = post("/v1/chat/completions", {
    "model": "gemini-3.5-flash",
    "messages": [{"role": "user", "content": [
        {"type": "text", "text": "what is this?"},
        {"type": "image_url", "image_url": {"url": "https://example.com/test.png"}},
    ]}],
})
check("http-url image 200", status == 200)
check("image fetched then uploaded", gen_calls[0]["file_refs"] == [UPLOADED_REF], str(gen_calls[0]))

# 4c. streaming with image
gen_calls.clear()
conn = http.client.HTTPConnection(BASE_HOST, BASE_PORT, timeout=20)
conn.request("POST", "/v1/chat/completions",
             json.dumps({"model": "gemini-3.5-flash", "stream": True,
                         "messages": [{"role": "user", "content": [
                             {"type": "image_url", "image_url": {"url": data_url}},
                             {"type": "text", "text": "stream it"}]}]}),
             {"Content-Type": "application/json"})
r = conn.getresponse()
sse = r.read().decode()
conn.close()
check("stream 200", r.status == 200)
check("sse chunks", "MOCK" in sse and "STREAM_OK" in sse, sse[:200])
check("stream passed file refs", gen_calls[0]["file_refs"] == [UPLOADED_REF])

# 4d. Google-native endpoint with inlineData
gen_calls.clear()
status, body = post("/v1beta/models/gemini-3.5-flash:generateContent", {
    "contents": [{"role": "user", "parts": [
        {"text": "google native style"},
        {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(PNG).decode()}},
    ]}],
})
check("native 200", status == 200)
check("native passed file refs", gen_calls[0]["file_refs"] == [UPLOADED_REF], str(gen_calls[0]))

server.shutdown()
print(f"\n{'='*40}\nRESULT: {PASS} passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
