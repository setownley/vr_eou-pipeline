#!/usr/bin/env python3
"""
dmr_example_app.py - Example application that sends playlists to the DMR server

This example shows how to integrate with the DMR server from your Python application.
"""

import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os
import threading
from dmr_client import send_playlist, send_video

class DMRControlApp:
    def __init__(self, root):
        self.root = root
        self.root.title("DMR Control Panel")
        self.root.geometry("600x500")
        self.root.resizable(True, True)
        
        self.videos_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "videos")
        self.available_videos = []
        self.selected_videos = []
        
        self.create_widgets()
        self.refresh_video_list()
    
    def create_widgets(self):
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Server settings
        settings_frame = ttk.LabelFrame(main_frame, text="Server Settings", padding="10")
        settings_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(settings_frame, text="Host:").grid(row=0, column=0, sticky=tk.W, padx=5)
        self.host_var = tk.StringVar(value="127.0.0.1")
        ttk.Entry(settings_frame, textvariable=self.host_var, width=15).grid(row=0, column=1, sticky=tk.W, padx=5)
        
        ttk.Label(settings_frame, text="Port:").grid(row=0, column=2, sticky=tk.W, padx=5)
        self.port_var = tk.IntVar(value=50000)
        ttk.Entry(settings_frame, textvariable=self.port_var, width=8).grid(row=0, column=3, sticky=tk.W, padx=5)
        
        # Available videos
        videos_frame = ttk.LabelFrame(main_frame, text="Available Videos", padding="10")
        videos_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        # Available videos list on the left
        left_frame = ttk.Frame(videos_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        ttk.Label(left_frame, text="Available Videos:").pack(anchor=tk.W)
        self.videos_listbox = tk.Listbox(left_frame, selectmode=tk.EXTENDED, height=15)
        self.videos_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        videos_scrollbar = ttk.Scrollbar(left_frame)
        videos_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.videos_listbox.config(yscrollcommand=videos_scrollbar.set)
        videos_scrollbar.config(command=self.videos_listbox.yview)
        
        # Buttons in the middle
        middle_frame = ttk.Frame(videos_frame)
        middle_frame.pack(side=tk.LEFT, padx=10)
        
        ttk.Button(middle_frame, text=">>", command=self.add_to_playlist).pack(pady=5)
        ttk.Button(middle_frame, text="<<", command=self.remove_from_playlist).pack(pady=5)
        ttk.Button(middle_frame, text="Refresh", command=self.refresh_video_list).pack(pady=5)
        
        # Selected playlist on the right
        right_frame = ttk.Frame(videos_frame)
        right_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        ttk.Label(right_frame, text="Selected Playlist:").pack(anchor=tk.W)
        self.playlist_listbox = tk.Listbox(right_frame, selectmode=tk.EXTENDED, height=15)
        self.playlist_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        playlist_scrollbar = ttk.Scrollbar(right_frame)
        playlist_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.playlist_listbox.config(yscrollcommand=playlist_scrollbar.set)
        playlist_scrollbar.config(command=self.playlist_listbox.yview)
        
        # Playlist controls
        playlist_controls = ttk.Frame(main_frame)
        playlist_controls.pack(fill=tk.X, pady=5)
        
        ttk.Button(playlist_controls, text="Move Up", command=self.move_up).pack(side=tk.LEFT, padx=5)
        ttk.Button(playlist_controls, text="Move Down", command=self.move_down).pack(side=tk.LEFT, padx=5)
        ttk.Button(playlist_controls, text="Clear", command=self.clear_playlist).pack(side=tk.LEFT, padx=5)
        
        # Action buttons
        actions_frame = ttk.Frame(main_frame)
        actions_frame.pack(fill=tk.X, pady=10)
        
        self.interrupt_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(actions_frame, text="Interrupt Current Playback", variable=self.interrupt_var).pack(anchor=tk.W, pady=5)
        
        buttons_frame = ttk.Frame(actions_frame)
        buttons_frame.pack(fill=tk.X, pady=5)
        
        ttk.Button(buttons_frame, text="Send Playlist", command=self.send_playlist_action).pack(side=tk.LEFT, padx=5)
        ttk.Button(buttons_frame, text="Send First Video", command=self.send_first_video).pack(side=tk.LEFT, padx=5)
        
        # Status
        self.status_var = tk.StringVar(value="Ready")
        status_bar = ttk.Label(main_frame, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM, pady=5)
    
    def refresh_video_list(self):
        """Refresh the list of available videos from the videos directory"""
        try:
            self.status_var.set("Refreshing video list...")
            self.available_videos = []
            
            # Check if the videos directory exists
            if not os.path.exists(self.videos_dir):
                os.makedirs(self.videos_dir)
                self.status_var.set(f"Created videos directory: {self.videos_dir}")
            
            # List video files
            for file in os.listdir(self.videos_dir):
                if file.lower().endswith(('.mp4', '.webm', '.mov')):
                    self.available_videos.append(file)
            
            # Update listbox
            self.videos_listbox.delete(0, tk.END)
            for video in sorted(self.available_videos):
                self.videos_listbox.insert(tk.END, video)
            
            self.status_var.set(f"Found {len(self.available_videos)} videos")
        except Exception as e:
            self.status_var.set(f"Error refreshing videos: {str(e)}")
    
    def add_to_playlist(self):
        """Add selected videos to the playlist"""
        selections = self.videos_listbox.curselection()
        if not selections:
            return
        
        for i in selections:
            video = self.videos_listbox.get(i)
            if video not in self.selected_videos:
                self.selected_videos.append(video)
        
        self.update_playlist_display()
    
    def remove_from_playlist(self):
        """Remove selected videos from the playlist"""
        selections = self.playlist_listbox.curselection()
        if not selections:
            return
        
        # Remove from highest index to lowest to avoid index shifting
        for i in sorted(selections, reverse=True):
            del self.selected_videos[i]
        
        self.update_playlist_display()
    
    def update_playlist_display(self):
        """Update the playlist display"""
        self.playlist_listbox.delete(0, tk.END)
        for video in self.selected_videos:
            self.playlist_listbox.insert(tk.END, video)
    
    def move_up(self):
        """Move selected playlist items up"""
        selections = self.playlist_listbox.curselection()
        if not selections or 0 in selections:
            return
        
        for i in sorted(selections):
            # Swap with the item above
            self.selected_videos[i], self.selected_videos[i-1] = self.selected_videos[i-1], self.selected_videos[i]
        
        self.update_playlist_display()
        
        # Reselect the moved items
        for i in selections:
            self.playlist_listbox.selection_set(i-1)
    
    def move_down(self):
        """Move selected playlist items down"""
        selections = self.playlist_listbox.curselection()
        if not selections or len(self.selected_videos)-1 in selections:
            return
        
        for i in sorted(selections, reverse=True):
            # Swap with the item below
            self.selected_videos[i], self.selected_videos[i+1] = self.selected_videos[i+1], self.selected_videos[i]
        
        self.update_playlist_display()
        
        # Reselect the moved items
        for i in selections:
            self.playlist_listbox.selection_set(i+1)
    
    def clear_playlist(self):
        """Clear the playlist"""
        self.selected_videos = []
        self.update_playlist_display()
    
    def send_playlist_action(self):
        """Send the current playlist to the DMR server"""
        if not self.selected_videos:
            messagebox.showwarning("Empty Playlist", "Please select videos for the playlist.")
            return
        
        # Get server settings
        host = self.host_var.get()
        port = self.port_var.get()
        interrupt = self.interrupt_var.get()
        
        # Update status
        self.status_var.set(f"Sending playlist ({len(self.selected_videos)} videos)...")
        
        # Run in a separate thread to avoid freezing the UI
        threading.Thread(target=self._send_playlist_thread, 
                        args=(self.selected_videos, interrupt, host, port), 
                        daemon=True).start()
    
    def _send_playlist_thread(self, playlist, interrupt, host, port):
        """Thread function to send playlist"""
        try:
            start_time = time.time()
            success, message = send_playlist(playlist, interrupt, host, port)
            elapsed = (time.time() - start_time) * 1000  # milliseconds
            
            if success:
                self.root.after(0, lambda: self.status_var.set(
                    f"Playlist sent successfully in {elapsed:.1f}ms: {message}"))
            else:
                self.root.after(0, lambda: self.status_var.set(
                    f"Failed to send playlist: {message}"))
        except Exception as e:
            self.root.after(0, lambda: self.status_var.set(
                f"Error: {str(e)}"))
    
    def send_first_video(self):
        """Send only the first video in the playlist"""
        if not self.selected_videos:
            messagebox.showwarning("Empty Playlist", "Please select at least one video.")
            return
        
        # Get server settings
        host = self.host_var.get()
        port = self.port_var.get()
        interrupt = self.interrupt_var.get()
        video = self.selected_videos[0]
        
        # Update status
        self.status_var.set(f"Sending single video: {video}...")
        
        # Run in a separate thread
        threading.Thread(target=self._send_video_thread, 
                        args=(video, interrupt, host, port), 
                        daemon=True).start()
    
    def _send_video_thread(self, video, interrupt, host, port):
        """Thread function to send a single video"""
        try:
            start_time = time.time()
            success, message = send_video(video, interrupt, host, port)
            elapsed = (time.time() - start_time) * 1000  # milliseconds
            
            if success:
                self.root.after(0, lambda: self.status_var.set(
                    f"Video sent successfully in {elapsed:.1f}ms: {message}"))
            else:
                self.root.after(0, lambda: self.status_var.set(
                    f"Failed to send video: {message}"))
        except Exception as e:
            self.root.after(0, lambda: self.status_var.set(
                f"Error: {str(e)}"))

if __name__ == "__main__":
    root = tk.Tk()
    app = DMRControlApp(root)
    root.mainloop()