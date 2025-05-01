#!/usr/bin/env python3
"""
dmr_test_server.py - Enhanced WebSocket server for DMR frontend

This server provides:
1. WebSocket server to communicate with the DMR frontend
2. Direct command interface for other Python applications to send playlists
"""

import asyncio
import json
import logging
import websockets
import time
import random
import argparse
import threading
from datetime import datetime
from multiprocessing.managers import BaseManager

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('dmr_test_server.log')
    ]
)
logger = logging.getLogger(__name__)

# Video playlist
DEFAULT_PLAYLIST = [
    "T0815.mp4",
    "T0830.mp4",
    "T0845.mp4",
    "T0900.mp4",
    "T0915.mp4",
    "T0930.mp4",
    "T0945.mp4"
]

# Store active connections
active_connections = set()

# Create a class to handle direct commands
class DMRCommandHandler:
    def __init__(self):
        self.loop = None
        self.active_connections = None
    
    def set_loop_and_connections(self, loop, connections):
        """Set the asyncio loop and connections reference"""
        self.loop = loop
        self.active_connections = connections
    
    def send_playlist(self, playlist, interrupt=True):
        """Send a playlist to all connected clients immediately"""
        if not self.loop or self.active_connections is None:
            return False, "Server not initialized"
        
        if not playlist:
            return False, "Empty playlist"
            
        # Create video paths
        video_paths = [f"videos/{video}" for video in playlist]
        
        # Generate command object
        cmd_type = "buttIn" if interrupt else "play"
        cmd_id = f"{cmd_type}-{get_timestamp()}"
        command = {
            "cmd": cmd_type,
            "id": cmd_id,
            "params": {
                "videos": video_paths
            }
        }
        
        # Execute send_to_all_clients in the event loop
        if not self.active_connections:
            return False, "No clients connected"
            
        # This is the key - we schedule the command to be sent immediately
        # on the asyncio event loop
        future = asyncio.run_coroutine_threadsafe(
            self._send_to_all_clients(command), 
            self.loop
        )
        
        # Wait for the result with a timeout
        try:
            result = future.result(timeout=0.05)  # 1 second timeout
            return True, f"Sent to {result} clients"
        except Exception as e:
            return False, str(e)
    
    async def _send_to_all_clients(self, command):
        """Send command to all clients and return count"""
        count = 0
        for websocket in list(self.active_connections):
            try:
                await websocket.send(json.dumps(command))
                count += 1
                logger.info(f"Sent {command['cmd']} command to client")
            except Exception as e:
                logger.error(f"Failed to send to client: {e}")
        return count

# Create the command handler instance
command_handler = DMRCommandHandler()

# Set up the Manager server to expose our command handler
class DMRManager(BaseManager):
    pass

async def handle_client(websocket):
    """Handle a client WebSocket connection."""
    client_id = f"client-{len(active_connections) + 1}"
    active_connections.add(websocket)
    
    # Flag to track if we've sent the interruption
    interruption_sent = False
    
    logger.info(f"New connection established: {client_id}")
    
    try:
        # Wait for the playerReady event
        async for message in websocket:
            try:
                event = json.loads(message)
                logger.info(f"Received event from {client_id}: {event}")
                
                if event.get("event") == "playerReady":
                    logger.info("Player is ready, initializing with idle video")
                    await initialize_player(websocket)
                    
                    # If auto-play is enabled, start the playlist after a delay
                    if args.auto_play:
                        logger.info(f"Auto-play enabled. Waiting {args.auto_play_delay} seconds before starting playlist")
                        await asyncio.sleep(args.auto_play_delay)
                        await play_entire_playlist(websocket)
                
            except json.JSONDecodeError:
                logger.error(f"Failed to parse message: {message}")
        
        # Continue receiving events for monitoring
        async for message in websocket:
            try:
                event = json.loads(message)
                logger.info(f"Received event from {client_id}: {event}")
                
                # Test interruption if enabled - COMMENTED OUT PER REQUEST
                # if (args.test_interruption and not interruption_sent and 
                #     event.get("event") == "videoStarted" and 
                #     event.get("data", {}).get("index") == 1):  # Second video (index 1)
                #     
                #     logger.info("Second video detected, waiting 2 seconds and then sending interruption")
                #     # Wait 2 seconds into the second video
                #     await asyncio.sleep(0.5)
                #     
                #     # Send a buttIn with a different video
                #     await send_interruption(websocket)
                #     interruption_sent = True
                #     logger.info("Interruption sent")
                
            except json.JSONDecodeError:
                logger.error(f"Failed to parse message: {message}")
                
    except websockets.exceptions.ConnectionClosed as e:
        logger.info(f"Connection closed for {client_id}: {e}")
    finally:
        # Clean up
        active_connections.remove(websocket)
        logger.info(f"Connection removed: {client_id}")

async def send_interruption(websocket):
    """Send a buttIn command to interrupt current playback with proper file checking"""
    # Check for a dedicated interruption video
    import os.path
    
    # Define the dedicated interruption video path
    interruption_video = "videos/interruption.mp4"
    
    # Check if the interruption video actually exists
    if not os.path.exists(interruption_video):
        logger.info(f"Dedicated interruption video not found at {interruption_video}")
        # Fall back to using a different video than current one (first in playlist)
        interruption_video = f"videos/{args.playlist[0]}"
        logger.info(f"Using fallback video for interruption: {interruption_video}")
    else:
        logger.info(f"Found dedicated interruption video: {interruption_video}")
    
    command = {
        "cmd": "buttIn",
        "id": f"interrupt-{get_timestamp()}",
        "params": {
            "videos": [interruption_video]
        }
    }
    
    logger.info(f"Sending interruption with {interruption_video}")
    await send_command(websocket, command)

# Find this function in dmr_test_server.py and fix the error:

async def initialize_player(websocket):
    """Initialize the player with the idle video."""
    command = {
        "cmd": "initialize",
        "id": f"init-{get_timestamp()}",
        "params": {
            "idleVideo": "http://localhost:8080/videos/idle.webm"
        }
    }
    await send_command(websocket, command)

async def play_entire_playlist(websocket):
    """Play the entire playlist as a single sequence."""
    
    # Create full video paths for each item in the playlist
    video_paths = [f"videos/{video}" for video in args.playlist]
    
    logger.info(f"Playing entire playlist: {', '.join(video_paths)}")
    
    # Generate a unique command ID
    command_id = f"buttIn-{get_timestamp()}"
    
    command = {
        "cmd": "buttIn",  # Use buttIn to ensure it interrupts idle
        "id": command_id,
        "params": {
            "videos": video_paths  # Send the entire playlist
        }
    }
    await send_command(websocket, command)

async def send_command(websocket, command):
    """Send a command to the client."""
    if websocket in active_connections:
        try:
            await websocket.send(json.dumps(command))
            logger.info(f"Sent command: {command['cmd']} with {len(command['params'].get('videos', []))} videos")
        except websockets.exceptions.ConnectionClosed:
            logger.error(f"Failed to send command - connection closed")
        except Exception as e:
            logger.error(f"Failed to send command: {e}")

def get_timestamp():
    """Generate a timestamp for command IDs."""
    return datetime.now().strftime("%Y%m%d%H%M%S%f")

async def main():
    """Start the WebSocket server and command interface."""
    # Store event loop reference
    loop = asyncio.get_running_loop()
    
    # Give command handler access to the loop and connections
    command_handler.set_loop_and_connections(loop, active_connections)
    
    # Register command handler with manager
    DMRManager.register('get_command_handler', callable=lambda: command_handler)
    manager = DMRManager(address=('127.0.0.1', args.manager_port), authkey=b'dmrserver')
    
    # Start manager server in a separate thread
    server_thread = threading.Thread(target=manager.get_server().serve_forever)
    server_thread.daemon = True
    server_thread.start()
    logger.info(f"Command interface started on port {args.manager_port}")
    
    # Start the WebSocket server
    ws_server = await websockets.serve(handle_client, args.host, args.port)
    logger.info(f"WebSocket server started on {args.host}:{args.port}")
    logger.info(f"Default playlist: {args.playlist}")
    
    # Keep the server running
    await asyncio.Future()  # Run forever

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='DMR Test WebSocket Server')
    parser.add_argument('--host', default='0.0.0.0', help='Host to bind to for WebSocket server')
    parser.add_argument('--port', type=int, default=8765, help='Port to bind to for WebSocket server')
    parser.add_argument('--manager-port', type=int, default=50000, help='Port for the direct command interface')
    parser.add_argument('--playlist', nargs='+', default=DEFAULT_PLAYLIST, 
                        help='List of videos to play')
    parser.add_argument('--auto-play', action='store_true', help='Auto-play the playlist on connection')
    parser.add_argument('--auto-play-delay', type=int, default=0, help='Delay in seconds before auto-playing')
    parser.add_argument('--test-interruption', action='store_true', help='Test interruption on second video')
    
    args = parser.parse_args()
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Server stopped by user")
    except Exception as e:
        logger.error(f"Server error: {e}")