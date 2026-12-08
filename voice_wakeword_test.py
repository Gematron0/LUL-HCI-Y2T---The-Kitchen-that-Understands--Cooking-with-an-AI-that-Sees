
import streamlit as st
import logging
import av
import numpy as np
import threading
import time

from pathlib import Path
from streamlit_webrtc import webrtc_streamer, WebRtcMode
from openwakeword.model import Model


# --------------------------------------------------
# Logging
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(threadName)s: %(message)s"
)

logger = logging.getLogger("VoiceAssistant")

logger.info("Passive voice detection module imported")


# --------------------------------------------------
# Model path
# --------------------------------------------------

MODEL_PATH = str(Path(__file__).with_name("hey_cookbook.onnx"))


# --------------------------------------------------
# Shared assistant state
# --------------------------------------------------

state_lock = threading.Lock()

assistant_state = {
    "mode": "STOPPED",
    "active_until": 0.0
}

logger.info("Assistant state initialized: STOPPED")


def get_assistant_mode():

    with state_lock:
        return assistant_state["mode"]


def activate_assistant():

    with state_lock:

        if assistant_state["mode"] != "PASSIVE":
            return False

        assistant_state["mode"] = "ACTIVE"

        # Temporary active period: 5 seconds
        assistant_state["active_until"] = time.monotonic() + 5.0

    logger.info("Wake word detected! Switching to ACTIVE mode")

    return True


def update_assistant_state():

    with state_lock:

        if assistant_state["mode"] == "ACTIVE":

            if time.monotonic() >= assistant_state["active_until"]:

                assistant_state["mode"] = "PASSIVE"
                assistant_state["active_until"] = 0.0

                logger.info(
                    "Temporary active period finished. "
                    "Returning to PASSIVE mode"
                )


# --------------------------------------------------
# Load model once
# --------------------------------------------------

@st.cache_resource
def load_wakeword_model():

    logger.info("Loading openWakeWord model...")

    model = Model(
        wakeword_model_paths=[MODEL_PATH]
    )

    logger.info("Wake-word model loaded successfully")

    return model


# --------------------------------------------------
# Audio callback
# --------------------------------------------------

def create_audio_callback(model):

    logger.info("Creating audio callback")

    resampler = av.AudioResampler(
        format="s16",
        layout="mono",
        rate=16000
    )

    pending_audio = np.empty(0, dtype=np.int16)

    # Detection settings
    consecutive_detections = 0
    detection_threshold = 0.5
    required_detections = 2

    # Rearming settings
    needs_rearm = False
    low_score_count = 0
    required_low_scores = 10

    # Cooldown settings
    cooldown_until = 0.0
    cooldown_seconds = 2.0

    # Logging
    prediction_count = 0

    def audio_frame_callback(frame: av.AudioFrame):

        nonlocal pending_audio
        nonlocal consecutive_detections
        nonlocal needs_rearm
        nonlocal low_score_count
        nonlocal cooldown_until
        nonlocal prediction_count

        # Check whether ACTIVE period has ended
        update_assistant_state()

        # ------------------------------------------
        # ACTIVE MODE: Ignore audio
        # ------------------------------------------

        if get_assistant_mode() != "PASSIVE":

            pending_audio = np.empty(0, dtype=np.int16)
            consecutive_detections = 0

            return frame

        # ------------------------------------------
        # Resample microphone audio to 16 kHz
        # ------------------------------------------

        resampled_frames = resampler.resample(frame)

        for resampled_frame in resampled_frames:

            audio = resampled_frame.to_ndarray().reshape(-1)

            audio = audio.astype(np.int16, copy=False)

            pending_audio = np.concatenate(
                (pending_audio, audio)
            )

        # ------------------------------------------
        # Process 80 ms chunks
        # ------------------------------------------

        while len(pending_audio) >= 1280:

            audio_chunk = pending_audio[:1280]
            pending_audio = pending_audio[1280:]

            # Check state before prediction
            if get_assistant_mode() != "PASSIVE":

                consecutive_detections = 0
                break

            # --------------------------------------
            # Wake-word prediction
            # --------------------------------------

            prediction = model.predict(audio_chunk)

            score = prediction.get("hey_cookbook", 0.0)

            prediction_count += 1

            if prediction_count % 10 == 0:

                logger.info(
                    "Mode: %s | Wake-word score: %.4f",
                    get_assistant_mode(),
                    score
                )

            # --------------------------------------
            # Rearming protection
            # --------------------------------------

            if needs_rearm:

                if score < detection_threshold:

                    low_score_count += 1

                    if low_score_count >= required_low_scores:

                        needs_rearm = False
                        low_score_count = 0

                        logger.info(
                            "Silence detected. "
                            "Wake-word detection rearmed."
                        )

                else:

                    low_score_count = 0

                continue

            # --------------------------------------
            # Cooldown
            # --------------------------------------

            if time.monotonic() < cooldown_until:
                continue

            # --------------------------------------
            # Wake-word detection
            # --------------------------------------

            if score >= detection_threshold:

                consecutive_detections += 1

                logger.debug(
                    "High score: %.4f | Consecutive: %s",
                    score,
                    consecutive_detections
                )

                if consecutive_detections >= required_detections:

                    if activate_assistant():

                        logger.info(
                            "Wake-word activation confirmed"
                        )

                        cooldown_until = (
                            time.monotonic() + cooldown_seconds
                        )

                        needs_rearm = True
                        low_score_count = 0

                    consecutive_detections = 0
                    pending_audio = np.empty(0, dtype=np.int16)

                    break

            else:

                consecutive_detections = 0

        return frame

    return audio_frame_callback


# --------------------------------------------------
# Passive voice detection controls
# --------------------------------------------------

def PassiveVoiceDetect_Start():

    with state_lock:

        if assistant_state["mode"] == "STOPPED":

            assistant_state["mode"] = "PASSIVE"
            assistant_state["active_until"] = 0.0

            logger.info("Starting passive voice detection")

        else:

            logger.info(
                "Voice detection already running. Current mode: %s",
                assistant_state["mode"]
            )


def PassiveVoiceDetect_End():

    logger.info("Stopping passive voice detection")

    with state_lock:

        assistant_state["mode"] = "STOPPED"
        assistant_state["active_until"] = 0.0

    logger.info("Assistant mode: STOPPED")


# --------------------------------------------------
# Start microphone
# --------------------------------------------------

def start_microphone():

    logger.info("Rendering microphone WebRTC component")

    # Create callback only once per Streamlit session
    if "wakeword_audio_callback" not in st.session_state:

        logger.info("Creating persistent wake-word audio callback")

        model = load_wakeword_model()

        st.session_state.wakeword_audio_callback = (
            create_audio_callback(model)
        )

    else:

        logger.info("Reusing existing wake-word audio callback")

    # Keep the same component key across reruns
    webrtc_ctx = webrtc_streamer(
        key="wakeword-main",
        mode=WebRtcMode.SENDONLY,
        audio_frame_callback=st.session_state.wakeword_audio_callback,
        media_stream_constraints={
            "audio": True,
            "video": False
        },
        async_processing=True
    )

    return webrtc_ctx
