from piper import PiperVoice
from huggingface_hub import hf_hub_download
from pathlib import Path
import wave
import base64
import streamlit as st
import logging
import queue
import streamlit as st

Voice = None


@st.cache_resource(show_spinner=False)
def _load_cached_voice() -> PiperVoice:
    voices_dir = Path("voices")
    voices_dir.mkdir(exist_ok=True)

    # Downloads directly from Hugging Face without needing manual URLs
    model_path = hf_hub_download(
        repo_id="rhasspy/piper-voices",
        filename="en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        local_dir=voices_dir,
    )
    config_path = hf_hub_download(
        repo_id="rhasspy/piper-voices",
        filename="en/en_US/lessac/medium/en_US-lessac-medium.onnx.json",
        local_dir=voices_dir,
    )

    return PiperVoice.load(model_path, config_path=config_path)

@st.cache_resource(show_spinner=False)
def downlodeTextToSpeechModel() -> None:
    global Voice
    Voice = _load_cached_voice()


def TextToSpeech(Text: str, AudioPath: str = "speech.wav") -> str:
    if Voice is None:
        downlodeTextToSpeechModel()
    with wave.open(AudioPath, "wb") as WavFile:
        WavFile.setnchannels(1)
        WavFile.setsampwidth(2)
        WavFile.setframerate(Voice.config.sample_rate)
        Voice.synthesize_wav(Text, WavFile, set_wav_format=False)
    return AudioPath

# Thread-safe queue shared across VoiceListenerThread, WebRTC, and MainThread
_audio_queue = queue.Queue()

def PlayAudio(file_path: str = "speech.wav", mime_type: str = "audio/wav") -> None:
    """Safe to call from ANY background thread (VoiceListenerThread, WebRTC, etc.)."""
    logging.info(f"Queueing audio to play: {file_path}")
    _audio_queue.put((file_path, mime_type))

def render_queued_audio() -> None:
    """Must be called from the main Streamlit UI thread (e.g., via @st.fragment)."""
    while not _audio_queue.empty():
        try:
            file_path, mime_type = _audio_queue.get_nowait()
            logging.info(f"Playing audio on main UI thread: {file_path}")
            st.audio(file_path, format=mime_type, autoplay=True)
        except queue.Empty:
            break

