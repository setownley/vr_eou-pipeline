# vlc_playlist_test.py
import os
import time
import subprocess
import tempfile

class PersistentVLCPlayer:
    def __init__(self, video_dir="videos"):
        self.video_dir = video_dir
        self.vlc_process = None
        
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
                print("Stopping VLC playback...")
                self.vlc_process.terminate()
                time.sleep(1)
                if self.vlc_process.poll() is None:
                    # Force kill if not terminated
                    self.vlc_process.kill()
                self.vlc_process = None
            except Exception as e:
                print(f"Error stopping VLC: {str(e)}")
    
    def close(self):
        """Same as stop - close VLC"""
        self.stop()
    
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
                
            print(f"Created playlist at: {playlist_path}")
            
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
            
            print("Starting VLC with playlist...")
            self.vlc_process = subprocess.Popen(cmd)
            
            print("Playback started. Press Enter when you want to stop or play something else.")
            return True
            
        except Exception as e:
            print(f"Error creating playlist or starting VLC: {str(e)}")
            return False

# Test harness
if __name__ == "__main__":
    player = PersistentVLCPlayer(video_dir="videos")
    
    print("\n🎬 VLC Playlist Player Test")
    print("Commands:")
    print("  play [segments] - Play a sequence of segments (e.g., 'play C1 DR1 C2')")
    print("  stop - Stop playback")
    print("  exit - Exit the test\n")
    
    while True:
        cmd = input("> ")
        
        if cmd.lower() == "exit":
            player.close()
            break
        elif cmd.lower() == "stop":
            player.stop()
        elif cmd.lower().startswith("play "):
            segments = cmd.split()[1:]
            if segments:
                print(f"Playing segments: {' '.join(segments)}")
                player.play_segments(segments)
            else:
                print("No segments specified")
        else:
            print("Unknown command")