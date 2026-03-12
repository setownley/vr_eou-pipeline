# Digital Receptionist — Voice AI Pipeline

A local, low-latency voice AI pipeline for a medical clinic reception kiosk.
Runs entirely on-device. No cloud dependencies. No network round-trips.

## Overview

The system handles walk-up patients via natural speech:
- Greeting and orienting patients
- Checking in patients for appointments
- Looking up doctors and confirming appointment details
- Providing facilities information
- Triggering video playback on an external display

## Pipeline Architecture

```
Microphone
    │
    ▼
Silero VAD              detects speech / silence boundaries
    │
    ▼
Smart Turn v3           audio-native turn gate (~12ms CPU)
    │                   reads prosody and intonation of raw audio
    │                   INCOMPLETE → keep accumulating audio
    │                   COMPLETE   → send to Whisper
    ▼
Whisper tiny.en         speech to text (~50ms, CUDA GPU)
    │
    ▼
LiveKit EOU             semantic text-level turn confirmation (~80ms CPU)
    │
    ▼
Intent Classifier       scikit-learn, classifies user intent
    │
    ▼
Dialog Manager          FSM-based response generation
    │
    ▼
Video Player            sends playlist commands via WebSocket to display
```

### Why this pipeline

VAD alone fires mid-sentence on natural pauses. Text-only EOU models
read the transcript, but Whisper can mishear an incomplete phrase as a
complete sentence ("I'm here to" → "I'm here too.") and EOU will
correctly but wrongly commit it.

Smart Turn v3 reads the raw audio waveform — specifically prosody and
intonation — before transcription. A mid-sentence rising "to..." sounds
different from a terminal "too." Smart Turn catches this before Whisper
ever runs, eliminating the false commit at its source.

Total committed utterance latency: ~142ms end-to-end on local hardware.

## Hardware

Developed and tested on:
- NVIDIA GeForce RTX 4060 Laptop GPU (Whisper runs on CUDA)
- Windows 11

## Models Required

These are not included in this repo. Download separately.

**1. Whisper tiny.en (whisper.cpp)**
```
# Build whisper.cpp with CUDA support and place model at:
whisper.cpp/models/ggml-tiny.en.bin
```

**2. LiveKit EOU Turn Detector**
```
huggingface-cli download livekit/turn-detector --local-dir D:\EOU\turn_detector_model
```
Required files: `tokenizer.json`, `model_quantized.onnx`

**3. Pipecat Smart Turn v3**
```
huggingface-cli download pipecat-ai/smart-turn-v3 --local-dir D:\EOU\smart_turn_model
```
Required file: `smart-turn-v3.2-cpu.onnx`

## Setup

1. Create and activate a virtual environment:
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

2. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and fill in your local model paths:
   ```
   copy .env.example .env
   ```

4. Train the intent classifier:
   ```
   python train_classifier.py
   ```

5. On first run, set `PRINT_TENSOR_NAMES = True` in `smart_turn_checker.py`
   to verify ONNX tensor names match your model file, then set back to `False`.

## Usage

Start the WebSocket display server:
```
python dmr_test_server.py
```

Start the static file server (for the display client):
```
python -m http.server 8080
```

Run the receptionist:
```
python voice_receptionist_eou.py
```

### Runtime commands (type while running)
| Command | Action |
|---|---|
| `text` | Switch to keyboard input mode |
| `voice` | Switch back to voice input mode |
| `video on` | Enable video playback on display |
| `video off` | Disable video playback |
| `vtext on` | Show video segment IDs without playback |
| `stats` | Show latency statistics |
| `exit` | Quit |

## Project Structure

| File | Purpose |
|---|---|
| `voice_receptionist_eou.py` | Main loop — VAD, Whisper, dialog orchestration |
| `smart_turn_checker.py` | Smart Turn v3 — audio-native pre-Whisper turn gate |
| `eou_checker.py` | LiveKit EOU — text-level semantic turn confirmation |
| `dialog_manager.py` | Intent routing and FSM management |
| `intent_classifier.py` | Scikit-learn intent classification |
| `fsm_greeting.py` | Greeting flow FSM |
| `fsm_checkin.py` | Patient check-in flow FSM |
| `fsm_facilities.py` | Facilities information FSM |
| `fsm_information.py` | General information FSM |
| `reference_data.py` | Doctor and appointment databases |
| `video_player.py` | WebSocket video playlist controller |
| `whisper_thread.py` | Threaded Whisper inference wrapper |
| `train_classifier.py` | Train the intent classifier |
| `dmr_test_server.py` | WebSocket server for display client |

## Sample Conversation

```
👤 Patient: I'm here to see Dr. Patel.
🤖 DR: I see you're here to see Dr. Patel. What's your name, please?

👤 Patient: John Smith.
🤖 DR: Thanks John. I've let Dr. Patel's team know you've arrived.
        Please take a seat in the waiting area.
```
