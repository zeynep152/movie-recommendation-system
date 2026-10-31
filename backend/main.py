import os
import asyncio
import json
import random
import hashlib
import string
from fastapi import FastAPI, HTTPException, Depends, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from google import genai
from db_connection import get_db, get_random_popular_movies
from ml_logic import ml_manager
from websocket_manager import manager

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

from db_connection import get_random_popular_movies  # db_connection'dan import edildi

ROOM_STATES = {}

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
            return json.loads(raw_text)
        except Exception:
            continue

    return {
        "question": f"'{genre}' filminin yönetmeni kimdir?",
        "options": ["Christopher Nolan", "Quentin Tarantino", "Martin Scorsese", "Steven Spielberg"],
        "correct_answer": "Christopher Nolan"
    }

@app.websocket("/ws/{room_id}")
async def websocket_endpoint(websocket: WebSocket, room_id: str):
    await manager.connect(websocket, room_id)
    
    # Oda önceden oluşturulmadıysa ilklendir
    if room_id not in ROOM_STATES:
        ROOM_STATES[room_id] = {}

    state = ROOM_STATES[room_id]
    
    # Eksik anahtarlar varsa güvenli varsayılan değerler ata (DB'den rastgele 5 film çekiliyor)
    state.setdefault("players", [])
    state.setdefault("selected_movies", get_random_popular_movies(5))
    state.setdefault("banned_movies", [])
    state.setdefault("active_movie", None)
    state.setdefault("current_turn_index", 0)
    state.setdefault("scores", {})
    state.setdefault("current_question", None)
    state.setdefault("question_answered", False)
    state.setdefault("game_started", False)

    try:
        while True:
            data = await websocket.receive_text()

            # 1. Oyuncu Odaya Katıldı
            if data.startswith("JOIN_PLAYER:"):
                player_name = data.split(":")[1]
                if player_name not in state["players"]:
                    state["players"].append(player_name)
                    state["scores"][player_name] = 0

                # 2 Oyuncu Odadaysa Maçı Başlat
                if len(state["players"]) >= 2:
                    state["game_started"] = True
                    await manager.broadcast_json({
                        "type": "ROOM_STATE",
                        "game_started": True,
                        "players": state["players"],
                        "movies": state["selected_movies"],
                        "banned_movies": state["banned_movies"],
                        "current_turn": state["players"][state["current_turn_index"]] if state["players"] else None,
                        "scores": state["scores"],
                        "active_movie": state["active_movie"],
                        "current_question": state["current_question"]
                    }, room_id)
                else:
                    await manager.broadcast_json({
                        "type": "ROOM_STATE",
                        "game_started": False,
                        "players": state["players"],
                        "scores": state["scores"]
                    }, room_id)

            # 2. Film Banlama (Eleme)
            elif data.startswith("BAN_MOVIE:"):
                parts = data.split(":", 2)
                sender_player = parts[1]
                banned_movie = parts[2]

                if not state["players"]:
                    continue

                current_turn_player = state["players"][state["current_turn_index"]]
                if sender_player.strip() == current_turn_player.strip() and banned_movie in state["selected_movies"] and banned_movie not in state["banned_movies"]:                    
                    state["banned_movies"].append(banned_movie)
                    remaining = [m for m in state["selected_movies"] if m not in state["banned_movies"]]

                    # Tek film kaldıysa -> O film seçilir ve Soru Üretilir
                    if len(remaining) == 1:
                        state["active_movie"] = remaining[0]
                        state.setdefault("asked_questions", [])  # Soru listesi başlatılıyor

                        # Soru üretilirken geçmiş sorular gönderiliyor
                        q_data = await generate_quiz_question(state["active_movie"], state["asked_questions"])
                        state["current_question"] = q_data
                        state["question_answered"] = False

                        # Üretilen ilk soru hafızaya kaydediliyor
                        if q_data and "question" in q_data:
                            state["asked_questions"].append(q_data["question"])

                        await manager.broadcast_json({
                            "type": "ROOM_STATE",
                            "game_started": True,
                            "players": state["players"],
                            "movies": state["selected_movies"],
                            "banned_movies": state["banned_movies"],
                            "current_turn": None,
                            "scores": state["scores"],
                            "active_movie": state["active_movie"],
                            "current_question": state["current_question"]
                        }, room_id)
                    else:
                        state["current_turn_index"] = 1 - state["current_turn_index"]
                        await manager.broadcast_json({
                            "type": "ROOM_STATE",
                            "game_started": True,
                            "players": state["players"],
                            "movies": state["selected_movies"],
                            "banned_movies": state["banned_movies"],
                            "current_turn": state["players"][state["current_turn_index"]],
                            "scores": state["scores"],
                            "active_movie": None,
                            "current_question": None
                        }, room_id)

            # 3. Cevap Verme
            elif data.startswith("SUBMIT_ANSWER:"):
                parts = data.split(":", 2)
                user_name = parts[1]
                answer = parts[2]

                # Soru için cevap listesini ilklendir
                state.setdefault("answered_players", set())
                state.setdefault("question_count", 1)  # Soru sayacı (Varsayılan 1)
                state.setdefault("asked_questions", []) # Soru listesini kontrol et

                if not state["question_answered"] and state["current_question"]:
                    correct = state["current_question"].get("correct_answer")
                    state["answered_players"].add(user_name)

                    is_correct = (answer == correct)
        
                    if is_correct:
                        state["question_answered"] = True
                        state["scores"][user_name] = state["scores"].get(user_name, 0) + 10
                        await manager.broadcast_json({
                            "type": "SCORE_UPDATE",
                            "winner": user_name,
                            "scores": state["scores"]
                        }, room_id)

                    # İki oyuncu da cevapladıysa veya doğru bilindiyse sonraki aşamaya geç
                    if is_correct or len(state["answered_players"]) >= len(state["players"]):
                        if not is_correct:
                            await manager.broadcast_json({
                                "type": "NO_WINNER",
                                "correct_answer": correct
                            }, room_id)

                        await asyncio.sleep(2)

                        # 10 Soru Kontrolü
                        if state["question_count"] >= 10:
                            # En yüksek puanı alanı belirle
                            scores = state["scores"]
                            p1_score = list(scores.values())[0] if len(scores) > 0 else 0
                            p2_score = list(scores.values())[1] if len(scores) > 1 else 0
                            
                            final_winner = "BERABERE"
                            if p1_score > p2_score:
                                final_winner = list(scores.keys())[0]
                            elif p2_score > p1_score:
                                final_winner = list(scores.keys())[1]

                            await manager.broadcast_json({
                                "type": "GAME_OVER",
                                "winner": final_winner,
                                "scores": state["scores"]
                            }, room_id)
                        else:
                            # Sonraki soruya geç
                            state["question_count"] += 1
                            state["answered_players"] = set()
                            state["question_answered"] = False

                            # Yeni soru üretilirken geçmiş sorular veriliyor
                            q_data = await generate_quiz_question(state["active_movie"], state["asked_questions"])
                            state["current_question"] = q_data

                            # Üretilen yeni soru da hafızaya ekleniyor
                            if q_data and "question" in q_data:
                                state["asked_questions"].append(q_data["question"])

                            await manager.broadcast_json({
                                "type": "NEW_QUESTION",
                                "current_question": state["current_question"],
                                "question_count": state["question_count"]
                            }, room_id)

    except WebSocketDisconnect:
        manager.disconnect(websocket, room_id)

@app.post("/create-room")
async def create_room():
    room_id = ''.join(random.choices(string.digits, k=6))
    ROOM_STATES[room_id] = {
        "players": [],
        "selected_movies": get_random_popular_movies(5),  # DB'den rastgele 5 film çekiliyor
        "banned_movies": [],
        "active_movie": None,
        "current_turn_index": 0,
        "scores": {},
        "current_question": None,
        "question_answered": False,
        "game_started": False
    }
    return {"room_id": room_id}