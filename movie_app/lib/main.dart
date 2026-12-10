import 'package:flutter/material.dart';
import 'services/user_session.dart';
import 'screens/home_screen.dart'; 
import 'screens/quiz_room_screen.dart'; // 🌟 Yeni ekranımız eklendi
import 'screens/lobby_screen.dart';

void main() async {
  // 1. Flutter'ın sistem araçlarını (SharedPreferences, vb.) hazır hale getirir
  WidgetsFlutterBinding.ensureInitialized();
  
  // 2. Not defterini oku: "Kayıtlı bir kullanıcı var mı?"
  await UserSession().loadSession();

  // 3. Uygulamayı çalıştır
  runApp(const MyApp());
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'CINEMOD',
      // Sağ üstteki 'Debug' bandını kaldırır
      debugShowCheckedModeBanner: false,
      
      // CINEMOD karanlık teması
      theme: ThemeData(
        brightness: Brightness.dark,
        scaffoldBackgroundColor: const Color(0xFF121212),
        primarySwatch: Colors.amber,
        appBarTheme: const AppBarTheme(
          backgroundColor: Color(0xFF1F1F1F),
          elevation: 0,
        ),
      ),
      
      // İki telefonlu canlı test/sunum için Lobi ekranı:
      home:LobbyScreen(),

      // Tekli ekran testi yapmak isterseniz üsttekini yorum yapıp bunu açabilirsiniz:
      // home: const QuizRoomScreen(roomId: 'quiz_room_1', playerName: 'Test'),
    );
  }
}