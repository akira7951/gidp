"""WebSocket router for transcript real-time updates (no auth)"""
from fastapi import APIRouter,WebSocket,WebSocketDisconnect
from app.api.ws_manager import transcript_ws_manager

router = APIRouter()

@router.websocket('/ws')
async def transcript_ws(ws: WebSocket):
    """WebSocket endpoint — 逐字稿即時狀態推送"""
    await transcript_ws_manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        transcript_ws_manager.disconnect(ws)
