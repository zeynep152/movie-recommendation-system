import 'dart:convert';
import 'dart:math';
import 'package:flutter/material.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import 'package:confetti/confetti.dart';
import '../config.dart';

class QuizRoomScreen extends StatefulWidget {
  final String roomId;
  const QuizRoomScreen({super.key, required this.roomId});

  @override
  State<QuizRoomScreen> createState() => _QuizRoomScreenState();
}

class _QuizRoomScreenState extends State<QuizRoomScreen> {
  late WebSocketChannel channel;
  late String myUsername;

  // Konfeti ve Bitiş Kontrolcüleri
  late ConfettiController _confettiController;
  bool isGameOver = false;
  String finalWinner = "";
  int questionCount = 1;

  bool gameStarted = false;
  List<String> players = [];
  List<String> poolMovies = [];
  List<String> bannedMovies = [];
  String? currentTurnPlayer;
  String? activeMovie;

  Map<String, dynamic>? currentQuestion;
  String? selectedOption;
  Map<String, dynamic> scores = {};
  List<String> logs = [];

  @override
  void initState() {
    super.initState();
    myUsername = "Oyuncu_${Random().nextInt(90) + 10}";

    _confettiController = ConfettiController(duration: const Duration(seconds: 5));

    channel = WebSocketChannel.connect(
      Uri.parse('$wsBase/ws/${widget.roomId}'),
    );

    Future.delayed(const Duration(milliseconds: 300), () {
      channel.sink.add("JOIN_PLAYER:$myUsername");
    });

    channel.stream.listen((dynamic rawData) {
      final String messageText = rawData.toString();

      try {
        final decoded = jsonDecode(messageText);
        if (decoded is Map<String, dynamic>) {
          String type = decoded['type'] ?? '';

          if (type == 'ROOM_STATE') {
            setState(() {
              gameStarted = decoded['game_started'] ?? false;
              players = List<String>.from(decoded['players'] ?? []);
              scores = Map<String, dynamic>.from(decoded['scores'] ?? {});

              if (gameStarted) {
                poolMovies = List<String>.from(decoded['movies'] ?? []);
                bannedMovies = List<String>.from(decoded['banned_movies'] ?? []);
                currentTurnPlayer = decoded['current_turn'];
                activeMovie = decoded['active_movie'];
                currentQuestion = decoded['current_question'];
              }
            });
          } else if (type == 'SCORE_UPDATE') {
            setState(() {
              scores = Map<String, dynamic>.from(decoded['scores'] ?? {});
              logs.add("🎉 ${decoded['winner']} doğru cevabı vererek +10 Puan kazandı!");
            });
          } else if (type == 'NO_WINNER') {
            setState(() {
              logs.add("❌ İki oyuncu da bilemedi! Doğru cevap: ${decoded['correct_answer']}");
            });
          } else if (type == 'NEW_QUESTION') {
            setState(() {
              currentQuestion = decoded['current_question'];
              questionCount = decoded['question_count'] ?? questionCount;
              selectedOption = null;
            });
          } else if (type == 'GAME_OVER') {
            setState(() {
              isGameOver = true;
              finalWinner = decoded['winner'] ?? '';
            });
            _confettiController.play();
          }
        }
      } catch (_) {}
    });
  }

  void banMovie(String movie) {
    if (currentTurnPlayer == myUsername) {
      channel.sink.add("BAN_MOVIE:$myUsername:$movie");
    }
  }

  void submitAnswer(String option) {
    if (selectedOption == null) {
      setState(() => selectedOption = option);
      channel.sink.add("SUBMIT_ANSWER:$myUsername:$option");
    }
  }

  @override
  void dispose() {
    _confettiController.dispose();
    channel.sink.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    String p1 = players.isNotEmpty ? players[0] : "Oyuncu 1";
    String p2 = players.length > 1 ? players[1] : "Oyuncu 2";
    int s1 = scores[p1] ?? 0;
    int s2 = scores[p2] ?? 0;

    return Scaffold(
      backgroundColor: const Color(0xFF121212),
      appBar: AppBar(
        backgroundColor: const Color(0xFF1E1E1E),
        title: Text(
          activeMovie != null ? "Kategori: $activeMovie" : "Cinemod Quiz",
          style: const TextStyle(color: Colors.white, fontSize: 16),
        ),
        centerTitle: true,
      ),
      body: Stack(
        children: [
          Column(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                color: const Color(0xFF1F1F1F),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          p1 == myUsername ? "$p1 (Ben)" : p1,
                          style: const TextStyle(
                            color: Colors.amber,
                            fontWeight: FontWeight.bold,
                            fontSize: 13,
                          ),
                        ),
                        Text("🏆 $s1 Puan", style: const TextStyle(color: Colors.white, fontSize: 12)),
                      ],
                    ),
                    const Text("VS", style: TextStyle(color: Colors.grey, fontWeight: FontWeight.bold, fontSize: 16)),
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Text(
                          p2 == myUsername ? "$p2 (Ben)" : p2,
                          style: const TextStyle(
                            color: Colors.amber,
                            fontWeight: FontWeight.bold,
                            fontSize: 13,
                          ),
                        ),
                        Text("🏆 $s2 Puan", style: const TextStyle(color: Colors.white, fontSize: 12)),
                      ],
                    ),
                  ],
                ),
              ),
              if (gameStarted && activeMovie != null)
                Padding(
                  padding: const EdgeInsets.only(top: 10.0),
                  child: Text(
                    "Soru $questionCount / 10",
                    style: const TextStyle(
                      color: Colors.amber,
                      fontSize: 14,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
              Expanded(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      if (!gameStarted) ...[
                        const SizedBox(height: 40),
                        const Text("ODA KODU", style: TextStyle(color: Colors.grey, letterSpacing: 2, fontSize: 14)),
                        const SizedBox(height: 8),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
                          decoration: BoxDecoration(
                            color: Colors.amber,
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Text(
                            widget.roomId,
                            style: const TextStyle(
                              color: Colors.black,
                              fontSize: 36,
                              fontWeight: FontWeight.bold,
                              letterSpacing: 4,
                            ),
                          ),
                        ),
                        const SizedBox(height: 30),
                        const CircularProgressIndicator(color: Colors.amber),
                        const SizedBox(height: 16),
                        const Text("İkinci oyuncunun katılması bekleniyor...", style: TextStyle(color: Colors.white70)),
                      ],
                      if (gameStarted && activeMovie == null) ...[
                        const SizedBox(height: 10),
                        Text(
                          currentTurnPlayer == myUsername
                              ? "👉 Sıra Sende! Bir film ele:"
                              : "⏳ $currentTurnPlayer film eliyor...",
                          style: TextStyle(
                            color: currentTurnPlayer == myUsername ? Colors.amber : Colors.white70,
                            fontWeight: FontWeight.bold,
                            fontSize: 16,
                          ),
                        ),

                        Text(
                          "Ben: $myUsername | Sıradaki: $currentTurnPlayer",
                          style: const TextStyle(color: Colors.grey, fontSize: 11),
                        ),
                        const SizedBox(height: 20),
                        Wrap(
                          spacing: 10,
                          runSpacing: 10,
                          alignment: WrapAlignment.center,
                          children: poolMovies.map((movie) {
                            bool isBanned = bannedMovies.contains(movie);
                            bool isMyTurn = currentTurnPlayer?.trim() == myUsername.trim();

                            return ElevatedButton(
                              style: ElevatedButton.styleFrom(
                                backgroundColor: isBanned ? Colors.red.withOpacity(0.2) : Colors.amber,
                                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                              ),
                              // Sıra bendeyse ve film elenmediyse basılabilir yap
                              onPressed: (isBanned || !isMyTurn)
                                  ? null
                                  : () {
                                      banMovie(movie);
                                    },
                              child: Text(
                                movie,
                                style: TextStyle(
                                  color: isBanned ? Colors.grey : Colors.black,
                                  decoration: isBanned ? TextDecoration.lineThrough : null,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                            );
                          }).toList(),
                        ),
                      ],
                      if (gameStarted && activeMovie != null && currentQuestion != null) ...[
                        Container(
                          padding: const EdgeInsets.all(16),
                          decoration: BoxDecoration(
                            color: const Color(0xFF1E1E1E),
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: Colors.amber.withOpacity(0.4)),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              Text(
                                currentQuestion!['question'] ?? '',
                                style: const TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.bold),
                              ),
                              const SizedBox(height: 16),
                              ...((currentQuestion!['options'] as List<dynamic>? ?? []).map((opt) {
                                final optionText = opt.toString();
                                final isSelected = selectedOption == optionText;

                                return Padding(
                                  padding: const EdgeInsets.only(bottom: 8.0),
                                  child: InkWell(
                                    onTap: () => submitAnswer(optionText),
                                    child: Container(
                                      padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 16),
                                      decoration: BoxDecoration(
                                        color: isSelected ? Colors.amber : const Color(0xFF2A2A2A),
                                        borderRadius: BorderRadius.circular(8),
                                      ),
                                      child: Text(
                                        optionText,
                                        style: TextStyle(
                                          color: isSelected ? Colors.black : Colors.white,
                                          fontWeight: FontWeight.bold,
                                        ),
                                      ),
                                    ),
                                  ),
                                );
                              })),
                            ],
                          ),
                        ),
                      ],
                      const SizedBox(height: 20),
                      ...logs.map((log) => Padding(
                            padding: const EdgeInsets.only(bottom: 4.0),
                            child: Text(log, style: const TextStyle(color: Colors.greenAccent, fontSize: 12)),
                          )),
                    ],
                  ),
                ),
              ),
            ],
          ),

          // DİNAMİK KAZANAN / KAYBEDEN / BERABERE EKRANI
          if (isGameOver)
            Builder(
              builder: (context) {
                bool isMeWinner = finalWinner == myUsername;
                bool isTie = finalWinner == "BERABERE";

                return Container(
                  color: Colors.black.withOpacity(0.92),
                  width: double.infinity,
                  height: double.infinity,
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      // Sadece kazanan oyuncuda konfeti patlar
                      if (isMeWinner)
                        ConfettiWidget(
                          confettiController: _confettiController,
                          blastDirectionality: BlastDirectionality.explosive,
                          shouldLoop: false,
                          colors: const [
                            Colors.amber,
                            Colors.red,
                            Colors.blue,
                            Colors.green,
                            Colors.purple
                          ],
                        ),

                      // İkon: Kazanan (Kupa), Kaybeden (Üzgün Yüz), Berabere (El Sıkışma)
                      Icon(
                        isTie
                            ? Icons.handshake
                            : (isMeWinner ? Icons.emoji_events : Icons.sentiment_very_dissatisfied),
                        color: isTie ? Colors.blueAccent : (isMeWinner ? Colors.amber : Colors.redAccent),
                        size: 90,
                      ),
                      const SizedBox(height: 20),

                      // Başlık Metni
                      Text(
                        isTie
                            ? "OYUN BERABERE!"
                            : (isMeWinner ? "TEBRİKLER! KAZANDINIZ 🎉" : "KAYBETTİNİZ... 💔"),
                        style: TextStyle(
                          color: isTie ? Colors.blueAccent : (isMeWinner ? Colors.amber : Colors.redAccent),
                          fontSize: 24,
                          fontWeight: FontWeight.bold,
                          letterSpacing: 1.2,
                        ),
                        textAlign: TextAlign.center,
                      ),
                      const SizedBox(height: 12),

                      // Detay Metni
                      Text(
                        isTie
                            ? "Eşit puanda kaldınız."
                            : (isMeWinner
                                ? "Harika bir performans sergiledin!"
                                : "Kazanan: $finalWinner"),
                        style: const TextStyle(color: Colors.white70, fontSize: 16),
                      ),
                      const SizedBox(height: 35),

                      ElevatedButton(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: isTie ? Colors.blueAccent : (isMeWinner ? Colors.amber : Colors.redAccent),
                          padding: const EdgeInsets.symmetric(horizontal: 32, vertical: 14),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                        ),
                        onPressed: () => Navigator.pop(context),
                        child: const Text(
                          "Lobiye Dön",
                          style: TextStyle(color: Colors.black, fontSize: 16, fontWeight: FontWeight.bold),
                        ),
                      ),
                    ],
                  ),
                );
              },
            ),
        ],
      ),
    );
  }
}