#!/usr/bin/env python3
"""
Test script for playing greeting videos with audio based on time of day.
Before running this script, make sure:
1. You have VLC media player installed on your system
2. You have python-vlc installed: pip install python-vlc
3. Your video files (G1.mp4, G2.mp4, G3.mp4) are in the greeting_videos directory
"""

import os
import datetime
import time
import argparse
import sys
import vlc
import tkinter as tk
from tkinter import ttk

class VideoPlayer:
    """Simple video player using VLC and Tkinter"""
    def __init__(self, video_path):
        self.video_path = video_path
        
        # Create Tkinter window
        self.root = tk.Tk()
        self.root.title("Clinic Greeting")
        
        # Set window size
        self.root.geometry("800x600")
        
        # Create a frame for the video
        self.frame = ttk.Frame(self.root)
        self.frame.pack(fill=tk.BOTH, expand=True)
        
        # Create VLC instance
        self.instance = vlc.Instance()
        
        # Create a media player
        self.player = self.instance.media_player_new()
        
        # Create a media
        self.media = self.instance.media_new(video_path)
        
        # Set media to the player
        self.player.set_media(self.media)
        
        # Create a container for the video
        if sys.platform.startswith('linux'):  # for Linux using the X Server
            self.player.set_xwindow(self.frame.winfo_id())
        elif sys.platform == "win32":  # for Windows
            self.player.set_hwnd(self.frame.winfo_id())
        elif sys.platform == "darwin":  # for MacOS
            self.player.set_nsobject(self.frame.winfo_id())
        
        # Add close button
        self.close_button = ttk.Button(self.root, text="Close", command=self.close)
        self.close_button.pack(pady=10)
        
        # Set up event for when the video ends
        self.is_playing = True
        self.check_video_end()
        
    def play(self):
        """Play the video with audio"""
        self.player.play()
        
    def check_video_end(self):
        """Check if video has ended and close the window if it has"""
        state = self.player.get_state()
        if state == vlc.State.Ended:
            self.close()
        elif self.is_playing:
            self.root.after(500, self.check_video_end)
        
    def close(self):
        """Stop the player and close the window"""
        self.is_playing = False
        self.player.stop()
        self.root.destroy()
        
    def run(self):
        """Run the video player"""
        self.play()
        self.root.mainloop()

def play_video_with_audio(video_path):
    """Play a video file with audio using VLC"""
    if not os.path.exists(video_path):
        print(f"Error: Video file not found at {video_path}")
        return False
    
    try:
        print(f"Playing video with audio: {os.path.basename(video_path)}")
        player = VideoPlayer(video_path)
        player.run()
        return True
    
    except Exception as e:
        print(f"Error playing video: {e}")
        return False

def get_greeting_video(video_dir, override_hour=None):
    """
    Determine which greeting video to play based on time of day
    or override with specific hour for testing
    """
    # Use override_hour if provided, otherwise get current hour
    if override_hour is not None:
        hour = override_hour
    else:
        hour = datetime.datetime.now().hour
    
    # Select video based on time
    if hour < 12:
        print("Good morning! Welcome to our clinic. How can I help you today?")
        video_file = "G1.mp4"
    elif hour < 18:
        print("Good afternoon! Welcome to our clinic. How can I help you today?")
        video_file = "G2.mp4"
    else:
        print("Good evening! Welcome to our clinic. How can I help you today?")
        video_file = "G3.mp4"
    
    return os.path.join(video_dir, video_file)

def main():
    # Set up command line arguments
    parser = argparse.ArgumentParser(description='Test greeting video playback with audio')
    parser.add_argument('--video-dir', default='./greeting_videos', 
                        help='Directory containing video files')
    parser.add_argument('--hour', type=int, default=None,
                        help='Override hour for testing (0-23)')
    parser.add_argument('--specific', type=str, default=None,
                        choices=['G1', 'G2', 'G3'],
                        help='Play a specific video (G1, G2, or G3)')
    
    args = parser.parse_args()
    
    # Create video directory if it doesn't exist
    if not os.path.exists(args.video_dir):
        print(f"Creating video directory: {args.video_dir}")
        os.makedirs(args.video_dir)
    
    # Play specific video if requested
    if args.specific:
        video_path = os.path.join(args.video_dir, f"{args.specific}.mp4")
        success = play_video_with_audio(video_path)
        if not success:
            print(f"Failed to play video: {video_path}")
        return
    
    # Otherwise play video based on time of day
    video_path = get_greeting_video(args.video_dir, args.hour)
    success = play_video_with_audio(video_path)
    if not success:
        print(f"Failed to play video: {video_path}")

if __name__ == "__main__":
    main()