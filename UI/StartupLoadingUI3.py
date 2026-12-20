import logging
import streamlit as st
import os
import re
import shutil
import tempfile
import time
import Tools.searchRecipes as searchRecipes
import Tools.getAllItems as getAllItems
import Tools.timers as timers
import Tools.textToSpeech as textToSpeech
import Tools.ingredientScanner as ingredientScanner
import Tools.warningSystem as warningSystem
import UI.RecipeResults as RecipeResults
import UI.WarningPanel as WarningPanel
import threading
import cv2
from streamlit_webrtc import webrtc_streamer, WebRtcMode
import UI.UserSettings as UserSettings
import convertRecipesIntoClass
import UI.ShowRecepy as ShowRecepy
import UI.AssistantPanel as AssistantPanel

# voice commands are handled by the VoiceDetectionRunner (VDR).
# this screen only tells it what to listen for and reacts to what it hears.
try:
    import Tools.VoiceModule.VoiceDetectionRunner as VDR

    VOICE_AVAILABLE = True
except Exception:  # if the voice stack is missing, the cooking screen still works
    logging.exception("voice assistant could not be loaded")
    VOICE_AVAILABLE = False


def speak(text):
    path = textToSpeech.TextToSpeech(text)
    UserSettings.apply_volume(path)
    textToSpeech.PlayAudio(path)


# the spoken commands this screen understands
# (labels must match the cases in quickSearch.infoExtraction)
VOICE_INTENTS = [
    "Go back a step",
    "Go forward a step",
    "Search for a recipe",
    "Clear the search",
    "List of allergens",
    "List of kitchen equipment",
    "List of ingredients"
]

RESULTS_INTENTS = [
    "Go back a step",
    "Select a recipe",
    "Search for a recipe",
    "List of ingredients",
    "List of allergens",
    "List of kitchen equipment",
    "Clear the search"
]

RESULTS_FILTERS = {
    "List of ingredients": ("have", 0),
    "List of allergens": ("avoid", 1),
    "List of kitchen equipment": ("have2", 2),
}

SCAN_KEYS = (
    "ingredient_scan_message",
    "ingredient_scan_found",
    "ingredient_scan_error",
)

COOKING_INTENTS = [
    "Go back a step",
    "Go forward a step",
    "Needing help with the recepy"
]


def add_css():

    st.markdown(
        """
    <style>

    [data-testid="stAppViewContainer"] {
        background-color: rgb(255, 255, 255);
        background: linear-gradient(
            180deg,
            transparent 40%,
            rgba(255, 107, 107, 0.18)
        );
    }

    h1, h2, h3 {
        text-align: center;
    }

    .stProgress > div > div > div > div {
        background-color: #e03131;
    }

    h1 {
        color: #e03131;
        animation: fadeIn 1.2s ease-out;
    }

    @keyframes fadeIn {
        from {
            opacity: 0;
            transform: translateY(-12px);
        }
        to {
            opacity: 1;
            transform: translateY(0);
        }
    }
    .st-key-back-button,
    .st-key-next-button,
    .st-key-skip-button {
        width: fit-content;
        margin: 0 auto;
    }

    .st-key-back-button button {
        background-color: white;
        color: red;
        border: 1px solid red;
        border-radius: 999px;
        min-width: 120px;
        padding: 10px 40px;
        transition: background-color 1s, color 1s;
    }

    .st-key-back-button button:hover {
        background-color: red;
        color: white;
    }

    .st-key-next-button button {
        background-color: white;
        color: blue;
        border: 1px solid blue;
        border-radius: 999px;
        min-width: 120px;
        padding: 10px 40px;
        transition: background-color 1s, color 1s;
    }

    .st-key-next-button button:hover {
        background-color: blue;
        color: white;
    }
    .st-key-skip-button button {
        background-color: white;
        color: purple;
        border: 1px solid purple;
        border-radius: 999px;
        min-width: 120px;
        padding: 10px 40px;
        transition: background-color 1s, color 1s;
    }

    .st-key-skip-button button:hover {
        background-color: purple;
        color: white;
    }

    .chip {
        display: inline-block;
        background-color: #e03131;
        color: white;
        border-radius: 999px;
        padding: 2px 12px;
        margin: 2px;
        font-size: 0.85em;
    }

    .camera-on {
        color: #e03131;
        font-weight: bold;
    }

    </style>
    """,
        unsafe_allow_html=True,
    )


def start_loading(app_ui):
    add_css()
    placeholder = app_ui.empty()
    with placeholder.container():
        st.title("Voice Assistant AI Cooker")
        st.header("Setting things up")

        _, middle, _ = st.columns([1, 2, 1])

        with middle:
            master_bar = st.progress(
                0, text="Please wait while we complete some final checks"
            )
            sub_bar = st.progress(0, text="")

    return placeholder, master_bar, sub_bar


def stop_loading(placeholder):
    placeholder.empty()


def next_page():
    st.session_state.step += 1


def back_button():
    if st.session_state.step > 1:
        st.session_state.step -= 1


def get_step_text(step):

    if hasattr(step, "getStepInstructions"):
        return step.getStepInstructions()
    return None


def clean_text(text):
    # "[soy sauce, 33%]" -> "soy sauce"
    return re.sub(r"\[([^,\]]+),[^\]]*\]", r"\1", str(text))


def photo_key(photo):
    return getattr(photo, "file_id", None) or (photo.name, photo.size)


def save_photo(photo):
    suffix = os.path.splitext(os.path.basename(photo.name))[1].lower()
    if suffix not in (".jpg", ".jpeg", ".png"):
        suffix = ".jpg"
    handle, path = tempfile.mkstemp(prefix="kitchen_photo_", suffix=suffix)
    with os.fdopen(handle, "wb") as f:
        f.write(photo.getbuffer())
    return path


def delete_photo(path):
    try:
        os.remove(path)
    except OSError:
        pass


def scan_ingredients(AllRecipes):
    with st.expander("📷 Scan my ingredients"):
        photo = st.file_uploader(
            "Take or upload a photo of your ingredients",
            type=["jpg", "jpeg", "png"],
            key="ingredient_photo",
        )
        if photo and st.session_state.get("scanned") != photo_key(photo):
            with st.spinner("Looking at your ingredients..."):
                options = getAllItems.getAllIngredient(AllRecipes)
                path = save_photo(photo)
                try:
                    found = ingredientScanner.ImageToIngredientScanner(
                        path, options)
                except Exception:
                    logging.exception("scanning the ingredient photo failed")
                    found = None
                finally:
                    delete_photo(path)
            st.session_state.scanned = photo_key(photo)
            st.session_state.scan_failed = found is None
            if found is not None:
                st.session_state.have = sorted(found & options)
        if photo:
            if st.session_state.get("scan_failed"):
                st.error("I could not read this photo, try another one.")
            elif st.session_state.get("have"):
                st.success("I can see: " + ", ".join(st.session_state.have))
            else:
                st.warning(
                    "I couldn't recognise any ingredients, try another photo.")


def check_for_danger():
    with st.expander("⚠️ No camera? Check a photo instead"):
        photo = st.file_uploader(
            "Take or upload a photo of what you're cooking",
            type=["jpg", "jpeg", "png"],
            key="danger_photo",
        )
        if photo and st.session_state.get("checked") != photo_key(photo):
            with st.spinner("Checking..."):
                path = save_photo(photo)
                try:
                    st.session_state.issues = warningSystem.CheckForIssues(
                        path)
                    st.session_state.check_failed = False
                except Exception:
                    logging.exception("checking the photo for dangers failed")
                    st.session_state.issues = []
                    st.session_state.check_failed = True
                finally:
                    delete_photo(path)
            st.session_state.checked = photo_key(photo)
            big = [
                warningSystem.Issues[i][1]
                for i, size in st.session_state.issues
                if size == "big"
            ]
            if big:
                speak(" ".join(big))
        if photo:
            for issue, size in st.session_state.get("issues", []):
                message = warningSystem.Issues[issue][1]
                if size == "big":
                    st.error(message)
                else:
                    st.warning(message)
            if st.session_state.get("check_failed"):
                st.error("I could not read this photo, try another one.")
            elif not st.session_state.get("issues"):
                st.success("Everything looks fine.")


def search_recipes(AllRecipes, RecipeKeys):
    """Returns (the names of all recipes that are safe, best match first; the names of those that really match the search)."""
    if "camera_have" in st.session_state:
        st.session_state.have = st.session_state.pop("camera_have")
    scan_ingredients(AllRecipes)
    with st.expander(
        "Search recipes",
        expanded=bool(st.session_state.get("have")
                      or st.session_state.get("have2")),
    ):
        query = st.text_input(
            "Recipe name", placeholder="e.g. chicken", key="query")
        have = st.multiselect(
            "Ingredients I have",
            sorted(getAllItems.getAllIngredient(AllRecipes)),
            key="have",
        )
        avoid = st.multiselect(
            "Allergies to avoid",
            sorted(getAllItems.getAllAllergen(AllRecipes)),
            key="avoid",
        )
        have2 = st.multiselect(
            "Equipment needed",
            sorted(getAllItems.getAllEquipment(AllRecipes)),
            key="have2",
        )

    if not (query or have or avoid or have2):
        return list(RecipeKeys.keys()), []

    clean = searchRecipes.CleanSearchText(query, AllRecipes)
    if clean["Changes"]:
        st.caption(
            "Searching for: "
            + ", ".join(sorted(clean["Text"]))
            + " (fixed "
            + ", ".join(f'"{old}"' for old in clean["Changes"])
            + ")"
        )
    search = {
        "Text": clean["Text"],
        "Ingredient": set(have) | clean["Ingredient"],
        "Allergen": set(avoid),
        "Equipment": set(have2),
    }
    ids = searchRecipes.searchRecipes(search, AllRecipes)
    match_ids = searchRecipes.findMatches(search, AllRecipes)
    # never suggest a recipe that has one of the user's allergies
    avoid_lower = {a.lower() for a in avoid}
    safe = {
        r.get_recipe_id(): r.get_name()
        for r in AllRecipes
        if not avoid_lower & {a.lower() for a in r.get_Allergies()}
    }
    return [safe[i] for i in ids if i in safe], [
        safe[i] for i in match_ids if i in safe
    ]


@st.fragment(run_every=1)
def show_timers():
    for msg in timers.check_timers():
        st.toast(msg)
        speak(msg)
    for TimerId, t in list(timers.Timers.items()):
        left = int(timers.time_left(TimerId))
        c1, c2, c3 = st.columns([3, 1, 1])
        c1.write(f"⏱ {t['name']}: {left // 60:02d}:{left % 60:02d}")
        if c2.button("+1 min", key=f"add{TimerId}"):
            timers.add_time(TimerId, 1, "minutes")
        if c3.button("Cancel", key=f"cancel{TimerId}"):
            timers.cancel_timer(TimerId)


def is_dangerous(text):
    return warningSystem.IsDangerousStep(text)


def duration_label(seconds):
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    parts = []
    if hours:
        parts.append(f"{hours} h")
    if minutes:
        parts.append(f"{minutes} min")
    if secs:
        parts.append(f"{secs} sec")
    return " ".join(parts) or "0 sec"


def suggested_timer(recipe, current):
    """(seconds, label, longest label or None) of the step's timer, or None."""
    total = recipe.GetTotalSteps()
    if total == 0:
        return None
    current = min(current, total - 1)
    text = get_step_text(recipe.Get_step(current))
    if not isinstance(text, str):
        return None
    next_text = None
    if current + 1 < total:
        next_text = get_step_text(recipe.Get_step(current + 1))
    if not isinstance(next_text, str):
        next_text = None
    try:
        found = warningSystem.StepTimerDuration(text, next_text)
    except Exception:
        logging.exception("could not read the time of this step")
        return None
    if not found:
        return None
    low, high = found
    seconds = low if low > 0 else high
    longest = duration_label(high) if high > seconds else None
    return seconds, duration_label(seconds), longest


def start_step_timer(seconds, name, step_key):
    started = st.session_state.setdefault("step_timers_started", set())
    running = any(t["name"] == name for t in timers.Timers.values())
    if step_key in started and running:
        st.toast("The timer of this step is already running.")
        return
    try:
        timers.create_timer(seconds, "seconds", name)
    except ValueError:
        logging.exception("could not start the timer of this step")
        return
    started.add(step_key)


def show_step_warnings(recipe=None, current=0):
    try:
        WarningPanel.Run(st.container(), recipe, current)
    except Exception:
        logging.exception("the warnings of this step could not be shown")


def suggested_timer_button(recipe, current):
    suggestion = suggested_timer(recipe, current)
    if not suggestion:
        return
    seconds, label, longest = suggestion
    name = f"Step {current + 1}"
    step_key = (recipe.get_recipe_id(), current)
    if longest:
        hint = (
            f"The step says {label} to {longest}. "
            "The timer is set for the shorter time, +1 min adds more."
        )
    else:
        hint = "The time is taken from the text of this step."
    st.button(
        f"⏱ Start {label} timer for this step",
        key=f"suggested-timer-{step_key[0]}-{step_key[1]}",
        help=hint,
        on_click=start_step_timer,
        args=(seconds, name, step_key),
    )


def own_timer_controls(current):
    with st.expander("⏱ Set your own timer"):
        c1, c2 = st.columns([1, 1])
        minutes = c1.number_input(
            "Minutes", 1, 180, 5, key="own-timer-minutes",
            label_visibility="collapsed",
        )
        if c2.button("Start timer", key="own-timer-start"):
            timers.create_timer(minutes, "minutes", f"Step {current + 1}")


def step_extras(recipe, current):
    """Warnings and timers of the step, under the step on the cooking page."""
    show_step_warnings(recipe, current)
    suggested_timer_button(recipe, current)
    own_timer_controls(current)
    show_timers()


@st.cache_resource
def get_camera():
    # only the newest frame is kept in memory, nothing is saved
    return {"frame": None, "lock": threading.Lock()}


def latest_frame_path():
    camera = get_camera()
    with camera["lock"]:
        frame = None if camera["frame"] is None else camera["frame"].copy()
    if frame is None:
        return None
    path = os.path.join(tempfile.gettempdir(), "camera_frame.jpg")
    cv2.imwrite(path, frame)
    return path


def forget_vdr_image():
    if not VOICE_AVAILABLE:
        return
    try:
        VDR.clearCurrentImage()
        vdr_path = os.path.join(tempfile.gettempdir(), "vdr_current.jpg")
        if os.path.exists(vdr_path):
            os.remove(vdr_path)
    except Exception:
        logging.exception("could not clear the voice assistant image")


@st.fragment(run_every=5)
def watch_camera():
    path = latest_frame_path()
    if path is None:
        return

    if VOICE_AVAILABLE:
        try:
            vdr_path = os.path.join(tempfile.gettempdir(), "vdr_current.jpg")
            shutil.copyfile(path, vdr_path)
            VDR.SetCurrentImage(vdr_path)
        except Exception:
            logging.exception(
                "could not give the camera photo to the voice assistant")

    try:
        issues = warningSystem.CheckForIssues(path)
    except Exception:
        logging.exception("checking the camera picture failed")
        issues = []
    finally:
        delete_photo(path)

    for issue, size in issues:
        message = warningSystem.Issues[issue][1]
        if size == "big":
            st.error(message)
        else:
            st.warning(message)

    big = [warningSystem.Issues[i][1] for i, size in issues if size == "big"]
    if big and big != st.session_state.get("last_warning"):
        speak(" ".join(big))
    st.session_state.last_warning = big


START_WAIT = 20
PRIME_WAIT = 1


def stream_wanted(name, wanted, playing):
    """
    Should the stream called name be asked to play? One that has not
    started after START_WAIT seconds is not asked again until the person
    presses "Try again", so a blocked microphone or camera does not start
    over and over.
    """
    since = f"{name}_since"
    gave_up = f"{name}_gave_up"
    if not wanted:
        st.session_state.pop(since, None)
        st.session_state.pop(gave_up, None)
        st.session_state.pop(f"{name}_prime", None)
        return False
    if playing:
        st.session_state.pop(since, None)
        return True
    if st.session_state.get(gave_up):
        return False
    started = st.session_state.get(since)
    if started is not None and time.monotonic() - started > START_WAIT:
        st.session_state[gave_up] = True
        return False
    return True


def stream_asked(name, asked, playing):
    """Call it after the stream was drawn: the waiting starts only now."""
    if asked and not playing:
        st.session_state.setdefault(f"{name}_since", time.monotonic())


def stream_start_later(name, asked):
    """
    A stream that was not on the page in the run before has to be drawn
    as stopped first. When it is drawn as playing right away it never
    connects. So the first run gives False and stream_prime_due says
    when to run again.
    """
    drawn_now = st.session_state.setdefault("drawn_now", set())
    fresh = name not in st.session_state.get("drawn_before", set())
    drawn_now.add(name)
    if fresh and asked:
        st.session_state[f"{name}_prime"] = time.monotonic()
        return False
    return asked


def stream_prime_due(name):
    """True once, PRIME_WAIT seconds after a stream was drawn as stopped."""
    armed = st.session_state.get(f"{name}_prime")
    if armed is None or time.monotonic() - armed < PRIME_WAIT:
        return False
    del st.session_state[f"{name}_prime"]
    return True


def stream_overdue(name):
    """True if the stream waited START_WAIT seconds and nobody noticed."""
    started = st.session_state.get(f"{name}_since")
    if started is None or st.session_state.get(f"{name}_gave_up"):
        return False
    return time.monotonic() - started > START_WAIT


def toggle_stream(name, default):
    """on_click of the buttons that switch the microphone or the camera."""
    if st.session_state.get(f"{name}_gave_up"):
        st.session_state[f"{name}_gave_up"] = False
        st.session_state.pop(f"{name}_since", None)
        st.session_state[name] = True
        return
    st.session_state[name] = not st.session_state.get(name, default)


@st.fragment(run_every=1)
def start_watcher(name):
    if stream_overdue(name) or stream_prime_due(name):
        st.rerun()


def scan_camera_ingredients(AllRecipes):
    path = latest_frame_path()
    if not path:
        return
    options = getAllItems.getAllIngredient(AllRecipes)
    try:
        found = ingredientScanner.ImageToIngredientScanner(path, options)
    except Exception:
        logging.exception("scanning the camera picture failed")
        found = None
    finally:
        delete_photo(path)
    if found is None:
        st.error("The scan did not work, please try again.")
    else:
        st.session_state.camera_have = sorted(found & options)
        st.rerun()


def camera_panel(AllRecipes, Scan=True, Container=None):
    """The camera card, in the sidebar unless Container is given."""
    camera = get_camera()
    name = "assistant_camera"

    def on_frame(frame):
        with camera["lock"]:
            camera["frame"] = frame.to_ndarray(format="bgr24")
        return frame

    with (st.sidebar if Container is None else Container):
        AssistantPanel.Css()
        with st.container(key="assistant-camera"):
            AssistantPanel.Title("📷", "Kitchen camera")
            wanted = st.session_state.get(name, False)
            asked = stream_wanted(
                name, wanted, st.session_state.get(f"{name}_playing", False))
            asked = stream_start_later(name, asked)
            live = webrtc_streamer(
                key="live-camera",
                mode=WebRtcMode.SENDRECV,
                video_frame_callback=on_frame,
                media_stream_constraints={
                    "video": UserSettings.camera_constraint(),
                    "audio": False},
                desired_playing_state=asked,
                media_toggle_controls=False,
                rtc_configuration={"iceServers": [
                    {"urls": ["stun:stun.l.google.com:19302"]}]},
            )
            playing = bool(live.state.playing)
            st.session_state[f"{name}_playing"] = playing
            stream_asked(name, asked, playing)
            gave_up = st.session_state.get(f"{name}_gave_up", False)

            if playing:
                AssistantPanel.Pill("Camera on", "hot")
                AssistantPanel.Hint("Nothing is saved or recorded.")
            elif gave_up:
                AssistantPanel.Pill("Camera not available", "bad")
                AssistantPanel.Hint(
                    "Allow the camera in your browser, then try again.")
            elif wanted:
                AssistantPanel.Pill("Starting the camera...", "wait")
            else:
                AssistantPanel.Pill("Camera off", "off")
                AssistantPanel.Hint(
                    "Turn it on to let the assistant see your cooking.")

            if gave_up:
                label = "Try again"
            else:
                label = "Turn camera off" if wanted else "Turn camera on"
            st.button(
                label,
                key="assistant-camera-toggle",
                on_click=toggle_stream,
                args=(name, False),
                use_container_width=True,
            )

            if playing:
                if Scan and st.button("📷 Scan ingredients from camera"):
                    scan_camera_ingredients(AllRecipes)
                watch_camera()
            else:
                with camera["lock"]:
                    camera["frame"] = None
                forget_vdr_image()
                if asked or f"{name}_prime" in st.session_state:
                    start_watcher(name)


def show_step_image(step):
    getter = getattr(step, "getImagePath", None)
    if getter is None:
        return
    try:
        path = getter() or ""
    except Exception:
        path = ""
    if path and os.path.isfile(path):
        try:
            st.image(path, width="stretch")
        except Exception:
            logging.exception("could not show the step image")


def steps_panel(recipe, current):
    total = recipe.GetTotalSteps()
    st.markdown("**STEPS**")
    if total == 0:
        st.info("This recipe has no steps yet.")
        return
    current = min(current, total - 1)
    st.progress((current + 1) / total, text=f"Step {current + 1} of {total}")

    for i in range(max(0, current - 1), min(total, current + 2)):
        text = get_step_text(recipe.Get_step(i))
        warning = " ⚠️" if is_dangerous(text) else ""
        if i == current:
            st.info(f"**Step {i + 1}{warning}**  \n**{clean_text(text)}**")
            show_step_image(recipe.Get_step(i))
        else:
            st.caption(f"Step {i + 1}{warning}: {clean_text(text)}")


def needed_now(recipe, current):
    if recipe.GetTotalSteps() == 0:
        return
    text = str(get_step_text(recipe.Get_step(
        min(current, recipe.GetTotalSteps() - 1))))
    ingredients = re.findall(r"\[([^,\]]+),", text)
    equipment = [e for e in recipe.get_Equipment() if e.lower()
                 in text.lower()]

    st.markdown("**NEEDED NOW**")
    st.caption("Ingredients: " + (", ".join(ingredients) or "nothing new"))
    if equipment:
        st.caption("Equipment: " + ", ".join(equipment))


def open_settings():
    st.session_state.step = 1


def show_load_errors():
    errors = convertRecipesIntoClass.get_load_errors()
    if errors:
        with st.expander(f"⚠️ {len(errors)} recipe(s) could not be loaded"):
            for error in errors:
                st.caption(error)


def open_recipe(recipe_id):
    st.session_state.recipe_choice = st.session_state.AllRecipes[recipe_id].get_name(
    )


@st.fragment(run_every=1)
def voice_listener():
    # checks once a second whether the voice system heard a command
    if not VOICE_AVAILABLE:
        return
    heard = False
    try:
        while VDR.CheckOutputQue():
            item = VDR.GetNextOutputQueElement()
            if item is None:
                break
            st.session_state.setdefault("voice_queue", []).append(item)
            heard = True
    except Exception:
        logging.exception("reading a voice command failed")
    text, tone = assistant_state()
    AssistantPanel.Pill(text, tone)
    name = "assistant_listening"
    if heard or stream_overdue(name) or stream_prime_due(name):
        st.rerun()


def go_to_settings():
    st.session_state.step = 0


def assistant_state():
    """(text, tone) of the status label on top of the assistant card."""
    name = "assistant_listening"
    if not UserSettings.voice_commands_on():
        return "Voice commands are off", "off"
    if not st.session_state.get(name, True):
        return "Paused", "off"
    if st.session_state.get(f"{name}_gave_up"):
        return "No microphone signal", "bad"
    if not st.session_state.get(f"{name}_playing"):
        return "Starting the microphone...", "wait"
    try:
        mode = VDR.GetAssistantMode()
    except Exception:
        mode = "PASSIVE"
    if mode == "ACTIVE":
        return "Listening to you...", "hot"
    return 'Say "Hey cookbook"', "ok"


def voice_panel(Intents=None, Hint=""):
    """
    The assistant card in the sidebar. The microphone goes to the VDR,
    it starts by itself while voice commands are on and the person can
    pause it with the button of the card.
    """
    if not VOICE_AVAILABLE:
        return
    name = "assistant_listening"
    with st.sidebar:
        AssistantPanel.Css()
        with st.container(key="assistant-voice"):
            AssistantPanel.Title("🎙", "Kitchen assistant")
            on = UserSettings.voice_commands_on()
            wanted = on and st.session_state.get(name, True)
            asked = stream_wanted(
                name, wanted, st.session_state.get(f"{name}_playing", False))
            if on:
                asked = stream_start_later(name, asked)
            playing = False
            try:
                if on:
                    VDR.SetInterests(Intents or VOICE_INTENTS)
                    live = VDR.RenderMicrophone(
                        UserSettings.mic_constraint(), Listening=asked)
                    playing = bool(live is not None and live.state.playing)
                if wanted:
                    VDR.PassiveVoiceDetect_Start()
                else:
                    VDR.PassiveVoiceDetect_End()
            except Exception:
                logging.exception("the voice assistant could not start")
                st.session_state.get("drawn_now", set()).discard(name)
                st.caption("Voice commands are not available right now.")
                return
            st.session_state[f"{name}_playing"] = playing
            stream_asked(name, asked, playing)
            voice_listener()

            if on:
                gave_up = st.session_state.get(f"{name}_gave_up", False)
                if gave_up:
                    label = "Try again"
                else:
                    label = "Pause listening" if wanted else "Start listening"
                st.button(
                    label,
                    key="assistant-toggle",
                    on_click=toggle_stream,
                    args=(name, True),
                    use_container_width=True,
                )
                if gave_up:
                    AssistantPanel.Hint(
                        "Allow the microphone in your browser, "
                        "then try again.")
                elif Hint:
                    AssistantPanel.Hint(Hint)
            else:
                AssistantPanel.Hint(
                    "Switch voice commands on in the settings "
                    "(Microphone, Enable voice commands).")
                st.button(
                    "Open settings",
                    key="assistant-settings",
                    on_click=go_to_settings,
                    use_container_width=True,
                )

            if st.session_state.get("voice_last"):
                AssistantPanel.Bubble(
                    st.session_state.voice_last, "Last command")
            if st.session_state.get("voice_help"):
                AssistantPanel.Bubble(
                    st.session_state.voice_help, "Assistant")


def process_voice_commands(AllRecipes, RecipeKeys):
    # applies the commands the listener collected, before any widgets are drawn
    commands = st.session_state.pop("voice_queue", [])
    if not commands:
        return
    names = list(RecipeKeys.keys())
    allergen_lookup = {
        a.lower(): a for a in getAllItems.getAllAllergen(AllRecipes)}
    for intent, info in commands:
        logging.info("voice command: %s -> %s", intent, info)
        st.session_state.voice_last = intent

        if intent == "Go back a step":
            st.session_state.recipe_step = max(
                0, st.session_state.get("recipe_step", 0) - 1
            )

        elif intent == "Go forward a step":
            name = st.session_state.get("recipe") or (
                names[0] if names else None)
            if name in RecipeKeys:
                total = AllRecipes[RecipeKeys[name]].GetTotalSteps()
                st.session_state.recipe_step = min(
                    max(total - 1, 0), st.session_state.get("recipe_step", 0) + 1
                )

        elif intent == "List of allergens":
            if info:
                chosen = set(st.session_state.get("avoid", []))
                for allergen in info:
                    real = allergen_lookup.get(str(allergen).lower())
                    if real:
                        chosen.add(real)
                st.session_state.avoid = sorted(chosen)

        elif intent == "Select a recipe":
            if info and info in RecipeKeys:
                # applied later, once we know which recipes are in the list
                st.session_state.recipe_choice_request = info

        elif intent == "Needing help with the recepy":
            if info:
                st.session_state.voice_help = str(info)
                try:
                    speak(str(info))
                except Exception:
                    logging.exception("could not read the help out loud")


def format_amount(value):
    # 2.0 -> "2", 2.5 -> "2.5", 0.33 -> "0.33"
    rounded = round(value, 2)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(int(round(rounded)))
    return f"{rounded:g}"


def servings_panel(recipe):
    # lets the user change the number of servings and scales the ingredients
    ingredients = recipe.Get_Ingredients()
    if not ingredients:
        return

    base = recipe.getNumberOfServings() or 1
    if base <= 0:
        base = 1

    key = f"servings_{recipe.get_recipe_id()}"
    servings = st.number_input(
        "Servings",
        min_value=1,
        max_value=50,
        value=int(base),
        step=1,
        key=key,
    )
    factor = servings / base

    st.markdown("**INGREDIENTS**")
    for ing in ingredients:
        try:
            name = ing.getIngredient()
            amount = format_amount(ing.getQuantity() * factor)
            unit = ing.getUnit()
        except Exception:
            logging.exception("could not read an ingredient")
            continue
        parts = [amount] + ([unit] if unit else []) + [name]
        st.caption("- " + " ".join(parts))

    if servings != base:
        st.caption(f"Scaled from {int(base)} serving(s).")


def cookbook_page():
    st.title("Your Cookbook")
    st.button("⚙ Settings", key="open-settings", on_click=open_settings)
    show_load_errors()

    AllRecipes = st.session_state.AllRecipes
    RecipeKeys = st.session_state.RecipeKeys

    if not RecipeKeys:
        st.info("No recipes are currently available.")
        return

    # act on anything the user said out loud, then show the microphone
    process_voice_commands(AllRecipes, RecipeKeys)
    voice_panel()

    st.subheader("Your available recipes")
    options, matched = search_recipes(AllRecipes, RecipeKeys)
    if not options:
        st.warning("No recipes match your search.")
        return

    if st.session_state.get("options_seen") != options:
        st.session_state.options_seen = options
        st.session_state.recipe_choice = options[0]

    # a spoken "open the ... recipe" wins, as long as that recipe is in the list
    spoken_choice = st.session_state.pop("recipe_choice_request", None)
    if spoken_choice in options:
        st.session_state.recipe_choice = spoken_choice
    # never let the dropdown hold a recipe that is not in the list (prevents a crash)
    if st.session_state.get("recipe_choice") not in options:
        st.session_state.recipe_choice = options[0]

    if (
        st.session_state.get("query")
        or st.session_state.get("have")
        or st.session_state.get("avoid")
        or st.session_state.get("have2")
    ):
        st.subheader("Search results")
        searched = (
            st.session_state.get("query")
            or st.session_state.get("have")
            or st.session_state.get("have2")
        )
        if searched and not matched:
            st.info(
                "No recipe matches your search. These are all the recipes you can cook:"
            )
        shown = matched if matched else options
        RecipeResults.DisplayRecipes(
            [RecipeKeys[name] for name in shown],
            AllRecipes,
            OnOpen=open_recipe,
            Ranked=bool(matched),
        )
        st.divider()

    selected_recipe = st.selectbox(
        "Choose a recipe:", options, key="recipe_choice")

    if st.session_state.get("recipe") != selected_recipe:
        st.session_state.recipe = selected_recipe
        st.session_state.recipe_step = 0
    recipe = AllRecipes[RecipeKeys[selected_recipe]]
    total = recipe.GetTotalSteps()
    current = min(st.session_state.recipe_step, max(total - 1, 0))

    # tell the voice assistant which recipe and step we are on, so spoken help is in context
    if VOICE_AVAILABLE:
        try:
            VDR.setRecepeyAndStep(recipe.get_recipe_id(), current)
        except Exception:
            logging.exception(
                "could not set the voice assistant recipe context")

    avoid = st.session_state.get("avoid", [])
    if avoid:
        chips = "".join(f'<span class="chip">{a}</span>' for a in avoid)
        st.markdown("Allergies: " + chips, unsafe_allow_html=True)

    st.divider()
    st.subheader(selected_recipe)

    with st.expander("🍽️ Ingredients & servings", expanded=False):
        servings_panel(recipe)

    left, right = st.columns([3, 2])
    with left:
        camera_panel(AllRecipes)
    with right:
        steps_panel(recipe, current)
        needed_now(recipe, current)
        show_step_warnings()

    st.divider()
    c1, c2, c3 = st.columns([2, 1, 1])
    if c1.button("🔊 Read current step aloud", disabled=total == 0):
        say = clean_text(get_step_text(recipe.Get_step(current)))
        speak(say)
    minutes = c2.number_input("Minutes", 1, 180, 5,
                              label_visibility="collapsed")
    if c3.button("⏱ Start timer"):
        timers.create_timer(minutes, "minutes", f"Step {current + 1}")

    suggested_timer_button(recipe, current)
    show_timers()
    check_for_danger()

    st.divider()
    if st.button("Back", key="back-button"):
        if current > 0:
            st.session_state.recipe_step -= 1
        st.rerun()

    if st.button("Next step", key="next-button"):
        if current < recipe.GetTotalSteps() - 1:
            st.session_state.recipe_step += 1
        st.rerun()


# Page 0: ingredients, allergens and kitchen equipment

ALLERGEN_INFO = {
    "egg": "Eggs and mayonnaise",
    "gluten": "Wheat, rye, barley and oats",
    "milk": "Milk, cheese, butter, cream and yoghurt",
    "soy": "Soy sauce, tofu and edamame",
    "wheat": "Bread, flour, pasta and cereals",
}


def recipe_options():
    # get ingredients, allergens and equipment from the recipes
    recipes = st.session_state.AllRecipes
    ingredients = sorted(getAllItems.getAllIngredient(recipes))
    allergens = sorted(getAllItems.getAllAllergen(recipes))
    equipment = sorted(getAllItems.getAllEquipment(recipes))
    return ingredients, allergens, equipment


def checkbox_grid(store, options, helps=None, on_change=None):
    """Show choices as checkboxes in three columns."""
    saved = st.session_state.setdefault(store, set())
    columns = st.columns(3)

    for i, name in enumerate(options):
        key = f"{store}_{name}"

        if key not in st.session_state:
            st.session_state[key] = name in saved

        with columns[i % 3]:
            st.checkbox(
                name,
                key=key,
                help=(helps or {}).get(name),
                on_change=on_change,
                args=(name,) if on_change else None,
            )

    st.session_state[store] = {
        name for name in options if st.session_state[f"{store}_{name}"]
    }


def process_voice_commands_requirements(ingredients, allergens, equipment):
    # voice commands for page 0, applied before the checkboxes are drawn
    commands = st.session_state.pop("voice_queue", [])
    ingredient_lookup = {i.strip().lower(): i for i in ingredients}
    allergen_lookup = {a.strip().lower(): a for a in allergens}
    equipment_lookup = {e.strip().lower(): e for e in equipment}
    for intent, info in commands:
        logging.info(
            "voice command (requirements page): %s -> %s", intent, info)
        st.session_state.voice_last = intent

        if intent == "List of ingredients" and info:
            for item in info:
                real = ingredient_lookup.get(str(item).strip().lower())
                if real:
                    st.session_state[f"selected_ingredients_{real}"] = True

        elif intent == "List of allergens" and info:
            for item in info:
                real = allergen_lookup.get(str(item).strip().lower())
                if real:
                    st.session_state[f"allergens_{real}"] = True

        elif intent == "List of kitchen equipment" and info:
            for item in info:
                real = equipment_lookup.get(str(item).strip().lower())
                if real:
                    st.session_state[f"equipment_{real}"] = True

        elif intent == "Search for a recipe":
            if info and str(info).strip():
                st.session_state.voice_go_search = str(info).strip()

        elif intent == "Clear the search":
            untick(("selected_ingredients", "equipment"))
            for key in SCAN_KEYS:
                st.session_state.pop(key, None)

        elif intent == "Go forward a step":
            st.session_state.voice_go_next = True

        elif intent == "Go back a step":
            st.session_state.voice_go_back = True


def requirements_page():
    st.title("Ingredients and Allergen Requirements")
    ingredients, allergens, equipment = recipe_options()

    # act on anything the user said out loud, then show the microphone
    process_voice_commands_requirements(ingredients, allergens, equipment)
    if st.session_state.pop("voice_go_back", False):
        st.session_state.pop("voice_go_search", None)
        st.session_state.step = max(0, st.session_state.step - 1)
        st.rerun()
    voice_panel(
        VOICE_INTENTS,
        'Try: "I have rice and eggs", "I am allergic to milk", '
        '"find pasta", "clear the search" or "go forward a step".',
    )

    st.write(
        "Choose the ingredients you already have, and tick any allergens you need to avoid.")

    st.subheader("Ingredients I have")
    checkbox_grid("selected_ingredients", ingredients)

    # Send the selected ingredients to the cookbook's recipe search
    st.session_state.have = sorted(st.session_state.selected_ingredients)

    # Allergens the user needs to avoid
    st.subheader("Allergens to avoid")
    st.caption(
        "Tick any allergens you need to avoid. Hover over a checkbox for more information.")
    helps = {allergen: ALLERGEN_INFO.get(
        allergen.strip().lower()) for allergen in allergens}
    checkbox_grid("allergens", allergens, helps=helps)

    # Send selected allergies to the cookbook's allergy filter
    st.session_state.avoid = sorted(st.session_state.allergens)

    # Kitchen equipment
    st.subheader("Kitchen equipment")
    st.caption("Tick the equipment you have available.")
    checkbox_grid("equipment", equipment)
    # Send selected equipment on (not used by the cookbook yet)
    st.session_state.have2 = sorted(st.session_state.equipment)

    # spoken "find ...": move on with the name, once the ticks are saved
    spoken_name = st.session_state.pop("voice_go_search", None)
    if spoken_name:
        st.session_state.voice_queue = [("Search for a recipe", spoken_name)]
        next_page()
        st.rerun()

    # spoken "go forward a step": move on once the ticked boxes are saved
    if st.session_state.pop("voice_go_next", False):
        next_page()
        st.rerun()

    st.divider()
    back, skip, nxt = st.columns(3)
    if back.button("Back", key="back-button"):
        st.session_state.step -= 1
        st.rerun()

    skip.button(
        "Skip",
        key="skip-button",
        type="tertiary",
        on_click=skip_requirements,
    )

    if nxt.button("Next", key="next-button"):
        next_page()
        st.rerun()


def untick(stores):
    """Forgets the ticks of the given checkbox groups of this page."""
    for store in stores:
        st.session_state[store] = set()
        for key in list(st.session_state.keys()):
            if key.startswith(f"{store}_"):
                st.session_state[key] = False
    if "selected_ingredients" in stores:
        st.session_state.have = []
    if "allergens" in stores:
        st.session_state.avoid = []
    if "equipment" in stores:
        st.session_state.have2 = []


def skip_requirements():
    """
    on_click of Skip: forget every tick of this page and go on, so the
    results are not filtered and Back shows an empty page.
    """
    untick(("selected_ingredients", "allergens", "equipment"))
    next_page()


def find_recipe(recipe_id):
    for recipe in convertRecipesIntoClass.get_recipes():
        if recipe.get_recipe_id() == recipe_id:
            return recipe
    return None


def avoided_allergens():
    return tuple(sorted(st.session_state.get("avoid", [])))


def allergens_to_avoid(recipe_id):
    """The allergens of a recipe that the user avoids, [] if it is safe."""
    recipe = find_recipe(recipe_id)
    if recipe is None:
        return []
    return RecipeResults.FindAllergens(recipe, avoided_allergens())


def refuse_recipe(name, allergens):
    """Tells the user why a spoken recipe is not opened."""
    notice = (
        f"{name} was not opened: it has {', '.join(allergens)}, "
        "which you chose to avoid."
    )
    st.session_state.results_notice = (notice, avoided_allergens())
    try:
        speak(notice)
    except Exception:
        logging.exception("could not read the allergy notice out loud")


def add_spoken_items(key, options, info):
    """Adds what was said to a filter of the results page."""
    if isinstance(info, str):
        info = [info]
    lookup = {o.strip().lower(): o for o in options}
    chosen = set(st.session_state.get(key, []))
    for item in info or []:
        real = lookup.get(str(item).strip().lower())
        if real:
            chosen.add(real)
    st.session_state[key] = sorted(chosen)


def process_voice_commands_results():
    """Spoken commands of the results page, applied before it is drawn."""
    commands = st.session_state.pop("voice_queue", [])
    names = st.session_state.get("RecipeKeys", {})
    if commands:
        st.session_state.pop("results_notice", None)
    for intent, info in commands:
        logging.info("voice command (results page): %s -> %s", intent, info)
        st.session_state.voice_last = intent
        if intent == "Go back a step":
            st.session_state.step = 1
        elif intent == "Select a recipe" and info in names:
            allergens = allergens_to_avoid(names[info])
            if allergens:
                refuse_recipe(info, allergens)
            else:
                st.session_state.recipeID = names[info]
                st.session_state.step = 3
        elif intent == "Search for a recipe":
            if info and str(info).strip():
                st.session_state.results_query = str(info).strip()
        elif intent == "Clear the search":
            st.session_state.results_query = ""
            st.session_state.have = []
            st.session_state.have2 = []
            for key in SCAN_KEYS:
                st.session_state.pop(key, None)
        elif intent in RESULTS_FILTERS and info:
            key, position = RESULTS_FILTERS[intent]
            add_spoken_items(key, recipe_options()[position], info)


def results_back_button():
    st.divider()
    back_col, _ = st.columns([1, 8])
    with back_col:
        st.button(
            "< Back",
            key="results-back",
            use_container_width=True,
            on_click=ShowRecepy.GoBackOneStep,
        )


def results_page():
    restore_filters()
    process_voice_commands_results()
    save_filters()
    if st.session_state.step != 2:
        st.rerun()
    voice_panel(
        RESULTS_INTENTS,
        'Try: "find pasta", "I have eggs", "I am allergic to milk", '
        '"open" and the name of a recipe, or "go back a step".',
    )

    notice = st.session_state.get("results_notice")
    if notice and notice[1] == avoided_allergens():
        st.warning(notice[0])

    Opened = RecipeResults._Demo()

    if Opened is not None:
        st.session_state.pop("results_notice", None)
        st.session_state.recipeID = Opened
        st.session_state.step = 3
        st.rerun()

    results_back_button()


def process_voice_commands_cooking(recipe):
    """Spoken commands of the cooking page, applied before it is drawn."""
    commands = st.session_state.pop("voice_queue", [])
    recipe_id = recipe.get_recipe_id()
    confirmed = f"recipe_{recipe_id}_servings_confirmed"
    step_key = f"recipe_{recipe_id}_current_step"
    last = max(recipe.GetTotalSteps() - 1, 0)
    for intent, info in commands:
        logging.info("voice command (cooking page): %s -> %s", intent, info)
        st.session_state.voice_last = intent
        current = st.session_state.get(step_key, 0)

        if intent == "Go back a step":
            if not st.session_state.get(confirmed):
                st.session_state.step = 2
            elif current == 0:
                st.session_state[confirmed] = False
            else:
                st.session_state[step_key] = current - 1

        elif intent == "Go forward a step":
            if st.session_state.get(confirmed):
                st.session_state[step_key] = min(last, current + 1)
            else:
                st.session_state[confirmed] = True
                st.session_state[step_key] = 0

        elif intent == "Needing help with the recepy" and info:
            st.session_state.voice_help = str(info)
            try:
                speak(str(info))
            except Exception:
                logging.exception("could not read the help out loud")


def tell_vdr_the_step(recipe):
    """Lets the voice assistant know the recipe and step, for its help."""
    if not VOICE_AVAILABLE:
        return
    step_key = f"recipe_{recipe.get_recipe_id()}_current_step"
    current = st.session_state.get(step_key, 0)
    servings = st.session_state.get(
        f"recipe_{recipe.get_recipe_id()}_servings")
    try:
        VDR.setRecepeyAndStep(recipe.get_recipe_id(), current, servings)
    except Exception:
        logging.exception("could not set the voice assistant recipe context")
    st.session_state.cooking_context = True


def leave_cooking_page():
    """Switches the camera off and clears what the VDR knows about it."""
    if not st.session_state.pop("cooking_context", False):
        return
    st.session_state.assistant_camera = False
    forget_vdr_image()
    if VOICE_AVAILABLE:
        try:
            VDR.clearRecepeyAndStep()
        except Exception:
            logging.exception("could not clear the voice assistant context")


def cooking_page():
    recipe = find_recipe(st.session_state.recipeID)
    if recipe is None:
        ShowRecepy.DisplayUI(st.session_state.recipeID)
        return

    process_voice_commands_cooking(recipe)
    if st.session_state.step != 3:
        st.rerun()
    voice_panel(
        COOKING_INTENTS,
        'Try: "go forward a step", "go back a step" or ask for help.',
    )
    camera_panel(st.session_state.AllRecipes, Scan=False)
    tell_vdr_the_step(recipe)
    ShowRecepy.DisplayUI(st.session_state.recipeID, extras=step_extras)


FILTER_KEYS = ("results_query", "have", "avoid", "have2")


def track_filters():
    """Notes that the cooking page was shown, so the filters come back."""
    step = st.session_state.get("step")
    if step == 3:
        st.session_state.filters_away = True
    elif step != 2:
        st.session_state.pop("filters_away", None)


def restore_filters():
    """Puts the filters of the results page back after a recipe was shown."""
    if not st.session_state.pop("filters_away", False):
        return
    saved = st.session_state.get("saved_filters", {})
    for key in FILTER_KEYS:
        if key in saved:
            st.session_state[key] = saved[key]


def save_filters():
    st.session_state.saved_filters = {
        key: st.session_state[key]
        for key in FILTER_KEYS
        if key in st.session_state
    }


def main():

    if "step" not in st.session_state:
        st.session_state.step = 0

    if "recipeID" not in st.session_state:
        st.session_state.recipeID = None

    add_css()
    track_filters()

    st.session_state.drawn_before = st.session_state.get("drawn_now", set())
    st.session_state.drawn_now = set()

    if st.session_state.step != 2:
        st.session_state.pop("results_notice", None)

    if st.session_state.step != 3:
        leave_cooking_page()

    if st.session_state.step == 0:
        UserSettings.page(Current=1, Total=2)

    elif st.session_state.step == 1:
        requirements_page()

    elif st.session_state.step == 2:
        results_page()

    elif st.session_state.step == 3:
        cooking_page()
