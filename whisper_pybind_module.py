# whisper_pybind_module.py
import os
import sys
import numpy as np
import logging
import time

# Configure logging
logger = logging.getLogger("whisper_pybind")

# Add your build directory to path
BUILD_BIN = os.path.abspath("whisper.cpp/build_with_python/bin")

# Add to Python's module search path
sys.path.insert(0, BUILD_BIN)

# Add DLL search directories (Windows)
os.add_dll_directory(BUILD_BIN)

# Add CUDA paths
cuda_base = r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA"
if os.path.exists(cuda_base):
    cuda_versions = [d for d in os.listdir(cuda_base) if d.startswith('v')]
    for version in sorted(cuda_versions, reverse=True):
        cuda_bin = os.path.join(cuda_base, version, "bin")
        if os.path.exists(cuda_bin):
            try:
                os.add_dll_directory(cuda_bin)
                logger.info(f"Added CUDA path: {cuda_bin}")
            except Exception as e:
                logger.warning(f"Failed to add CUDA path {cuda_bin}: {e}")
            break

# Try to import the binding
try:
    import whisper_bindings
    logger.info("Successfully imported whisper_bindings")
except ImportError as e:
    logger.error(f"Failed to import whisper_bindings: {e}")
    logger.error(f"Python path: {sys.path}")
    logger.error(f"Files in {BUILD_BIN}: {os.listdir(BUILD_BIN)}")
    raise

# Global model instance
_model = None

def initialize_whisper(model_path="whisper.cpp/models/ggml-tiny.en.bin"):
    """Initialize the Whisper model"""
    global _model
    if _model is None:
        logger.info(f"Loading Whisper model from {model_path}")
        _model = whisper_bindings.Whisper(model_path, use_gpu=True)
        
        # Warm up the model with dummy transcription
        logger.info("Warming up Whisper model...")
        dummy_audio = np.zeros(16000, dtype=np.float32)  # 1 second of silence
        
        # Check if the model has the numpy method
        if hasattr(_model, 'transcribe_text_numpy'):
            _model.transcribe_text_numpy(dummy_audio, 16000)
        else:
            logger.warning("NumPy methods not available, using list conversion")
            _model.transcribe_text(dummy_audio.tolist(), 16000)
        
        logger.info("Whisper model loaded and warmed up successfully")
    return _model

def transcribe_audio(audio_data, sample_rate=16000):
    """Transcribe audio data directly using NumPy method"""
    global _model
    
    function_start = time.perf_counter()
    
    if _model is None:
        raise RuntimeError("Whisper model not initialized. Call initialize_whisper() first.")
    
    start_time = time.perf_counter()
    
    # Time numpy conversion
    convert_start = time.perf_counter()
    # Ensure numpy array and float32
    if not isinstance(audio_data, np.ndarray):
        audio_data = np.array(audio_data, dtype=np.float32)
    elif audio_data.dtype != np.float32:
        audio_data = audio_data.astype(np.float32)
    convert_time = (time.perf_counter() - convert_start) * 1000
    
    pre_whisper = time.perf_counter()
    logger.info(f"[TIMING] Pre-whisper overhead: {(pre_whisper - function_start)*1000:.1f}ms")
    
    # Time actual whisper call
    whisper_start = time.perf_counter()
    if hasattr(_model, 'transcribe_text_numpy'):
        result = _model.transcribe_text_numpy(audio_data, sample_rate)
    else:
        # Fallback to list conversion (slower)
        logger.warning("Using fallback list conversion - NumPy method not available")
        result = _model.transcribe_text(audio_data.tolist(), sample_rate)
    whisper_time = (time.perf_counter() - whisper_start) * 1000
    
    post_whisper = time.perf_counter()
    logger.info(f"[TIMING] Post-whisper overhead: {(post_whisper - whisper_start - whisper_time/1000)*1000:.1f}ms")
    
    total_time = (time.perf_counter() - start_time) * 1000
    logger.info(f"Transcription timings - Convert: {convert_time:.1f}ms, Whisper: {whisper_time:.1f}ms, Total: {total_time:.1f}ms")
    
    return result
    
def transcribe_with_details(audio_data, sample_rate=16000, language="auto", get_timings=False):
    """Transcribe audio and get detailed results including segments and timing"""
    global _model
    if _model is None:
        raise RuntimeError("Whisper model not initialized. Call initialize_whisper() first.")
    
    start_time = time.perf_counter()
    
    # Ensure numpy array and float32
    if not isinstance(audio_data, np.ndarray):
        audio_data = np.array(audio_data, dtype=np.float32)
    elif audio_data.dtype != np.float32:
        audio_data = audio_data.astype(np.float32)
    
    # Use NumPy method if available
    if hasattr(_model, 'transcribe_numpy'):
        result = _model.transcribe_numpy(
            audio_data, 
            sample_rate=sample_rate,
            language=language,
            get_timings=get_timings
        )
    else:
        # Fallback to list conversion
        logger.warning("Using fallback list conversion - NumPy method not available")
        result = _model.transcribe(
            audio_data.tolist(), 
            sample_rate=sample_rate,
            language=language,
            get_timings=get_timings
        )
    
    total_time = (time.perf_counter() - start_time) * 1000
    logger.info(f"Detailed transcription took {total_time:.1f}ms")
    
    return result

def benchmark_transcription(audio_data, sample_rate=16000, n_runs=5):
    """Benchmark transcription performance"""
    global _model
    if _model is None:
        raise RuntimeError("Whisper model not initialized. Call initialize_whisper() first.")
    
    # Ensure numpy array and float32
    if not isinstance(audio_data, np.ndarray):
        audio_data = np.array(audio_data, dtype=np.float32)
    elif audio_data.dtype != np.float32:
        audio_data = audio_data.astype(np.float32)
    
    times = []
    results = []
    
    # Check if NumPy method is available
    use_numpy = hasattr(_model, 'transcribe_text_numpy')
    method_name = "NumPy" if use_numpy else "List"
    
    logger.info(f"Running benchmark with {method_name} method...")
    
    for i in range(n_runs):
        start_time = time.perf_counter()
        
        if use_numpy:
            result = _model.transcribe_text_numpy(audio_data, sample_rate)
        else:
            result = _model.transcribe_text(audio_data.tolist(), sample_rate)
        
        elapsed = (time.perf_counter() - start_time) * 1000
        times.append(elapsed)
        results.append(result)
        
        logger.info(f"Run {i+1}: {elapsed:.1f}ms")
    
    # Calculate statistics
    avg_time = np.mean(times)
    min_time = np.min(times)
    max_time = np.max(times)
    std_time = np.std(times)
    
    benchmark_result = {
        "method": method_name,
        "runs": n_runs,
        "times_ms": times,
        "avg_ms": avg_time,
        "min_ms": min_time,
        "max_ms": max_time,
        "std_ms": std_time,
        "results": results
    }
    
    logger.info(f"Benchmark complete: {avg_time:.1f}ms average ({method_name} method)")
    
    return benchmark_result

# Optional: Streaming support
def initialize_streaming():
    """Initialize streaming transcriber"""
    global _model
    if _model is None:
        raise RuntimeError("Whisper model not initialized. Call initialize_whisper() first.")
    _model.init_stream()
    logger.info("Streaming mode initialized")

def process_stream_chunk(audio_chunk):
    """Process a streaming audio chunk"""
    global _model
    if _model is None:
        raise RuntimeError("Whisper model not initialized")
    
    # Convert to float32 if needed
    if not isinstance(audio_chunk, np.ndarray):
        audio_chunk = np.array(audio_chunk, dtype=np.float32)
    elif audio_chunk.dtype != np.float32:
        audio_chunk = audio_chunk.astype(np.float32)
    
    # Process chunk (streaming still uses list for now)
    return _model.process_stream_chunk(audio_chunk.tolist())

# Model information
def get_model_info():
    """Get information about the loaded model"""
    global _model
    if _model is None:
        raise RuntimeError("Whisper model not initialized")
    return _model.get_model_info()

def get_available_languages():
    """Get list of available languages"""
    return whisper_bindings.available_languages()

def get_system_info():
    """Get system information"""
    return whisper_bindings.system_info()