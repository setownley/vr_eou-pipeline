# whisper_processor_inprocess.py

from whisper_bindings import Whisper
import numpy as np
import os

# Use same config model path
WHISPER_MODEL_PATH = os.path.join("whisper.cpp", "models", "ggml-tiny.en.bin")

# Global Whisper model object (loaded once)
_whisper_model = None

def initialize_whisper_inprocess(model_path=WHISPER_MODEL_PATH):
    global _whisper_model
    if _whisper_model is None:
        print("[whisper-inprocess] Loading Whisper model into main process...")
        _whisper_model = Whisper(model_path, use_gpu=True, device_id=0)  # ✅ Fixed constructor
        print("[whisper-inprocess] Model ready.")


def transcribe_audio_inprocess(audio_data: np.ndarray, sample_rate: int = 16000) -> str:
    if _whisper_model is None:
        raise RuntimeError("Whisper model not initialized. Call initialize_whisper_inprocess() first.")

    # Run transcription directly
    return _whisper_model.transcribe(audio_data)
