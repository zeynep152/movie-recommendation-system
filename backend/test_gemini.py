import os, time, httpx
from dotenv import load_dotenv

load_dotenv()
key = os.getenv("GEMINI_API_KEY")
H = {"x-goog-api-key": key}
BASE = "https://generativelanguage.googleapis.com/v1beta"

# 1) generateContent destekleyen flash modellerini listele
r = httpx.get(f"{BASE}/models?pageSize=200", headers=H, timeout=20)
names = [
    m["name"].replace("models/", "")
    for m in r.json().get("models", [])
    if "generateContent" in m.get("supportedGenerationMethods", [])
]
print("Bulunan modeller:", [n for n in names if "flash" in n])

# 2) Aday modelleri kısa timeout ile dene
adaylar = ["gemini-flash-latest", "gemini-flash-lite-latest", "gemini-3.8-flash", "gemini-2.5-flash-lite"]
payload = {"contents": [{"parts": [{"text": "Sadece 'merhaba' yaz."}]}]}

for model in adaylar:
    start = time.time()
    try:
        r = httpx.post(f"{BASE}/models/{model}:generateContent", json=payload, headers=H, timeout=25)
        print(f"{model}: {r.status_code} | {round(time.time()-start,1)} sn | {r.text[:120]!r}")
    except Exception as e:
        print(f"{model}: {type(e).__name__} | {round(time.time()-start,1)} sn")