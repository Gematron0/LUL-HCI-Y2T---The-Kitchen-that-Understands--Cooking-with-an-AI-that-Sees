import unittest
from unittest.mock import patch

import av
import numpy as np

from Tools.VoiceModule import PassiveVoiceDetect


class AlwaysDetectWakeWord:
    def predict(self, audio):
        return {"hey_cookbook": 1.0}

    def reset(self):
        pass


class SpeechThenSilence:
    def __init__(self):
        self.first_frame = True

    def is_speech(self, frame, sample_rate):
        if self.first_frame:
            self.first_frame = False
            return True
        return False


class VoiceRecordingTests(unittest.TestCase):
    @staticmethod
    def make_frame(sample_count):
        samples = np.zeros((1, sample_count), dtype=np.int16)
        frame = av.AudioFrame.from_ndarray(
            samples,
            format="s16",
            layout="mono",
        )
        frame.sample_rate = 16000
        return frame

    def test_audio_after_wake_confirmation_is_kept(self):
        module = PassiveVoiceDetect
        with module.state_lock:
            module.assistant_state["mode"] = "PASSIVE"
            module.assistant_state["active_audio_chunks"] = []

        try:
            callback = module.create_audio_callback(AlwaysDetectWakeWord())
            samples = np.arange(4000, dtype=np.int16).reshape(1, -1)
            frame = av.AudioFrame.from_ndarray(
                samples,
                format="s16",
                layout="mono",
            )
            frame.sample_rate = 16000

            callback(frame)

            recorded = module.get_active_audio()
            self.assertEqual(len(recorded), len(samples.reshape(-1)))
            np.testing.assert_array_equal(recorded, samples.reshape(-1))
        finally:
            with module.state_lock:
                module.assistant_state["mode"] = "STOPPED"
                module.assistant_state["active_audio_chunks"] = []

    def test_short_pause_does_not_end_recording(self):
        module = PassiveVoiceDetect
        with module.state_lock:
            module.assistant_state["mode"] = "ACTIVE"
            module.assistant_state["active_until"] = 0.0
            module.assistant_state["active_audio_chunks"] = []

        try:
            callback = module.create_audio_callback(AlwaysDetectWakeWord())
            with (
                patch.object(module, "vad", SpeechThenSilence()),
                patch.object(module.ActiveVoiceDetect, "save_recording") as save_recording,
            ):
                callback(self.make_frame(320 * 75))
                self.assertEqual(module.get_assistant_mode(), "ACTIVE")

                callback(self.make_frame(320))

                self.assertEqual(module.get_assistant_mode(), "PASSIVE")
                save_recording.assert_called_once()
        finally:
            with module.state_lock:
                module.assistant_state["mode"] = "STOPPED"
                module.assistant_state["active_until"] = 0.0
                module.assistant_state["active_audio_chunks"] = []
