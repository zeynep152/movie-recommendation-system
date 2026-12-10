import 'dart:convert';
import 'package:http/http.dart' as http;
import '../models/movie.dart';
import '../config.dart';

class ApiService {
  // Sunucu adresi tek yerden (config.dart) yönetilir; quiz ekranlarıyla aynı adres kullanılır.
  // Fiziksel telefon, emülatör ve masaüstünde bilgisayarın ağ IP'si çalışır.
  String get baseUrl => httpBase;

  // Popüler Filmleri Getir
  Future<List<Movie>> fetchPopularMovies() async {
    try {
      final response = await http.get(Uri.parse("$baseUrl/movies/lists/popular"));
      if (response.statusCode == 200) {
        List data = json.decode(response.body);
        return data.map((item) => Movie.fromJson(item)).toList();
      }
    } catch (e) {
      print("Popüler filmler çekilemedi: $e");
    }
    return [];
  }

  // En Yüksek Puanlı Filmleri Getir
  Future<List<Movie>> fetchTopRatedMovies() async {
    try {
      final response = await http.get(Uri.parse("$baseUrl/movies/lists/top-rated"));
      if (response.statusCode == 200) {
        List data = json.decode(response.body);
        return data.map((item) => Movie.fromJson(item)).toList();
      }
    } catch (e) {
      print("Puanlı filmler çekilemedi: $e");
    }
    return [];
  }

  // Mod (Inside Out) Filmlerini Getir
  Future<Map<String, dynamic>> fetchMoodMovies() async {
    try {
      final response = await http.get(Uri.parse("$baseUrl/movies/lists/mood-esintisi"));
      if (response.statusCode == 200) {
        return json.decode(response.body);
      }
    } catch (e) {
      print("Mod filmleri çekilemedi: $e");
    }
    return {"mood_name": "Belirsiz", "emotion": "Nötr", "movies": []};
  }

  // 🌟 YAPAY ZEKA ÖNERİLERİNİ GETİR (kNN Modeli)
  Future<List<Movie>> fetchAIRecommendations(int userId) async {
    try {
      final response = await http.get(Uri.parse("$baseUrl/recommendations/$userId"));
      if (response.statusCode == 200) {
        List data = json.decode(response.body);
        return data.map((item) => Movie.fromJson(item)).toList();
      }
    } catch (e) {
      print("AI Önerileri çekilemedi: $e");
    }
    return [];
  }

  // Film Arama
  Future<List<Movie>> searchMovies(String query) async {
    try {
      final response = await http.get(Uri.parse("$baseUrl/search?query=$query"));
      if (response.statusCode == 200) {
        List data = json.decode(response.body);
        return data.map((item) => Movie.fromJson(item)).toList();
      }
    } catch (e) {
      print("Arama hatası: $e");
    }
    return [];
  }

  // FAVORİYE EKLEME (Detay sayfasından çağrılacak)
  Future<bool> addToFavorites(int userId, int movieId) async {
    try {
      final response = await http.post(
        Uri.parse("$baseUrl/favorites/add"),
        headers: {"Content-Type": "application/json"},
        body: json.encode({"user_id": userId, "movie_id": movieId}),
      );
      return response.statusCode == 200;
    } catch (e) {
      return false;
    }
  }

  // Favorileri Getir
  Future<List<Movie>> getFavorites(int userId) async {
    final response = await http.get(Uri.parse("$baseUrl/favorites/$userId"));
    if (response.statusCode == 200) {
      List data = json.decode(response.body);
      return data.map((item) => Movie.fromJson(item)).toList();
    }
    return [];
  }

  // İzleme listesini getir
  Future<List<Movie>> fetchWatchlist(int userId) async {
    final response = await http.get(Uri.parse("$baseUrl/watchlist/$userId"));
    if (response.statusCode == 200) {
      List data = json.decode(response.body);
      return data.map((item) => Movie.fromJson(item)).toList();
    }
    return [];
  }

  // İzleme listesine film ekle
  Future<bool> addToWatchlist(int userId, int movieId) async {
    final response = await http.post(
      Uri.parse("$baseUrl/watchlist/add"),
      headers: {"Content-Type": "application/json"},
      body: json.encode({"user_id": userId, "movie_id": movieId}),
    );
    return response.statusCode == 200;
  }

  // Quiz profili: seviye, ilerleme ve rozetler (oyuncu adına göre)
  Future<Map<String, dynamic>?> fetchPlayerProfile(String playerName) async {
    try {
      final response = await http.get(
        Uri.parse("$baseUrl/player/${Uri.encodeComponent(playerName)}/profile"),
      );
      if (response.statusCode == 200) {
        return json.decode(utf8.decode(response.bodyBytes));
      }
    } catch (e) {
      print("Quiz profili alınamadı: $e");
    }
    return null;
  }

  //  KULLANICI GİRİŞİ (Login)
  Future<Map<String, dynamic>?> login(String email, String password) async {
    try {
      final response = await http.post(
        Uri.parse("$baseUrl/users/login"),
        headers: {"Content-Type": "application/json"},
        body: json.encode({"email": email, "password": password}),
      );
      if (response.statusCode == 200) {
        return json.decode(response.body);
      }
    } catch (e) {
      print("Giriş sırasında hata: $e");
    }
    return null;
  }

  // KULLANICI KAYDI (Register)
  Future<bool> register(String username, String email, String password) async {
    try {
      final response = await http.post(
        Uri.parse("$baseUrl/users/register"),
        headers: {"Content-Type": "application/json"},
        body: json.encode({
          "username": username,
          "email": email,
          "password": password
        }),
      );
      return response.statusCode == 200;
    } catch (e) {
      print("Kayıt sırasında hata: $e");
      return false;
    }
  }
}