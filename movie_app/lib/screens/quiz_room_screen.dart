import 'dart:async';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import 'package:confetti/confetti.dart';
import '../config.dart';

class QuizRoomScreen extends StatefulWidget {
  final String roomId;
  final String playerName;
  const QuizRoomScreen({super.key, required this.roomId, required this.playerName});

  @override
  State<QuizRoomScreen> createState() => _QuizRoomScreenState();
}

class _QuizRoomScreenState extends State<QuizRoomScreen> {
  late WebSocketChannel channel;
  late String myUsername;

  // Konfeti ve Bitiş Kontrolcüleri
  late ConfettiController _confettiController;
  bool isGameOver = false;
  bool _connectionClosedHandled = false; // Bağlantı kopma uyarısı bir kez gösterilsin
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

  // Çok oyunculu lobi bilgileri
  int minPlayers = 2;
  int maxPlayers = 8;
  int? countdownLeft;          // Oyunun başlamasına kalan saniye (null: geri sayım yok)
  Timer? _countdownTimer;
  List<dynamic> leaderboard = []; // Oyun sonu sıralaması

  // Hız odaklı soru bilgileri
  int questionTimeLimit = 15;
  int? questionTimeLeft;       // Sorunun kapanmasına kalan saniye
  Timer? _questionTimer;
  String? revealedAnswer;      // Soru kapanınca sunucunun açıkladığı doğru cevap
  int answeredCount = 0;
  int answeredTotal = 0;

  // Yeni soru geldiğinde ekranı sıfırlar ve soru sayacını başlatır
  void _onNewQuestion(int? seconds) {
    selectedOption = null;
    revealedAnswer = null;
    answeredCount = 0;
    answeredTotal = 0;
    _questionTimer?.cancel();
    questionTimeLeft = seconds;
    if (seconds == null) return;
    _questionTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted) return;
      setState(() {
        if ((questionTimeLeft ?? 0) > 0) questionTimeLeft = questionTimeLeft! - 1;
      });
      if ((questionTimeLeft ?? 0) <= 0) timer.cancel();
    });
  }

  // Sunucudan gelen geri sayımı ekranda saniye saniye azaltır
  void _startLocalCountdown(int? seconds) {
    _countdownTimer?.cancel();
    countdownLeft = seconds;
    if (seconds == null) return;
    _countdownTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted) return;
      setState(() {
        if ((countdownLeft ?? 0) > 0) countdownLeft = countdownLeft! - 1;
      });
      if ((countdownLeft ?? 0) <= 0) timer.cancel();
    });
  }

  @override
  void initState() {
    super.initState();
    myUsername = widget.playerName;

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

          if (type == 'JOIN_REJECTED') {
            // Oda dolu / oyun başlamış / isim kullanımda / oda yok
            _connectionClosedHandled = true; // Sunucu bağlantıyı kapatacak; kopma uyarısı gösterilmesin
            if (mounted) {
              ScaffoldMessenger.of(context).showSnackBar(
                SnackBar(content: Text('Odaya katılamadın: ${decoded['reason']}')),
              );
              Navigator.pop(context);
            }
          } else if (type == 'ROOM_STATE') {
            setState(() {
              gameStarted = decoded['game_started'] ?? false;
              players = List<String>.from(decoded['players'] ?? []);
              scores = Map<String, dynamic>.from(decoded['scores'] ?? {});

              if (gameStarted) {
                _startLocalCountdown(null);
                poolMovies = List<String>.from(decoded['movies'] ?? []);
                bannedMovies = List<String>.from(decoded['banned_movies'] ?? []);
                currentTurnPlayer = decoded['current_turn'];
                activeMovie = decoded['active_movie'];
                questionTimeLimit = decoded['time_limit'] ?? questionTimeLimit;
                final newQuestion = decoded['current_question'];
                // İlk soru (veya yeniden bağlanınca mevcut soru) ROOM_STATE ile gelir
                if (newQuestion != null && newQuestion['question'] != currentQuestion?['question']) {
                  _onNewQuestion(decoded['question_time_left'] ?? questionTimeLimit);
                }
                currentQuestion = newQuestion;
                questionCount = decoded['question_count'] ?? questionCount;
              } else {
                minPlayers = decoded['min_players'] ?? minPlayers;
                maxPlayers = decoded['max_players'] ?? maxPlayers;
                _startLocalCountdown(decoded['countdown_seconds_left']);
              }
            });
          } else if (type == 'PLAYER_ANSWERED') {
            setState(() {
              answeredCount = decoded['answered_count'] ?? answeredCount;
              answeredTotal = decoded['player_count'] ?? answeredTotal;
            });
          } else if (type == 'QUESTION_RESULT') {
            // Soru kapandı: doğru cevap ve hıza göre kazanılan puanlar açıklanır
            _questionTimer?.cancel();
            setState(() {
              questionTimeLeft = null;
              revealedAnswer = decoded['correct_answer'];
              scores = Map<String, dynamic>.from(decoded['scores'] ?? scores);
              final roundPoints = Map<String, dynamic>.from(decoded['round_points'] ?? {});
              if (roundPoints.isEmpty) {
                logs.add("❌ Soru $questionCount: Kimse bilemedi! Doğru cevap: $revealedAnswer");
              } else {
                final gains = roundPoints.entries.map((e) => "${e.key} +${e.value}").join(", ");
                logs.add("✅ Soru $questionCount: $gains");
              }
            });
          } else if (type == 'NEW_QUESTION') {
            setState(() {
              currentQuestion = decoded['current_question'];
              questionCount = decoded['question_count'] ?? questionCount;
              questionTimeLimit = decoded['time_limit'] ?? questionTimeLimit;
              _onNewQuestion(questionTimeLimit);
            });
          } else if (type == 'GAME_OVER') {
            setState(() {
              isGameOver = true;
              finalWinner = decoded['winner'] ?? '';
              scores = Map<String, dynamic>.from(decoded['scores'] ?? scores);
              leaderboard = decoded['leaderboard'] ?? [];
            });
            _confettiController.play();
          }
        }
      } catch (_) {}
    },
    // Bağlantı koparsa (Wi-Fi gitti, sunucu kapandı vb.) oyuncu bilgilendirilir
    onDone: _onConnectionLost,
    onError: (_) => _onConnectionLost());
  }

  // Bağlantı koptuğunda uyarı gösterir; oyuncu aynı isim ve oda koduyla geri dönebilir
  void _onConnectionLost() {
    if (!mounted || _connectionClosedHandled || isGameOver) return;
    _connectionClosedHandled = true;
    _countdownTimer?.cancel();
    _questionTimer?.cancel();

    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (dialogContext) => AlertDialog(
        backgroundColor: const Color(0xFF1E1E1E),
        title: const Text("📡 Bağlantı koptu", style: TextStyle(color: Colors.white)),
        content: Text(
          "Sunucuyla bağlantın kesildi. Oyun diğer oyuncular için devam ediyor.\n\n"
          "Lobiden aynı isim ($myUsername) ve oda kodu (${widget.roomId}) ile tekrar katılarak "
          "kaldığın yerden devam edebilirsin.",
          style: const TextStyle(color: Colors.white70),
        ),
        actions: [
          TextButton(
            onPressed: () {
              Navigator.pop(dialogContext); // Uyarıyı kapat
              Navigator.pop(context, widget.roomId); // Lobiye dön (oda kodu otomatik doldurulur)
            },
            child: const Text("Lobiye Dön", style: TextStyle(color: Colors.amber)),
          ),
        ],
      ),
    );
  }

  void banMovie(String movie) {
    if (currentTurnPlayer == myUsername) {
      channel.sink.add("BAN_MOVIE:$myUsername:$movie");
    }
  }

  void submitAnswer(String option) {
    // Soru kapandıysa veya süre bittiyse cevap gönderilmez
    if (selectedOption == null && revealedAnswer == null && (questionTimeLeft ?? 1) > 0) {
      setState(() => selectedOption = option);
      channel.sink.add("SUBMIT_ANSWER:$myUsername:$option");
    }
  }

  @override
  void dispose() {
    _countdownTimer?.cancel();
    _questionTimer?.cancel();
    _confettiController.dispose();
    channel.sink.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    // Skor şeridi için oyuncular puana göre sıralanır
    final rankedPlayers = List<String>.from(players)
      ..sort((a, b) => ((scores[b] ?? 0) as num).compareTo((scores[a] ?? 0) as num));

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
              // Skor şeridi: tüm oyuncular puan sırasıyla (yatay kaydırılabilir)
              Container(
                height: 64,
                color: const Color(0xFF1F1F1F),
                child: ListView(
                  scrollDirection: Axis.horizontal,
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                  children: rankedPlayers.map((p) {
                    final isMe = p == myUsername;
                    return Container(
                      margin: const EdgeInsets.only(right: 8),
                      padding: const EdgeInsets.symmetric(horizontal: 12),
                      decoration: BoxDecoration(
                        color: isMe ? Colors.amber.withOpacity(0.15) : const Color(0xFF2A2A2A),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: isMe ? Colors.amber : Colors.transparent),
                      ),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Text(
                            isMe ? "$p (Ben)" : p,
                            style: const TextStyle(color: Colors.amber, fontWeight: FontWeight.bold, fontSize: 13),
                          ),
                          Text("🏆 ${scores[p] ?? 0} Puan", style: const TextStyle(color: Colors.white, fontSize: 12)),
                        ],
                      ),
                    );
                  }).toList(),
                ),
              ),
              if (gameStarted && activeMovie != null)
                Padding(
                  padding: const EdgeInsets.only(top: 10.0),
                  child: Column(
                    children: [
                      Text(
                        questionTimeLeft != null
                            ? "Soru $questionCount / 10   ⏱️ $questionTimeLeft sn"
                            : "Soru $questionCount / 10",
                        style: TextStyle(
                          color: (questionTimeLeft ?? 99) <= 5 ? Colors.redAccent : Colors.amber,
                          fontSize: 14,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      // Kalan süre çubuğu (hızlı cevap = daha çok puan)
                      if (questionTimeLeft != null)
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
                          child: LinearProgressIndicator(
                            value: questionTimeLeft! / questionTimeLimit,
                            backgroundColor: const Color(0xFF2A2A2A),
                            color: questionTimeLeft! <= 5 ? Colors.redAccent : Colors.amber,
                            minHeight: 6,
                          ),
                        ),
                    ],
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
                        const SizedBox(height: 24),
                        Text(
                          "${players.length} / $maxPlayers oyuncu",
                          style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.bold),
                        ),
                        const SizedBox(height: 12),
                        if (countdownLeft != null)
                          Text(
                            "⏱️ Oyun $countdownLeft sn içinde başlıyor",
                            style: const TextStyle(color: Colors.amber, fontSize: 16, fontWeight: FontWeight.bold),
                          )
                        else ...[
                          const CircularProgressIndicator(color: Colors.amber),
                          const SizedBox(height: 12),
                          Text(
                            "En az $minPlayers oyuncu bekleniyor... (${players.length}/$minPlayers)",
                            style: const TextStyle(color: Colors.white70),
                          ),
                        ],
                        const SizedBox(height: 20),
                        // Odadaki oyuncular
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          alignment: WrapAlignment.center,
                          children: players.map((p) => Chip(
                                avatar: const Icon(Icons.person, size: 18),
                                label: Text(p == myUsername ? "$p (Ben)" : p),
                              )).toList(),
                        ),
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
                      if (gameStarted && activeMovie != null && currentQuestion == null) ...[
                        const SizedBox(height: 40),
                        const CircularProgressIndicator(color: Colors.amber),
                        const SizedBox(height: 16),
                        Text(
                          "🎬 Seçilen film: $activeMovie\nSorular hazırlanıyor...",
                          textAlign: TextAlign.center,
                          style: const TextStyle(color: Colors.white70, fontSize: 15),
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

                                // Renkler: seçilen = sarı; soru kapanınca doğru = yeşil, yanlış seçimim = kırmızı
                                Color bgColor = isSelected ? Colors.amber : const Color(0xFF2A2A2A);
                                if (revealedAnswer != null) {
                                  if (optionText == revealedAnswer) {
                                    bgColor = Colors.green;
                                  } else if (isSelected) {
                                    bgColor = Colors.redAccent;
                                  }
                                }
                                final textColor = (isSelected && revealedAnswer == null) ? Colors.black : Colors.white;

                                return Padding(
                                  padding: const EdgeInsets.only(bottom: 8.0),
                                  child: InkWell(
                                    onTap: () => submitAnswer(optionText),
                                    child: Container(
                                      padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 16),
                                      decoration: BoxDecoration(
                                        color: bgColor,
                                        borderRadius: BorderRadius.circular(8),
                                      ),
                                      child: Text(
                                        optionText,
                                        style: TextStyle(
                                          color: textColor,
                                          fontWeight: FontWeight.bold,
                                        ),
                                      ),
                                    ),
                                  ),
                                );
                              })),
                              // Cevap durumu
                              if (revealedAnswer == null && (selectedOption != null || answeredCount > 0))
                                Padding(
                                  padding: const EdgeInsets.only(top: 6),
                                  child: Text(
                                    selectedOption != null
                                        ? "✓ Cevabın alındı — $answeredCount/$answeredTotal oyuncu cevapladı"
                                        : "$answeredCount/$answeredTotal oyuncu cevapladı",
                                    textAlign: TextAlign.center,
                                    style: const TextStyle(color: Colors.white70, fontSize: 12),
                                  ),
                                ),
                              if (revealedAnswer != null)
                                Padding(
                                  padding: const EdgeInsets.only(top: 6),
                                  child: Text(
                                    selectedOption == revealedAnswer
                                        ? "🎉 Doğru! Sonraki soru geliyor..."
                                        : "Doğru cevap: $revealedAnswer — sonraki soru geliyor...",
                                    textAlign: TextAlign.center,
                                    style: TextStyle(
                                      color: selectedOption == revealedAnswer ? Colors.greenAccent : Colors.white70,
                                      fontSize: 13,
                                      fontWeight: FontWeight.bold,
                                    ),
                                  ),
                                ),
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
                  child: Center(
                    child: SingleChildScrollView(
                  padding: const EdgeInsets.symmetric(vertical: 24, horizontal: 16),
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
                      const SizedBox(height: 24),

                      // Sıralama (Leaderboard)
                      ...leaderboard.asMap().entries.map((entry) {
                        final rank = entry.key + 1;
                        final row = entry.value as Map<String, dynamic>;
                        final isMe = row['player'] == myUsername;
                        final medal = rank == 1 ? "🥇" : rank == 2 ? "🥈" : rank == 3 ? "🥉" : "$rank.";
                        return Padding(
                          padding: const EdgeInsets.symmetric(vertical: 3),
                          child: Text(
                            "$medal  ${row['player']}${isMe ? ' (Ben)' : ''}  —  ${row['score']} puan"
                            "${(row['bonus'] ?? 0) > 0 ? '  (+${row['bonus']} sıralama)' : ''}",
                            style: TextStyle(
                              color: isMe ? Colors.amber : Colors.white,
                              fontSize: 16,
                              fontWeight: isMe ? FontWeight.bold : FontWeight.normal,
                            ),
                          ),
                        );
                      }),

                      // Oyunlaştırma: benim seviyem, seviye atlama ve yeni rozetlerim
                      ...() {
                        final myRow = leaderboard.cast<Map<String, dynamic>>().firstWhere(
                              (r) => r['player'] == myUsername,
                              orElse: () => <String, dynamic>{},
                            );
                        final level = myRow['level'] as Map<String, dynamic>?;
                        if (level == null) return <Widget>[];
                        final newBadges = (myRow['new_badges'] as List<dynamic>?) ?? [];
                        return <Widget>[
                          const SizedBox(height: 16),
                          Text(
                            myRow['level_up'] == true
                                ? "⬆️ Seviye atladın: ${level['icon']} ${level['name']}!"
                                : "Seviyen: ${level['icon']} ${level['name']}",
                            style: TextStyle(
                              color: myRow['level_up'] == true ? Colors.greenAccent : Colors.white70,
                              fontSize: 16,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                          ...newBadges.map((b) => Padding(
                                padding: const EdgeInsets.only(top: 6),
                                child: Text(
                                  "🏅 Yeni rozet: ${b['icon']} ${b['name']} — ${b['description']}",
                                  style: const TextStyle(color: Colors.amber, fontSize: 14, fontWeight: FontWeight.bold),
                                ),
                              )),
                        ];
                      }(),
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
                    ),
                  ),
                );
              },
            ),
        ],
      ),
    );
  }
}