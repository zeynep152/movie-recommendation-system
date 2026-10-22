import os
import json
import random
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Gemini yoğun olduğunda kullanılacak çeşitli yedek soru havuzu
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
    },
    {
        "question": "Yüzüklerin Efendisi serisinde Tek Yüzük hangi dağın ateşinde yok edilebilir?",
        "options": ["A) Erebor", "B) Karadras", "C) Hüküm Dağı (Mount Doom)", "D) Gundabad"],
        "correct_answer": "C) Hüküm Dağı (Mount Doom)"
    },
    {
        "question": "Yıldız Savaşları (Star Wars) evreninde 'Güç sizinle olsun' ifadesinin orijinali nedir?",
        "options": ["A) May the Force be with you", "B) Live long and prosper", "C) I am Iron Man", "D) Winter is coming"],
        "correct_answer": "A) May the Force be with you"
    }
]

def generate_quiz_question(genre="Genel Sinema"):
    if not GEMINI_API_KEY:
        return random.choice(FALLBACK_QUESTIONS)

    client = genai.Client(api_key=GEMINI_API_KEY)

    prompt = f"""
    Sen Cinemod uygulamasının Quiz Night modülü için soru üreten bir yapay zekasın.
    {genre} kategorisinde zorlayıcı ama eğlenceli 1 adet 4 seçenekli sinema sorusu üret.
    
    CEVABINI SADECE VE SADECE AŞAĞIDAKİ JSON FORMATINDA VER. BAŞKA HİÇBİR AÇIKLAMA VEYA METİN YAZMA!
    
    {{
        "question": "Soru metni buraya",
        "options": ["A) Seçenek 1", "B) Seçenek 2", "C) Seçenek 3", "D) Seçenek 4"],
        "correct_answer": "A) Seçenek 1"
    }}
    """

    try:
        response = client.models.generate_content(
            model="gemini-3.8-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.7,
            ),
        )
        if response and response.text:
            return json.loads(response.text)
    except Exception as e:
        print(f"⚠️ Gemini API Hatası: {e}")

    # Yapay zeka servis dışı ise rastgele farklı bir soru seç
    return random.choice(FALLBACK_QUESTIONS)