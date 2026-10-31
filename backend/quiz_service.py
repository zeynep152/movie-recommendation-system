import os
import json
import random
import asyncio
import httpx
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

FALLBACK_QUESTIONS = [
    {
        "question": "Hangi Christopher Nolan filminde rüyalar içinde rüyalara yolculuk yapılır?",
        "options": ["A) Interstellar", "B) Inception", "C) Tenet", "D) Memento"],
        "correct_answer": "B) Inception"
    },
    {
        "question": "Matrix filminde Neo hangi renk hapı seçerek gerçek dünyaya uyanır?",
        "options": ["A) Mavi Hap", "B) Kırmızı Hap", "C) Yeşil Hap", "D) Sarı Hap"],
        "correct_answer": "B) Kırmızı Hap"
    }
]

# Hızlı Lite modeller ve yedek zinciri
MODEL_CHAIN = [
    os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest"),
    "gemini-3.1-flash-lite",
    "gemini-flash-latest"
]

def _is_valid_question(data: dict) -> bool:
    return (
        isinstance(data, dict)
        and "question" in data
        and "options" in data
        and "correct_answer" in data
        and len(data["options"]) == 4
    )

async def _call_gemini(genre_or_film: str, model: str):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"

    prompt = f"""
    '{genre_or_film}' konusu veya filmi hakkında 1 adet 4 seçenekli zorlu sinema sorusu üret.
    CEVABINI SADECE JSON FORMATINDA VER:
    {{
        "question": "Soru metni",
        "options": ["A) ...", "B) ...", "C) ...", "D) ..."],
        "correct_answer": "A) ..."
    }}
    """

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "response_mime_type": "application/json",
            "temperature": 0.7
        }
    }

    async with httpx.AsyncClient(timeout=6.0) as client:
        response = await client.post(url, json=payload)
        if response.status_code == 200:
            res_data = response.json()
            text_content = res_data['candidates'][0]['content']['parts'][0]['text']
            return json.loads(text_content)
        else:
            raise Exception(f"HTTP {response.status_code}")

async def generate_quiz_question(genre_or_film="Genel Sinema"):
    if not GEMINI_API_KEY:
        print("❌ HATA: GEMINI_API_KEY .env dosyasında bulunamadı!")
        return random.choice(FALLBACK_QUESTIONS)

    for model in MODEL_CHAIN:
        try:
            print(f"🔄 {model} deneniyor ({genre_or_film})...")
            # Her model için maks 8 saniye bekle
            question = await asyncio.wait_for(_call_gemini(genre_or_film, model), timeout=8.0)
            if question and _is_valid_question(question):
                print(f"✅ {model} CANLI SORUYU BAŞARIYLA GETİRDİ! ({genre_or_film})")
                return question
        except Exception as e:
            print(f"⚠️ {model} başarısız: {type(e).__name__} ({e})")

    print("⚠️ Tüm canlı modeller denendi, yanıt alınamadı. Yedek soruya geçildi.")
    return random.choice(FALLBACK_QUESTIONS)