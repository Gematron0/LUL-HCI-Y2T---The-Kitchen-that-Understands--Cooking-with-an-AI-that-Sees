"""
The look of the assistant cards (microphone and camera) in the sidebar.
This file only draws, the microphone and the camera are started in
UI/StartupLoadingUI3.py.
"""
import html

import streamlit as st

TONES = ("ok", "hot", "wait", "off", "bad")

_CSS = """
<style>
section[data-testid="stSidebar"] {
    background: rgba(255, 255, 255, 0.78);
    border-right: 1px solid rgba(224, 49, 49, 0.16);
}

.st-key-assistant-voice,
.st-key-assistant-camera {
    background: #ffffff;
    border: 1px solid rgba(224, 49, 49, 0.22);
    border-radius: 18px;
    padding: 1rem 1.1rem;
    box-shadow: 0 8px 22px rgba(224, 49, 49, 0.10);
}

[class*="st-key-wakeword-main"],
.st-key-assistant-camera:not(:has(.assistant-pill.hot))
    [class*="st-key-live-camera"] {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    opacity: 0;
    pointer-events: none;
}

[class*="st-key-live-camera"] iframe {
    border-radius: 14px;
}

.assistant-title {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    font-weight: 700;
    font-size: 1.05rem;
    color: #e03131;
}

.assistant-title .icon {
    display: grid;
    place-items: center;
    width: 2rem;
    height: 2rem;
    border-radius: 50%;
    background: #fff0f0;
    font-size: 1rem;
}

.assistant-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    padding: 0.3rem 0.85rem;
    border-radius: 999px;
    font-size: 0.85rem;
    font-weight: 600;
}

.assistant-pill .dot {
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 50%;
    background: currentColor;
}

.assistant-pill.ok { background: #e7f7ee; color: #1b7f4b; }
.assistant-pill.hot { background: #ffe3e3; color: #e03131; }
.assistant-pill.wait { background: #fff4db; color: #a86400; }
.assistant-pill.off { background: #eef0f3; color: #5c6370; }
.assistant-pill.bad { background: #ffe3e3; color: #b02a2a; }

.assistant-pill.ok .dot { animation: assistant-pulse 2s ease-out infinite; }
.assistant-pill.hot .dot { animation: assistant-pulse 0.9s ease-out infinite; }

@keyframes assistant-pulse {
    0% {
        box-shadow: 0 0 0 0
            color-mix(in srgb, currentColor 45%, transparent);
    }
    70% { box-shadow: 0 0 0 0.5rem transparent; }
    100% { box-shadow: 0 0 0 0 transparent; }
}

.assistant-hint {
    font-size: 0.8rem;
    line-height: 1.4;
    color: #6c757d;
}

.assistant-bubble {
    margin-top: 0.25rem;
    padding: 0.6rem 0.8rem;
    border-radius: 14px;
    border-left: 4px solid #e03131;
    background: #fff5f5;
    font-size: 0.9rem;
    line-height: 1.35;
}

.assistant-bubble .label {
    display: block;
    margin-bottom: 0.15rem;
    font-size: 0.72rem;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: #868e96;
}

.st-key-assistant-voice button,
.st-key-assistant-camera button {
    border-radius: 999px;
    border: 1px solid #e03131;
    background: #ffffff;
    color: #e03131;
    transition: background-color 0.3s, color 0.3s;
}

.st-key-assistant-voice button:hover,
.st-key-assistant-camera button:hover {
    background: #e03131;
    color: #ffffff;
}
</style>
"""


def Css() -> None:
    """Puts the styles of the assistant cards on the page."""
    st.markdown(_CSS, unsafe_allow_html=True)


def Title(Icon: str, Text: str) -> None:
    """The title line of a card, with a round icon in front."""
    st.markdown(
        f'<div class="assistant-title"><span class="icon">'
        f'{html.escape(Icon)}</span>{html.escape(Text)}</div>',
        unsafe_allow_html=True,
    )


def Pill(Text: str, Tone: str = "off") -> None:
    """
    A small status label with a dot.
    Tone is one of TONES: ok (green), hot (red, pulsing), wait (yellow),
    off (grey) or bad (red).
    """
    if Tone not in TONES:
        Tone = "off"
    st.markdown(
        f'<span class="assistant-pill {Tone}"><span class="dot"></span>'
        f'{html.escape(Text)}</span>',
        unsafe_allow_html=True,
    )


def Hint(Text: str) -> None:
    """A line of small grey text."""
    st.markdown(
        f'<div class="assistant-hint">{html.escape(Text)}</div>',
        unsafe_allow_html=True,
    )


def Bubble(Text: str, Label: str = "") -> None:
    """A speech bubble, for the last command or the answer of the assistant."""
    Head = f'<span class="label">{html.escape(Label)}</span>' if Label else ""
    st.markdown(
        f'<div class="assistant-bubble">{Head}{html.escape(Text)}</div>',
        unsafe_allow_html=True,
    )
