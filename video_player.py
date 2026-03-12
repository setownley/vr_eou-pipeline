# video_player.py
import os
import time
import threading
import subprocess
import logging
import signal
import tempfile
import sys
from dmr_client import send_playlist, send_video
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("DMRVideoPlayer")

class VideoPlayer:
    def __init__(self, video_dir="videos"):
        """Initialize the DMR-based video player
        
        Args:
            video_dir (str): Directory containing video files
        """
        self.video_dir = video_dir
        self.server_process = None
        self.monitor_thread = None
        self.server_host = "0.0.0.0"  # Listen on all interfaces
        self.server_port = 8765
        self.manager_port = 50000
        self.frontend_url = f"http://localhost:{self.server_port}"
        self.is_playing = False
        self.play_lock = threading.Lock()
        self.server_ready = threading.Event()
        self.current_playback_id = None
        
        # Ensure video directory exists and has the required idle video
        self._setup_video_directory()
        
        # Start the DMR server
        self._start_server()
        
        # Wait for server to initialize (with timeout)
        if not self.server_ready.wait(timeout=5.0):
            logger.warning("Server initialization timeout - continuing anyway")
    
    def _setup_video_directory(self):
        """Set up the video directory with required files"""
        # Ensure main videos directory exists
        if not os.path.exists(self.video_dir):
            os.makedirs(self.video_dir, exist_ok=True)
            logger.info(f"Created video directory: {self.video_dir}")
        
        # Ensure we have an idle.webm file (required by DMR)
        idle_path = os.path.join(self.video_dir, "idle.webm")
        if not os.path.exists(idle_path):
            # Create a simple placeholder video if it doesn't exist
            logger.warning(f"No idle.webm found in {self.video_dir}, creating a placeholder")
            self._create_placeholder_idle(idle_path)
    
    def _create_placeholder_idle(self, path):
        """Create a placeholder idle.webm file with minimal black screen"""
        try:
            # Try to find ffmpeg
            ffmpeg_path = "ffmpeg"  # Default
            
            # Check if we have ffmpeg available
            try:
                subprocess.run([ffmpeg_path, "-version"], 
                              stdout=subprocess.PIPE, 
                              stderr=subprocess.PIPE,
                              check=True)
            except (subprocess.SubprocessError, FileNotFoundError):
                logger.error("ffmpeg not found, cannot create placeholder idle video")
                # Create empty file as fallback
                with open(path, 'wb') as f:
                    f.write(b'')
                return
                
            # Create a 5-second black video
            cmd = [
                ffmpeg_path,
                "-f", "lavfi",
                "-i", "color=black:s=1280x720:r=15",
                "-t", "5",
                "-c:v", "libvpx-vp9",
                "-pix_fmt", "yuv420p",
                path
            ]
            
            subprocess.run(cmd, 
                          stdout=subprocess.PIPE, 
                          stderr=subprocess.PIPE,
                          check=True)
            logger.info(f"Created placeholder idle.webm at {path}")
            
        except Exception as e:
            logger.error(f"Failed to create placeholder idle video: {e}")
            # Create empty file as fallback
            with open(path, 'wb') as f:
                f.write(b'')
    
    def _start_server(self):
        """Start the DMR WebSocket server in a separate process with detailed logging"""
        logger.info("Starting DMR WebSocket server...")
        
        try:
            # Find the server script relative to the current script
            base_dir = Path(__file__).parent
            server_script = base_dir / "dmr_test_server.py"
            
            logger.info(f"Looking for server script at: {server_script}")
            
            if not server_script.exists():
                # Try current working directory
                server_script = Path("dmr_test_server.py")
                logger.info(f"Not found, trying current directory: {server_script}")
            
            if not server_script.exists():
                logger.error(f"Server script not found at {server_script}")
                logger.info(f"Current working directory: {os.getcwd()}")
                # List files in current directory for debugging
                logger.info(f"Files in current directory: {[f for f in os.listdir('.')]}")
                raise FileNotFoundError("dmr_test_server.py not found")
                
            logger.info(f"Server script found at: {server_script}")
                
            # Base command to start the server
            cmd = [
                sys.executable,  # Use the current Python interpreter
                str(server_script),
                "--host", self.server_host,
                "--port", str(self.server_port),
                "--manager-port", str(self.manager_port)
            ]
            
            logger.info(f"Starting server with command: {' '.join(cmd)}")
            
            # Start the server process with both stdout and stderr captured
            self.server_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,  # Capture stderr too
                text=True,
                bufsize=1
            )
            
            # Read the first few lines of output to check for immediate errors
            stderr_output = []
            for _ in range(5):  # Try to read first 5 lines
                if self.server_process.poll() is not None:
                    # Process has already terminated
                    break
                    
                # Try to read a line from stderr without blocking
                err_line = self.server_process.stderr.readline().strip()
                if err_line:
                    stderr_output.append(err_line)
                    logger.error(f"Server stderr: {err_line}")
            
            # Check if process is still running
            if self.server_process.poll() is not None:
                # Process has already terminated with an error
                return_code = self.server_process.poll()
                out, err = self.server_process.communicate()
                logger.error(f"Server exited immediately with code {return_code}")
                logger.error(f"Server stdout: {out}")
                logger.error(f"Server stderr: {err}")
                raise RuntimeError(f"Server failed to start. Error code: {return_code}")
            
            # Start a thread to monitor the server output
            self.monitor_thread = threading.Thread(
                target=self._monitor_server_output,
                daemon=True
            )
            self.monitor_thread.start()
            
            logger.info("DMR WebSocket server started")
        
        except Exception as e:
            logger.error(f"Failed to start DMR server: {e}")
            if hasattr(e, "__traceback__"):
                import traceback
                logger.error(f"Traceback: {traceback.format_exc()}")
            # Try to clean up
            self.stop()
    
    def _monitor_server_output(self):
        """Monitor the server process output and log it"""
        if not self.server_process:
            return
            
        try:
            for line in self.server_process.stdout:
                line = line.strip()
                logger.debug(f"DMR Server: {line}")
                
                # Detect server startup from logs
                if "WebSocket server started" in line:
                    self.server_ready.set()
                    logger.info("DMR server is ready")
            
            # If we get here, the process has exited
            return_code = self.server_process.wait()
            if return_code != 0:
                logger.warning(f"DMR server exited with code {return_code}")
            else:
                logger.info("DMR server exited normally")
                
        except Exception as e:
            logger.error(f"Error in server monitor thread: {e}")
    
    def stop(self):
        """Stop the DMR server and clean up resources"""
        logger.info("Stopping DMR video player...")
        
        # First, try to stop any playback
        self.is_playing = False
        self.current_playback_id = None
        
        # Stop the server process if it's running
        if self.server_process and self.server_process.poll() is None:
            try:
                # Try sending SIGTERM first (graceful shutdown)
                self.server_process.terminate()
                
                # Wait for the process to terminate
                for _ in range(10):  # Try for 1 second
                    if self.server_process.poll() is not None:
                        break
                    time.sleep(0.1)
                
                # Force kill if still running
                if self.server_process.poll() is None:
                    logger.warning("DMR server didn't terminate gracefully, forcing...")
                    self.server_process.kill()
                    self.server_process.wait(timeout=1.0)
                
                logger.info("DMR server stopped")
            
            except Exception as e:
                logger.error(f"Error stopping DMR server: {e}")
        
        # Reset server state
        self.server_process = None
        self.server_ready.clear()
    
    def is_busy(self):
        """Check if the player is currently busy (playing videos)"""
        with self.play_lock:
            return self.is_playing
    
    def play_segments(self, segments):
        start_time = time.time()
        logger.info(f"Starting play_segments for {len(segments)} segments")
        
        # Time segment processing
        process_start = time.time()
        valid_segments = [f"{segment}.mp4" for segment in segments]
        process_time = (time.time() - process_start) * 1000
        logger.info(f"Segment processing took {process_time:.2f}ms")
        
        # Time the playlist sending
        send_start = time.time()
        try:
            success, message = send_playlist(
                playlist=valid_segments,
                interrupt=True,
                host='127.0.0.1',
                port=self.manager_port
            )
            send_time = (time.time() - send_start) * 1000
            logger.info(f"send_playlist took {send_time:.2f}ms: {success} - {message}")
            
            total_time = (time.time() - start_time) * 1000
            logger.info(f"Total play_segments time: {total_time:.2f}ms")
            
            return success
        except Exception as e:
            logger.error(f"Error in play_segments: {e}")
            return False