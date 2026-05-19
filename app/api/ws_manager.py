"""
WebSocket 連線管理器 — 管理逐字稿頁面的即時推送
"""
import logging
import asyncio
from typing import Set
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class TranscriptWSManager:
    """管理 Transcript 頁面所有 WebSocket 連線"""

    def __init__(self):
        self._connections: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._connections.add(ws)
        logger.info(f'[WS] Client connected, total={len(self._connections)}')

    def disconnect(self, ws: WebSocket):
        self._connections.discard(ws)
        logger.info(f'[WS] Client disconnected, total={len(self._connections)}')

    async def broadcast(self, data: dict):
        """廣播 JSON 訊息到所有已連線的 client"""
        if not self._connections:
            return
        dead: Set[WebSocket] = set()
        for ws in self._connections:
            try:
                await ws.send_json(data)
            except Exception:
                dead.add(ws)
        # 清除已斷線的 client
        for ws in dead:
            self._connections.discard(ws)

    @property
    def client_count(self) -> int:
        return len(self._connections)


# 單例
transcript_ws_manager = TranscriptWSManager()
