# smart_turn_checker.py
# Audio-native turn detection using Pipecat Smart Turn v3 ONNX model.
# Runs BEFORE Whisper — gates audio on prosody/intonation, not text.
#
# ── Change in voice_receptionist_eou.py ──────────────────────────────────────
#
#   Add import:
#     from smart_turn_checker import SmartTurnChecker
#
#   After eou = EOUChecker(), add:
#     smart_turn = SmartTurnChecker()
#     smart_turn.warmup()   # eliminates 1100ms cold start on first audio
#
#   Replace:
#     mic_manager.on_speech_detected(lambda audio: whisper_thread.enqueue(audio, SAMPLE_RATE))
#   With:
#     mic_manager.on_speech_detected(
#         lambda audio: smart_turn.on_audio(audio, whisper_thread, SAMPLE_RATE)
#     )
#
# ── Model ─────────────────────────────────────────────────────────────────────
#   Download: huggingface-cli download pipecat-ai/smart-turn-v3 --local-dir D:\EOU\smart_turn_model
# ─────────────────────────────────────────────────────────────────────────────

import numpy as np
import onnxruntime as ort
import librosa          # module-level import — keeps JIT warm after first call
import logging
import time

logger = logging.getLogger("smart_turn_checker")

# ── Configuration ─────────────────────────────────────────────────────────────

MODEL_PATH = r"D:\EOU\smart_turn_model\smart-turn-v3.2-cpu.onnx"

# P(complete) threshold. >= fires to Whisper, < accumulates more audio.
COMPLETE_THRESHOLD = 0.5

SAMPLE_RATE = 16000

# Whisper mel spectrogram parameters — must match Smart Turn v3 training exactly
N_FFT      = 400
HOP_LENGTH = 160
N_MELS     = 80
MAX_FRAMES = 800   # 8 seconds at 16kHz / hop 160


# ── SmartTurnChecker ──────────────────────────────────────────────────────────

class SmartTurnChecker:
    """
    Audio-native turn gate. Sits between VAD and Whisper.

    Each time VAD fires speech_detected, call on_audio().
    Audio accumulates across VAD gaps. Once Smart Turn predicts the turn
    is complete, the full concatenated audio is flushed to Whisper in one shot.

    Whisper therefore always sees the complete utterance — best transcription
    accuracy, no re-transcription needed.
    """

    def __init__(self,
                 model_path: str   = MODEL_PATH,
                 threshold:  float = COMPLETE_THRESHOLD):

        self.threshold  = threshold
        self._session   = None
        self._available = False
        self._input_name  = None
        self._output_name = None

        # Accumulated raw audio chunks across VAD gaps for the current turn
        self._audio_chunks: list[np.ndarray] = []

        self._load(model_path)

    # ── Loading ───────────────────────────────────────────────────────────────

    def _load(self, model_path: str):
        try:
            sess_opts = ort.SessionOptions()
            sess_opts.inter_op_num_threads = 1
            sess_opts.intra_op_num_threads = 2

            self._session = ort.InferenceSession(
                model_path,
                sess_options=sess_opts,
                providers=["CPUExecutionProvider"]
            )

            self._input_name  = self._session.get_inputs()[0].name
            self._output_name = self._session.get_outputs()[0].name

            self._available = True
            logger.info(f"[SmartTurn] Loaded. input='{self._input_name}' output='{self._output_name}'")
            print(f"[SmartTurn] Smart Turn v3 loaded — audio-native turn gating active.")
            print(f"[SmartTurn] input='{self._input_name}' output='{self._output_name}'")

        except Exception as e:
            logger.warning(f"[SmartTurn] Load failed: {e}. Pass-through mode — all VAD audio goes to Whisper.")
            print(f"[SmartTurn] WARNING: Could not load model ({e}).")
            print(f"[SmartTurn] Pass-through mode active.")

    # ── Public interface ──────────────────────────────────────────────────────

    @property
    def available(self) -> bool:
        return self._available

    def warmup(self):
        """
        Call once at startup to trigger librosa JIT compilation.
        Eliminates the ~1100ms cold-start penalty on the first real audio chunk.
        """
        if not self._available:
            return
        print("[SmartTurn] Warming up librosa + ONNX session...")
        dummy = np.zeros(SAMPLE_RATE * 2, dtype=np.float32)  # 2s silence
        t0 = time.perf_counter()
        self._infer_from_audio(dummy)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        print(f"[SmartTurn] Warmup complete ({elapsed_ms:.0f}ms — subsequent calls will be ~21ms).")

    def reset(self):
        """
        Reset accumulated audio for a new conversation.
        Call at the same point dialog_manager resets (new patient).
        """
        self._audio_chunks = []
        logger.info("[SmartTurn] Audio buffer reset.")

    def on_audio(self, audio: np.ndarray, whisper_thread, sample_rate: int = SAMPLE_RATE):
        """
        Called from on_speech_detected callback instead of whisper_thread.enqueue.

        Accumulates audio across VAD gaps. Runs Smart Turn inference on full
        accumulated audio. Flushes to Whisper only when turn is complete.

        Args:
            audio:          Raw float32 PCM from this VAD gap (16kHz mono)
            whisper_thread: WhisperThread — has .enqueue(audio, sample_rate)
            sample_rate:    Must be 16000
        """
        self._audio_chunks.append(audio.astype(np.float32))

        # Pass-through fallback if model failed to load
        if not self._available:
            self._flush(whisper_thread, sample_rate)
            return

        full_audio = np.concatenate(self._audio_chunks)
        prob = self._infer_from_audio(full_audio)

        complete   = prob >= self.threshold
        total_sec  = len(full_audio) / sample_rate

        print(
            f"[SmartTurn] p={prob:.3f} threshold={self.threshold} "
            f"complete={complete} gaps={len(self._audio_chunks)} "
            f"audio={total_sec:.2f}s"
        )
        logger.info(
            f"[SmartTurn] p={prob:.3f} complete={complete} "
            f"gaps={len(self._audio_chunks)} audio={total_sec:.2f}s"
        )

        if complete:
            self._flush(whisper_thread, sample_rate)

    # ── Internal ──────────────────────────────────────────────────────────────

    def _flush(self, whisper_thread, sample_rate: int):
        """Concatenate all accumulated chunks and enqueue to Whisper."""
        full_audio = np.concatenate(self._audio_chunks)
        self._audio_chunks = []
        logger.info(f"[SmartTurn] Flushing {len(full_audio)/sample_rate:.2f}s audio to Whisper.")
        whisper_thread.enqueue(full_audio, sample_rate)

    def _extract_features(self, audio: np.ndarray) -> np.ndarray:
        """
        Convert raw 16kHz mono audio to Whisper mel spectrogram [1, 80, 800].
        Right-aligned: zero padding at start, speech at end.
        ~3-4ms warm, ~1100ms cold (warmup() eliminates the cold penalty).
        """
        max_samples = SAMPLE_RATE * 8  # 128000
        if len(audio) > max_samples:
            audio = audio[-max_samples:]

        # Right-align
        padded = np.zeros(max_samples, dtype=np.float32)
        padded[-len(audio):] = audio

        mel = librosa.feature.melspectrogram(
            y=padded,
            sr=SAMPLE_RATE,
            n_fft=N_FFT,
            hop_length=HOP_LENGTH,
            n_mels=N_MELS,
            fmin=0.0,
            fmax=8000.0,
        )

        # Whisper log-mel normalisation
        mel = np.maximum(mel, 1e-10)
        mel = np.log10(mel)
        mel = np.maximum(mel, mel.max() - 8.0)
        mel = (mel + 4.0) / 4.0

        # Truncate/pad to MAX_FRAMES
        if mel.shape[1] > MAX_FRAMES:
            mel = mel[:, -MAX_FRAMES:]
        elif mel.shape[1] < MAX_FRAMES:
            pad = np.zeros((N_MELS, MAX_FRAMES - mel.shape[1]), dtype=np.float32)
            mel = np.concatenate([pad, mel], axis=1)

        return mel[np.newaxis, :, :].astype(np.float32)  # [1, 80, 800]

    def _infer_from_audio(self, audio: np.ndarray) -> float:
        """
        Extract features and run one ONNX forward pass.
        Returns P(turn complete) as float in [0, 1].
        Model outputs probability directly — no sigmoid needed.
        """
        try:
            t0       = time.perf_counter()
            features = self._extract_features(audio)
            t1       = time.perf_counter()

            result   = self._session.run(
                [self._output_name],
                {self._input_name: features}
            )
            t2 = time.perf_counter()

            extract_ms = (t1 - t0) * 1000
            infer_ms   = (t2 - t1) * 1000
            logger.info(f"[SmartTurn] extract={extract_ms:.1f}ms infer={infer_ms:.1f}ms")
            print(f"[SmartTurn] extract={extract_ms:.1f}ms infer={infer_ms:.1f}ms")

            # Model outputs P(complete) directly — raw[0] is the probability
            return float(result[0].flatten()[0])

        except Exception as e:
            logger.warning(f"[SmartTurn] Inference error: {e}. Defaulting to complete.")
            return 1.0  # safe fallback — let audio through to Whisper
