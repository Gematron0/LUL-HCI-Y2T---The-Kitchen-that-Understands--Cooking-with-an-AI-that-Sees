import html
import logging
import wave
from pathlib import Path

import numpy as np
import streamlit as st
import streamlit.components.v1 as components

_Panel = components.declare_component("kitchen_devices", path=str(Path(__file__).parent / "device_panel"))

DEFAULTS = {
    "mic_id": "default",          # "default" = the system microphone
    "speaker_id": "default",
    "camera_id": "default",
    "mic_label": "",              # the name of the device: the id can change between visits, the name stays
    "speaker_label": "",
    "camera_label": "",
    "mic_volume": 75,             # 0..100
    "speaker_volume": 75,
    "assistant_volume": 80,
    "voice_commands": False,
}
_Ids = ("mic_id", "speaker_id", "camera_id")
_Labels = ("mic_label", "speaker_label", "camera_label")
_Volumes = ("mic_volume", "speaker_volume", "assistant_volume")
_AudioKeys = ("mic_id", "speaker_id", "mic_label", "speaker_label", "mic_volume", "speaker_volume", "assistant_volume", "voice_commands")
_StateKey = "user_settings"
_Permissions = ("prompt", "granted", "denied", "unsupported", "insecure")


def clean_settings(Raw) -> dict:
    """Keeps only known settings with sensible values (what comes from the browser is never trusted)."""
    Clean = {}
    if not isinstance(Raw, dict):
        return Clean

    for Key in _Ids:
        if Key in Raw:
            Value = Raw[Key]
            Clean[Key] = Value if isinstance(Value, str) and 0 < len(Value) <= 300 else "default"

    for Key in _Labels:
        if Key in Raw:
            Clean[Key] = Raw[Key][:200] if isinstance(Raw[Key], str) else ""

    for Key in _Volumes:
        Value = Raw.get(Key)
        if Key in Raw and isinstance(Value, (int, float)) and not isinstance(Value, bool) and Value == Value:
            Clean[Key] = int(round(min(100, max(0, Value))))

    if "voice_commands" in Raw:
        Clean["voice_commands"] = Raw["voice_commands"] is True
    return Clean


def _Store() -> dict:
    if _StateKey not in st.session_state:
        st.session_state[_StateKey] = {"values": dict(DEFAULTS), "audio_seen": False, "camera_seen": False,
                                       "permission": "prompt", "test": None, "devices": {}}
    return st.session_state[_StateKey]


def get_settings() -> dict:
    """All the settings with their values (the defaults if the page was never opened)."""
    return dict(_Store()["values"])


def get_status() -> dict:
    """What the browser told us: {"permission", "mic_test", "devices"}. mic_test is None until the test button was used."""
    Store = _Store()
    return {"permission": Store["permission"], "mic_test": Store["test"], "devices": dict(Store["devices"])}


def assistant_volume() -> float:
    """How loud the voice of the assistant should be, 0..1 (speaker volume x assistant volume)."""
    Values = get_settings()
    return (Values["speaker_volume"] / 100) * (Values["assistant_volume"] / 100)


def _DeviceConstraint(Key: str):
    Id = get_settings()[Key]
    if not isinstance(Id, str) or Id in ("", "default"):
        return True  # no choice made = the default device of the browser
    return {"deviceId": {"ideal": Id}}  # "ideal": if the device is gone, the browser takes another one instead of failing


def mic_constraint():
    """For streamlit_webrtc: media_stream_constraints={"audio": mic_constraint()}. The microphone the person picked in the settings."""
    return _DeviceConstraint("mic_id")


def camera_constraint():
    """For streamlit_webrtc: media_stream_constraints={"video": camera_constraint()}. The camera the person picked in the settings."""
    return _DeviceConstraint("camera_id")


def voice_commands_on() -> bool:
    """True when the user switched "Enable voice commands" on in the settings (off until they do)."""
    return get_settings()["voice_commands"] is True


def apply_volume(AudioPath: str, Volume=None) -> None:
    """
    Makes a spoken sentence (a 16 bit wav file, like the ones textToSpeech writes) as loud as the user wants.
    Call it after TextToSpeech and before PlayAudio. The file is changed in place; a problem with the file is only logged.

    Parameters:
    AudioPath (str): the wav file
    Volume (float): 0..1, not given = assistant_volume()
    """
    Volume = assistant_volume() if Volume is None else Volume
    if not isinstance(Volume, (int, float)) or isinstance(Volume, bool) or Volume != Volume:
        logging.warning(f"apply_volume: the volume must be a number, got {Volume!r}")
        return
    Volume = min(1.0, max(0.0, float(Volume)))
    if Volume >= 1.0:
        return  # nothing to change

    try:
        with wave.open(AudioPath, "rb") as Source:
            Params = Source.getparams()
            Frames = Source.readframes(Params.nframes)
        if Params.sampwidth != 2 or Params.comptype != "NONE":
            logging.warning("apply_volume: only 16 bit wav files are supported, the file was left as it is")
            return
        Samples = np.frombuffer(Frames, dtype="<i2").astype(np.float32) * Volume
        Quieter = np.rint(Samples).astype("<i2").tobytes()
        with wave.open(AudioPath, "wb") as Target:
            Target.setparams(Params)
            Target.writeframes(Quieter)
    except (OSError, EOFError, wave.Error, ValueError) as Error:
        logging.warning(f"apply_volume: could not change the volume of {AudioPath}: {Error}")


def _Devices(Raw, Kinds) -> dict:
    Devices = {}
    if not isinstance(Raw, dict):
        return Devices
    for Kind in Kinds:
        Items = Raw.get(Kind)
        if isinstance(Items, list):
            Devices[Kind] = [{"id": str(Item["id"])[:300], "label": str(Item.get("label", ""))[:200]}
                             for Item in Items[:30] if isinstance(Item, dict) and isinstance(Item.get("id"), str)]
    return Devices


def _Take(Store: dict, Value, Kind: str) -> None:
    """Takes what a panel sent back and keeps it."""
    if not isinstance(Value, dict) or Value.get("kind") != Kind:
        return

    Store["values"].update(clean_settings(Value.get("settings")))
    if Kind == "audio":
        Store["audio_seen"] = True
        if Value.get("permission") in _Permissions:
            Store["permission"] = Value["permission"]
        Test = Value.get("test")
        Store["test"] = {"status": str(Test.get("status"))[:30]} if isinstance(Test, dict) else None
        Store["devices"].update(_Devices(Value.get("devices"), ("mics", "speakers")))
    else:
        Store["camera_seen"] = True
        Store["devices"].update(_Devices(Value.get("devices"), ("cameras",)))


def _Css() -> None:
    st.markdown(
        """
    <style>
    .settings-title { text-align: center; color: #e03131; font-weight: 700; margin: 0 0 1.2rem; }
    .section-title { display: flex; align-items: center; gap: 1rem; margin: 1.6rem 0 .6rem; font-weight: 700;
                     letter-spacing: .1em; text-transform: uppercase; }
    .section-title::before, .section-title::after { content: ""; flex: 1; border-top: 1px solid rgba(128, 128, 128, .55); }
    .dots { display: flex; justify-content: center; gap: 10px; margin-bottom: 1rem; }   /* 1rem cancels the margin Streamlit puts under text */
    .dots .dot { width: 11px; height: 11px; border-radius: 50%; border: 2px solid #31333f; }
    .dots .dot.on { background: #31333f; }
    .st-key-settings-back button, .st-key-settings-next button { border-radius: 999px; padding: .35rem 1.6rem; background: #fff;
                                                              transition: background-color .25s, color .25s; }
    .st-key-settings-back button { border: 1px solid #e03131 !important; color: #e03131 !important; }
    .st-key-settings-next button { border: 1px solid #1971c2 !important; color: #1971c2 !important; }
    .st-key-settings-back button:hover:not(:disabled) { background: #e03131 !important; color: #fff !important; }
    .st-key-settings-next button:hover:not(:disabled) { background: #1971c2 !important; color: #fff !important; }
    /* the four footer items stay in one row, also on a phone (Streamlit would stack them) */
    .st-key-settings-footer [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: .4rem; }
    .st-key-settings-footer [data-testid="stColumn"] { min-width: 0 !important; }
    .st-key-settings-footer button { padding-left: .9rem; padding-right: .9rem; }
    .st-key-settings-skip button { border: none !important; background: transparent !important; text-decoration: underline;
                                 color: #6b6f7b !important; }
    </style>
    """,
        unsafe_allow_html=True,
    )


def _Section(Name: str) -> None:
    st.markdown(f'<div class="section-title">{html.escape(Name)}</div>', unsafe_allow_html=True)


def _Advance() -> None:
    st.session_state.step = st.session_state.get("step", 0) + 1


def _Footer(Current: int, Total: int, OnBack, OnNext, OnSkip) -> None:
    # the keys start with "settings-" because the cookbook has its own "back-button" and "next-button":
    # with the same key, pressing Next here also counted as pressing "Next step" there (the recipe opened on step 2)
    st.write("")
    with st.container(key="settings-footer"):
        Left, Middle, Skip, Next = st.columns([1.2, 3, 1, 1.2], vertical_alignment="center")
        Left.button("Back", key="settings-back", on_click=OnBack, disabled=OnBack is None)
        Dots = "".join(f'<span class="dot{" on" if Number == Current else ""}"></span>' for Number in range(1, Total + 1))
        Middle.markdown(f'<div class="dots" role="img" aria-label="Page {Current} of {Total}">{Dots}</div>', unsafe_allow_html=True)
        Skip.button("Skip", key="settings-skip", on_click=OnSkip or OnNext or _Advance)
        Next.button("Next", key="settings-next", on_click=OnNext or _Advance)


def page(Current: int = 1, Total: int = 3, OnBack=None, OnNext=None, OnSkip=None) -> None:
    """
    Draws the User settings page.

    Parameters:
    Current (int): the number of this page in the row of pages, it lights up one of the dots at the bottom
    Total (int): how many pages there are (how many dots)
    OnBack, OnNext, OnSkip (function): called when the button is pressed, before the page is drawn again.
        No OnBack = the Back button is grey. OnNext / OnSkip not given = step + 1 in st.session_state.
    """
    if not (isinstance(Total, int) and Total >= 1 and isinstance(Current, int) and 1 <= Current <= Total):
        logging.error(f"Current must be between 1 and Total; got: {Current!r}, {Total!r}")
        raise ValueError("Current must be between 1 and Total.")

    Store = _Store()
    _Css()
    st.markdown('<h1 class="settings-title">User settings</h1>', unsafe_allow_html=True)

    # what we already know goes back into the panel; the camera is never switched on by itself
    _Section("Microphone")
    Initial = {Key: Store["values"][Key] for Key in _AudioKeys} if Store["audio_seen"] else None
    _Take(Store, _Panel(mode="audio", initial=Initial, key="settings-audio", default=None), "audio")

    _Section("Camera")
    Initial = {"camera_id": Store["values"]["camera_id"], "camera_label": Store["values"]["camera_label"]} if Store["camera_seen"] else None
    _Take(Store, _Panel(mode="camera", initial=Initial, key="settings-camera", default=None), "camera")

    _Footer(Current, Total, OnBack, OnNext, OnSkip)


# look at the page alone: streamlit run UI/UserSettings.py
def _Demo() -> None:
    st.set_page_config(page_title="User settings", layout="centered")
    page(Current=1, Total=3, OnNext=lambda: st.toast("Next"), OnSkip=lambda: st.toast("Skip"), OnBack=lambda: st.toast("Back"))
    with st.expander("What the rest of the app gets"):
        st.json({"settings": get_settings(), "assistant_volume": round(assistant_volume(), 3), "status": get_status()})


if __name__ == "__main__":
    _Demo()
