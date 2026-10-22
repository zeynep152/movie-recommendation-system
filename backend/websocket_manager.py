import json
import asyncio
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
            self.active_rooms[room_id].remove(websocket)
            if not self.active_rooms[room_id]:
                del self.active_rooms[room_id]

    async def broadcast(self, message: str, room_id: str):
        if room_id in self.active_rooms:
            for connection in self.active_rooms[room_id]:
                await connection.send_text(message)

    async def send_next_question(self, room_id: str, genre: str = "Bilim Kurgu Filmleri"):
        # Senkron Gemini çağrısını asenkron thread'e devrediyoruz (bloke etmemesi için)
        loop = asyncio.get_event_loop()
        question = await loop.run_in_executor(None, generate_quiz_question, genre)
        
        if question:
            payload = {
                "type": "NEW_QUESTION",
                "data": question
            }
            await self.broadcast(json.dumps(payload, ensure_ascii=False), room_id)
            return True
        return False

manager = ConnectionManager()