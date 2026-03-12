import threading
import queue
import numpy as np
import time
import soundfile as sf
from whisper_bindings import Whisper

# Path to your Whisper model
WHISPER_MODEL_PATH = "whisper.cpp/models/ggml-tiny.en.bin"

class WhisperJob:
    def __init__(self, audio_data: np.ndarray, sample_rate: int, callback=None):
        self.audio_data = audio_data
        self.sample_rate = sample_rate
        self.callback = callback
        self.text = None
        self.done = threading.Event()

class WhisperThread:
    def __init__(self, model_path=WHISPER_MODEL_PATH):
        # Initialize model with GPU support
        self.model = Whisper(model_path, use_gpu=True, device_id=0)
        
        # Worker queues
        self._q = queue.Queue()
        self._results = queue.Queue()

        # Load drpatel.wav and store into self.dr_buffer
        self.sr = 16000
        audio, sr = sf.read("drpatel.wav", dtype="float32")
        if sr != self.sr:
            raise ValueError(f"drpatel.wav must be {self.sr} Hz, but is {sr}")
        if audio.ndim > 1:
            audio = np.mean(audio, axis=1)  # convert to mono if stereo
        self.dr_buffer = audio

        # Start the worker thread
        t = threading.Thread(target=self._worker, daemon=True)
        t.start()
        
    def transcribe_inline(self, audio: np.ndarray, sample_rate: int = 16000) -> str:
        #MAX_SAMPLES = int(1.5 * sample_rate)
        #if audio.shape[0] > MAX_SAMPLES:
        #    audio = audio[:MAX_SAMPLES]

        self.model.reset_timings()
        t0 = time.perf_counter()
        text = self.model.transcribe_text_numpy(audio, sample_rate)
        wall_ms = (time.perf_counter() - t0) * 1000
        tm = self.model.get_timings()

        print(f"[INLINE] sample={tm['sample_ms']:.1f} ms | encode={tm['encode_ms']:.1f} ms | decode={tm['decode_ms']:.1f} ms | total wall={wall_ms:.1f} ms")
        return text

    def enqueue(self, audio: np.ndarray, sample_rate=16000, callback=None) -> WhisperJob:
        job = WhisperJob(audio, sample_rate, callback)
        self._q.put(job)
        return job

    def has_result(self) -> bool:
        return not self._results.empty()

    def get_result(self):
        """Returns the completed WhisperJob so caller can access both .text and .audio_data."""
        try:
            return self._results.get_nowait()
        except queue.Empty:
            return None

    def shutdown(self):
        self._q.put(None)

    def _worker(self):
        # Warm up the CUDA context
        dummy = np.zeros(16000, dtype=np.float32)
        self.model.transcribe_text_numpy(dummy, 16000)

        #MAX_DURATION_S = 1.5
        #MAX_SAMPLES = int(MAX_DURATION_S * 16000)

        while True:
            job = self._q.get()
            if job is None:
                break

            # Use actual audio from job
            pcm = job.audio_data

            # Timing reset and transcription
            self.model.reset_timings()
            t0 = time.perf_counter()
            txt = self.model.transcribe_text_numpy(pcm, self.sr)
            wall_ms = (time.perf_counter() - t0) * 1000

            # Log timings
            tm = self.model.get_timings()
            print(f"[STAT] sample={tm['sample_ms']:.1f}  encode={tm['encode_ms']:.1f}  decode={tm['decode_ms']:.1f}  wall={wall_ms:.1f} ms")

            # Complete job — audio_data retained on job for cumulative re-transcription
            job.text = txt
            job.done.set()
            if job.callback:
                job.callback(txt)
            self._results.put(job)
