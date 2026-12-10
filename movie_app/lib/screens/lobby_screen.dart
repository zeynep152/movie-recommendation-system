import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'dart:math';
import 'quiz_room_screen.dart';
import '../config.dart';
import '../services/user_session.dart';
import '../widgets/quiz_profile_card.dart';

class LobbyScreen extends StatefulWidget {
  const LobbyScreen({super.key});

  @override
  State<LobbyScreen> createState() => _LobbyScreenState();
}

class _LobbyScreenState extends State<LobbyScreen> {
  final TextEditingController _codeController = TextEditingController();
  final TextEditingController _nameController = TextEditingController();
  bool _isLoading = false;

  // Oda ayarları (çok oyunculu lobi)
  int _minPlayers = 2;
  int _maxPlayers = 8;
  int _countdownSeconds = 30;

  // Quiz profil kartı: hangi isim için gösterildiği ve yenileme sayacı
  String _profileName = '';
  int _profileVersion = 0;

  @override
  void initState() {
    super.initState();
    // Giriş yapılmışsa kullanıcı adı, yoksa rastgele bir isim önerilir
    _nameController.text = UserSession().username ?? "Oyuncu_${Random().nextInt(900) + 100}";
    _profileName = _nameController.text.trim();
  }

  // Odadan dönüldüğünde: bağlantı koptuysa oda kodu geri gelir ve kutuya yazılır (tekrar katılım kolaylığı)
  void _onReturnFromRoom(dynamic result) {
    if (result is String) _codeController.text = result;
    _refreshProfile();
  }

  // İsim değiştiğinde veya oyundan dönüldüğünde profil kartını yeniler
  void _refreshProfile() {
    if (!mounted) return;
    setState(() {
      _profileName = _nameController.text.replaceAll(':', '').trim();
      _profileVersion++;
    });
  }

  @override
  void dispose() {
    _codeController.dispose();
    _nameController.dispose();
    super.dispose();
  }

  // İsim WebSocket mesajlarında ':' ile ayrıldığı için ':' karakteri temizlenir
  String? _playerName() {
    final name = _nameController.text.replaceAll(':', '').trim();
    if (name.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Lütfen bir oyuncu adı girin!')),
      );
      return null;
    }
    return name;
  }

  Future<void> _createRoom() async {
    final name = _playerName();
    if (name == null) return;

    setState(() => _isLoading = true);
    try {
      final response = await http.post(
        Uri.parse('$httpBase/create-room'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({
          'min_players': _minPlayers,
          'max_players': _maxPlayers,
          'countdown_seconds': _countdownSeconds,
        }),
      );
      if (response.statusCode == 200) {
        final data = jsonDecode(response.body);
        String createdRoomId = data['room_id'];

        if (mounted) {
          Navigator.push(
            context,
            MaterialPageRoute(
              builder: (context) => QuizRoomScreen(roomId: createdRoomId, playerName: name),
            ),
          ).then(_onReturnFromRoom); // Oyun bitince yeni seviye/rozetler görünsün
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Oda oluşturulamadı: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  void _joinRoom() {
    final name = _playerName();
    if (name == null) return;

    String code = _codeController.text.trim();
    if (code.length == 6) {
      Navigator.push(
        context,
        MaterialPageRoute(
          builder: (context) => QuizRoomScreen(roomId: code, playerName: name),
        ),
      ).then(_onReturnFromRoom);
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Lütfen 6 haneli geçerli bir oda kodu girin!')),
      );
    }
  }

  Widget _settingDropdown(String label, int value, List<int> options, ValueChanged<int> onChanged) {
    return Expanded(
      child: InputDecorator(
        decoration: InputDecoration(
          labelText: label,
          labelStyle: const TextStyle(color: Colors.grey),
          filled: true,
          fillColor: const Color(0xFF1E1E1E),
          contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide.none),
        ),
        child: DropdownButtonHideUnderline(
          child: DropdownButton<int>(
            value: value,
            isExpanded: true,
            dropdownColor: const Color(0xFF2A2A2A),
            style: const TextStyle(color: Colors.white, fontSize: 16),
            items: options.map((o) => DropdownMenuItem(value: o, child: Text('$o'))).toList(),
            onChanged: (v) {
              if (v != null) onChanged(v);
            },
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF121212),
      appBar: AppBar(
        title: const Text('Cinemod Lobi', style: TextStyle(color: Colors.white)),
        backgroundColor: const Color(0xFF1E1E1E),
      ),
      body: Center(
        child: SingleChildScrollView(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: _nameController,
              maxLength: 16,
              style: const TextStyle(color: Colors.white, fontSize: 16),
              textAlign: TextAlign.center,
              decoration: InputDecoration(
                labelText: 'Oyuncu Adın',
                labelStyle: const TextStyle(color: Colors.grey),
                filled: true,
                fillColor: const Color(0xFF1E1E1E),
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide.none),
              ),
              onSubmitted: (_) => _refreshProfile(),
              onTapOutside: (_) {
                FocusScope.of(context).unfocus();
                if (_nameController.text.trim() != _profileName) _refreshProfile();
              },
            ),
            // Bu isimle oynanan oyunlara göre seviye ve rozetler
            if (_profileName.isNotEmpty)
              QuizProfileCard(
                key: ValueKey('$_profileName-$_profileVersion'),
                playerName: _profileName,
              ),
            const SizedBox(height: 16),
            // Oda ayarları: min/max oyuncu ve katılım süresi
            Row(
              children: [
                _settingDropdown('Min', _minPlayers, List.generate(7, (i) => i + 2), (v) {
                  setState(() {
                    _minPlayers = v;
                    if (_maxPlayers < v) _maxPlayers = v;
                  });
                }),
                const SizedBox(width: 8),
                _settingDropdown('Maks', _maxPlayers, List.generate(7, (i) => i + 2), (v) {
                  setState(() {
                    _maxPlayers = v;
                    if (_minPlayers > v) _minPlayers = v;
                  });
                }),
                const SizedBox(width: 8),
                _settingDropdown('Süre (sn)', _countdownSeconds, const [15, 30, 60], (v) {
                  setState(() => _countdownSeconds = v);
                }),
              ],
            ),
            const SizedBox(height: 12),
            ElevatedButton(
              style: ElevatedButton.styleFrom(
                backgroundColor: Colors.amber,
                padding: const EdgeInsets.symmetric(vertical: 16),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              ),
              onPressed: _isLoading ? null : _createRoom,
              child: _isLoading 
                ? const CircularProgressIndicator(color: Colors.black)
                : const Text('Yeni Oda Oluştur 🎲', style: TextStyle(color: Colors.black, fontSize: 16, fontWeight: FontWeight.bold)),
            ),
            const SizedBox(height: 32),
            const Row(
              children: [
                Expanded(child: Divider(color: Colors.grey)),
                Padding(
                  padding: EdgeInsets.symmetric(horizontal: 12),
                  child: Text('VEYA', style: TextStyle(color: Colors.grey)),
                ),
                Expanded(child: Divider(color: Colors.grey)),
              ],
            ),
            const SizedBox(height: 32),
            TextField(
              controller: _codeController,
              keyboardType: TextInputType.number,
              maxLength: 6,
              style: const TextStyle(color: Colors.white, fontSize: 18, letterSpacing: 4),
              textAlign: TextAlign.center,
              decoration: InputDecoration(
                hintText: '6 Haneli Oda Kodu',
                hintStyle: const TextStyle(color: Colors.grey, fontSize: 14, letterSpacing: 0),
                filled: true,
                fillColor: const Color(0xFF1E1E1E),
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide.none),
              ),
            ),
            const SizedBox(height: 12),
            OutlinedButton(
              style: OutlinedButton.styleFrom(
                side: const BorderSide(color: Colors.amber),
                padding: const EdgeInsets.symmetric(vertical: 16),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              ),
              onPressed: _joinRoom,
              child: const Text('Odaya Katıl 🚀', style: TextStyle(color: Colors.amber, fontSize: 16, fontWeight: FontWeight.bold)),
            ),
          ],
        ),
        ),
      ),
    );
  }
}