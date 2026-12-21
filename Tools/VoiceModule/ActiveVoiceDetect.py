# this file containes AI
import logging
import wave
import threading
import time
from pathlib import Path
import numpy as np
import webrtcvad
import threading
import Tools.VoiceModule.VoiceDetectionRunner as VoiceDetectionRunner

RECORDINGS_DIR = Path(__file__).parent / "Recordings"

recording_lock = threading.Lock()

is_recording = False
recording_chunks = []
pending_audio = np.empty(0, dtype=np.int16)

recording_started_at = 0.0
silence_frames = 0

# VAD configuration
vad = webrtcvad.Vad(2)

SAMPLE_RATE = 16000
FRAME_SIZE = 320                 # 20 ms
SILENCE_LIMIT = 50               # 1 second
MAX_RECORDING_TIME = 10.0        # 10 seconds

RECORDINGCALLOUT = False


def save_recording(audio):
    global RECORDINGCALLOUT
    RECORDINGCALLOUT = True
    """Save 16 kHz mono audio as a WAV file."""

    if audio is None or audio.size == 0:
        logging.warning("No audio to save")
        return None

    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

    path = RECORDINGS_DIR / "command_recording.wav"

    try:
        with wave.open(str(path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(SAMPLE_RATE)
            wav_file.writeframes(
                audio.astype(np.int16, copy=False).tobytes()
            )

        RECORDINGCALLOUT = False
        logging.info("Recording saved: %s", path)
        return path

    except Exception:
        logging.exception("Failed to save recording")
        RECORDINGCALLOUT = False
        return None


def getRecordingCallout() -> bool:
    global RECORDINGCALLOUT
    return RECORDINGCALLOUT


def _save_manual_recording(chunks):
    """Save manual audio and start processing after a successful save."""

    if not chunks:
        logging.warning("No manual audio recorded")
        return None

    audio = np.concatenate(chunks)

    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    path = RECORDINGS_DIR / "command_recording.wav"

    try:
        with wave.open(str(path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(SAMPLE_RATE)
            wav_file.writeframes(
                audio.astype(np.int16, copy=False).tobytes()
            )

        logging.info("Manual recording saved: %s", path)

        # Start audio processing in a background thread.
        threading.Thread(
            target=_process_manual_recording,
            args=(path,),
            daemon=True
        ).start()

        return path

    except Exception:
        logging.exception("Failed to save manual recording")
        return None


def _process_manual_recording(path):
    """Process the saved manual recording."""
    try:
        logging.info("Starting processing of manual recording: %s", path)
        VoiceDetectionRunner.ProcessAudio()
    except Exception:
        logging.exception("Manual voice processing failed")


def ActiveVoiceDetect_Start():
    """Start manual recording."""

    global is_recording
    global recording_chunks
    global pending_audio
    global recording_started_at
    global silence_frames

    with recording_lock:
        if is_recording:
            logging.warning("Manual recording already active")
            return False

        recording_chunks = []
        pending_audio = np.empty(0, dtype=np.int16)

        silence_frames = 0
        recording_started_at = time.monotonic()

        is_recording = True

    logging.info("Manual recording started")
    return True


def add_audio_chunk(audio):
    """Receive microphone audio and automatically stop when needed."""

    global is_recording
    global recording_chunks
    global pending_audio
    global silence_frames

    if audio is None or audio.size == 0:
        return

    chunks_to_save = None

    with recording_lock:

        if not is_recording:
            return

        audio = audio.astype(np.int16, copy=False)

        # Store the recording.
        recording_chunks.append(audio.copy())

        # Add audio to the VAD buffer.
        pending_audio = np.concatenate((pending_audio, audio))

        # Check maximum recording duration.
        elapsed = time.monotonic() - recording_started_at

        should_stop = elapsed >= MAX_RECORDING_TIME

        # Process 20 ms audio frames.
        while not should_stop and len(pending_audio) >= FRAME_SIZE:

            frame = pending_audio[:FRAME_SIZE]
            pending_audio = pending_audio[FRAME_SIZE:]

            speech_detected = vad.is_speech(
                frame.tobytes(),
                SAMPLE_RATE
            )

            if speech_detected:
                silence_frames = 0
            else:
                silence_frames += 1

            if silence_frames >= SILENCE_LIMIT:
                should_stop = True

        if should_stop:
            is_recording = False

            chunks_to_save = recording_chunks.copy()

            recording_chunks = []
            pending_audio = np.empty(0, dtype=np.int16)

            logging.info(
                "Manual recording stopped automatically after %.2f seconds",
                elapsed
            )

    # Save outside the lock.
    if chunks_to_save is not None:
        _save_manual_recording(chunks_to_save)


def ActiveVoiceDetect_End():
    """Manually stop recording if required."""

    global is_recording
    global recording_chunks
    global pending_audio

    with recording_lock:

        if not is_recording:
            return None

        is_recording = False

        chunks = recording_chunks.copy()

        recording_chunks = []
        pending_audio = np.empty(0, dtype=np.int16)

    return _save_manual_recording(chunks)
