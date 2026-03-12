# ─────────────────────────────────────────────────────────────
# CHANGES TO voice_receptionist.py
# Add WebSocket sender so text_response is pushed to ws_bridge
# ─────────────────────────────────────────────────────────────

# 1. Add to imports at the top of voice_receptionist.py:
import asyncio
import json
import threading
import websockets   # pip install websockets

# 2. Add this class anywhere before main():

class WsBridgeSender:
    """
    Pushes text_response messages to ws_bridge.py over WebSocket.
    Runs its own asyncio event loop in a background thread so it
    doesn't touch the main thread's event loop.
    """
    WS_URL = "ws://localhost:8765"

    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._ws   = None
        self._lock = asyncio.Lock()
        t = threading.Thread(target=self._run_loop, daemon=True)
        t.start()

    def _run_loop(self):
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._connect_loop())

    async def _connect_loop(self):
        """Keep trying to connect; reconnect on drop."""
        while True:
            try:
                async with websockets.connect(self.WS_URL) as ws:
                    self._ws = ws
                    logger.info("[WsBridge] Connected to ws_bridge.py")
                    await asyncio.Future()   # hold connection open
            except Exception as e:
                self._ws = None
                logger.warning(f"[WsBridge] Disconnected ({e}) — retrying in 3s")
                await asyncio.sleep(3)

    def send(self, text_response: str):
        """Call this from the main thread — fire and forget."""
        if self._ws is None:
            logger.warning("[WsBridge] Not connected — text_response dropped")
            return
        payload = json.dumps({"text_response": text_response})
        asyncio.run_coroutine_threadsafe(self._ws.send(payload), self._loop)


# 3. In main(), after initialize_dialog_system(), add:
#
#    ws_sender = WsBridgeSender()
#
# 4. In the main loop, replace the existing print line:
#
#    print(f"🤖 DR: {text_response}")
#
# with:
#
#    print(f"🤖 DR: {text_response}")
#    ws_sender.send(text_response)          # ← NEW: push to HeyGen avatar page
