import 'package:flutter/material.dart';
import '../services/api_service.dart';

/// Quiz profil kartı: seviye, sonraki seviyeye ilerleme, istatistikler ve film temalı rozetler.
/// Lobi ekranında ve Profil sekmesinde kullanılır.
class QuizProfileCard extends StatefulWidget {
  final String playerName;
  const QuizProfileCard({super.key, required this.playerName});

  @override
  State<QuizProfileCard> createState() => _QuizProfileCardState();
}

class _QuizProfileCardState extends State<QuizProfileCard> {
  late Future<Map<String, dynamic>?> _profileFuture;

  @override
  void initState() {
    super.initState();
    // Lobideki isimle aynı temizlik yapılır (boşluk ve ':' karakteri), böylece istatistikler eşleşir
    _profileFuture = ApiService().fetchPlayerProfile(widget.playerName.replaceAll(':', '').trim());
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<Map<String, dynamic>?>(
      future: _profileFuture,
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) {
          return const SizedBox(height: 60, child: Center(child: CircularProgressIndicator(color: Colors.amber)));
        }
        final profile = snapshot.data;
        if (profile == null) return const SizedBox.shrink();

        final level = profile['level'] as Map<String, dynamic>;
        final nextLevel = profile['next_level'] as Map<String, dynamic>?;
        final progress = (profile['progress'] as num).toDouble();
        final badges = profile['badges'] as List<dynamic>;
        final totalPoints = profile['total_points'];

        return Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: const Color(0xFF1A1A1A),
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: Colors.amber.withOpacity(0.3)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Seviye başlığı
              Row(
                children: [
                  Text(level['icon'] ?? '', style: const TextStyle(fontSize: 30)),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          "Seviye ${level['index']}: ${level['name']}",
                          style: const TextStyle(color: Colors.amber, fontSize: 16, fontWeight: FontWeight.bold),
                        ),
                        Text(
                          "$totalPoints puan • ${profile['games_played']} oyun • ${profile['wins']} galibiyet",
                          style: const TextStyle(color: Colors.white70, fontSize: 12),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),

              // Sonraki seviyeye ilerleme
              LinearProgressIndicator(
                value: progress,
                minHeight: 8,
                backgroundColor: const Color(0xFF2A2A2A),
                color: Colors.amber,
                borderRadius: BorderRadius.circular(4),
              ),
              const SizedBox(height: 4),
              Text(
                nextLevel != null
                    ? "Sonraki seviye: ${nextLevel['icon']} ${nextLevel['name']} (${nextLevel['min_points']} puan)"
                    : "En yüksek seviyedesin! 🏆",
                style: const TextStyle(color: Colors.grey, fontSize: 11),
              ),
              const SizedBox(height: 12),

              // Rozetler: kazanılanlar renkli, kazanılmayanlar soluk (dokununca açıklama)
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: badges.map((b) {
                  final earned = b['earned'] == true;
                  return Tooltip(
                    message: "${b['name']}: ${b['description']}${earned ? ' ✓' : ''}",
                    triggerMode: TooltipTriggerMode.tap,
                    child: Opacity(
                      opacity: earned ? 1.0 : 0.3,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                        decoration: BoxDecoration(
                          color: earned ? Colors.amber.withOpacity(0.15) : const Color(0xFF2A2A2A),
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: earned ? Colors.amber : Colors.white24),
                        ),
                        child: Text(
                          "${b['icon']} ${b['name']}",
                          style: const TextStyle(color: Colors.white, fontSize: 12),
                        ),
                      ),
                    ),
                  );
                }).toList(),
              ),
            ],
          ),
        );
      },
    );
  }
}
