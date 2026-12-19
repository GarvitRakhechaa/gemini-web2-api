#!/usr/bin/env python3
"""Interactive chat client for gemini-web2api — server chalta rahe, tum baat karte raho.

Pehle server chalao (Terminal 1):  python gemini_web2api.py
Phir chat shuru karo (Terminal 2): python chat.py

Usage:
    python chat.py
    python chat.py --model gemini-3.6-flash
    python chat.py --url http://localhost:8081/v1

Chat ke andar commands:
    /image <url-ya-local-path> [sawal]   image jodo (agli baat mein, ya turant bhejo)
    /clear                       history reset
    /help                        help dikhao
    /quit                        band karo

Image URL directly chalenge to server khud download karke upload karega.
Path mein space ho to quotes mein likho: /image "my photo.jpg"
"""
import argparse
import base64
import json
import mimetypes
import os
import re
import sys
import urllib.request

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False


def build_ref(path_or_url):
    """Local file -> base64 data URL ; http(s) URL -> waise hi."""
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    if not os.path.isfile(path_or_url):
        raise FileNotFoundError(path_or_url)
    with open(path_or_url, "rb") as f:
        raw = f.read()
    mime = mimetypes.guess_type(path_or_url)[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


def ask(base, model, messages, stream=True, timeout=180):
    """Gemini se jawab lo aur print karo. Returns full text."""
    payload = {"model": model, "messages": messages, "stream": bool(stream)}

    if not stream or not HAS_HTTPX:
        payload["stream"] = False
        req = urllib.request.Request(
            base + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        r = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode())
        text = r["choices"][0]["message"]["content"] or ""
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
        return text

    full = ""
    with httpx.Client(timeout=timeout) as client:
        with client.stream("POST", base + "/chat/completions",
                           json=payload,
                           headers={"Content-Type": "application/json"}) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[6:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                piece = (choices[0].get("delta") or {}).get("content")
                if piece:
                    sys.stdout.write(piece)
                    sys.stdout.flush()
                    full += piece
    sys.stdout.write("\n")
    sys.stdout.flush()
    return full


def main():
    ap = argparse.ArgumentParser(description="Interactive chat for gemini-web2api")
    ap.add_argument("--url", default="http://127.0.0.1:8081/v1")
    ap.add_argument("--model", default="gemini-3.6-flash")
    ap.add_argument("--no-stream", action="store_true", help="Streaming band karo")
    args = ap.parse_args()
    base = args.url.rstrip("/")
    stream = not args.no_stream

    print(f"gemini-web2api chat — {base} | model: {args.model} | stream: {'on' if stream else 'off'}")
    print("Commands: /image <url-or-path> [sawal] · /clear · /help · /quit")
    print("-" * 50)

    messages = []
    state = {"pending_image": None}

    def send(text):
        if state["pending_image"]:
            try:
                ref = build_ref(state["pending_image"])
            except Exception as e:
                print(f"[image load fail: {e}]")
                return
            messages.append({"role": "user", "content": [
                {"type": "text", "text": text},
                {"type": "image_url", "image_url": {"url": ref}},
            ]})
            state["pending_image"] = None
        else:
            messages.append({"role": "user", "content": text})

        print("Gemini> ", end="", flush=True)
        try:
            answer = ask(base, args.model, messages, stream=stream)
        except Exception as e:
            print(f"\n[error: {e}]")
            messages.pop()  # fail hua message history se hatao
            return
        messages.append({"role": "assistant", "content": answer})

    while True:
        try:
            line = input("tum> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAlvida!")
            break

        if not line:
            continue
        if line in ("/quit", "/exit"):
            print("Alvida!")
            break
        if line == "/clear":
            messages.clear()
            state["pending_image"] = None
            print("[history reset]")
            continue
        if line in ("/help", "/?"):
            print("  /image <url-or-path> [sawal]  image jodo (agli baat ya turant bhejo)")
            print("  /clear                      history reset")
            print("  /quit                       band karo")
            print("  Path mein space ho to quotes mein likho.")
            continue
        if line.startswith("/image"):
            rest = line[len("/image"):].strip()
            if not rest:
                print("  usage: /image <url-or-path> [sawal]")
                continue
            # Pehla token = path (quotes ke andar space ho to bhi), baaki = sawal
            m = re.match(r'^("(.*?)"|\'(.*?)\'|(\S+))\s*(.*)$', rest, re.DOTALL)
            if not m:
                print("  usage: /image <url-or-path> [sawal]")
                continue
            img = m.group(2) or m.group(3) or m.group(4)
            sawal = (m.group(5) or "").strip() or None
            try:
                build_ref(img)  # validate
            except Exception as e:
                print(f"[image nahi mili: {e}]")
                continue
            state["pending_image"] = img
            if sawal:
                print(f"[image attach: {img}]")
                send(sawal)
            else:
                print(f"[image attach ho gayi: {img}]  (ab sawal likho)")
            continue

        send(line)


if __name__ == "__main__":
    main()
