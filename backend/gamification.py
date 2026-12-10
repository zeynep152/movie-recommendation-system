"""
Oyunlaştırma modülü: Quiz puanlarına göre seviye (level) ve film temalı rozetler.

Oyuncu istatistikleri oyuncu adına göre player_stats tablosunda kalıcı olarak tutulur.
Seviyeler toplam puana, rozetler istatistik eşiklerine göre hesaplanır (DB'de ayrıca saklanmaz).
"""
from db_connection import get_db

# Seviyeler: (gereken toplam puan, seviye adı, ikon). Bir oyunda en fazla ~100 puan kazanılır.
LEVELS = [
    (0, "Acemi", "🎟️"),
    (50, "Figüran", "🎭"),
    (150, "Yardımcı Oyuncu", "🎬"),
    (300, "Başrol", "⭐"),
    (600, "Yönetmen", "🎥"),
    (1000, "Sinema Efsanesi", "🏆"),
]

# Film temalı rozetler: id, ad, ikon, açıklama ve kazanma koşulu (istatistiklere göre)
BADGES = [
    {"id": "first_show", "name": "İlk Gösterim", "icon": "🎬", "description": "İlk oyununu tamamla",
     "check": lambda s: s["games_played"] >= 1},
    {"id": "matrix", "name": "Matrix", "icon": "💊", "description": "10 oyun oyna",
     "check": lambda s: s["games_played"] >= 10},
    {"id": "iron_man", "name": "Iron Man", "icon": "🦾", "description": "3 oyun kazan",
     "check": lambda s: s["wins"] >= 3},
    {"id": "lotr", "name": "Yüzüklerin Efendisi", "icon": "💍", "description": "10 oyun kazan",
     "check": lambda s: s["wins"] >= 10},
    {"id": "film_scientist", "name": "Film Bilim Adamı", "icon": "🧪", "description": "Toplam 100 puan topla",
     "check": lambda s: s["total_points"] >= 100},
    {"id": "fast_furious", "name": "Hızlı ve Öfkeli", "icon": "🏎️", "description": "Tek oyunda 70+ puan al",
     "check": lambda s: s["best_game_score"] >= 70},
]


def init_stats_table():
    """Sunucu açılışında tabloyu oluşturur (yoksa)."""
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS player_stats (
            player_name TEXT PRIMARY KEY,
            total_points INTEGER DEFAULT 0,
            games_played INTEGER DEFAULT 0,
            wins INTEGER DEFAULT 0,
            best_game_score INTEGER DEFAULT 0,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()


def is_bot(player_name: str) -> bool:
    """Test botlarının (sim_players.py) istatistikleri kaydedilmez."""
    return player_name.startswith("Bot_")


def get_level(total_points: int) -> dict:
    """Toplam puana göre mevcut seviyeyi, sonraki seviyeyi ve ilerleme oranını döndürür."""
    index = 0
    for i, (min_points, _, _) in enumerate(LEVELS):
        if total_points >= min_points:
            index = i

    min_points, name, icon = LEVELS[index]
    level = {"index": index + 1, "name": name, "icon": icon, "min_points": min_points}

    if index + 1 < len(LEVELS):
        next_min, next_name, next_icon = LEVELS[index + 1]
        progress = (total_points - min_points) / (next_min - min_points)
        next_level = {"name": next_name, "icon": next_icon, "min_points": next_min}
    else:
        progress = 1.0
        next_level = None

    return {"level": level, "next_level": next_level, "progress": round(progress, 2)}


def earned_badge_ids(stats: dict) -> set:
    return {b["id"] for b in BADGES if b["check"](stats)}


def badge_info(badge: dict, earned: bool = True) -> dict:
    return {"id": badge["id"], "name": badge["name"], "icon": badge["icon"],
            "description": badge["description"], "earned": earned}


def get_stats(player_name: str) -> dict:
    conn = get_db()
    row = conn.execute("SELECT * FROM player_stats WHERE player_name = ?", (player_name,)).fetchone()
    conn.close()
    if row:
        return dict(row)
    return {"player_name": player_name, "total_points": 0, "games_played": 0, "wins": 0, "best_game_score": 0}


def record_game_result(player_name: str, score: int, won: bool) -> dict:
    """
    Oyun sonucunu kaydeder; seviye atlama ve yeni kazanılan rozetleri döndürür.
    """
    before = get_stats(player_name)
    after = {
        "player_name": player_name,
        "total_points": before["total_points"] + score,
        "games_played": before["games_played"] + 1,
        "wins": before["wins"] + (1 if won else 0),
        "best_game_score": max(before["best_game_score"], score),
    }

    conn = get_db()
    conn.execute("""
        INSERT INTO player_stats (player_name, total_points, games_played, wins, best_game_score, updated_at)
        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(player_name) DO UPDATE SET
            total_points = excluded.total_points,
            games_played = excluded.games_played,
            wins = excluded.wins,
            best_game_score = excluded.best_game_score,
            updated_at = CURRENT_TIMESTAMP
    """, (player_name, after["total_points"], after["games_played"], after["wins"], after["best_game_score"]))
    conn.commit()
    conn.close()

    level_before = get_level(before["total_points"])["level"]
    level_after = get_level(after["total_points"])
    new_ids = earned_badge_ids(after) - earned_badge_ids(before)

    return {
        "total_points": after["total_points"],
        "level": level_after["level"],
        "level_up": level_after["level"]["index"] > level_before["index"],
        "new_badges": [badge_info(b) for b in BADGES if b["id"] in new_ids],
    }


def get_player_profile(player_name: str) -> dict:
    """Profil ekranı için: istatistikler, seviye/ilerleme ve tüm rozetler (kazanılmış mı?)."""
    stats = get_stats(player_name)
    earned = earned_badge_ids(stats)
    return {
        "player": player_name,
        "total_points": stats["total_points"],
        "games_played": stats["games_played"],
        "wins": stats["wins"],
        "best_game_score": stats["best_game_score"],
        **get_level(stats["total_points"]),
        "badges": [badge_info(b, b["id"] in earned) for b in BADGES],
    }
