# vlc_simple_test.py
import os
import subprocess
import tempfile

class SimpleVLCPlayer:
    def __init__(self, video_dir="videos"):
        self.video_dir = video_dir
        self.vlc_path = "C:\\Program Files\\VideoLAN\\VLC\\vlc.exe"
        
    def play_segments(self, segments):
        """Play a sequence of video segments using VLC"""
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
            
        # Create a temporary playlist
        with tempfile.NamedTemporaryFile(suffix='.m3u', delete=False, mode='w') as playlist:
            playlist_path = playlist.name
            playlist.write("#EXTM3U\n")
            
            for path in valid_segments:
                playlist.write(f"{path}\n")
                print(f"Added to playlist: {path}")
        
        # Start VLC with the playlist
        print(f"Starting VLC with {len(valid_segments)} segments")
        subprocess.Popen([
            self.vlc_path,
            "--fullscreen",
            "--play-and-exit",
            playlist_path
        ])
        
        return True

# Test harness
if __name__ == "__main__":
    print("\n🎬 Simple VLC Player Test")
    print("\nCommands:")
    print("  play [segments] - Play segments (e.g., 'play C1 DR1 C2')")
    print("  exit - Exit the test\n")
    
    player = SimpleVLCPlayer()
    
    while True:
        cmd = input("> ").strip()
        
        if cmd.lower() == "exit":
            break
        elif cmd.lower().startswith("play "):
            segments = cmd.split()[1:]
            if segments:
                print(f"Playing segments: {' '.join(segments)}")
                player.play_segments(segments)
            else:
                print("No segments specified")
        else:
            print("Unknown command")