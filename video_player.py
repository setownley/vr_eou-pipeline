# video_player.py
import os
import time
import subprocess
import tempfile

class VideoPlayer:
    def __init__(self, video_dir="videos"):
        self.video_dir = video_dir
        self.vlc_process = None
        
        # Ensure video directory exists
        if not os.path.exists(video_dir):
            os.makedirs(video_dir, exist_ok=True)
            print(f"Created video directory: {video_dir}")
        
    def _find_vlc(self):
        """Find VLC executable path"""
        vlc_paths = [
            "C:\\Program Files\\VideoLAN\\VLC\\vlc.exe",
            "C:\\Program Files (x86)\\VideoLAN\\VLC\\vlc.exe",
            "/usr/bin/vlc",
            "/Applications/VLC.app/Contents/MacOS/VLC"
        ]
        
        for path in vlc_paths:
            if os.path.exists(path):
                return path
                
        return None
    
    def stop(self):
        """Stop current playback and close VLC"""
        if self.vlc_process:
            try:
                self.vlc_process.terminate()
                time.sleep(1)
                if self.vlc_process.poll() is None:
                    # Force kill if not terminated
                    self.vlc_process.kill()
                self.vlc_process = None
            except Exception as e:
                print(f"Error stopping VLC: {str(e)}")
    
    def is_busy(self):
        """Check if VLC is currently running"""
        return self.vlc_process is not None and self.vlc_process.poll() is None
    
    def play_segments(self, segments):
        """Play a sequence of video segments using a temporary playlist"""
        # Stop any existing VLC instance
        self.stop()
        
        # Find valid segments
        valid_segments = []
        for segment in segments:
            file_path = os.path.join(self.video_dir, f"{segment}.mp4")
            if os.path.exists(file_path):
                valid_segments.append(os.path.abspath(file_path))
            else:
                print(f"Warning: File not found: {file_path}")
        
        if not valid_segments:
            print("No valid segments to play")
            return False
        
        # Create a temporary M3U playlist
        try:
            # Use a NamedTemporaryFile that doesn't get deleted when closed
            with tempfile.NamedTemporaryFile(suffix='.m3u', delete=False, mode='w') as playlist:
                playlist_path = playlist.name
                
                # Write the M3U header
                playlist.write("#EXTM3U\n")
                
                # Add each valid segment to the playlist
                for path in valid_segments:
                    # M3U format accepts regular file paths
                    playlist.write(f"{path}\n")
                    print(f"Added to playlist: {path}")
                
            # Find VLC
            vlc_path = self._find_vlc()
            if not vlc_path:
                print("Error: VLC executable not found")
                return False
            
            # Start VLC with the playlist
            cmd = [
                vlc_path,
                "--fullscreen",           # Fullscreen mode
                "--no-video-title-show",  # No title
                "--play-and-exit",        # Exit when playlist completes
                playlist_path             # The playlist file
            ]
            
            print("Starting VLC with playlist - waiting for playback to complete...")
            self.vlc_process = subprocess.Popen(cmd)
            
            # Wait for the process to complete - this makes the method blocking
            # It won't return until playback is finished
            self.vlc_process.wait()
            
            print("Playlist playback complete")
            return True
            
        except Exception as e:
            print(f"Error creating playlist or starting VLC: {str(e)}")
            return False

# Test function when run directly
if __name__ == "__main__":
    player = VideoPlayer()
    print("Testing VideoPlayer with a few segments...")
    
    # Test with some segments
    test_segments = ["C1", "C2", "DR1"]
    player.play_segments(test_segments)
    
    print("Press Enter to stop playback...")
    input()
    player.stop()