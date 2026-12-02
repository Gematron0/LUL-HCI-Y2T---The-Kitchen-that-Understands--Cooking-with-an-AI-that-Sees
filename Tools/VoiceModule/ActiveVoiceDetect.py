
import logging
import wave
from pathlib import Path

import numpy as np
import streamlit as st
import queue
import av

logger = logging.getLogger("VoiceAssistant")
audio_prompt_queue = queue.Queue()

# Audio recordings will be saved here.
RECORDINGS_DIR = Path(__file__).parent / "Recordings"

def save_recording(audio):
    """
    Save 16 kHz, mono, 16-bit audio as a WAV file.
    """

    if audio.size == 0:
        logger.warning("No audio to save")
        return None

    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

    recording_path = RECORDINGS_DIR / "command_recording.wav"

    try:
        with wave.open(str(recording_path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(16000)
            wav_file.writeframes(
                audio.astype(np.int16, copy=False).tobytes()
            )

        logger.info("Recording saved to: %s", recording_path)

        # Request the browser to play the exit prompt.
        audio_prompt_queue.put("Detect_Exit.mp3")
        logger.info("Queued recording-exit prompt")

        return recording_path

    except Exception:
        logger.exception("Failed to save audio recording")
        return None

def ActiveVoiceDetect_Start():
    """Request the browser to play the recording-start prompt."""
    logger.info("Queued recording-start prompt")