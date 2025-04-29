#!/usr/bin/env python3
"""
dmr_client.py - Client library for sending playlists to the DMR server

This library provides a simple interface for Python applications to send
playlists to the DMR WebSocket server without any queues or delays.
"""

from multiprocessing.managers import BaseManager
import logging
import sys
import time

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
)
logger = logging.getLogger(__name__)

# Define the manager class matching the server
class DMRManager(BaseManager):
    pass

# Register the command handler type
DMRManager.register('get_command_handler')

def connect_to_server(host='127.0.0.1', port=50000, retries=1, retry_delay=0.5):
    """Connect to the DMR server command interface
    
    Args:
        host (str): Host address where the DMR server is running
        port (int): Port for the direct command interface
        retries (int): Number of connection attempts
        retry_delay (float): Delay between retries in seconds
        
    Returns:
        object: Command handler or None if connection failed
    """
    for attempt in range(retries):
        try:
            manager = DMRManager(address=(host, port), authkey=b'dmrserver')
            manager.connect()
            handler = manager.get_command_handler()
            logger.debug(f"Connected to DMR server at {host}:{port}")
            return handler
        except Exception as e:
            if attempt < retries - 1:
                logger.warning(f"Connection attempt {attempt+1} failed: {e}. Retrying in {retry_delay}s...")
                time.sleep(retry_delay)
            else:
                logger.error(f"Failed to connect to DMR server at {host}:{port}: {e}")
                return None

def send_playlist(playlist, interrupt=True, host='127.0.0.1', port=50000):
    """Send a playlist directly to the DMR server
    
    Args:
        playlist (list): List of video filenames
        interrupt (bool): Whether to interrupt current playback
        host (str): Host address where the DMR server is running
        port (int): Port for the direct command interface
    
    Returns:
        tuple: (success, message)
    """
    start_time = time.time()
    handler = connect_to_server(host, port)
    if not handler:
        return False, "Could not connect to server"
    
    # Direct synchronous call to the server
    success, message = handler.send_playlist(playlist, interrupt)
    
    # Calculate and log the time taken
    elapsed = (time.time() - start_time) * 1000  # Convert to milliseconds
    logger.info(f"Playlist sent in {elapsed:.1f}ms: {success} - {message}")
    
    return success, message

def send_video(video_file, interrupt=True, host='127.0.0.1', port=50000):
    """Convenience function to send a single video
    
    Args:
        video_file (str): Video filename
        interrupt (bool): Whether to interrupt current playback
        host (str): Host address where the DMR server is running
        port (int): Port for the direct command interface
    
    Returns:
        tuple: (success, message)
    """
    return send_playlist([video_file], interrupt, host, port)

if __name__ == "__main__":
    # Example usage from command line
    if len(sys.argv) < 2:
        print("Usage: python dmr_client.py video1.mp4 video2.mp4 ...")
        sys.exit(1)
    
    playlist = sys.argv[1:]
    print(f"Sending playlist: {playlist}")
    success, message = send_playlist(playlist)
    print(f"Result: {success} - {message}")