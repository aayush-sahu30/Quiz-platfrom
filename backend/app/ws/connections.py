"""Tracks open sockets. One active connection per student; a new one replaces the old."""
import asyncio

from fastapi import WebSocket

SEND_TIMEOUT = 5  # a stuck client must not delay a broadcast


class ConnectionManager:
    def __init__(self):
        self.students: dict[int, dict[int, WebSocket]] = {}   # room id -> participant id -> socket
        self.admins: dict[int, set[WebSocket]] = {}           # room id -> sockets

    async def add_student(self, room_id: int, pid: int, ws: WebSocket):
        room = self.students.setdefault(room_id, {})
        old = room.get(pid)
        room[pid] = ws
        if old is not None and old is not ws:
            try:
                await old.close(code=4409)   # "replaced by a newer session"
            except Exception:
                pass

    async def close_student(self, room_id: int, pid: int, code: int = 4401):
        """Force-closes a student's LIVE connection right now, if they have one open.

        Used when an admin resets a participant's session (see api/admin.py): without this,
        a device that was already connected at the moment of the reset would simply keep
        working until it happened to disconnect and reconnect on its own — the reset would
        only have blocked FUTURE reconnect attempts, not actually ended the current session.
        """
        sock = self.students.get(room_id, {}).get(pid)
        if sock is not None:
            await self._safe_send(sock, '{"t":"kicked"}')
            try:
                await sock.close(code=code)
            except Exception:
                pass

    def remove_student(self, room_id: int, pid: int, ws: WebSocket):
        room = self.students.get(room_id, {})
        if room.get(pid) is ws:
            del room[pid]

    def add_admin(self, room_id: int, ws: WebSocket):
        self.admins.setdefault(room_id, set()).add(ws)

    def remove_admin(self, room_id: int, ws: WebSocket):
        self.admins.get(room_id, set()).discard(ws)

    def count(self, room_id: int) -> int:
        return len(self.students.get(room_id, {}))

    @staticmethod
    async def _safe_send(ws: WebSocket, text: str):
        try:
            await asyncio.wait_for(ws.send_text(text), SEND_TIMEOUT)
        except Exception:
            pass

    async def broadcast(self, room_id: int, text: str):
        """Same text to every student and admin of the room (encode once, send many)."""
        targets = list(self.students.get(room_id, {}).values()) + list(self.admins.get(room_id, ()))
        await asyncio.gather(*(self._safe_send(w, text) for w in targets))

    async def send_to_students(self, room_id: int, texts: dict[int, str]):
        """A different text per student (only for students currently connected)."""
        sockets = self.students.get(room_id, {})
        await asyncio.gather(*(self._safe_send(sockets[pid], t) for pid, t in texts.items() if pid in sockets))

    async def send_admins(self, room_id: int, text: str):
        await asyncio.gather(*(self._safe_send(w, text) for w in list(self.admins.get(room_id, ()))))


connections = ConnectionManager()
