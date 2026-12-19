#!/usr/bin/env python3
"""Live smoke test — server chalana zaroori hai (python gemini_web2api.py).

Usage:
    python smoke_test.py
    python smoke_test.py --url http://localhost:9000
    python smoke_test.py --image test.png
    python smoke_test.py --image test.png --image-prompt "Is image mein kya hai?" --expect "red"

--expect diya ho to jawab mein woh word hona chahiye (case-insensitive) —
isase image ka jawab sahi hai ya nahi, wo verify ho jata hai.

Shell se curl ke json-quoting issues se bachne ke liye ye script use karo.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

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


def get_json(base, path, timeout=30):
    return urllib.request.urlopen(base.rstrip("/") + path, timeout=timeout).read().decode()


def post_json(base, path, payload, timeout=120):
    req = urllib.request.Request(
        base.rstrip("/") + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    return urllib.request.urlopen(req, timeout=timeout).read().decode()


def main():
    ap = argparse.ArgumentParser(description="Live smoke test for gemini-web2api")
    ap.add_argument("--url", default="http://127.0.0.1:8081")
    ap.add_argument("--model", default="gemini-3.6-flash")
    ap.add_argument("--image", default=None, help="Image file for the multimodal test")
    ap.add_argument("--image-prompt", default="Is image mein kya hai? Short mein batao.")
    ap.add_argument("--expect", default=None,
                    help="Keyword jo image ke jawab mein hona chahiye (verification)")
    args = ap.parse_args()
    base = args.url

    print(f"== Server: {base} ==\n")

    # 1. health
    try:
        h = json.loads(get_json(base, "/"))
        check("health", h.get("status") == "ok", str(h)[:120])
    except Exception as e:
        check("health", False, str(e))
        print("\nServer chalu hai? -> python gemini_web2api.py")
        sys.exit(1)

    # 2. models
    try:
        m = json.loads(get_json(base, "/v1/models"))
        ids = [d["id"] for d in m.get("data", [])]
        check("models list", args.model in ids, f"{len(ids)} models")
    except Exception as e:
        check("models list", False, str(e))

    # 3. chat (non-stream)
    try:
        r = json.loads(post_json(base, "/v1/chat/completions",
            {"model": args.model,
             "messages": [{"role": "user", "content": "Reply with exactly: PONG"}]}))
        content = r["choices"][0]["message"]["content"]
        print(f"  Chat answer: {content!r}")
        check("chat non-stream", "PONG" in content.upper(), repr(content)[:120])
    except Exception as e:
        check("chat non-stream", False, str(e))

    # 4. stream (SSE)
    try:
        raw = post_json(base, "/v1/chat/completions",
            {"model": args.model, "stream": True,
             "messages": [{"role": "user", "content": "Count 1 to 3"}]})
        check("stream SSE", "data:" in raw and "[DONE]" in raw,
              raw[:120].replace("\n", " "))
    except Exception as e:
        check("stream SSE", False, str(e))

    # 5. google native
    try:
        r = json.loads(post_json(base, f"/v1beta/models/{args.model}:generateContent",
            {"contents": [{"role": "user", "parts": [{"text": "Say OK"}]}]}))
        txt = r["candidates"][0]["content"]["parts"][0]["text"]
        print(f"  Native answer: {txt!r}")
        check("google native", "OK" in txt.upper(), repr(txt)[:120])
    except Exception as e:
        check("google native", False, str(e))

    # 6. image (optional)
    if args.image:
        try:
            import base64
            import mimetypes
            with open(args.image, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
            mime = mimetypes.guess_type(args.image)[0] or "image/png"
            r = json.loads(post_json(base, "/v1/chat/completions",
                {"model": args.model, "messages": [{"role": "user", "content": [
                    {"type": "text", "text": args.image_prompt},
                    {"type": "image_url",
                     "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ]}]}))
            content = r["choices"][0]["message"]["content"]
            print(f"  Image answer: {content!r}")
            if args.expect:
                ok = args.expect.lower() in content.lower()
                check(f"image answer contains '{args.expect}'", ok, repr(content)[:160])
            else:
                check("image input", bool(content.strip()), repr(content)[:120])
        except Exception as e:
            check("image input", False, str(e))

    print("\n" + "=" * 40)
    print(f"RESULT: {PASS} passed, {FAIL} failed")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
