import sqlite3
import os

# Proje dizinini dinamik ve garanti olarak buluyoruz
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "database", "movies.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def get_random_popular_movies(limit=5):
    try:
        conn = get_db()
        cursor = conn.cursor()
        
        query = """
            SELECT title FROM (
                SELECT title 
                FROM movies 
                WHERE vote_count > 1000 
                ORDER BY popularity DESC 
                LIMIT 50
            ) ORDER BY RANDOM() LIMIT ?;
        """
        cursor.execute(query, (limit,))
        rows = cursor.fetchall()
        conn.close()
        
        movies = [row["title"] for row in rows]
        # Eğer veritabanından veri dönmezse sistemin çökmemesi için yedek liste
        if not movies:
            return ["Inception", "Interstellar", "The Dark Knight", "The Matrix", "Pulp Fiction"]
        return movies
    except Exception as e:
        print(f"DB Error: {e}")
        # Hata durumunda uygulamanın takılmaması için varsayılan liste
        return ["Inception", "Interstellar", "The Dark Knight", "The Matrix", "Pulp Fiction"]

def get_movie_year(title):
    """Film adına göre vizyon yılını döndürür (yedek quiz sorusu için)."""
    try:
        conn = get_db()
        row = conn.execute("SELECT release_year FROM movies WHERE title = ? LIMIT 1", (title,)).fetchone()
        conn.close()
        if row and row["release_year"]:
            return int(row["release_year"])
    except Exception as e:
        print(f"DB Error: {e}")
    return None


def get_random_movies_with_year(limit=4):
    """Farklı yıllarda çıkmış rastgele popüler filmler (yedek quiz sorusu için)."""
    try:
        conn = get_db()
        rows = conn.execute("""
            SELECT title, release_year FROM movies
            WHERE vote_count > 500 AND release_year IS NOT NULL
            GROUP BY release_year
            ORDER BY RANDOM() LIMIT ?
        """, (limit,)).fetchall()
        conn.close()
        return [(row["title"], int(row["release_year"])) for row in rows]
    except Exception as e:
        print(f"DB Error: {e}")
        return []
