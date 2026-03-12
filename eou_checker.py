# eou_checker.py
# Direct ONNX inference — no LiveKit framework dependency.
# Loads model_quantized.onnx and tokenizer directly from the downloaded model folder.
#
# Interface — two calls only from voice_receptionist.py:
#
#   is_complete, utterance = eou.add_chunk(chunk_text)
#   eou.add_assistant(response_text)

import re
import time
import unicodedata
import logging
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

logger = logging.getLogger("eou_checker")

# ── Configuration ─────────────────────────────────────────────────────────────

# Path to downloaded model folder
MODEL_DIR = r"D:\EOU\turn_detector_model"

# EOU probability threshold.
# >= threshold → utterance complete, fire to dialog.
# <  threshold → keep accumulating.
# English true-negative rate is 87% at default threshold per LiveKit benchmarks.
# Tune up (0.6-0.7) if firing too eagerly, down (0.3-0.4) if too slow.
EOU_THRESHOLD = 0.5

# Maximum VAD chunks before forcing a commit regardless of EOU decision.
MAX_CHUNKS = 6

# Maximum conversation turns to keep in context (model trained on 6 turns max)
MAX_TURNS = 6

# Token IDs from tokenizer_config.json
TOKEN_IM_START  = "<|im_start|>"
TOKEN_IM_END    = "<|im_end|>"
TOKEN_USER      = "<|user|>"
TOKEN_ASSISTANT = "<|assistant|>"


# ── Text Preprocessing ────────────────────────────────────────────────────────

def _clean_chunk(text: str) -> str:
    """Strip Whisper artefacts before accumulation.
    Removes ellipsis and cleans whitespace — keeps punctuation intact for accumulation."""
    text = text.strip()
    text = re.sub(r'\.{2,}', '', text)   # remove ellipsis Whisper adds on incomplete audio
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def _preprocess(text: str) -> str:
    """Multilingual model preprocessing as documented in README:
    NFKC normalisation → lowercase → remove punctuation (keep ' and -) → collapse whitespace."""
    text = unicodedata.normalize("NFKC", text)
    text = text.lower()
    text = re.sub(r"[^\w\s'\-]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


# ── EOUChecker ────────────────────────────────────────────────────────────────

class EOUChecker:
    def __init__(self,
                 model_dir: str = MODEL_DIR,
                 threshold: float = EOU_THRESHOLD,
                 max_chunks: int = MAX_CHUNKS):

        self.threshold  = threshold
        self.max_chunks = max_chunks

        self._tokenizer  = None
        self._session    = None
        self._available  = False

        # Conversation history — list of {"role": "user"|"assistant", "content": str}
        # Permanent for the conversation lifetime, capped at MAX_TURNS
        self._history = []

        # Current partial utterance accumulating across VAD chunks
        self._partial      = ""
        self._chunk_count  = 0

        # Token ID for <|im_end|> — we read its logit as the EOU probability
        self._im_end_id = None

        self._load(model_dir)

    def _load(self, model_dir: str):
        """Load tokenizer and ONNX session. Fails gracefully."""
        import os
        try:
            tok_path   = os.path.join(model_dir, "tokenizer.json")
            model_path = os.path.join(model_dir, "model_quantized.onnx")

            # Load tokenizer
            self._tokenizer = Tokenizer.from_file(tok_path)
            self._tokenizer.no_padding()
            self._tokenizer.no_truncation()

            # Get <|im_end|> token ID — this is what the model predicts at EOU
            self._im_end_id = self._tokenizer.token_to_id(TOKEN_IM_END)
            if self._im_end_id is None:
                raise ValueError(f"Could not find {TOKEN_IM_END} in tokenizer vocab")

            logger.info(f"[EOU] <|im_end|> token id = {self._im_end_id}")

            # Load ONNX session — CPU only for POC
            sess_opts = ort.SessionOptions()
            sess_opts.inter_op_num_threads = 1
            sess_opts.intra_op_num_threads = 2
            self._session = ort.InferenceSession(
                model_path,
                sess_options=sess_opts,
                providers=["CPUExecutionProvider"]
            )

            self._available = True
            logger.info("[EOU] Model loaded successfully — direct ONNX mode.")
            print("[EOU] Turn-detector loaded (direct ONNX, no framework).")

        except Exception as e:
            logger.warning(f"[EOU] Load failed: {e}. Falling back to VAD-only mode.")
            print(f"[EOU] WARNING: Could not load model ({e}). VAD-only mode.")

    @property
    def available(self) -> bool:
        return self._available

    # ── Public interface ──────────────────────────────────────────────────────

    def add_chunk(self, chunk_text: str) -> tuple[bool, str]:
        """
        Called after every Whisper transcription (every VAD gap).

        Accumulates chunk_text into the current partial utterance,
        runs EOU inference, and decides whether to commit.

        Returns:
            (True,  full_utterance)  — complete, fire to dialog_manager
            (False, "")              — incomplete, keep accumulating
        """
        self._partial = (self._partial + " " + _clean_chunk(chunk_text)).strip()
        self._chunk_count += 1

        # Force commit if safety valve reached
        if self._chunk_count >= self.max_chunks:
            logger.info(f"[EOU] MAX_CHUNKS ({self.max_chunks}) reached — forcing commit.")
            return self._commit()

        # VAD-only fallback
        if not self._available:
            return self._commit()

        prob = self._infer(self._partial)
        complete = prob >= self.threshold

        logger.info(
            f"[EOU] prob={prob:.3f} threshold={self.threshold} "
            f"complete={complete} chunks={self._chunk_count} "
            f"text=\"{self._partial}\""
        )
        print(f"[EOU] p={prob:.3f} complete={complete} | \"{self._partial}\"")

        if complete:
            return self._commit()
        return False, ""

    def add_assistant(self, response_text: str):
        """
        Called once after dialog_manager.process() returns.
        Adds the assistant response to conversation history.
        """
        if response_text and response_text.strip():
            self._history.append({"role": "assistant", "content": response_text})
            if len(self._history) > MAX_TURNS * 2:
                self._history = self._history[-(MAX_TURNS * 2):]

    # ── Internal ──────────────────────────────────────────────────────────────

    def _commit(self) -> tuple[bool, str]:
        """Commit current partial to history and reset accumulation state."""
        utterance = self._partial
        self._history.append({"role": "user", "content": utterance})
        if len(self._history) > MAX_TURNS * 2:
            self._history = self._history[-(MAX_TURNS * 2):]
        self._partial     = ""
        self._chunk_count = 0
        return True, utterance

    def _build_prompt(self, partial: str) -> str:
        """
        Build input prompt using the Qwen chat template from tokenizer_config.json:
            <|im_start|><|user|>content<|im_end|>
            <|im_start|><|assistant|>content<|im_end|>
            <|im_start|><|user|>current_partial        ← no closing token
        The model predicts whether <|im_end|> comes next.
        """
        prompt = ""
        for turn in self._history:
            role_token = TOKEN_USER if turn["role"] == "user" else TOKEN_ASSISTANT
            content = _preprocess(turn["content"])
            prompt += f"{TOKEN_IM_START}{role_token}{content}{TOKEN_IM_END}"

        # Current partial — deliberately no closing token
        partial_processed = _preprocess(partial)
        prompt += f"{TOKEN_IM_START}{TOKEN_USER}{partial_processed}"
        return prompt

    def _infer(self, partial: str) -> float:
        """Run one ONNX forward pass and return P(<|im_end|>)."""
        try:
            prompt = self._build_prompt(partial)

            # Tokenise
            encoding = self._tokenizer.encode(prompt)
            input_ids = np.array([encoding.ids], dtype=np.int64)

            t0 = time.perf_counter()

            # model_quantized.onnx only accepts input_ids — no attention_mask
            outputs = self._session.run(
                None,
                {
                    "input_ids": input_ids,
                }
            )

            elapsed_ms = (time.perf_counter() - t0) * 1000
            logger.info(f"[EOU] inference={elapsed_ms:.1f}ms tokens={input_ids.shape[1]}")
            print(f"[EOU] inference={elapsed_ms:.1f}ms tokens={input_ids.shape[1]}")

            # outputs[0] shape: [batch, seq_len, vocab_size]
            # Read logits at the last token position
            logits = outputs[0][0, -1, :]

            # Softmax for probabilities
            logits = logits - np.max(logits)  # numerical stability
            probs  = np.exp(logits) / np.sum(np.exp(logits))

            return float(probs[self._im_end_id])

        except Exception as e:
            logger.warning(f"[EOU] Inference error: {e}. Defaulting to complete.")
            return 1.0
