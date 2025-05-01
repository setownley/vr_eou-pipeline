# voice_receptionist.py
import torch
import sounddevice as sd
import numpy as np
import wave
import time
import tempfile
import shutil
import threading
import os
from collections import deque
import logging

from dialog_manager import DialogManager
from intent_classifier import IntentClassifier
from fsm_greeting import GreetingFSM
from fsm_checkin import CheckInFSM
from fsm_facilities import FacilitiesFSM
from fsm_information import InformationFSM
from reference_data import DoctorDatabase, AppointmentDatabase
from video_player import VideoPlayer

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("voice_receptionist")

# Whisper configuration from whisper_module.py
WHISPER_BINARY = os.path.join("whisper.cpp", "build", "bin", "Release", "whisper-cli.exe")
WHISPER_MODEL = os.path.join("whisper.cpp", "models", "ggml-tiny.en.bin")
WHISPER_PROMPT = "The patient names today are Patel, Manmohan, Sukhdeep, Najat, and Jeevika."

# Silero VAD configuration
SAMPLE_RATE = 16000
CHANNELS = 1
CHUNK_SAMPLES = 512  # Required by Silero at 16kHz
CHUNK_DURATION_SEC = CHUNK_SAMPLES / SAMPLE_RATE
MAX_RECORD_TIME = 10
EOS_TIMEOUT_SEC = 0.300  # Changed from 0.6 to 0.05 to reduce latency
SILENCE_FRAMES_REQUIRED = int(EOS_TIMEOUT_SEC / CHUNK_DURATION_SEC)
PRE_ROLL_SEC = 0.6  # Amount of pre-voice audio to include before trimming

# Add global variables to track latency measurements
latency_measurements = []
eos_timestamp = None
last_speech_timestamp = None  # New global variable to track last speech
last_response_time = 0  # Track when system last responded

# Special marker for text mode switch
TEXT_MODE_MARKER = "#TEXT_MODE#"

def transcribe_wav(filepath):
    """Transcribe audio using Whisper CLI"""
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"[ERROR] Audio file not found: {filepath}")
    if not os.path.exists(WHISPER_MODEL):
        raise FileNotFoundError(f"[ERROR] Whisper model not found: {WHISPER_MODEL}")
    if not os.path.exists(WHISPER_BINARY):
        raise FileNotFoundError(f"[ERROR] Whisper binary not found: {WHISPER_BINARY}")

    logger.info(f"Transcribing: {filepath}")
    start_time = time.time()

    cmd = [
        WHISPER_BINARY,
        "-m", WHISPER_MODEL,
        "-f", filepath,
        "-otxt",
        "-nt",
        "--prompt", WHISPER_PROMPT
    ]

    try:
        import subprocess
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            logger.error(f"Whisper CLI failed: {result.stderr}")
            return ""

        txt_path = filepath + ".txt"
        if not os.path.exists(txt_path):
            logger.error("Transcription output not found.")
            return ""

        with open(txt_path, "r", encoding="utf-8") as f:
            transcription = f.read().strip()
            
        end_time = time.time()
        logger.info(f"Transcription took {(end_time - start_time)*1000:.0f}ms: {transcription}")
        return transcription
    except Exception as e:
        logger.error(f"Error during transcription: {str(e)}")
        return ""

def save_wav(filename, audio_data, samplerate):
    """Save audio data to WAV file"""
    audio_int16 = np.int16(audio_data * 32767)
    with wave.open(filename, 'w') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(samplerate)
        wf.writeframes(audio_int16.tobytes())
    logger.info(f"Saved audio to: {filename}")

def _record_and_process_audio():
    """Record audio and process it - internal helper function"""
    global eos_timestamp, last_speech_timestamp
    
    # Initialize variables for this recording session
    last_speech_timestamp = None
    
    # Load Silero model
    model, utils = torch.hub.load(
        repo_or_dir='snakers4/silero-vad', 
        model='silero_vad', 
        force_reload=False
    )
    (get_speech_timestamps, save_audio, read_audio, _, _) = utils
    
    # State variables
    recorded_audio = []
    silence_queue = deque(maxlen=SILENCE_FRAMES_REQUIRED)
    voice_started = False
    voice_start_time = None
    voice_end_time = None
    eos_time = None
    stop_event = threading.Event()
    start_time = time.time()
    
    def audio_callback(indata, frames, time_info, status):
        nonlocal voice_started, voice_start_time, voice_end_time, eos_time, silence_queue
        global eos_timestamp, last_speech_timestamp  # Access the global variables
        
        if status:
            logger.warning(f"Stream status: {status}")

        chunk = indata[:, 0].astype(np.float32).flatten()
        recorded_audio.append(chunk)

        if len(chunk) != CHUNK_SAMPLES:
            logger.warning(f"Bad chunk size: {len(chunk)}")
            return

        # Process with Silero VAD
        with torch.no_grad():
            input_tensor = torch.tensor(chunk).unsqueeze(0)
            speech_prob = model(input_tensor, SAMPLE_RATE).item()
        is_speech = speech_prob > 0.5

        # Audio level for visualization
        rms = np.sqrt(np.mean(chunk ** 2))
        db = 20 * np.log10(rms + 1e-10)
        current_time = time.time() - start_time
        
        # Visual indicator of voice activity
        indicator = "#" * int(min(20, speech_prob * 20))
        print(f"\r[{'●' if is_speech else ' '}] {indicator:<20} {speech_prob:.2f}", end="")

        if is_speech:
            # Update last speech timestamp whenever speech is detected
            last_speech_timestamp = time.time()
            
            if not voice_started:
                voice_started = True
                voice_start_time = current_time
                print(f"\n[🎤] Voice detected!")
            silence_queue.clear()
        else:
            if voice_started:
                silence_queue.append(current_time)
                if len(silence_queue) == SILENCE_FRAMES_REQUIRED:
                    voice_end_time = silence_queue[0]
                    eos_time = current_time
                    
                    # Record the timestamp when EOS is detected
                    eos_timestamp = time.time()
                    
                    # Calculate and display the gap between last speech and EOS
                    if last_speech_timestamp:
                        silence_duration_ms = (eos_timestamp - last_speech_timestamp) * 1000
                        print(f"\n[🛑] Voice ended (EOS detected at {eos_timestamp})")
                        print(f"[🔊] Last speech detected at: {last_speech_timestamp}")
                        print(f"[📏] Silence duration before EOS: {silence_duration_ms:.2f}ms")
                    else:
                        print(f"\n[🛑] Voice ended (EOS detected at {eos_timestamp})")
                    
                    stop_event.set()
                    raise sd.CallbackStop()

    print("\n[🎤] Listening... (press Ctrl+C to switch to text mode)")
    
    try:
        with sd.InputStream(
            channels=CHANNELS,
            samplerate=SAMPLE_RATE,
            dtype='float32',
            blocksize=CHUNK_SAMPLES,
            callback=audio_callback
        ):
            while not stop_event.wait(timeout=0.1):
                if time.time() - start_time > MAX_RECORD_TIME:
                    print("\n[⏱️] Max recording time reached")
                    break
    except sd.CallbackStop:
        pass
    except KeyboardInterrupt:
        print("\n[✋] Recording interrupted with Ctrl+C")
        return TEXT_MODE_MARKER
    except Exception as e:
        logger.error(f"Recording error: {str(e)}")
        return ""

    # Check if we captured any voice
    if not voice_started:
        print("\n[❌] No voice detected")
        eos_timestamp = None  # Reset the timestamp if no voice was detected
        last_speech_timestamp = None  # Reset last speech timestamp
        return ""
        
    print("\n[💾] Processing audio...")
    
    # Combine audio segments
    audio = np.concatenate(recorded_audio)

    # Trim leading silence with pre-roll padding
    if voice_start_time is not None:
        start_sample = max(0, int((voice_start_time - PRE_ROLL_SEC) * SAMPLE_RATE))
        audio_trimmed = audio[start_sample:]
    else:
        audio_trimmed = audio

    # Save to temp file for Whisper
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        temp_path = tmp.name
        save_wav(temp_path, audio_trimmed, SAMPLE_RATE)

    # Transcribe with Whisper
    whisper_start = time.time()
    transcription = transcribe_wav(temp_path)
    whisper_time = (time.time() - whisper_start) * 1000
    print(f"[⏱️] Whisper processing took {whisper_time:.2f}ms")
    
    # Create archives directory if it doesn't exist
    os.makedirs("voice_archives", exist_ok=True)
    
    # Archive the audio with timestamp
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    output_path = f"voice_archives/audio_{timestamp}.wav"
    try:
        shutil.copy(temp_path, output_path)
    except Exception as e:
        logger.error(f"Could not archive audio: {str(e)}")
    
    # Clean up temp file
    try:
        os.unlink(temp_path)
        if os.path.exists(temp_path + ".txt"):
            os.unlink(temp_path + ".txt")
    except:
        pass

    return transcription

def capture_voice():
    """Capture voice using Silero VAD and return transcribed text"""
    global eos_timestamp, latency_measurements, last_speech_timestamp, last_response_time
    
    # Keep trying to capture voice until successful or explicit switch to text mode
    while True:
        try:
            # Check if we're in cooldown period after system response
            current_time = time.time()
            time_since_response = current_time - last_response_time
            
            if time_since_response < 2.0:  # Reduced from 3.0 to 2.0 seconds for better responsiveness
                print(f"\n[🔒] Cooldown active ({time_since_response:.1f}s / 2.0s), waiting...")
                # Sleep until cooldown is complete instead of returning empty string
                time.sleep(max(0, 2.0 - time_since_response))
            
            # Record and process audio
            transcription = _record_and_process_audio()
            
            # Check if this is a signal to switch to text mode
            if transcription == TEXT_MODE_MARKER:
                return TEXT_MODE_MARKER
                
            # Check for system feedback in transcription
            if transcription:
                # Check for likely system feedback
                lower_text = transcription.lower()
                feedback_phrases = ["i see you're", "what's your name", "dr:", "please take", "welcome", 
                                   "do you have an appointment", "how can i help"]
                
                if any(phrase in lower_text for phrase in feedback_phrases):
                    print(f"\n[🔄] Detected likely system feedback: '{transcription}'")
                    # Don't return - keep trying
                    continue
                    
                # Got a valid transcription - return it
                return transcription
            
            # If we got no transcription, just keep trying
            print("\n[ℹ️] No voice detected or transcription failed, continuing to listen...")
            time.sleep(0.5)  # Short pause to prevent CPU overuse
            
        except KeyboardInterrupt:
            # Explicit switch to text mode
            print("\n[⌨️] Switching to text input mode due to Ctrl+C")
            return TEXT_MODE_MARKER
        except Exception as e:
            logger.error(f"Error in voice capture: {str(e)}")
            # On other errors, add small delay but try again
            time.sleep(1.0)

def extract_video_segments(response):
    """Extract video segments from a response string"""
    # Look for a pattern like [VIDEO: C2 → DR2 → C3]
    import re
    match = re.search(r'\[VIDEO: (.*?)\]', response)
    if match:
        segments_str = match.group(1)
        # Split by the arrow and strip whitespace
        segments = [s.strip() for s in segments_str.split('→')]
        return segments
    return None

def initialize_dialog_system():
    """Initialize the Digital Receptionist dialog system"""
    # Load the intent classifier
    classifier = IntentClassifier.load('model.joblib')
    
    # Setup reference data
    doctor_db = DoctorDatabase()
    appointment_db = AppointmentDatabase()
    
    # Create and configure the dialog manager
    dialog_manager = DialogManager(classifier, doctor_db, appointment_db)
    dialog_manager.register_fsm('Greeting', GreetingFSM)
    dialog_manager.register_fsm('CheckIn', CheckInFSM)
    dialog_manager.register_fsm('Facilities', FacilitiesFSM)
    dialog_manager.register_fsm('Information', InformationFSM)
    
    return dialog_manager

def calculate_latency_stats():
    """Calculate and display latency statistics"""
    if not latency_measurements:
        return "No latency measurements recorded yet."
    
    avg_latency = sum(latency_measurements) / len(latency_measurements)
    max_latency = max(latency_measurements)
    min_latency = min(latency_measurements)
    
    return (f"Latency Statistics (EOS to Response):\n"
            f"  Average: {avg_latency:.2f} ms\n"
            f"  Min: {min_latency:.2f} ms\n"
            f"  Max: {max_latency:.2f} ms\n"
            f"  Total measurements: {len(latency_measurements)}")

def main():
    """Main function for the voice-enabled Digital Receptionist"""
    global eos_timestamp, latency_measurements, last_speech_timestamp, last_response_time
    
    print("\n🏥 Voice-Enabled Digital Receptionist")
    print("Type 'text' to switch to text input mode")
    print("Type 'voice' to switch to voice input mode (default)")
    print("Type 'vtext on' to show video segment IDs without playback")
    print("Type 'video on' to enable video playback")
    print("Type 'video off' to disable video mode completely")
    print("Type 'test video' to immediately play a test video")
    print("Type 'stats' to see latency statistics")
    print("Type 'exit' to quit\n")
    print("🔊 Continuous voice mode enabled - press Ctrl+C to switch to text input")
    
    # Initialize dialog system
    dialog_manager = initialize_dialog_system()
    # Enable video mode by default
    dialog_manager.set_video_mode(True)
    
    # Initialize video player
    video_player = VideoPlayer(video_dir="videos")
    
    # Default to voice input mode
    input_mode = "voice"
    # Default to both video modes on
    vtext_mode = True  # Show segment IDs
    video_mode = True  # Actually play videos
    
    print("📹 Video mode is ON by default (showing segments and playing videos)")
    print("   Type 'video off' to disable or 'vtext on' for text-only video segments")
    
    while True:
        if input_mode == "voice":
            print("\n🎤 Voice input mode (press Ctrl+C to switch to text mode)")
            user_input = capture_voice()
            
            # Check if this is a signal to switch to text mode temporarily
            if user_input == TEXT_MODE_MARKER:
                text_input = input("\n⌨️ Type your input (or mode command): ")
                if text_input.lower() == 'exit':
                    break
                elif text_input.lower() == 'text':
                    input_mode = "text"
                    continue
                elif text_input.lower() == 'voice':
                    input_mode = "voice"
                    continue
                elif text_input.lower() == 'stats':
                    print(calculate_latency_stats())
                    continue
                elif text_input.lower() == 'vtext on':
                    dialog_manager.set_video_mode(True)
                    vtext_mode = True
                    video_mode = False
                    print("🤖 DR: Video text mode activated. Responses will show video segments without playback.")
                    continue
                elif text_input.lower() == 'video on':
                    dialog_manager.set_video_mode(True)
                    vtext_mode = True
                    video_mode = True
                    print("🤖 DR: Video mode activated with playback.")
                    continue
                elif text_input.lower() == 'video off':
                    dialog_manager.set_video_mode(False)
                    vtext_mode = False
                    video_mode = False
                    print("🤖 DR: Video mode deactivated.")
                    continue
                elif text_input.lower() == 'test video':
                    # Immediately play a test video for timing comparison
                    print("🧪 Testing immediate video playback...")
                    test_start = time.time()
                    success = video_player.play_segments(["C1"])
                    print(f"[⏱️] Test video command took {(time.time() - test_start)*1000:.2f}ms")
                    if success:
                        print("[✓] Test video playback started")
                    # Update cooldown timer
                    last_response_time = time.time()
                    continue
                else:
                    user_input = text_input
            
            # Process voice input if we got it
            if user_input and user_input != TEXT_MODE_MARKER:
                print(f"\n👤 You said: {user_input}")
            
        else:  # text mode
            user_input = input("\n⌨️ You: ")
            if user_input.lower() == 'exit':
                break
            elif user_input.lower() == 'voice':
                input_mode = "voice"
                continue
            elif user_input.lower() == 'text':
                input_mode = "text"
                continue
            elif user_input.lower() == 'stats':
                print(calculate_latency_stats())
                continue
            elif user_input.lower() == 'vtext on':
                dialog_manager.set_video_mode(True)
                vtext_mode = True
                video_mode = False
                print("🤖 DR: Video text mode activated. Responses will show video segments without playback.")
                continue
            elif user_input.lower() == 'video on':
                dialog_manager.set_video_mode(True)
                vtext_mode = True
                video_mode = True
                print("🤖 DR: Video mode activated with playback.")
                continue
            elif user_input.lower() == 'video off':
                dialog_manager.set_video_mode(False)
                vtext_mode = False
                video_mode = False
                print("🤖 DR: Video mode deactivated.")
                continue
            elif user_input.lower() == 'test video':
                # Test video playback
                print("🧪 Testing immediate video playback...")
                test_start = time.time()
                success = video_player.play_segments(["C1"])
                print(f"[⏱️] Test video command took {(time.time() - test_start)*1000:.2f}ms")
                if success:
                    print("[✓] Test video playback started")
                # Update cooldown timer
                last_response_time = time.time()
                continue
                
        # Process the input through dialog manager - Add timing
        dialog_start = time.time()
        
        # Only process if we have input to process
        if user_input and user_input != TEXT_MODE_MARKER:
            # Measure the time from EOS to response
            if eos_timestamp is not None:
                # Process the input
                response = dialog_manager.process(user_input)
                
                # Record the response timestamp and update cooldown timer
                response_timestamp = time.time()
                last_response_time = response_timestamp
                
                # Calculate and record latency
                latency_ms = (response_timestamp - eos_timestamp) * 1000
                latency_measurements.append(latency_ms)
                
                # Extract text and video segments
                extract_start = time.time()
                text_response = response
                segments = None
                
                if "[VIDEO:" in response:
                    segments = extract_video_segments(response)
                    text_response = response.split("]", 1)[1].strip()
                    print(f"[⏱️] Segment extraction took {(time.time() - extract_start)*1000:.2f}ms")
                
                # Display text response
                print(f"🤖 DR: {text_response}")
                print(f"[⏱️] Response latency: {latency_ms:.2f} ms (EOS to response)")
                print(f"[⏱️] Dialog processing took {(response_timestamp - dialog_start)*1000:.2f}ms")
                
                # Show video segments in vtext mode
                if segments and vtext_mode:
                    print(f"[📹] Video segments: {' → '.join(segments)}")
                
                # Play videos if video mode is on
                if segments and video_mode:
                    print("[🎬] Playing video segments...")
                    
                    # Calculate time from last actual speech to playlist command
                    play_start = time.time()
                    if last_speech_timestamp is not None:
                        speech_to_command_ms = (play_start - last_speech_timestamp) * 1000
                        print(f"[⏱️] Time from last actual speech to playlist command: {speech_to_command_ms:.2f}ms")
                    
                    # Calculate time from EOS to playlist command
                    if eos_timestamp is not None:
                        eos_to_command_ms = (play_start - eos_timestamp) * 1000
                        print(f"[⏱️] Time from EOS to playlist command: {eos_to_command_ms:.2f}ms")
                    
                    # Play the videos with the playlist-based VideoPlayer
                    success = video_player.play_segments(segments)
                    
                    play_time = (time.time() - play_start) * 1000
                    print(f"[⏱️] Video play_segments call took {play_time:.2f}ms")
                    
                    # Calculate total time from last speech to playlist sent
                    if last_speech_timestamp is not None:
                        total_speech_to_playlist_ms = speech_to_command_ms + play_time
                        print(f"[⏱️] Total time from last speech to playlist sent: {total_speech_to_playlist_ms:.2f}ms")
                    
                    # Calculate total time from EOS to playlist sent
                    if eos_timestamp is not None:
                        total_eos_to_playlist_ms = eos_to_command_ms + play_time
                        print(f"[⏱️] Total time from EOS to playlist sent: {total_eos_to_playlist_ms:.2f}ms")
                    
                    if success:
                        print("[✓] Video playback started")
                    else:
                        print("[❌] Error starting video playback")
                    
                    # Update the cooldown timer after video playback
                    last_response_time = time.time()
                
                # Reset the timestamp
                eos_timestamp = None
                last_speech_timestamp = None
            else:
                # No EOS timestamp (likely text input) - still add timing
                dialog_start = time.time()
                response = dialog_manager.process(user_input)
                
                # Update cooldown timer
                last_response_time = time.time()
                
                dialog_time = (time.time() - dialog_start) * 1000
                
                # Extract text and video segments
                extract_start = time.time()
                text_response = response
                segments = None
                
                if "[VIDEO:" in response:
                    segments = extract_video_segments(response)
                    text_response = response.split("]", 1)[1].strip()
                    extract_time = (time.time() - extract_start) * 1000
                    print(f"[⏱️] Segment extraction took {extract_time:.2f}ms")
                
                # Display text response
                print(f"🤖 DR: {text_response}")
                print(f"[⏱️] Dialog processing took {dialog_time:.2f}ms")
                
                # Show video segments in vtext mode
                if segments and vtext_mode:
                    print(f"[📹] Video segments: {' → '.join(segments)}")
                    
                # Play videos if video mode is on
                if segments and video_mode:
                    print("[🎬] Playing video segments...")
                    play_start = time.time()
                    
                    # Play the videos with the playlist-based VideoPlayer
                    success = video_player.play_segments(segments)
                    
                    play_time = (time.time() - play_start) * 1000
                    print(f"[⏱️] Video play_segments call took {play_time:.2f}ms")
                    
                    if success:
                        print("[✓] Video playback started")
                    else:
                        print("[❌] Error starting video playback")
                    
                    # Update the cooldown timer after video playback
                    last_response_time = time.time()

if __name__ == "__main__":
    main()