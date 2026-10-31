import json
from fastapi import WebSocket
from typing import List, Dict
from quiz_service import generate_quiz_question

class ConnectionManager:
    def __init__(self):
        self.active_rooms: Dict[str, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, room_id: str):
        await websocket.accept()
        if room_id not in self.active_rooms:
            self.active_rooms[room_id] = []
        self.active_rooms[room_id].append(websocket)

    def disconnect(self, websocket: WebSocket, room_id: str):
        if room_id in self.active_rooms:
            if websocket in self.active_rooms[room_id]:
                self.active_rooms[room_id].remove(websocket)
            if not self.active_rooms[room_id]:
                del self.active_rooms[room_id]

    async def broadcast(self, message: str, room_id: str):
        if room_id in self.active_rooms:
            for connection in list(self.active_rooms[room_id]):
                try:
                    await connection.send_text(message)
                except Exception:
                    pass

    async def broadcast_json(self, data: dict, room_id: str):
        if room_id in self.active_rooms:
            message = json.dumps(data, ensure_ascii=False)
            for connection in list(self.active_rooms[room_id]):
                try:
                    await connection.send_text(message)
                except Exception:
                    pass

    async def send_next_question(self, room_id: str, genre: str = "Bilim Kurgu Filmleri"):
        question = await generate_quiz_question(genre)
        if question:
            payload = {
                "type": "NEW_QUESTION",
                "data": question
            }
            await self.broadcast_json(payload, room_id)
            return True
        return False

manager = ConnectionManager()