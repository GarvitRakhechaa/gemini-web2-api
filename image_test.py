#!/usr/bin/env python3
"""Quick live test — local image bhejo running server ko, Gemini ka jawab print karo.

Usage:
    python image_test.py path/to/image.png
    python image_test.py path/to/image.png --model gemini-3.6-flash
    python image_test.py --url http://localhost:9000/v1 path/to/image.png

Image path: argv[1], ya IMAGE_TEST_PATH env, default "test.png"
Server URL: --url, ya IMAGE_TEST_URL env, default http://127.0.0.1:8081/v1
Pehle server chalao: python gemini_web2api.py
"""
import argparse
import base64
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:8081/v1"
DEFAULT_MODEL = "gemini-3.6-flash"


def main():
    parser = argparse.ArgumentParser(description="Live image test for gemini-web2api")
    parser.add_argument(
        "image", nargs="?", default=os.environ.get("IMAGE_TEST_PATH", "test.png"),
        help="Image file path (default: test.png / IMAGE_TEST_PATH)",
    )
    parser.add_argument(
        "--url", default=os.environ.get("IMAGE_TEST_URL", DEFAULT_URL),
        help="Server base URL (default: http://127.0.0.1:8081/v1)",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Model name")
    parser.add_argument("--prompt", default="Is image mein kya hai? Short mein batao.")
    args = parser.parse_args()

    if not os.path.isfile(args.image):
        sys.exit(f"Image not found: {args.image}")

    with open(args.image, "rb") as f:
        raw = f.read()
    b64 = base64.b64encode(raw).decode()
    mime = mimetypes.guess_type(args.image)[0] or "image/png"

    body = json.dumps({
        "model": args.model,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": args.prompt},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]}],
    }).encode()

    req = urllib.request.Request(
        args.url.rstrip("/") + "/chat/completions", data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        resp = json.loads(urllib.request.urlopen(req, timeout=180).read())
    except urllib.error.HTTPError as e:
        sys.exit(f"Server error {e.code}: {e.read().decode(errors='replace')[:500]}")

    print("Gemini bola:", resp["choices"][0]["message"]["content"])


if __name__ == "__main__":
    main()
