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
import multiprocessing as mp
from multiprocessing import Queue, Process
import queue  # for queue.Empty exception
import signal
import re

from dialog_manager import DialogManager
from intent_classifier import IntentClassifier
from fsm_greeting import GreetingFSM
from fsm_checkin import CheckInFSM
from fsm_facilities import FacilitiesFSM
from fsm_information import InformationFSM
from reference_data import DoctorDatabase, AppointmentDatabase
from video_player import VideoPlayer
from whisper_pybind_module import transcribe_audio

from whisper_pybind_module import (
    initialize_whisper as initialize_whisper_inprocess,
    transcribe_audio as transcribe_audio_inprocess
)
from whisper_thread import WhisperThread
from eou_checker import EOUChecker
from smart_turn_checker import SmartTurnChecker

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("voice_receptionist")

# Whisper configuration
WHISPER_BINARY = os.path.join("whisper.cpp", "build", "bin", "Release", "whisper-cli.exe")
WHISPER_MODEL = os.path.join("whisper.cpp", "models", "ggml-tiny.en.bin")
WHISPER_PROMPT = "The patient names today are Patel, Manmohan, Sukhdeep, Najat, and Jeevika."

# Silero VAD configuration
SAMPLE_RATE = 16000
CHANNELS = 1
CHUNK_SAMPLES = 512  # Required by Silero at 16kHz
CHUNK_DURATION_SEC = CHUNK_SAMPLES / SAMPLE_RATE
MAX_RECORD_TIME = 10
EOS_TIMEOUT_SEC = 0.500   # minimum 0.100s
EOS_POSTROLL_MS = 96      # post-roll grabbed from ring buffer at EOV (3 chunks × 32ms)
SILENCE_FRAMES_REQUIRED = int(EOS_TIMEOUT_SEC / CHUNK_DURATION_SEC)
PRE_ROLL_SEC = 0.6

# VAD threshold configuration — asymmetric (hysteresis) to prevent flickering
# Raise both for noisy environments, lower for quiet
# Stop lower than start = less silence needed to commit
# For testing: keep stop low so you don't wait long
VAD_THRESHOLD_START = 0.5   # prob must exceed this to begin recording
VAD_THRESHOLD_STOP  = 0.5   # prob must drop below this to count as silence

# Global variables for latency tracking
latency_measurements = []
eos_timestamp = None
last_speech_timestamp = None
last_response_time = 0
_vad_model = None
_vad_utils = None

# Special marker for text mode switch
TEXT_MODE_MARKER = "#TEXT_MODE#"

# Use in-process Whisper binding instead of subprocess
USE_INPROCESS_WHISPER = True


if USE_INPROCESS_WHISPER:
    from whisper_processor_inprocess import (
        initialize_whisper_inprocess,
        transcribe_audio_inprocess,
    )
else:
    _whisper_process = None
    _whisper_input_queue = None
    _whisper_output_queue = None
    from voice_receptionist_subprocess import (
        initialize_whisper_process,
        shutdown_whisper_process,
        transcribe_audio_via_process,
    )

# Global variables for Whisper process
# _whisper_process = None
# _whisper_input_queue = None
# _whisper_output_queue = None

# Global VAD model
_vad_model = None
_vad_utils = None

#os.environ["CUDA_LAUNCH_BLOCKING"] = "1"

whisper_thread = None


import sounddevice as sd
import numpy as np
import threading
import time
from collections import deque
import torch



import sounddevice as sd
import numpy as np
import threading
import time
from collections import deque
import torch


def sanity_benchmark(model, audio_buffer):
    print("\n[🔬] Sanity benchmark inside voice_receptionist.py")
    for i in range(5):
        model.reset_timings()
        t0 = time.perf_counter()
        model.transcribe_text_numpy(audio_buffer, 16000)
        wall = (time.perf_counter() - t0) * 1000
        tm = model.get_timings()
        print(f"Run {i+1} | wall {wall:.1f} ms | encode {tm['encode_ms']:.1f} | decode {tm['decode_ms']:.1f}")


class LongLivedMicManager:
    def __init__(self, vad_model, vad_utils, samplerate=16000, chunk_size=512,
                 silence_timeout=0.300, pre_roll=0.6,
                 silence_threshold_start=VAD_THRESHOLD_START,
                 silence_threshold_stop=VAD_THRESHOLD_STOP):
        self._tick = 0

        self.vad_model = vad_model.eval().cpu()
        self.get_speech_timestamps, *_ = vad_utils

        self.samplerate = samplerate
        self.chunk_size = chunk_size
        self.input_tensor = torch.zeros(1, self.chunk_size)
        chunk_duration = chunk_size / samplerate

        self.silence_frames_required = int(silence_timeout / chunk_duration)
        self.pre_roll_chunks = int(pre_roll / chunk_duration)
        self.silence_threshold_start = silence_threshold_start
        self.silence_threshold_stop  = silence_threshold_stop

        self.ring_buffer = deque(maxlen=self.pre_roll_chunks)
        self.audio_buffer = []

        self.voice_started = False
        self.silence_frames = 0
        self.vad_enabled = True
        self.speech_detected_callback = None
        self.running = False
        self._new_chunk = threading.Event()  # signals _vad_loop that a new chunk has arrived

        self.stream = sd.InputStream(
            samplerate=samplerate,
            channels=2,
            dtype='float32',
            blocksize=chunk_size,
            callback=self._audio_callback
        )

    def _audio_callback(self, indata, frames, time_info, status):
        chunk = indata[:, 0].astype(np.float32).flatten()
        self.ring_buffer.append(chunk)
        if self.voice_started:
            self.audio_buffer.append(chunk)
        self._new_chunk.set()  # notify _vad_loop a new chunk is ready

    def _vad_loop(self):
        print("[VAD] Background VAD thread started")
        while self.running:
            # Wait for _audio_callback to signal a new chunk has arrived.
            # Times out every 100ms to check self.running on shutdown.
            if not self._new_chunk.wait(timeout=0.1):
                continue
            self._new_chunk.clear()

            if not self.vad_enabled or not self.ring_buffer:
                continue

            chunk = self.ring_buffer[-1]
            self.input_tensor[0] = torch.from_numpy(chunk)

            with torch.no_grad():
                prob = self.vad_model(self.input_tensor, self.samplerate).item()

            if not self.voice_started:
                if prob > self.silence_threshold_start:
                    self.voice_started = True
                    # Only seed audio_buffer with (EOS_TIMEOUT_SEC - EOS_POSTROLL_MS) of silence
                    # — guaranteed to be clear of any previous chunk's speech or post-roll
                    pre_roll_keep_chunks = int((EOS_TIMEOUT_SEC - (EOS_POSTROLL_MS / 1000)) / CHUNK_DURATION_SEC)
                    print(f"[VAD] pre_roll_keep_chunks={pre_roll_keep_chunks} ({pre_roll_keep_chunks * CHUNK_DURATION_SEC * 1000:.0f}ms)")
                    self.audio_buffer = list(self.ring_buffer)[-pre_roll_keep_chunks:]
                    print(f"[VAD] audio_buffer seeded with {len(self.audio_buffer)} chunks ({len(self.audio_buffer) * 32}ms)")
                    self.silence_frames = 0
            else:
                if prob <= self.silence_threshold_stop:
                    self.silence_frames += 1
                    print(f"[VAD] silence_frame={self.silence_frames} of {self.silence_frames_required} prob={prob:.3f}")
                    if self.silence_frames >= self.silence_frames_required:
                        print(f"[VAD] audio_buffer chunks={len(self.audio_buffer)} ({len(self.audio_buffer) * 32}ms)")
                        audio_data = np.concatenate(self.audio_buffer)
                        print(f"[VAD] audio_data samples={len(audio_data)} ({len(audio_data)/16000:.3f}s)")
                        if self.speech_detected_callback:
                            self.speech_detected_callback(audio_data)
                        self.voice_started = False
                        self.audio_buffer = []
                        self.silence_frames = 0
                else:
                    self.silence_frames = 0

    def start(self):
        self.running = True
        self.stream.start()
        self.vad_thread = threading.Thread(target=self._vad_loop, daemon=True)
        self.vad_thread.start()

    def stop(self):
        self.running = False
        time.sleep(0.2)
        self.stream.stop()
        self.stream.close()

    def on_speech_detected(self, callback):
        self.speech_detected_callback = callback


def initialize_vad():
    """Initialize VAD model once at startup"""
    global _vad_model, _vad_utils
    if _vad_model is None:
        _vad_model, _vad_utils = torch.hub.load(
            repo_or_dir='snakers4/silero-vad', 
            model='silero_vad', 
            force_reload=False
        )
        _vad_model = _vad_model.cpu()
        _vad_model.eval()
    return _vad_model, _vad_utils

def whisper_worker_process(input_queue, output_queue):
    """Whisper worker that runs in a separate process"""
    import sys
    import os
    import numpy as np
    import signal
    
    # Handle interrupts gracefully
    def signal_handler(sig, frame):
        return
    
    signal.signal(signal.SIGINT, signal_handler)
    
    try:
        # Add paths for the Whisper process
        sys.path.append("whisper.cpp/build_with_python/bin")
        os.add_dll_directory(os.path.abspath("whisper.cpp/build_with_python/bin"))
        
        from whisper_pybind_module import initialize_whisper, transcribe_audio
        
        # Initialize Whisper in this process
        initialize_whisper("whisper.cpp/models/ggml-tiny.en.bin")
        print("Whisper initialized in separate process")
        
        while True:
            try:
                item = input_queue.get(timeout=0.5)
                
                if item is None:  # Shutdown signal
                    break
                    
                audio_data, sample_rate = item
                
                # Transcribe
                result = transcribe_audio(audio_data, sample_rate)
                output_queue.put(result)
                
            except queue.Empty:
                continue
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"Whisper process error: {e}")
                output_queue.put("")
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"Fatal error in Whisper process: {e}")

def initialize_whisper_process():
    """Initialize the Whisper process and queues"""
    global _whisper_process, _whisper_input_queue, _whisper_output_queue
    
    if _whisper_process is None or not _whisper_process.is_alive():
        _whisper_input_queue = mp.Queue()
        _whisper_output_queue = mp.Queue()
        
        _whisper_process = mp.Process(
            target=whisper_worker_process, 
            args=(_whisper_input_queue, _whisper_output_queue)
        )
        _whisper_process.start()
        
        # Wait for process to initialize
        time.sleep(1.0)
        print("Whisper process started")
    
    return _whisper_input_queue, _whisper_output_queue

def shutdown_whisper_process():
    """Shutdown the Whisper process cleanly"""
    global _whisper_process, _whisper_input_queue, _whisper_output_queue
    
    if _whisper_process and _whisper_process.is_alive():
        try:
            _whisper_input_queue.put(None)  # Send shutdown signal
            _whisper_process.join(timeout=2.0)
            
            if _whisper_process.is_alive():
                _whisper_process.terminate()
                _whisper_process.join(timeout=1.0)
                
        except Exception as e:
            print(f"Error during shutdown: {e}")
            if _whisper_process.is_alive():
                _whisper_process.terminate()
            
        _whisper_process = None
        _whisper_input_queue = None
        _whisper_output_queue = None
        print("Whisper process stopped")

def transcribe_audio_via_process(audio_data, sample_rate=16000):
    """Transcribe audio using the already-initialized Whisper subprocess"""
    global _whisper_input_queue, _whisper_output_queue

    if _whisper_input_queue is None or _whisper_output_queue is None:
        raise RuntimeError("Whisper process not initialized. Call initialize_whisper_process() first.")

    # Send audio for transcription
    return transcribe_audio(audio_data, sample_rate)

    # Wait for result
    result = _whisper_output_queue.get()
    return result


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
    
    # Get the pre-loaded VAD model
    model, utils = initialize_vad()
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
        global eos_timestamp, last_speech_timestamp
        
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
                    eos_timestamp = time.time()
                    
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
    
    # Create stream with explicit management
    stream = sd.InputStream(
        channels=CHANNELS,
        samplerate=SAMPLE_RATE,
        dtype='float32',
        blocksize=CHUNK_SAMPLES,
        callback=audio_callback
    )
    
    try:
        stream.start()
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
    finally:
        stream.stop()
        stream.close()
        # Give sounddevice time to fully release resources
        time.sleep(0.1)

    # Check if we captured any voice
    if not voice_started:
        print("\n[❌] No voice detected")
        eos_timestamp = None
        last_speech_timestamp = None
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
    # Before whisper test
    print("[🧪] Stopping VAD completely...")
    mic_manager.stop()

    # Check if VAD thread actually stopped
    if hasattr(mic_manager, 'vad_thread') and mic_manager.vad_thread.is_alive():
        print("[🧪] Waiting for VAD thread to finish...")
        mic_manager.vad_thread.join(timeout=2.0)  # Wait up to 2 seconds
        
        if mic_manager.vad_thread.is_alive():
            print("[⚠️] WARNING: VAD thread still running after 2s - results may be affected")
        else:
            print("[✓] VAD thread stopped cleanly")
    else:
        print("[✓] VAD thread already stopped")

    # Extra safety wait for any residual audio callbacks
    time.sleep(0.5)

    # Clear any PyTorch state
    import torch
    if torch.cuda.is_available():
        print("[🧪] Clearing PyTorch GPU cache...")
        torch.cuda.empty_cache()
        torch.cuda.synchronize()
        print("[✓] PyTorch GPU state cleared")

    # Now test whisper in complete isolation
    print("[🧪] Testing Whisper processing in isolation...")
    # Transcribe using WhisperThread (non-blocking GPU-safe thread)
    whisper_start = time.time()
    transcription = whisper_thread.transcribe_inline(audio_trimmed, SAMPLE_RATE)
    whisper_time = (time.time() - whisper_start) * 1000
    print(f"[⏱️] Inline Whisper processing took {whisper_time:.2f}ms")
    if isinstance(transcription, dict):
        transcription = transcription.get("text", "")
    whisper_time = (time.time() - whisper_start) * 1000
    print(f"[⏱️] WhisperThread processing took {whisper_time:.2f}ms")


    # Restart VAD with fresh instance
    print("[🧪] Creating fresh VAD instance...")
    try:
        # Create completely new mic manager
        mic_manager = LongLivedMicManager(vad_model, vad_utils)
        mic_manager.on_speech_detected(lambda audio: smart_turn.on_audio(audio, whisper_thread, SAMPLE_RATE))
        mic_manager.start()
        print("[✓] Fresh VAD instance started successfully")
    except Exception as e:
        print(f"[❌] Error restarting VAD: {e}")
        # Fallback: continue without VAD for this test

    
    # Create archives directory if it doesn't exist
    os.makedirs("voice_archives", exist_ok=True)
    
    # Archive the audio with timestamp
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    output_path = f"voice_archives/audio_{timestamp}.wav"
    try:
        save_wav(output_path, audio_trimmed, SAMPLE_RATE)
    except Exception as e:
        logger.error(f"Could not archive audio: {str(e)}")
    
    return transcription

def capture_voice():
    """Capture voice using Silero VAD and return transcribed text"""
    global eos_timestamp, latency_measurements, last_speech_timestamp, last_response_time
    
    while True:
        try:
            current_time = time.time()
            time_since_response = current_time - last_response_time
            
            if time_since_response < 2.0:
                print(f"\n[🔒] Cooldown active ({time_since_response:.1f}s / 2.0s), waiting...")
                time.sleep(max(0, 2.0 - time_since_response))
            
            transcription = _record_and_process_audio()
            
            if transcription == TEXT_MODE_MARKER:
                return TEXT_MODE_MARKER
                
            if transcription:
                lower_text = transcription.lower()
                feedback_phrases = ["i see you're", "what's your name", "dr:", "please take", "welcome", 
                                   "do you have an appointment", "how can i help"]
                
                if any(phrase in lower_text for phrase in feedback_phrases):
                    print(f"\n[🔄] Detected likely system feedback: '{transcription}'")
                    continue
                    
                return transcription
            
            print("\n[ℹ️] No voice detected or transcription failed, continuing to listen...")
            time.sleep(0.5)
            
        except KeyboardInterrupt:
            print("\n[⌨️] Switching to text input mode due to Ctrl+C")
            return TEXT_MODE_MARKER
        except Exception as e:
            logger.error(f"Error in voice capture: {str(e)}")
            time.sleep(1.0)

def extract_video_segments(response):
    """Extract video segments from a response string"""
    import re
    match = re.search(r'\[VIDEO: (.*?)\]', response)
    if match:
        segments_str = match.group(1)
        segments = [s.strip() for s in segments_str.split('→')]
        return segments
    return None

def initialize_dialog_system():
    """Initialize the Digital Receptionist dialog system"""
    classifier = IntentClassifier.load('model.joblib')
    
    doctor_db = DoctorDatabase()
    appointment_db = AppointmentDatabase()
    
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
    
    try:
        whisper_thread = WhisperThread()

        # ✅ Prewarm Whisper to trigger all kernels/memory
        dummy = np.zeros(16000, dtype=np.float32)
        whisper_thread.model.transcribe_text_numpy(dummy, 16000)

        
        # Run an inline benchmark before pipeline starts
        sanity_benchmark(whisper_thread.model, whisper_thread.dr_buffer)

        # Initialise EOU turn detector
        eou = EOUChecker()
        
        # Initialise Pipecat SmartTurn
        smart_turn = SmartTurnChecker()
        smart_turn.warmup()
       
        
        # Instantiate and start persistent mic + VAD
        # ✅ Now it's safe to touch anything Torch-based
        vad_model, vad_utils = initialize_vad()
        print("✓ VAD model loaded successfully")
        mic_manager = LongLivedMicManager(vad_model, vad_utils)
        mic_manager.on_speech_detected(lambda audio: smart_turn.on_audio(audio, whisper_thread, SAMPLE_RATE))
        mic_manager.start()

        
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
        dialog_manager.set_video_mode(True)
        
        # Initialize video player
        video_player = VideoPlayer(video_dir="videos")
        
        # Default to voice input mode
        input_mode = "voice"
        vtext_mode = True
        video_mode = True
        
        print("📹 Video mode is ON by default (showing segments and playing videos)")
        print("   Type 'video off' to disable or 'vtext on' for text-only video segments")
        
        while True:
            if input_mode == "voice":
                print("\n🎤 Voice input mode…")
                user_input = None

                # Poll for Whisper chunks and feed through EOU.
                # Audio chunks are accumulated so the final commit re-transcribes
                # the full sentence — giving Whisper full context for best accuracy.
                # Accumulate audio segments and text chunks until EOU commits.
                accumulated_audio = []
                while user_input is None:
                    if whisper_thread.has_result():
                        job = whisper_thread.get_result()
                        chunk_text = job.text
                        audio_segment = job.audio_data
                        accumulated_audio.append(audio_segment)
                        print(f"[Whisper raw] \"{chunk_text}\"")

                        is_complete, utterance = eou.add_chunk(chunk_text)

                        if is_complete:
                            if len(accumulated_audio) > 1:
                                # No trim needed — chunk 2+ audio_buffer is seeded with only
                                # (EOS_TIMEOUT_SEC - EOS_POSTROLL_MS) of silence, guaranteed clear
                                # of any previous chunk's speech or post-roll content.
                                full_audio = np.concatenate(accumulated_audio)
                                print(f"[EOU] Re-transcribing {len(accumulated_audio)} chunks as full sentence...")
                                user_input = whisper_thread.model.transcribe_text_numpy(full_audio, SAMPLE_RATE)
                                print(f"[Whisper final] \"{user_input}\"")
                            else:
                                full_audio = audio_segment
                                user_input = utterance
                            eos_timestamp = time.time()
                            # Archive committed audio
                            try:
                                os.makedirs("voice_archives", exist_ok=True)
                                timestamp = time.strftime("%Y%m%d_%H%M%S")
                                archive_path = f"voice_archives/audio_{timestamp}.wav"
                                save_wav(archive_path, full_audio, SAMPLE_RATE)
                                print(f"[🎙️] Archived: {archive_path}")
                            except Exception as e:
                                logger.warning(f"Could not archive audio: {e}")
                    else:
                        time.sleep(0.05)
                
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
                        print("🧪 Testing immediate video playback...")
                        test_start = time.time()
                        success = video_player.play_segments(["C1"])
                        print(f"[⏱️] Test video command took {(time.time() - test_start)*1000:.2f}ms")
                        if success:
                            print("[✓] Test video playback started")
                        last_response_time = time.time()
                        continue
                    else:
                        user_input = text_input
                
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
                    print("🧪 Testing immediate video playback...")
                    test_start = time.time()
                    success = video_player.play_segments(["C1"])
                    print(f"[⏱️] Test video command took {(time.time() - test_start)*1000:.2f}ms")
                    if success:
                        print("[✓] Test video playback started")
                    last_response_time = time.time()
                    continue
                    
            # Process the input through dialog manager
            dialog_start = time.time()

            # Strip Whisper bracketed artefacts e.g. [clears throat], [laughter]
            if user_input and user_input != TEXT_MODE_MARKER:
                user_input = re.sub(r'\[.*?\]', '', user_input).strip()
                if not user_input:
                    print(f"[Filter] Ignoring Whisper artefact — no speech content")
                    continue

            if user_input and user_input != TEXT_MODE_MARKER:
                if eos_timestamp is not None:
                    response = dialog_manager.process(user_input)
                    eou.add_assistant(response)
                    response_timestamp = time.time()
                    last_response_time = response_timestamp
                    
                    latency_ms = (response_timestamp - eos_timestamp) * 1000
                    latency_measurements.append(latency_ms)
                    
                    extract_start = time.time()
                    text_response = response
                    segments = None
                    
                    if "[VIDEO:" in response:
                        segments = extract_video_segments(response)
                        text_response = response.split("]", 1)[1].strip()
                        print(f"[⏱️] Segment extraction took {(time.time() - extract_start)*1000:.2f}ms")
                    
                    print(f"🤖 DR: {text_response}")
                    print(f"[⏱️] Response latency: {latency_ms:.2f} ms (EOS to response)")
                    print(f"[⏱️] Dialog processing took {(response_timestamp - dialog_start)*1000:.2f}ms")
                    
                    if segments and vtext_mode:
                        print(f"[📹] Video segments: {' → '.join(segments)}")
                    
                    if segments and video_mode:
                        print("[🎬] Playing video segments...")
                        
                        play_start = time.time()
                        if last_speech_timestamp is not None:
                            speech_to_command_ms = (play_start - last_speech_timestamp) * 1000
                            print(f"[⏱️] Time from last actual speech to playlist command: {speech_to_command_ms:.2f}ms")
                        
                        if eos_timestamp is not None:
                            eos_to_command_ms = (play_start - eos_timestamp) * 1000
                            print(f"[⏱️] Time from EOS to playlist command: {eos_to_command_ms:.2f}ms")
                        
                        success = video_player.play_segments(segments)
                        
                        play_time = (time.time() - play_start) * 1000
                        print(f"[⏱️] Video play_segments call took {play_time:.2f}ms")
                        
                        if last_speech_timestamp is not None:
                            total_speech_to_playlist_ms = speech_to_command_ms + play_time
                            print(f"[⏱️] Total time from last speech to playlist sent: {total_speech_to_playlist_ms:.2f}ms")
                        
                        if eos_timestamp is not None:
                            total_eos_to_playlist_ms = eos_to_command_ms + play_time
                            print(f"[⏱️] Total time from EOS to playlist sent: {total_eos_to_playlist_ms:.2f}ms")
                        
                        if success:
                            print("[✓] Video playback started")
                        else:
                            print("[❌] Error starting video playback")
                        
                        last_response_time = time.time()
                    
                    eos_timestamp = None
                    last_speech_timestamp = None
                else:
                    dialog_start = time.time()
                    response = dialog_manager.process(user_input)
                    eou.add_assistant(response)
                    last_response_time = time.time()
                    dialog_time = (time.time() - dialog_start) * 1000
                    
                    extract_start = time.time()
                    text_response = response
                    segments = None
                    
                    if "[VIDEO:" in response:
                        segments = extract_video_segments(response)
                        text_response = response.split("]", 1)[1].strip()
                        extract_time = (time.time() - extract_start) * 1000
                        print(f"[⏱️] Segment extraction took {extract_time:.2f}ms")
                    
                    print(f"🤖 DR: {text_response}")
                    print(f"[⏱️] Dialog processing took {dialog_time:.2f}ms")
                    
                    if segments and vtext_mode:
                        print(f"[📹] Video segments: {' → '.join(segments)}")
                        
                    if segments and video_mode:
                        print("[🎬] Playing video segments...")
                        play_start = time.time()
                        
                        success = video_player.play_segments(segments)
                        
                        play_time = (time.time() - play_start) * 1000
                        print(f"[⏱️] Video play_segments call took {play_time:.2f}ms")
                        
                        if success:
                            print("[✓] Video playback started")
                        else:
                            print("[❌] Error starting video playback")
                        
                        last_response_time = time.time()

    except KeyboardInterrupt:
        print("\n\nShutting down gracefully...")
    except Exception as e:
        print(f"Error in main: {e}")
    finally:
        # Cleanup on exit
        if not USE_INPROCESS_WHISPER:
            shutdown_whisper_process()
        print("Goodbye!")

if __name__ == "__main__":
    # Required for multiprocessing on Windows
    mp.freeze_support()
    main()