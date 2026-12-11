import logging
import streamlit as st
import os
import re
import tempfile
import Tools.searchRecipes as searchRecipes
import Tools.getAllItems as getAllItems
import Tools.timers as timers
import Tools.textToSpeech as textToSpeech
import Tools.ingredientScanner as ingredientScanner
import Tools.warningSystem as warningSystem
import UI.RecipeResults as RecipeResults
import threading
import cv2
from streamlit_webrtc import webrtc_streamer, WebRtcMode
import UI.UserSettings as UserSettings
import convertRecipesIntoClass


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
    .st-key-next-button {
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
    # tells two uploads apart, also when both have the same file name (a phone names every photo the same)
    return getattr(photo, "file_id", None) or (photo.name, photo.size)


def save_photo(photo):
    # a file of its own for every upload: the name from the user is never used as a path, uploads can not overwrite each other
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
                    found = ingredientScanner.ImageToIngredientScanner(path, options)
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
                st.warning("I couldn't recognise any ingredients, try another photo.")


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
                    st.session_state.issues = warningSystem.CheckForIssues(path)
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
                textToSpeech.PlayAudio(textToSpeech.TextToSpeech(" ".join(big)))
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
    with st.expander("Search recipes", expanded=bool(st.session_state.get("have"))):
        query = st.text_input("Recipe name", placeholder="e.g. chicken", key="query")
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

    if not (query or have or avoid):
        return list(RecipeKeys.keys()), []

    # "eggs" and "omlet" are fixed to "egg" and "omelette", every word is searched on its own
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
    return [safe[i] for i in ids if i in safe], [safe[i] for i in match_ids if i in safe]


@st.fragment(run_every=1)
def show_timers():
    for msg in timers.check_timers():
        st.toast(msg)
        textToSpeech.PlayAudio(textToSpeech.TextToSpeech(msg))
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


@st.fragment(run_every=5)
def watch_camera():
    path = latest_frame_path()
    if path is None:
        return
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
        textToSpeech.PlayAudio(textToSpeech.TextToSpeech(" ".join(big)))
    st.session_state.last_warning = big


def camera_panel(AllRecipes):
    camera = get_camera()

    def on_frame(frame):
        with camera["lock"]:
            camera["frame"] = frame.to_ndarray(format="bgr24")
        return frame

    live = webrtc_streamer(
        key="live-camera",
        mode=WebRtcMode.SENDRECV,
        video_frame_callback=on_frame,
        media_stream_constraints={"video": True, "audio": False},
        rtc_configuration={"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]},
    )

    if live.state.playing:
        st.markdown(
            '<span class="camera-on">🔴 Camera on</span> · nothing is saved',
            unsafe_allow_html=True,
        )
        if st.button("📷 Scan ingredients from camera"):
            path = latest_frame_path()
            if path:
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
        watch_camera()
    else:
        with camera["lock"]:
            camera["frame"] = None
        st.caption("Camera off. Press START to let the assistant see your cooking.")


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
        else:
            st.caption(f"Step {i + 1}{warning}: {clean_text(text)}")


def needed_now(recipe, current):
    if recipe.GetTotalSteps() == 0:
        return
    text = str(get_step_text(recipe.Get_step(min(current, recipe.GetTotalSteps() - 1))))
    ingredients = re.findall(r"\[([^,\]]+),", text)
    equipment = [e for e in recipe.get_Equipment() if e.lower() in text.lower()]

    st.markdown("**NEEDED NOW**")
    st.caption("Ingredients: " + (", ".join(ingredients) or "nothing new"))
    if equipment:
        st.caption("Equipment: " + ", ".join(equipment))

def open_settings():
    # back to the settings page (microphone, speaker, camera)
    st.session_state.step = 1


def show_load_errors():
    errors = convertRecipesIntoClass.get_load_errors()
    if errors:
        with st.expander(f"⚠️ {len(errors)} recipe(s) could not be loaded"):
            for error in errors:
                st.caption(error)


def open_recipe(recipe_id):
    # runs when "Open this recipe" is pressed, before the page runs again
    st.session_state.recipe_choice = st.session_state.AllRecipes[recipe_id].get_name()

def cookbook_page():
    st.title("Your Cookbook")
    st.button("⚙ Settings", key="open-settings", on_click=open_settings)
    show_load_errors()

    AllRecipes = st.session_state.AllRecipes
    RecipeKeys = st.session_state.RecipeKeys

    if not RecipeKeys:
        st.info("No recipes are currently available.")
        return

    st.subheader("Your available recipes")
    options, matched = search_recipes(AllRecipes, RecipeKeys)
    if not options:
        st.warning("No recipes match your search.")
        return
    
    # a new search starts on the best match again
    if st.session_state.get("options_seen") != options:
        st.session_state.options_seen = options
        st.session_state.recipe_choice = options[0]

    # the recipes of the search, best match first
    if st.session_state.get("query") or st.session_state.get("have") or st.session_state.get("avoid"):
        st.subheader("Search results")
        searched = st.session_state.get("query") or st.session_state.get("have")
        if searched and not matched:
            st.info("No recipe matches your search. These are all the recipes you can cook:")
        shown = matched if matched else options
        # only a real search has a "best match"; nothing found, or only allergies picked, is just a list
        RecipeResults.DisplayRecipes(
            [RecipeKeys[name] for name in shown], AllRecipes, OnOpen=open_recipe, Ranked=bool(matched)
        )
        st.divider()

    selected_recipe = st.selectbox("Choose a recipe:", options, key="recipe_choice")

    if st.session_state.get("recipe") != selected_recipe:
        st.session_state.recipe = selected_recipe
        st.session_state.recipe_step = 0
    recipe = AllRecipes[RecipeKeys[selected_recipe]]
    total = recipe.GetTotalSteps()
    current = min(st.session_state.recipe_step, max(total - 1, 0))

    avoid = st.session_state.get("avoid", [])
    if avoid:
        chips = "".join(f'<span class="chip">{a}</span>' for a in avoid)
        st.markdown("Allergies: " + chips, unsafe_allow_html=True)

    st.divider()
    st.subheader(selected_recipe)

    left, right = st.columns([3, 2])
    with left:
        camera_panel(AllRecipes)
    with right:
        steps_panel(recipe, current)
        needed_now(recipe, current)

    st.divider()
    c1, c2, c3 = st.columns([2, 1, 1])
    if c1.button("🔊 Read current step aloud", disabled=total == 0):
        say = clean_text(get_step_text(recipe.Get_step(current)))
        textToSpeech.PlayAudio(textToSpeech.TextToSpeech(say))
    minutes = c2.number_input("Minutes", 1, 180, 5, label_visibility="collapsed")
    if c3.button("⏱ Start timer"):
        timers.create_timer(minutes, "minutes", f"Step {current + 1}")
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


def main():

    if "step" not in st.session_state:
        st.session_state.step = 1

    add_css()

    if st.session_state.step == 1:
        UserSettings.page(Current=1, Total=2)
    elif st.session_state.step == 2:
        cookbook_page()
