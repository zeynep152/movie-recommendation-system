"""
WebSocket yük / stabilite testi: Aynı anda birden fazla odada çok sayıda bot oyuncu oynatır.

Ölçülenler:
  - Tüm oyunlar sonuna kadar tamamlandı mı, beklenmeyen bağlantı kopması oldu mu?
  - Yayın gecikmesi (broadcast spread): Aynı mesajın odadaki ilk ve son oyuncuya ulaşması
    arasındaki süre. Sunucu her mesajı odadaki herkese aynı anda gönderdiği için bu süre
    küçük olmalı (birkaç ms).

Kullanım (backend klasöründen, sunucu çalışırken):
  python tools/stress_test.py --rooms 3 --players 8
"""
import argparse
import asyncio
import json
import random
import statistics
import time
import urllib.request
from collections import defaultdict

import websockets


def create_room(host, players):
    body = json.dumps({"min_players": players, "max_players": players, "countdown_seconds": 30}).encode()
    req = urllib.request.Request(f"http://{host}/create-room", data=body,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req) as res:
        return json.loads(res.read())["room_id"]


async def bot(name, room_id, host, receipts, result):
    """receipts: aynı ham mesajın her bota ulaşma zamanları (yayın gecikmesi ölçümü için)."""
    try:
        async with websockets.connect(f"ws://{host}/ws/{room_id}") as ws:
            await ws.send(f"JOIN_PLAYER:{name}")
            answered = None
            async for raw in ws:
                receipts[raw].append(time.perf_counter())
                msg = json.loads(raw)
                t = msg.get("type")
                if t == "JOIN_REJECTED":
                    result["errors"].append(f"{name}: reddedildi ({msg.get('reason')})")
                    return
                if t == "GAME_OVER":
                    result["finished"] += 1
                    return

                question = None
                if t == "ROOM_STATE" and msg.get("game_started"):
                    if msg.get("active_movie") is None and msg.get("current_turn") == name:
                        remaining = [m for m in msg["movies"] if m not in msg["banned_movies"]]
                        await asyncio.sleep(random.uniform(0.2, 0.8))
                        await ws.send(f"BAN_MOVIE:{name}:{random.choice(remaining)}")
                    question = msg.get("current_question")
                elif t == "NEW_QUESTION":
                    question = msg.get("current_question")

                q_count = msg.get("question_count")
                if question and q_count != answered:
                    answered = q_count
                    asyncio.create_task(answer_later(ws, name, question))
    except Exception as e:
        result["errors"].append(f"{name}: bağlantı hatası ({type(e).__name__}: {e})")


async def answer_later(ws, name, question):
    await asyncio.sleep(random.uniform(0.5, 3))
    try:
        await ws.send(f"SUBMIT_ANSWER:{name}:{random.choice(question['options'])}")
    except Exception:
        pass


async def run_room(index, host, players):
    room_id = create_room(host, players)
    receipts = defaultdict(list)
    result = {"room": room_id, "finished": 0, "errors": []}
    start = time.perf_counter()
    tasks = [asyncio.create_task(bot(f"Bot_{index}_{i + 1}", room_id, host, receipts, result))
             for i in range(players)]
    await asyncio.gather(*tasks)
    result["duration"] = time.perf_counter() - start

    # Odadaki herkese ulaşan mesajlar için ilk-son alıcı arası süre (ms)
    result["spreads"] = [(max(ts) - min(ts)) * 1000 for ts in receipts.values() if len(ts) == players]
    result["messages"] = len(receipts)
    return result


async def main():
    parser = argparse.ArgumentParser(description="CINEMOD WebSocket yük testi")
    parser.add_argument("--host", default="127.0.0.1:8000")
    parser.add_argument("--rooms", type=int, default=3, help="Aynı anda oynanan oda sayısı")
    parser.add_argument("--players", type=int, default=8, help="Oda başına bot sayısı")
    args = parser.parse_args()

    total = args.rooms * args.players
    print(f"{args.rooms} oda x {args.players} oyuncu = {total} eşzamanlı WebSocket bağlantısı başlatılıyor...\n")
    results = await asyncio.gather(*[run_room(i + 1, args.host, args.players) for i in range(args.rooms)])

    all_spreads = []
    for r in results:
        spreads = r["spreads"]
        all_spreads += spreads
        status = "TAMAM" if r["finished"] == args.players and not r["errors"] else "SORUNLU"
        print(f"Oda {r['room']}: {status} | oyunu bitiren {r['finished']}/{args.players} | "
              f"{r['messages']} yayın | süre {r['duration']:.0f} sn | "
              f"yayın gecikmesi ort {statistics.mean(spreads):.1f} ms, maks {max(spreads):.1f} ms")
        for err in r["errors"]:
            print(f"   ! {err}")

    finished = sum(r["finished"] for r in results)
    errors = sum(len(r["errors"]) for r in results)
    print(f"\nSONUÇ: {finished}/{total} oyuncu oyunu bitirdi, {errors} hata")
    if all_spreads:
        p95 = sorted(all_spreads)[int(len(all_spreads) * 0.95) - 1]
        print(f"Yayın gecikmesi (aynı mesajın odadaki ilk ve son oyuncuya ulaşması arası): "
              f"ortalama {statistics.mean(all_spreads):.1f} ms, %95 {p95:.1f} ms, maks {max(all_spreads):.1f} ms")


if __name__ == "__main__":
    asyncio.run(main())
