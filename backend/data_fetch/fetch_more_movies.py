import os
import requests
import json
from dotenv import load_dotenv

# Ana dizindeki .env dosyasını otomatik yükler
load_dotenv()

API_KEY = os.getenv("TMDB_API_KEY")
BASE_URL = "https://api.themoviedb.org/3"

def fetch_popular_movies(total_pages=60):
    """
    TMDB'den sayfa sayfa gezerek filmleri çeker.
    60 sayfa x 20 film = ~1200+ film.
    """
    if not API_KEY:
        print("❌ HATA: TMDB_API_KEY .env dosyasında bulunamadı!")
        return

    all_movies = []
    seen_ids = set()

    # Ana dizindeki data klasörünü hedefliyoruz
    data_dir = os.path.join(os.path.dirname(__file__), "..", "..", "data")
    existing_file = os.path.join(data_dir, "movies.json")
    output_file = os.path.join(data_dir, "movies_expanded.json")

    # Varsa mevcut filmleri yükle ki mükerrer kayıt olmasın
    if os.path.exists(existing_file):
        with open(existing_file, "r", encoding="utf-8") as f:
            existing_data = json.load(f)
            for m in existing_data:
                seen_ids.add(m.get("id"))
            all_movies = existing_data
            print(f"Mevcut {len(all_movies)} film yüklendi. Yeni filmler ekleniyor...")

    for page in range(1, total_pages + 1):
        url = f"{BASE_URL}/discover/movie"
        params = {
            "api_key": API_KEY,
            "language": "tr-TR",
            "page": page
        }
        
        response = requests.get(url, params=params)
        
        if response.status_code != 200:
            print(f"Sayfa {page} çekilemedi. Hata kodu: {response.status_code}")
            continue

        data = response.json()
        results = data.get("results", [])

        for movie in results:
            movie_id = movie.get("id")
            # Mükerrer kaydı önle: Sadece listede olmayan ve özet bilgisi olanları ekle
            if movie_id not in seen_ids and movie.get("overview"):
                seen_ids.add(movie_id)
                all_movies.append({
                    "id": movie_id,
                    "title": movie.get("title"),
                    "overview": movie.get("overview"),
                    "poster_path": movie.get("poster_path"),
                    "vote_average": movie.get("vote_average"),
                    "release_date": movie.get("release_date"),
                    "genre_ids": movie.get("genre_ids")
                })

        print(f"Sayfa {page}/{total_pages} çekildi. Toplam film sayısı: {len(all_movies)}")

    # Güncellenmiş veriyi ana dizindeki data/movies_expanded.json'a kaydet
    os.makedirs(data_dir, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(all_movies, f, ensure_ascii=False, indent=4)

    print(f"\n✅ İşlem tamamlandı! Toplam {len(all_movies)} film '{output_file}' dosyasına kaydedildi.")

if __name__ == "__main__":
    fetch_popular_movies(total_pages=60)