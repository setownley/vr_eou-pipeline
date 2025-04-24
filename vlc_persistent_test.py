# vlc_persistent_test.py

import os
import sys
import time
import socket
import subprocess
import logging

# ──────────────────────────────────────────────────────────────
# Logging setup
# ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("vlc_persistent.log"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("vlc_persistent")


class PersistentVLCPlayer:
    def __init__(self, video_dir="videos", rc_port=9090, rc_password="Spike"):
        self.video_dir    = video_dir
        self.rc_port      = rc_port
        self.rc_password  = rc_password  # set in VLC GUI
        self.vlc_path     = self._find_vlc()
        self.vlc_process  = None
        self.socket       = None
        self.is_connected = False

        os.makedirs(self.video_dir, exist_ok=True)

    def _find_vlc(self):
        """Locate either cvlc.exe or vlc.exe on Windows (or vlc on *nix)."""
        candidates = [
            r"C:\Program Files\VideoLAN\VLC\cvlc.exe",
            r"C:\Program Files\VideoLAN\VLC\vlc.exe",
            r"C:\Program Files (x86)\VideoLAN\VLC\cvlc.exe",
            r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
            "/usr/bin/cvlc",
            "/usr/bin/vlc",
            "/Applications/VLC.app/Contents/MacOS/VLC",
        ]
        for p in candidates:
            if os.path.isfile(p):
                print(f"Found VLC binary at: {p}")
                return p

        print("VLC not found. Enter full path to cvlc.exe or vlc.exe:")
        user = input("> ").strip()
        if os.path.isfile(user) and "vlc" in os.path.basename(user).lower():
            return user

        print("ERROR: VLC executable not found.")
        sys.exit(1)

    def start(self):
        """
        Start VLC (cvlc if available) with RC interface on 127.0.0.1:<port>.
        """
        vlc_dir = os.path.dirname(self.vlc_path)
        plugin_dir = os.path.join(vlc_dir, "plugins")

        # Detect if this is cvlc (console) or vlc
        exe_name = os.path.basename(self.vlc_path).lower()
        if exe_name.startswith("cvlc"):
            executable = self.vlc_path
            args = [executable, "-I", "rc", "--rc-host", f"127.0.0.1:{self.rc_port}"]
        else:
            # fallback to vlc.exe with explicit plugin-path
            executable = self.vlc_path
            args = [
                executable,
                "--intf", "rc",
                "--rc-host", f"127.0.0.1:{self.rc_port}",
                "--plugin-path", plugin_dir
            ]

        print("\nStarting VLC:")
        print("  ", " ".join(args))

        env = os.environ.copy()
        env["VLC_PLUGIN_PATH"] = plugin_dir  # ensure plugins can be found

        # shell=False so we pass args directly
        self.vlc_process = subprocess.Popen(args, cwd=vlc_dir, env=env)

        # wait up to ~10s for VLC to bind the RC port
        for _ in range(10):
            try:
                sock = socket.create_connection(("127.0.0.1", self.rc_port), timeout=1)
                sock.close()
                break
            except OSError:
                time.sleep(1)
        else:
            print(f"ERROR: VLC RC interface never appeared on port {self.rc_port}")
            return False

        return self._connect()

    def _connect(self):
        """Handshake the Password: prompt (if any) and grab the final '>'."""
        if self.is_connected:
            return True

        for attempt, timeout in enumerate([1, 2, 3, 5], start=1):
            try:
                print(f"Connect attempt {attempt} (timeout={timeout}s)…")
                if self.socket:
                    self.socket.close()

                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(timeout)
                s.connect(("127.0.0.1", self.rc_port))

                banner = s.recv(4096).decode("utf-8", errors="ignore").strip()
                print("‹", banner)

                # If VLC asks for a password, send it
                if banner.lower().startswith("password"):
                    print("Sending RC password…")
                    s.sendall((self.rc_password + "\n").encode("utf-8"))
                    banner = s.recv(4096).decode("utf-8", errors="ignore").strip()
                    print("›", banner)

                # Now expect the '>' prompt
                if banner.endswith(">"):
                    print("✅ RC prompt received.")
                    self.socket = s
                    self.is_connected = True
                    return True
                else:
                    raise RuntimeError("No '>' prompt")

            except Exception as e:
                print("  ✗", e)
                time.sleep(1)

        print("ERROR: Failed to connect to VLC RC after multiple attempts.")
        return False

    def send_command(self, cmd, timeout=2.0):
        if not self._connect():
            print("Not connected; cannot send command.")
            return None

        try:
            print(">>", cmd)
            self.socket.sendall((cmd + "\n").encode("utf-8"))

            self.socket.settimeout(timeout)
            resp = ""
            start = time.time()
            while ">" not in resp and (time.time() - start) < timeout:
                chunk = self.socket.recv(4096).decode("utf-8", errors="ignore")
                if not chunk:
                    break
                resp += chunk

            print("<<", resp.strip())
            return resp.strip()

        except Exception as e:
            print("Error sending command:", e)
            self.is_connected = False
            return None

    def get_status(self):
        r = (self.send_command("status") or "").lower()
        if "playing" in r: return "playing"
        if "paused" in r:  return "paused"
        if "stopped" in r: return "stopped"
        return "unknown"

    def play_segments(self, segs):
        if not self._connect() and not self.start():
            return False

        files = []
        for seg in segs:
            p = os.path.join(self.video_dir, f"{seg}.mp4")
            if os.path.isfile(p):
                files.append(os.path.abspath(p))
            else:
                print(f"Missing segment: {p}")

        if not files:
            print("ERROR: No valid segments to play.")
            return False

        self.send_command("clear"); time.sleep(0.2)
        for f in files:
            p2 = f.replace("\\", "/")
            self.send_command(f"add {p2}")
            time.sleep(0.1)

        self.send_command("play")
        time.sleep(1)
        return self.get_status() == "playing"

    def stop_playback(self):
        return self.send_command("stop")

    def stop(self):
        if self.is_connected:
            self.send_command("quit")
            self.socket.close()
            self.is_connected = False

        if self.vlc_process:
            time.sleep(1)
            if self.vlc_process.poll() is None:
                self.vlc_process.terminate()
                time.sleep(1)
                if self.vlc_process.poll() is None:
                    self.vlc_process.kill()
        print("VLC stopped.")


if __name__ == "__main__":
    print("\n🎬 VLC Persistent Player Test (RC Interface)\n")
    print("Commands: start | play SEG1 SEG2 … | stop | status | quit\n")

    player = PersistentVLCPlayer(rc_port=9090, rc_password="Spike")
    while True:
        parts = input("> ").strip().split()
        if not parts:
            continue
        cmd, *args = parts
        cmd = cmd.lower()

        if cmd == "quit":
            player.stop()
            break
        elif cmd == "start":
            print("start→", player.start())
        elif cmd == "play":
            print("play→", player.play_segments(args))
        elif cmd == "stop":
            player.stop_playback()
        elif cmd == "status":
            print("status→", player.get_status())
        else:
            print("Unknown command.")
