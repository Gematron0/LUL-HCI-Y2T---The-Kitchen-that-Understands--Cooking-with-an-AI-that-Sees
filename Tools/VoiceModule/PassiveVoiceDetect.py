# this file containes AI
import streamlit as st
import logging
import av
import numpy as np
import threading
import time
from pathlib import Path
import webrtcvad
from streamlit_webrtc import webrtc_streamer, WebRtcMode
from openwakeword.model import Model

import Tools.VoiceModule.ActiveVoiceDetect as ActiveVoiceDetect
import Tools.VoiceModule.VoiceDetectionRunner as VoiceDetectionRunner

# --------------------------------------------------
# Logging
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(threadName)s: %(message)s"
)

logger = logging.getLogger("VoiceAssistant")

logger.info("Passive voice detection module imported")

MODEL_PATH = str(Path(__file__).with_name("hey_cookbook.onnx"))


# --------------------------------------------------
# Voice Activity Detection
# --------------------------------------------------

vad = webrtcvad.Vad(2)

logger.info("WebRTC VAD initialised successfully")


# --------------------------------------------------
# Shared assistant state
# --------------------------------------------------

state_lock = threading.Lock()

assistant_state = {
    "mode": "STOPPED",
    "active_until": 0.0,
    "active_audio_chunks": []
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

        # Clear previous recording
        assistant_state["active_audio_chunks"] = []

        # VAD now decides when the command is finished
        assistant_state["active_until"] = 0.0

    logger.info("Wake word detected! Switching to ACTIVE mode")

    return True


def update_assistant_state():

    with state_lock:

        if assistant_state["mode"] == "ACTIVE":

            # A value of 0 means there is no automatic timeout.
            # VAD will return the assistant to PASSIVE mode.
            if assistant_state["active_until"] > 0.0:

                if time.monotonic() >= assistant_state["active_until"]:

                    assistant_state["mode"] = "PASSIVE"
                    assistant_state["active_until"] = 0.0

                    logger.info(
                        "Active timeout reached. Returning to PASSIVE mode"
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

    # Original resampler for passive wake-word detection
    resampler = av.AudioResampler(
        format="s16",
        layout="mono",
        rate=16000
    )

    # Separate resampler for manual recording
    manual_resampler = av.AudioResampler(
        format="s16",
        layout="mono",
        rate=16000
    )

    pending_audio = np.empty(0, dtype=np.int16)

    # Detection settings
    consecutive_detections = 0
    detection_threshold = 0.1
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

    # time
    active_recording_started_at = None

    # --------------------------------------------------
    # Voice Activity Detection settings
    # --------------------------------------------------

    # WebRTC VAD requires 10, 20 or 30 ms frames.
    # At 16 kHz, 20 ms = 320 audio samples.

    active_pending_audio = np.empty(0, dtype=np.int16)

    speech_started = False
    silence_frames = 0

    # 1.5 seconds / 20 ms = 75 frames
    required_silence_frames = 75

    # Keep a short tail of passive audio so speech immediately after the
    # wake word is not lost while the wake-word model confirms activation.
    pre_roll_samples = 4000
    pre_roll_audio = np.empty(0, dtype=np.int16)

    logger.info(
        "VAD settings initialised: "
        "20 ms frames, 1.5 second silence threshold"
    )

    def audio_frame_callback(frame: av.AudioFrame) -> av.AudioFrame:

        # Capture audio for independent manual recording
        manual_frames = manual_resampler.resample(frame)

        for manual_frame in manual_frames:
            manual_audio = manual_frame.to_ndarray().reshape(-1)
            manual_audio = manual_audio.astype(np.int16, copy=False)

            ActiveVoiceDetect.add_audio_chunk(manual_audio)

        nonlocal pending_audio
        nonlocal consecutive_detections
        nonlocal needs_rearm
        nonlocal low_score_count
        nonlocal cooldown_until
        nonlocal prediction_count
        nonlocal active_pending_audio
        nonlocal speech_started
        nonlocal silence_frames
        nonlocal pre_roll_audio
        nonlocal active_recording_started_at

        # Check whether ACTIVE period has ended
        update_assistant_state()

        current_mode = get_assistant_mode()

        # ------------------------------------------
        # ACTIVE MODE: Capture command audio
        # ------------------------------------------

        if current_mode == "ACTIVE":

            # Start the recording timer when ACTIVE mode begins
            if active_recording_started_at is None:
                active_recording_started_at = time.time()

            # Convert microphone audio to 16 kHz
            resampled_frames = resampler.resample(frame)

            for resampled_frame in resampled_frames:

                audio = resampled_frame.to_ndarray().reshape(-1)
                audio = audio.astype(np.int16, copy=False)

                # Store audio safely for later use
                with state_lock:
                    if assistant_state["mode"] == "ACTIVE":
                        assistant_state["active_audio_chunks"].append(
                            audio.copy()
                        )

                # Add audio to the VAD buffer
                active_pending_audio = np.concatenate(
                    (active_pending_audio, audio)
                )

            # Check maximum recording duration
            recording_time = time.time() - active_recording_started_at

            should_stop_recording = recording_time >= 10

            if should_stop_recording:
                logger.info(
                    "10-second recording limit reached. "
                    "Returning to PASSIVE mode"
                )

            # Process audio in 20 ms frames
            while len(active_pending_audio) >= 320 and not should_stop_recording:

                vad_frame = active_pending_audio[:320]
                active_pending_audio = active_pending_audio[320:]

                # Check whether this frame contains speech
                is_speech = vad.is_speech(
                    vad_frame.tobytes(),
                    16000
                )

                if is_speech:

                    speech_started = True
                    silence_frames = 0

                elif speech_started:

                    silence_frames += 1

                    if silence_frames >= required_silence_frames:

                        logger.info(
                            "1.5 seconds of silence detected. "
                            "Returning to PASSIVE mode"
                        )

                        should_stop_recording = True
                        break

            # ------------------------------------------
            # STOP RECORDING: Silence OR 10 seconds
            # ------------------------------------------

            if should_stop_recording:

                with state_lock:
                    if assistant_state["mode"] == "ACTIVE":
                        assistant_state["mode"] = "PASSIVE"
                        assistant_state["active_until"] = 0.0

                # Save the completed voice recording
                saved_path = ActiveVoiceDetect.save_recording(
                    get_active_audio())
                if saved_path is not None:

                    logger.info(
                        "Recording saved. Starting audio processing...")

                    threading.Thread(
                        target=VoiceDetectionRunner.ProcessAudio,
                        daemon=True
                    ).start()

                else:
                    logger.error(
                        "Recording could not be saved. Audio processing skipped.")

                # Clear the recording buffer
                with state_lock:
                    assistant_state["active_audio_chunks"] = []

                model.reset()
                logger.info("Wake-word prediction history reset")

                # Reset recording and VAD state
                active_pending_audio = np.empty(0, dtype=np.int16)

                speech_started = False
                silence_frames = 0
                active_recording_started_at = None

            pending_audio = np.empty(0, dtype=np.int16)
            consecutive_detections = 0

            return frame

        # ------------------------------------------
        # STOPPED MODE: Ignore audio
        # ------------------------------------------

        if current_mode != "PASSIVE":

            pending_audio = np.empty(0, dtype=np.int16)
            pre_roll_audio = np.empty(0, dtype=np.int16)
            consecutive_detections = 0

            return frame

        # Resample microphone audio to 16 kHz
        resampled_frames = resampler.resample(frame)

        for resampled_frame in resampled_frames:

            audio = resampled_frame.to_ndarray().reshape(-1)

            audio = audio.astype(np.int16, copy=False)

            pending_audio = np.concatenate(
                (pending_audio, audio)
            )

        # Process 80 ms chunks
        while len(pending_audio) >= 1280:

            audio_chunk = pending_audio[:1280]
            pending_audio = pending_audio[1280:]

            pre_roll_audio = np.concatenate(
                (pre_roll_audio, audio_chunk)
            )[-pre_roll_samples:]

            # Check microphone input volume
            audio_rms = np.sqrt(np.mean(audio_chunk.astype(np.float32) ** 2))

            # Check state before prediction
            if get_assistant_mode() != "PASSIVE":
                consecutive_detections = 0
                break

            prediction = model.predict(audio_chunk)
            logger.info("Wake-word prediction: %s", prediction)

            score = prediction.get("hey_cookbook", 0.0)

            prediction_count += 1

            audio_peak = np.max(np.abs(audio_chunk.astype(np.int32)))

            logger.info(
                "Mode: %s | Wake-word score: %.4f | Audio RMS: %.2f | Audio Peak: %d",
                get_assistant_mode(),
                score,
                audio_rms,
                audio_peak
            )

            # ------------------------------------------
            # Rearming protection
            # ------------------------------------------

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

            # ------------------------------------------
            # Cooldown
            # ------------------------------------------

            if time.monotonic() < cooldown_until:
                continue

            # ------------------------------------------
            # Wake-word detection
            # ------------------------------------------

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

                        with state_lock:
                            if assistant_state["mode"] == "ACTIVE":
                                if pre_roll_audio.size:
                                    assistant_state["active_audio_chunks"].append(
                                        pre_roll_audio.copy()
                                    )
                                if pending_audio.size:
                                    assistant_state["active_audio_chunks"].append(
                                        pending_audio.copy()
                                    )

                        pre_roll_audio = np.empty(0, dtype=np.int16)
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

# Create the audio callback only once per Streamlit session.


def start_microphone(AudioConstraint=True, Listening=None):
    """
    Draws the microphone component and gives back its context.
    Listening None: the component shows its own START / STOP buttons.
    Listening True or False: no buttons are shown, the caller starts and
    stops the microphone with this value.
    """
    logger.info("Rendering microphone WebRTC component")

    # Create the audio callback only once per Streamlit session.
    if "wakeword_audio_callback" not in st.session_state:
        logger.info("Creating persistent wake-word audio callback")

        model = load_wakeword_model()
        st.session_state.wakeword_audio_callback = create_audio_callback(model)

    else:
        logger.info("Reusing existing wake-word audio callback")

    # Keep the same component key across Streamlit reruns.
    webrtc_ctx = webrtc_streamer(
        key="wakeword-main",
        mode=WebRtcMode.SENDONLY,
        audio_frame_callback=st.session_state.wakeword_audio_callback,
        media_stream_constraints={
            "audio": AudioConstraint,
            "video": False
        },
        desired_playing_state=Listening,
        async_processing=True
    )

    return webrtc_ctx


def get_active_audio():

    with state_lock:
        audio_chunks = list(assistant_state["active_audio_chunks"])

    if not audio_chunks:
        logger.warning("No active audio has been recorded")
        return np.empty(0, dtype=np.int16)

    audio = np.concatenate(audio_chunks)

    duration = len(audio) / 16000

    logger.info(
        "Retrieved active audio: %s samples, %.2f seconds",
        len(audio),
        duration
    )

    return audio
