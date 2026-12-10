import os
import asyncio
import json
import random
import hashlib
import string
import time
from typing import Optional
from fastapi import FastAPI, HTTPException, Depends, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from google import genai
from db_connection import get_db, get_random_popular_movies
from ml_logic import ml_manager
from websocket_manager import manager
import gamification

app = FastAPI(title="CINEMOD API")

# Gemini Client Kurulumu (GEMINI_API_KEY ortam değişkeninden okur)
client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

# Hızlı ve güvenilir model öncelik sırası (Fallback Chain)
MODEL_CHAIN = [
    "gemini-flash-lite-latest",
    "gemini-3.1-flash-lite",
    "gemini-flash-latest"
]

async def generate_quiz_question(genre: str = "Sinema") -> dict:
    """
    Gemini API kullanarak hızlı ve garantili JSON formatında quiz sorusu üretir.
    """
    prompt = f"""
    '{genre}' konusu/filmi hakkında zorluk seviyesi orta olan 1 adet çoktan seçmeli sinema sorusu üret.
    
    Yanıtı SADECE aşağıdaki JSON formatında ver, başka hiçbir açıklama metni ekleme:
    {{
        "question": "Soru metni buraya",
        "options": ["A Şıkkı", "B Şıkkı", "C Şıkkı", "D Şıkkı"],
        "correct_answer": "Doğru olan şıkkın birebir metni"
    }}
    """

    for model_name in MODEL_CHAIN:
        try:
            # 8 saniyelik timeout ile hızlı yanıt zorlaması
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    client.models.generate_content,
                    model=model_name,
                    contents=prompt,
                    config={"response_mime_type": "application/json"}
                ),
                timeout=8.0
            )
            
            raw_text = response.text.strip()
            # JSON bloğu temizliği (varsa markdown işaretlerini kaldırır)
            if raw_text.startswith("```json"):
                raw_text = raw_text.replace("```json", "").replace("```", "").strip()
            
            return json.loads(raw_text)

        except Exception as e:
            print(f"⚠️ {model_name} ile soru üretilemedi ({e}), bir sonraki modele geçiliyor...")
            continue

    # Fallback: API bağlantısı tamamen koparsa veya timeout olursa uygulamanın çökmemesi için yedek soru
    return {
        "question": f"'{genre}' filminin yönetmeni kimdir?",
        "options": ["Christopher Nolan", "Quentin Tarantino", "Martin Scorsese", "Steven Spielberg"],
        "correct_answer": "Christopher Nolan"
    }


# --- CORS AYARLARI ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- MODELLER (Pydantic) ---
class FavoriteRequest(BaseModel):
    user_id: int
    movie_id: int

class UserLogin(BaseModel):
    email: str
    password: str

class UserRegister(BaseModel):
    username: str
    email: str
    password: str

class WatchlistRequest(BaseModel):
    user_id: int
    movie_id: int

class CreateRoomRequest(BaseModel):
    min_players: int = 2
    max_players: int = 8
    countdown_seconds: int = 30

class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, room_id: str):
        await websocket.accept()
        if room_id not in self.active_connections:
            self.active_connections[room_id] = []
        self.active_connections[room_id].append(websocket)

    def disconnect(self, websocket: WebSocket, room_id: str):
        if room_id in self.active_connections:
            if websocket in self.active_connections[room_id]:
                self.active_connections[room_id].remove(websocket)
            if not self.active_connections[room_id]:
                del self.active_connections[room_id]

    async def broadcast_json(self, data: dict, room_id: str):
        if room_id in self.active_connections:
            for connection in list(self.active_connections[room_id]):
                try:
                    await connection.send_json(data)
                except Exception as e:
                    print(f"Broadcast hatası: {e}")

    async def broadcast(self, message: str, room_id: str):
        if room_id in self.active_connections:
            for connection in list(self.active_connections[room_id]):
                try:
                    await connection.send_text(message)
                except Exception as e:
                    print(f"Broadcast metin hatası: {e}")

manager = ConnectionManager()

# Şifreleri güvenli hale getiren yardımcı fonksiyon
def hash_password(password: str):
    return hashlib.sha256(password.encode()).hexdigest()

# Duygu ve Tür eşleşmeleri (Inside Out mantığı)
GENRE_COLORS = {
    28: {"name": "Aksiyon", "emotion": "Öfke"},
    35: {"name": "Komedi", "emotion": "Neşe"},
    18: {"name": "Dram", "emotion": "Hüzün"},
    27: {"name": "Korku", "emotion": "Korku"},
    10749: {"name": "Romantik", "emotion": "Sevgi"},
    878: {"name": "Bilim Kurgu", "emotion": "Merak"}
}

# --- AÇILIŞTA ML MODELİNİ ÇALIŞTIR ---
@app.on_event("startup")
def startup_event():
    ml_manager.build_knn()
    gamification.init_stats_table()

# --- API ENDPOINT'LERİ ---

@app.post("/users/login")
async def login(req: UserLogin):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username FROM users WHERE email=? AND password_hash=?", 
                   (req.email, hash_password(req.password)))
    user = cursor.fetchone()
    conn.close()
    if not user:
        raise HTTPException(status_code=401, detail="Hatalı giriş")
    return {"user_id": user["id"], "username": user["username"]}

@app.post("/users/register")
async def register(req: UserRegister):
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
            (req.username, req.email, hash_password(req.password))
        )
        conn.commit()
        return {"status": "success", "message": "Kayıt başarılı"}
    except Exception as e:
        raise HTTPException(status_code=400, detail="Bu e-posta veya kullanıcı adı zaten kullanımda.")
    finally:
        conn.close()

@app.get("/recommendations/{user_id}")
async def get_recommendations(user_id: int):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT movie_id FROM favorites WHERE user_id = ?", (user_id,))
    favs = [row["movie_id"] for row in cursor.fetchall()]
    
    if not favs:
        cursor.execute("SELECT * FROM movies LIMIT 6")
        res = [dict(m) for m in cursor.fetchall()]
        conn.close()
        return res

    recommendations = []
    for fav_id in favs:
        if fav_id in ml_manager.movie_index:
            idx = ml_manager.movie_index[fav_id]
            _, indices = ml_manager.model.kneighbors([ml_manager.matrix[idx]], n_neighbors=5)
            for i in indices[0]:
                mid = ml_manager.movie_ids[i]
                if mid not in favs:
                    cursor.execute("SELECT * FROM movies WHERE id=?", (mid,))
                    m = cursor.fetchone()
                    if m: recommendations.append(dict(m))
    
    conn.close()
    if not recommendations:
        return []
    return random.sample(recommendations, min(len(recommendations), 10))

@app.get("/movies/lists/popular")
async def popular():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM movies ORDER BY popularity DESC LIMIT 10")
    res = [dict(m) for m in cursor.fetchall()]
    conn.close()
    return res

@app.get("/movies/lists/top-rated")
async def top_rated():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM movies ORDER BY vote_average DESC, vote_count DESC LIMIT 10")
    res = [dict(m) for m in cursor.fetchall()]
    conn.close()
    return res

@app.get("/movies/lists/mood-esintisi")
async def mood_esintisi():
    conn = get_db()
    cursor = conn.cursor()
    
    genre_id = random.choice(list(GENRE_COLORS.keys()))
    mood_info = GENRE_COLORS[genre_id]
    
    cursor.execute("""
        SELECT * FROM movies m 
        JOIN movie_genres mg ON m.id = mg.movie_id 
        WHERE mg.genre_id = ? 
        ORDER BY m.popularity DESC 
        LIMIT 10
    """, (genre_id,))
    movies = [dict(m) for m in cursor.fetchall()]
    conn.close()
    
    return {
        "mood_name": mood_info["name"],
        "emotion": mood_info["emotion"],
        "movies": movies
    }

@app.get("/favorites/{user_id}")
async def favorites(user_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT m.* FROM movies m JOIN favorites f ON m.id = f.movie_id WHERE f.user_id=?", (user_id,))
    res = [dict(m) for m in cursor.fetchall()]
    conn.close()
    return res

@app.post("/favorites/add")
async def add_fav(req: FavoriteRequest):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO favorites (user_id, movie_id) VALUES (?,?)", (req.user_id, req.movie_id))
        conn.commit()
        return {"status": "ok"}
    except:
        return {"status": "error"}
    finally:
        conn.close()

@app.get("/watchlist/{user_id}")
async def get_watchlist(user_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM movies m 
        JOIN watchlist w ON m.id = w.movie_id 
        WHERE w.user_id = ? 
    """, (user_id,))
    res = [dict(m) for m in cursor.fetchall()]
    conn.close()
    return res

@app.post("/watchlist/add")
async def add_to_watchlist(req: WatchlistRequest):
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO watchlist (user_id, movie_id) VALUES (?,?)", 
                       (req.user_id, req.movie_id))
        conn.commit()
        return {"status": "success", "message": "İzleme listesine eklendi"}
    except:
        return {"status": "exists", "message": "Zaten listede"}
    finally:
        conn.close()

@app.get("/user/{user_id}/emotion-profile")
async def get_user_emotion_profile(user_id: int):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT movie_id FROM favorites WHERE user_id = ?", (user_id,))
    fav_ids = [row["movie_id"] for row in cursor.fetchall()]
    
    if not fav_ids:
        conn.close()
        return {"profile": {}}

    profile_counts = {"Neşe": 0, "Hüzün": 0, "Öfke": 0, "Korku": 0, "Sevgi": 0, "Merak": 0}
    
    for m_id in fav_ids:
        cursor.execute("SELECT genre_id FROM movie_genres WHERE movie_id = ?", (m_id,))
        genres = [row["genre_id"] for row in cursor.fetchall()]
        for g_id in genres:
            if g_id in GENRE_COLORS:
                emotion_key = GENRE_COLORS[g_id]["emotion"]
                profile_counts[emotion_key] += 1

    total_points = sum(profile_counts.values())
    profile_percentages = {}
    
    if total_points > 0:
        for emotion, count in profile_counts.items():
            percentage = int((count / total_points) * 100)
            if percentage > 0:
                profile_percentages[emotion] = percentage
    
    conn.close()
    return {"profile": profile_percentages}

# --- WEBSOCKET & BAN/PICK AKIŞI ---

from db_connection import get_random_popular_movies, get_movie_year, get_random_movies_with_year  # db_connection'dan import edildi
from quiz_service import FALLBACK_QUESTIONS

ROOM_STATES = {}
TOTAL_QUESTIONS = 10
MAX_PLAYERS_LIMIT = 8
QUESTION_TIME = 15            # Her soru için cevap süresi (sn)
RANK_BONUS = [3, 2, 1]        # Oyun sonunda ilk 3'e verilen sıralama puanı

BACKGROUND_TASKS = set()      # Arka plan görevlerinin referansı (çöp toplayıcı silmesin diye)

def run_background(coro):
    task = asyncio.create_task(coro)
    BACKGROUND_TASKS.add(task)
    task.add_done_callback(BACKGROUND_TASKS.discard)
    return task

def speed_points(elapsed: float) -> int:
    """Hız odaklı puan (10 üzerinden): anında bilen 10, süre bitmek üzereyken bilen 5 puan alır."""
    ratio = min(max(elapsed / QUESTION_TIME, 0), 1)
    return int(round(10 - 5 * ratio))

def new_room_state(min_players: int = 2, max_players: int = MAX_PLAYERS_LIMIT, countdown_seconds: int = 30) -> dict:
    return {
        "players": [],
        "player_sockets": {},          # Bağlı oyuncular: isim -> websocket
        "selected_movies": get_random_popular_movies(5),  # DB'den rastgele 5 film çekiliyor
        "banned_movies": [],
        "active_movie": None,
        "current_turn_index": 0,
        "scores": {},
        "current_question": None,
        "question_answered": False,
        "question_count": 1,
        "answered_players": set(),
        "asked_questions": [],
        "question_id": 0,              # Her yeni soruda artar (süre dolumu kontrolü için)
        "question_start": None,        # Sorunun yayınlandığı an
        "round_points": {},            # Bu soruda doğru bilenler: isim -> kazanılan puan
        "game_started": False,
        "game_over": False,
        # Çok oyunculu lobi ayarları
        "min_players": min_players,
        "max_players": max_players,
        "countdown_seconds": countdown_seconds,
        "countdown_end": None,         # Geri sayımın biteceği an (time.time())
        "countdown_task": None,
    }

def lobby_state_payload(state: dict) -> dict:
    seconds_left = None
    if state["countdown_end"] is not None:
        seconds_left = max(0, int(state["countdown_end"] - time.time()))
    return {
        "type": "ROOM_STATE",
        "game_started": False,
        "players": state["players"],
        "scores": state["scores"],
        "min_players": state["min_players"],
        "max_players": state["max_players"],
        "countdown_seconds_left": seconds_left
    }

def game_state_payload(state: dict) -> dict:
    current_turn = None
    if state["active_movie"] is None and state["players"]:
        current_turn = state["players"][state["current_turn_index"]]
    return {
        "type": "ROOM_STATE",
        "game_started": True,
        "players": state["players"],
        "movies": state["selected_movies"],
        "banned_movies": state["banned_movies"],
        "current_turn": current_turn,
        "scores": state["scores"],
        "active_movie": state["active_movie"],
        "current_question": state["current_question"],
        "question_count": state["question_count"],
        "time_limit": QUESTION_TIME,
        "question_time_left": question_time_left(state)
    }

def question_time_left(state: dict):
    if state["question_start"] is None or state["question_answered"]:
        return None
    return max(0, int(QUESTION_TIME - (time.time() - state["question_start"])))

def connected_players(state: dict) -> list:
    return [p for p in state["players"] if p in state["player_sockets"]]

def next_turn_index(state: dict) -> int:
    """Eleme sırasını bağlı olan bir sonraki oyuncuya geçirir (N oyuncu destekli)."""
    n = len(state["players"])
    for step in range(1, n + 1):
        i = (state["current_turn_index"] + step) % n
        if state["players"][i] in state["player_sockets"]:
            return i
    return state["current_turn_index"]

async def start_game(room_id: str):
    state = ROOM_STATES[room_id]
    if state["game_started"]:
        return
    if state["countdown_task"] is not None:
        state["countdown_task"].cancel()
        state["countdown_task"] = None
    state["countdown_end"] = None
    state["game_started"] = True
    state["current_turn_index"] = 0
    await manager.broadcast_json(game_state_payload(state), room_id)

async def run_countdown(room_id: str):
    state = ROOM_STATES.get(room_id)
    if not state:
        return
    await asyncio.sleep(state["countdown_seconds"])
    state["countdown_task"] = None
    # Süre doldu: en az oyuncu sayısı sağlanıyorsa mevcut katılımcılarla başlat
    if not state["game_started"] and len(state["players"]) >= state["min_players"]:
        await start_game(room_id)

def update_countdown(state: dict, room_id: str):
    """Minimum oyuncu sayısına ulaşılınca geri sayımı başlatır, altına düşülürse iptal eder."""
    count = len(state["players"])
    if count >= state["min_players"] and state["countdown_task"] is None:
        state["countdown_end"] = time.time() + state["countdown_seconds"]
        state["countdown_task"] = run_background(run_countdown(room_id))
    elif count < state["min_players"] and state["countdown_task"] is not None:
        state["countdown_task"].cancel()
        state["countdown_task"] = None
        state["countdown_end"] = None

def fallback_question(movie: str, asked_questions: list) -> dict:
    """Gemini yanıt vermezse filme özel, doğruluğu DB'den gelen yedek soru."""
    year = get_movie_year(movie)
    question = f"'{movie}' filmi hangi yıl vizyona girdi?"
    if year and question not in asked_questions:
        options = [str(year)] + [str(year + d) for d in random.sample([-3, -2, -1, 1, 2, 3], 3)]
        random.shuffle(options)
        return {"question": question, "options": options, "correct_answer": str(year)}

    # Daha önce sorulmamış hazır yedek soru varsa onu kullan
    unused = [q for q in FALLBACK_QUESTIONS if q["question"] not in asked_questions]
    if unused:
        return random.choice(unused)

    # Son çare: DB'den rastgele filmlerle "hangisi daha eski" sorusu (her seferinde farklı)
    movies = get_random_movies_with_year(4)
    if len(movies) == 4:
        oldest = min(movies, key=lambda m: m[1])[0]
        return {
            "question": "Aşağıdaki filmlerden hangisi daha önce vizyona girdi?",
            "options": [m[0] for m in movies],
            "correct_answer": oldest
        }
    return random.choice(FALLBACK_QUESTIONS)

async def generate_quiz_question(genre: str = "Sinema", asked_questions: list = None) -> dict:
    if asked_questions is None:
        asked_questions = []

    # Geçmiş soruları prompt'a negatif koşul olarak ekliyoruz
    avoid_instruction = ""
    if asked_questions:
        questions_str = " | ".join(asked_questions)
        avoid_instruction = f"\nDİKKAT: Bu oyun boyunca şu sorular zaten soruldu: [{questions_str}]. Bu soruları veya bunlara benzer detayları SAKIN tekrar sorma! Filmle ilgili tamamen farklı, yeni ve özgün bir soru üret."

    prompt = f"""
    '{genre}' filmi hakkında zorluk seviyesi orta olan 1 adet çoktan seçmeli sinema sorusu üret.{avoid_instruction}
    Yanıtı SADECE şu JSON formatında ver:
    {{
        "question": "Soru metni",
        "options": ["A Şıkkı", "B Şıkkı", "C Şıkkı", "D Şıkkı"],
        "correct_answer": "Doğru şık metni"
    }}
    """
    for model_name in MODEL_CHAIN:
        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    client.models.generate_content,
                    model=model_name,
                    contents=prompt,
                    config={"response_mime_type": "application/json"}
                ),
                timeout=8.0
            )
            raw_text = response.text.strip()
            if raw_text.startswith("```json"):
                raw_text = raw_text.replace("```json", "").replace("```", "").strip()
            q_data = json.loads(raw_text)
            # Doğru cevap şıklardan biri değilse soru kullanılamaz
            if q_data.get("correct_answer") in q_data.get("options", []):
                return q_data
        except Exception:
            continue

    return fallback_question(genre, asked_questions)

def publish_question(state: dict, room_id: str, q_data: dict):
    """Yeni soruyu aktif hale getirir ve cevap süresini başlatır."""
    state["current_question"] = q_data
    state["question_answered"] = False
    state["answered_players"] = set()
    state["round_points"] = {}
    state["question_start"] = time.time()
    state["question_id"] += 1

    # Üretilen soru hafızaya kaydediliyor (Negative Prompting için)
    if q_data and "question" in q_data:
        state["asked_questions"].append(q_data["question"])

    run_background(question_timeout(room_id, state["question_id"]))

async def question_timeout(room_id: str, question_id: int):
    """Süre dolduğunda soru hâlâ açıksa cevap vermeyenleri beklemeden kapatır."""
    await asyncio.sleep(QUESTION_TIME)
    state = ROOM_STATES.get(room_id)
    if state and state["question_id"] == question_id and not state["question_answered"] and not state["game_over"]:
        await close_question(room_id)

async def close_question(room_id: str):
    """Soruyu kapatır, sonucu (doğru cevap + kazanılan puanlar) yayınlar ve sonraki soruya geçer."""
    state = ROOM_STATES[room_id]
    if state["question_answered"]:
        return
    state["question_answered"] = True

    await manager.broadcast_json({
        "type": "QUESTION_RESULT",
        "correct_answer": state["current_question"].get("correct_answer"),
        "round_points": state["round_points"],
        "scores": state["scores"]
    }, room_id)

    await asyncio.sleep(3)
    await next_question_or_finish(room_id)

async def next_question_or_finish(room_id: str):
    """Soru bittiğinde: 10. soruysa oyunu bitirir, değilse yeni soruyu üretip yayınlar."""
    state = ROOM_STATES[room_id]

    if state["question_count"] >= TOTAL_QUESTIONS:
        # Puana göre sıralama (leaderboard) + ilk 3'e sıralama puanı
        ranking = sorted(state["scores"].items(), key=lambda x: x[1], reverse=True)
        leaderboard = []
        for i, (player, score) in enumerate(ranking):
            # Eşit puanlı oyuncular aynı sıralama puanını alır
            if i > 0 and score == ranking[i - 1][1]:
                bonus = leaderboard[-1]["bonus"]
            else:
                bonus = RANK_BONUS[i] if i < len(RANK_BONUS) else 0
            state["scores"][player] = score + bonus
            leaderboard.append({"player": player, "score": score + bonus, "bonus": bonus})

        top_score = leaderboard[0]["score"] if leaderboard else 0
        leaders = [row["player"] for row in leaderboard if row["score"] == top_score]
        final_winner = leaders[0] if len(leaders) == 1 else "BERABERE"

        # Oyunlaştırma: sonuçları kalıcı kaydet, seviye atlama ve yeni rozetleri ekle (botlar hariç)
        for row in leaderboard:
            if gamification.is_bot(row["player"]):
                continue
            try:
                result = gamification.record_game_result(row["player"], row["score"], row["player"] == final_winner)
                row.update({
                    "level": result["level"],
                    "level_up": result["level_up"],
                    "new_badges": result["new_badges"]
                })
            except Exception as e:
                print(f"Istatistik kaydedilemedi ({row['player']}): {e}")

        state["game_over"] = True
        await manager.broadcast_json({
            "type": "GAME_OVER",
            "winner": final_winner,
            "scores": state["scores"],
            "leaderboard": leaderboard
        }, room_id)
        return

    # Sonraki soruya geç
    state["question_count"] += 1

    # Yeni soru üretilirken geçmiş sorular veriliyor
    q_data = await generate_quiz_question(state["active_movie"], state["asked_questions"])
    publish_question(state, room_id, q_data)

    await manager.broadcast_json({
        "type": "NEW_QUESTION",
        "current_question": state["current_question"],
        "question_count": state["question_count"],
        "time_limit": QUESTION_TIME
    }, room_id)

async def reject_join(websocket: WebSocket, reason: str):
    await websocket.send_json({"type": "JOIN_REJECTED", "reason": reason})
    await websocket.close()

@app.websocket("/ws/{room_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str):
    await manager.connect(websocket, room_id)
    player_name = None  # Bu bağlantıya ait oyuncu adı

    try:
        if room_id not in ROOM_STATES:
            await reject_join(websocket, "Oda bulunamadı")
            return

        state = ROOM_STATES[room_id]

        while True:
            data = await websocket.receive_text()

            # 1. Oyuncu Odaya Katıldı
            if data.startswith("JOIN_PLAYER:"):
                name = data.split(":", 1)[1].strip()
                if not name or player_name is not None:
                    continue

                if name in state["player_sockets"]:
                    await reject_join(websocket, "Bu isim odada zaten kullanılıyor")
                    return

                # Oyun sırasında kopan oyuncu aynı isimle geri dönebilir
                rejoining = name in state["players"]
                if not rejoining:
                    if state["game_started"]:
                        await reject_join(websocket, "Oyun başladı, odaya katılamazsın")
                        return
                    if len(state["players"]) >= state["max_players"]:
                        await reject_join(websocket, "Oda dolu")
                        return

                player_name = name
                state["player_sockets"][name] = websocket

                if rejoining:
                    await websocket.send_json(game_state_payload(state) if state["game_started"] else lobby_state_payload(state))
                    continue

                state["players"].append(name)
                state["scores"][name] = 0

                # Oda dolduysa beklemeden başlat, değilse geri sayımı güncelle
                if len(state["players"]) >= state["max_players"]:
                    await start_game(room_id)
                else:
                    update_countdown(state, room_id)
                    await manager.broadcast_json(lobby_state_payload(state), room_id)

            # 2. Film Banlama (Eleme)
            elif data.startswith("BAN_MOVIE:"):
                parts = data.split(":", 2)
                if len(parts) < 3 or not state["game_started"] or state["active_movie"] is not None:
                    continue
                sender_player = parts[1]
                banned_movie = parts[2]

                current_turn_player = state["players"][state["current_turn_index"]]
                if sender_player.strip() == current_turn_player.strip() and banned_movie in state["selected_movies"] and banned_movie not in state["banned_movies"]:
                    state["banned_movies"].append(banned_movie)
                    remaining = [m for m in state["selected_movies"] if m not in state["banned_movies"]]

                    # Tek film kaldıysa -> O film seçilir ve Soru Üretilir
                    if len(remaining) == 1:
                        state["active_movie"] = remaining[0]
                        # Soru hazırlanırken herkes seçilen filmi görsün
                        await manager.broadcast_json(game_state_payload(state), room_id)

                        # Soru üretilirken geçmiş sorular gönderiliyor
                        q_data = await generate_quiz_question(state["active_movie"], state["asked_questions"])
                        publish_question(state, room_id, q_data)

                        await manager.broadcast_json(game_state_payload(state), room_id)
                    else:
                        state["current_turn_index"] = next_turn_index(state)
                        await manager.broadcast_json(game_state_payload(state), room_id)

            # 3. Cevap Verme
            elif data.startswith("SUBMIT_ANSWER:"):
                parts = data.split(":", 2)
                if len(parts) < 3:
                    continue
                user_name = parts[1]
                answer = parts[2]

                if user_name not in state["players"] or user_name in state["answered_players"]:
                    continue

                if not state["question_answered"] and state["current_question"] and not state["game_over"]:
                    correct = state["current_question"].get("correct_answer")
                    state["answered_players"].add(user_name)

                    # Doğru cevaba hıza göre puan (5-10); soru herkes cevaplayana veya süre dolana kadar açık kalır
                    if answer == correct:
                        points = speed_points(time.time() - state["question_start"])
                        state["round_points"][user_name] = points
                        state["scores"][user_name] = state["scores"].get(user_name, 0) + points

                    # Kimin cevap verdiği herkese bildirilir (ne cevapladığı gizli kalır)
                    await manager.broadcast_json({
                        "type": "PLAYER_ANSWERED",
                        "player": user_name,
                        "answered_count": len(state["answered_players"]),
                        "player_count": len(connected_players(state))
                    }, room_id)

                    # Bağlı herkes cevapladıysa süreyi beklemeden soruyu kapat
                    if all(p in state["answered_players"] for p in connected_players(state)):
                        run_background(close_question(room_id))

    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket, room_id)
        state = ROOM_STATES.get(room_id)
        if state and player_name and state["player_sockets"].get(player_name) is websocket:
            del state["player_sockets"][player_name]

            if not state["game_started"]:
                # Lobide ayrılan oyuncu listeden çıkarılır
                state["players"].remove(player_name)
                state["scores"].pop(player_name, None)
                update_countdown(state, room_id)
                await manager.broadcast_json(lobby_state_payload(state), room_id)
            elif not state["game_over"] and connected_players(state):
                # Eleme sırası kopan oyuncudaysa sıra bir sonrakine geçer
                if state["active_movie"] is None and state["players"][state["current_turn_index"]] == player_name:
                    state["current_turn_index"] = next_turn_index(state)
                    await manager.broadcast_json(game_state_payload(state), room_id)
                # Kalan herkes cevap verdiyse soru kopan oyuncuyu beklemez
                elif state["current_question"] and not state["question_answered"] and \
                        all(p in state["answered_players"] for p in connected_players(state)):
                    run_background(close_question(room_id))

@app.post("/create-room")
async def create_room(req: Optional[CreateRoomRequest] = None):
    if req is None:
        req = CreateRoomRequest()

    # Ayarları güvenli aralıkta tut
    min_players = max(2, min(req.min_players, MAX_PLAYERS_LIMIT))
    max_players = max(min_players, min(req.max_players, MAX_PLAYERS_LIMIT))
    countdown_seconds = max(5, min(req.countdown_seconds, 300))

    room_id = ''.join(random.choices(string.digits, k=6))
    while room_id in ROOM_STATES:
        room_id = ''.join(random.choices(string.digits, k=6))

    ROOM_STATES[room_id] = new_room_state(min_players, max_players, countdown_seconds)
    return {
        "room_id": room_id,
        "min_players": min_players,
        "max_players": max_players,
        "countdown_seconds": countdown_seconds
    }

@app.get("/player/{player_name}/profile")
async def player_profile(player_name: str):
    """Quiz profili: toplam puan, seviye, sonraki seviyeye ilerleme ve rozetler."""
    return gamification.get_player_profile(player_name)
