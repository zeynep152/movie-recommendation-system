"""
Sanal oyuncu (bot) simülatörü: Çok oyunculu quiz'i telefon olmadan test etmek için.

Kullanım (backend klasöründen, sunucu çalışırken):
  python tools/sim_players.py --players 4                  # Yeni oda kurar, 4 bot katılır
  python tools/sim_players.py --players 2 --room 123456    # Telefondan kurulan odaya 2 bot ekler

Botlar sırası gelince rastgele film eler ve sorulara rastgele şık seçerek cevap verir.
Gereken paket: pip install websockets
"""
import argparse
import asyncio
import json
import random
import urllib.request

import websockets


def create_room(host, min_players, max_players, countdown):
    body = json.dumps({
        "min_players": min_players,
        "max_players": max_players,
        "countdown_seconds": countdown
    }).encode()
    req = urllib.request.Request(
        f"http://{host}/create-room", data=body,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req) as res:
        return json.loads(res.read())


async def bot(name, room_id, host, is_reporter, afk=False):
    """is_reporter=True olan bot oda olaylarını ekrana yazar (çıktı tekrarlanmasın diye)."""
    async with websockets.connect(f"ws://{host}/ws/{room_id}") as ws:
        await ws.send(f"JOIN_PLAYER:{name}")
        answered_count = None  # Cevaplanan son sorunun numarası

        async for raw in ws:
            msg = json.loads(raw)
            msg_type = msg.get("type")
            question = None
            q_count = msg.get("question_count")

            if msg_type == "JOIN_REJECTED":
                print(f"[{name}] katılım reddedildi: {msg.get('reason')}")
                return

            elif msg_type == "ROOM_STATE":
                if not msg.get("game_started"):
                    if is_reporter:
                        print(f"[LOBİ] {len(msg['players'])}/{msg['max_players']} oyuncu "
                              f"(min {msg['min_players']}) | geri sayım: {msg.get('countdown_seconds_left')} sn | {msg['players']}")
                    continue

                if msg.get("active_movie") is None:
                    if is_reporter:
                        print(f"[ELEME] sıra: {msg.get('current_turn')} | elenen: {msg.get('banned_movies')}")
                    if msg.get("current_turn") == name:
                        remaining = [m for m in msg["movies"] if m not in msg["banned_movies"]]
                        await asyncio.sleep(random.uniform(0.5, 1.5))
                        movie = random.choice(remaining)
                        print(f"[{name}] eledi: {movie}")
                        await ws.send(f"BAN_MOVIE:{name}:{movie}")
                else:
                    question = msg.get("current_question")
                    if is_reporter and question is None:
                        print(f"[FİLM SEÇİLDİ] {msg['active_movie']} - soru hazırlanıyor...")

            elif msg_type == "NEW_QUESTION":
                question = msg.get("current_question")

            elif msg_type == "QUESTION_RESULT" and is_reporter:
                gains = ", ".join(f"{p} +{pts}" for p, pts in msg["round_points"].items()) or "kimse bilemedi"
                print(f"  doğru cevap: {msg['correct_answer']} | {gains}")
                print(f"  skorlar: {msg['scores']}")

            elif msg_type == "GAME_OVER":
                if is_reporter:
                    print(f"\n[OYUN BİTTİ] kazanan: {msg['winner']}")
                    for i, row in enumerate(msg.get("leaderboard", []), 1):
                        print(f"  {i}. {row['player']}: {row['score']} puan (sıralama bonusu +{row.get('bonus', 0)})")
                        if row.get("level"):
                            up = " (SEVİYE ATLADI!)" if row.get("level_up") else ""
                            print(f"     seviye: {row['level']['name']}{up}")
                        for badge in row.get("new_badges", []):
                            print(f"     yeni rozet: {badge['name']}")
                return

            # Yeni bir soru geldiyse bir kez cevapla
            if question and q_count != answered_count and not afk:
                answered_count = q_count
                if is_reporter:
                    print(f"\n[SORU {q_count}/10] {question['question']}\n  şıklar: {question['options']}")
                await asyncio.sleep(random.uniform(1, 4))
                await ws.send(f"SUBMIT_ANSWER:{name}:{random.choice(question['options'])}")


async def main():
    parser = argparse.ArgumentParser(description="CINEMOD quiz bot simülatörü")
    parser.add_argument("--host", default="127.0.0.1:8000")
    parser.add_argument("--players", type=int, default=3, help="Bot sayısı")
    parser.add_argument("--room", help="Var olan oda kodu (verilmezse yeni oda kurulur)")
    parser.add_argument("--min", type=int, default=2, help="Yeni oda için minimum oyuncu")
    parser.add_argument("--max", type=int, default=8, help="Yeni oda için maksimum oyuncu")
    parser.add_argument("--countdown", type=int, default=10, help="Yeni oda için geri sayım (sn)")
    parser.add_argument("--afk", action="store_true", help="Son bot hiç cevap vermez (süre dolumu testi)")
    parser.add_argument("--prefix", default="Bot_", help="Bot isim öneki (Bot_ ile başlayanların istatistiği kaydedilmez)")
    args = parser.parse_args()

    room_id = args.room
    if not room_id:
        room = create_room(args.host, args.min, args.max, args.countdown)
        room_id = room["room_id"]
        print(f"Oda kuruldu: {room_id} (min {room['min_players']}, max {room['max_players']}, "
              f"geri sayım {room['countdown_seconds']} sn)")

    tasks = []
    for i in range(args.players):
        afk = args.afk and i == args.players - 1
        tasks.append(asyncio.create_task(bot(f"{args.prefix}{i + 1}", room_id, args.host, i == 0, afk)))
        await asyncio.sleep(0.3)  # Botlar sırayla katılsın
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
