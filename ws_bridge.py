"""
ws_bridge.py
------------
WebSocket bridge between voice_receptionist.py and heygen_avatar.html.

- Reads HEYGEN_API_KEY (and other config) from .env automatically
- On HTML client connect: sends config so page auto-starts the avatar
- Receives text_response from Python sender, broadcasts to HTML clients

Run:
    python ws_bridge.py

Requires:
    pip install websockets python-dotenv
"""

import asyncio
import json
import logging
import os
import websockets
from websockets.server import serve
from dotenv import load_dotenv

# ── Load .env ──────────────────────────────────────────────────────────────────
# Always look for .env next to this script file, regardless of cwd
_HERE = os.path.dirname(os.path.abspath(__file__))
_ENV_PATH = os.path.join(_HERE, ".env")
_loaded = load_dotenv(dotenv_path=_ENV_PATH, verbose=True)

# Fallback: also try cwd in case script is run from project root
if not _loaded:
    load_dotenv(verbose=True)

HEYGEN_API_KEY   = os.getenv("HEYGEN_API_KEY", "")
HEYGEN_AVATAR_ID = os.getenv("HEYGEN_AVATAR_ID", "Wayne_20240711")
HEYGEN_VOICE_ID  = os.getenv("HEYGEN_VOICE_ID", "")
HEYGEN_QUALITY   = os.getenv("HEYGEN_QUALITY", "medium")

HOST = os.getenv("WS_HOST", "localhost")
PORT = int(os.getenv("WS_PORT", "8765"))

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [ws_bridge] %(levelname)s %(message)s"
)
logger = logging.getLogger("ws_bridge")

# ── Client registry ────────────────────────────────────────────────────────────
# SENDER   = voice_receptionist.py  — pushes {"text_response": "..."}
# RECEIVER = heygen_avatar.html     — sends  {"type": "hello", "role": "receiver"}
#
# If a client sends no hello within 2s it is treated as a SENDER.

connected_receivers: set = set()
connected_senders:   set = set()


async def handler(websocket):
    client_addr = websocket.remote_address
    role = "sender"
    first_message = None

    # ── Identify role via hello handshake (2 second window) ───────────────────
    try:
        raw = await asyncio.wait_for(websocket.recv(), timeout=2.0)
        data = json.loads(raw)
        if data.get("type") == "hello":
            role = data.get("role", "receiver")
        else:
            # First message was already a payload — buffer it
            first_message = raw
    except asyncio.TimeoutError:
        pass  # Python side never sends hello — default to sender

    logger.info(f"Client [{role}] connected: {client_addr}")

    if role == "receiver":
        connected_receivers.add(websocket)

        # ── Push .env config immediately so HTML auto-starts ──────────────────
        await websocket.send(json.dumps({
            "type":      "config",
            "api_key":   HEYGEN_API_KEY,
            "avatar_id": HEYGEN_AVATAR_ID,
            "voice_id":  HEYGEN_VOICE_ID,
            "quality":   HEYGEN_QUALITY,
        }))
        logger.info(f"Config pushed to receiver "
                    f"(api_key={'SET ****' + HEYGEN_API_KEY[-4:] if HEYGEN_API_KEY else 'NOT SET'} | "
                    f"quality={HEYGEN_QUALITY})")

        try:
            async for _ in websocket:
                pass  # receivers are read-only
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            connected_receivers.discard(websocket)
            logger.info(f"Receiver disconnected: {client_addr}  "
                        f"(remaining: {len(connected_receivers)})")

    else:  # sender
        connected_senders.add(websocket)
        # Process any message that arrived during role detection
        if first_message:
            await _broadcast(first_message)
        try:
            async for raw_message in websocket:
                await _broadcast(raw_message)
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            connected_senders.discard(websocket)
            logger.info(f"Sender disconnected: {client_addr}")


async def _broadcast(raw_message: str):
    """Parse a sender message and forward text_response to all receivers."""
    try:
        data = json.loads(raw_message)
    except json.JSONDecodeError:
        data = {"text_response": str(raw_message)}

    text = data.get("text_response", "").strip()
    if not text:
        return

    logger.info(f"Broadcasting ({len(text)} chars): "
                f"{text[:80]}{'…' if len(text) > 80 else ''}")

    if not connected_receivers:
        logger.warning("No HTML receivers connected — message dropped")
        return

    payload = json.dumps({"type": "speak", "text_response": text})
    results = await asyncio.gather(
        *[c.send(payload) for c in connected_receivers],
        return_exceptions=True
    )
    ok = sum(1 for r in results if not isinstance(r, Exception))
    logger.info(f"Delivered to {ok}/{len(connected_receivers)} receiver(s)")


async def main():
    logger.info(f".env path: {_ENV_PATH}  |  exists: {os.path.exists(_ENV_PATH)}")
    if not HEYGEN_API_KEY:
        logger.warning("⚠  HEYGEN_API_KEY not set — HTML page will need manual entry")
    else:
        logger.info(f"HEYGEN_API_KEY loaded (****{HEYGEN_API_KEY[-4:]})")
    logger.info(f"HEYGEN_AVATAR_ID: {HEYGEN_AVATAR_ID}")
    logger.info(f"HEYGEN_VOICE_ID:  {HEYGEN_VOICE_ID or '(default)'}")

    logger.info(f"WebSocket bridge starting on ws://{HOST}:{PORT}")
    async with serve(handler, HOST, PORT):
        logger.info("Bridge ready — waiting for connections.")
        await asyncio.Future()  # run forever


if __name__ == "__main__":
    asyncio.run(main())
