import base64, json, urllib.request
path = r"C:\Users\garvi\Downloads\test.png"   # <<< APNI IMAGE KA PATH YAHAN LIKHO
with open(path, "rb") as f:
    b64 = base64.b64encode(f.read()).decode()
ext = path.split(".")[-1].lower()
mime = {"jpg":"image/jpeg","jpeg":"image/jpeg","png":"image/png",
        "webp":"image/webp","gif":"image/gif"}.get(ext, "image/png")
body = json.dumps({
    "model": "gemini-3.5-flash",
    "messages": [{"role": "user", "content": [
        {"type": "text", "text": "Is image mein kya hai? Short mein batao."},
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
    ]}],
}).encode()
req = urllib.request.Request("http://127.0.0.1:8081/v1/chat/completions", data=body,
                             headers={"Content-Type": "application/json"})
resp = json.loads(urllib.request.urlopen(req, timeout=120).read())
print("Gemini bola:", resp["choices"][0]["message"]["content"])
