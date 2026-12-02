
import streamlit as st
import logging
import av
import numpy as np

from streamlit_webrtc import (
    webrtc_streamer,
    WebRtcMode
)

# -----------------------------------
# LOGGING CONFIGURATION
# -----------------------------------

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(threadName)s: %(message)s"
)

logger = logging.getLogger("VoiceAssistant")

logger.info("Starting voice application")


# -----------------------------------
# AUDIO CALLBACK
# -----------------------------------

def audio_frame_callback(frame: av.AudioFrame):

    logger.debug("Received an audio frame")

    audio = frame.to_ndarray()

    logger.debug(
        "Audio frame shape: %s",
        audio.shape
    )

    logger.debug(
        "Audio sample rate: %s",
        frame.sample_rate
    )

    logger.debug(
        "Audio format: %s",
        frame.format.name
    )

    return frame


# -----------------------------------
# STREAMLIT INTERFACE
# -----------------------------------

st.title("Voice Assistant - Microphone Test")

st.write("Testing microphone access through Firefox.")

webrtc_ctx = webrtc_streamer(
    key="voice-assistant",
    mode=WebRtcMode.SENDONLY,
    audio_frame_callback=audio_frame_callback,
    media_stream_constraints={
        "audio": True,
        "video": False
    },
    async_processing=True
)

if webrtc_ctx.state.playing:
    st.success("Microphone stream is running!")
    logger.info("Microphone stream is active")
else:
    st.warning("Waiting for microphone connection...")
    logger.debug("Microphone is not currently active")
