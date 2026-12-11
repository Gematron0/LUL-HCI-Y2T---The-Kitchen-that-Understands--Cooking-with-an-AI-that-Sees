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
import threading
import cv2
from streamlit_webrtc import webrtc_streamer, WebRtcMode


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


def save_photo(photo):
    path = os.path.join(tempfile.gettempdir(), photo.name)
    with open(path, "wb") as f:
        f.write(photo.getbuffer())
    return path


def scan_ingredients(AllRecipes):
    with st.expander("📷 Scan my ingredients"):
        photo = st.file_uploader(
            "Take or upload a photo of your ingredients",
            type=["jpg", "jpeg", "png"],
            key="ingredient_photo",
        )
        if photo and st.session_state.get("scanned") != photo.name:
            with st.spinner("Looking at your ingredients..."):
                options = getAllItems.getAllIngredient(AllRecipes)
                found = ingredientScanner.ImageToIngredientScanner(
                    save_photo(photo), options
                )
            st.session_state.scanned = photo.name
            st.session_state.have = sorted(found & options)
        if photo:
            if st.session_state.get("have"):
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
        if photo and st.session_state.get("checked") != photo.name:
            with st.spinner("Checking..."):
                st.session_state.issues = warningSystem.CheckForIssues(
                    save_photo(photo)
                )
            st.session_state.checked = photo.name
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
            if not st.session_state.get("issues"):
                st.success("Everything looks fine.")


def search_recipes(AllRecipes, RecipeKeys):
    if "camera_have" in st.session_state:
        st.session_state.have = st.session_state.pop("camera_have")
    scan_ingredients(AllRecipes)
    with st.expander("Search recipes", expanded=bool(st.session_state.get("have") or st.session_state.get("avoid") or st.session_state.get("have2") )):
        query = st.text_input("Recipe name", placeholder="e.g. chicken")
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
        have2 = st.multiselect( "Equipment needed", sorted(getAllItems.getAllEquipment(AllRecipes)),key="have2",)

    if not (query or have or avoid or have2):
        return list(RecipeKeys.keys())

    search = {
        "Text": {query} if query else set(),
        "Ingredient": set(have),
        "Allergen": set(avoid),
        "Equipment": set(have2),
    }
    ids = searchRecipes.searchRecipes(search, AllRecipes)
    # never suggest a recipe that has one of the user's allergies
    avoid_lower = {a.lower() for a in avoid}
    safe = {
        r.get_recipe_id(): r.get_name()
        for r in AllRecipes
        if not avoid_lower & {a.lower() for a in r.get_Allergies()}
    }
    return [safe[i] for i in ids if i in safe]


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


DANGER_WORDS = ["boil", "hot", "oil", "oven", "knife", "cut", "fry", "burn", "steam"]


def is_dangerous(text):
    return any(word in str(text).lower() for word in DANGER_WORDS)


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
    issues = warningSystem.CheckForIssues(path)
    os.remove(path)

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
                st.session_state.camera_have = sorted(
                    ingredientScanner.ImageToIngredientScanner(path, options) & options
                )
                os.remove(path)
                st.rerun()
        watch_camera()
    else:
        with camera["lock"]:
            camera["frame"] = None
        st.caption("Camera off. Press START to let the assistant see your cooking.")


def steps_panel(recipe, current):
    total = recipe.GetTotalSteps()
    st.markdown("**STEPS**")
    st.progress((current + 1) / total, text=f"Step {current + 1} of {total}")

    for i in range(max(0, current - 1), min(total, current + 2)):
        text = get_step_text(recipe.Get_step(i))
        warning = " ⚠️" if is_dangerous(text) else ""
        if i == current:
            st.info(f"**Step {i + 1}{warning}**  \n**{clean_text(text)}**")
        else:
            st.caption(f"Step {i + 1}{warning}: {clean_text(text)}")


def needed_now(recipe, current):
    text = str(get_step_text(recipe.Get_step(current)))
    ingredients = re.findall(r"\[([^,\]]+),", text)
    equipment = [e for e in recipe.get_Equipment() if e.lower() in text.lower()]

    st.markdown("**NEEDED NOW**")
    st.caption("Ingredients: " + (", ".join(ingredients) or "nothing new"))
    if equipment:
        st.caption("Equipment: " + ", ".join(equipment))


#page 0 ingredients, allergens and kitchen equipment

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
            st.checkbox(name,key=key, help=(helps or {}).get(name), on_change=on_change,args=(name,) if on_change else None,)

    st.session_state[store] = {
        name for name in options if st.session_state[f"{store}_{name}"]
    }


def requirements_page():
    st.title("Ingredients and Allergen Requirements")
    ingredients, allergens, equipment = recipe_options()

    st.write("Choose the ingredients you already have, and tick any allergens you need to avoid.")


    st.subheader("Ingredients I have")
    checkbox_grid("selected_ingredients", ingredients)

    # Send the selected ingredients to the cookbook's recipe search
    st.session_state.have = sorted(st.session_state.selected_ingredients)

    # Allergens the user needs to avoid
    st.subheader("Allergens to avoid")
    st.caption("Tick any allergens you need to avoid. Hover over a checkbox for more information.")
    helps = {
        allergen: ALLERGEN_INFO.get(allergen.strip().lower())
        for allergen in allergens
    }
    checkbox_grid("allergens", allergens, helps=helps)

    # Send selected allergies to the cookbook's allergy filter
    st.session_state.avoid = sorted(st.session_state.allergens)

    # Kitchen equipment 
    st.subheader("Kitchen equipment")
    st.caption("Tick the equipment you have available.")
    checkbox_grid("equipment", equipment)
    # Send selected equipment to the cookbook's allergy filter
    st.session_state.have2 = sorted(st.session_state.equipment)
    st.divider()
    skip, nxt  = st.columns(2)

    if skip.button("Skip", key="back-button", type="tertiary"):
        st.session_state.avoid = []
        st.session_state.have = []
        st.session_state.have2 = []
        next_page()
        st.rerun()

    if nxt.button("Next", key="next-button"):
        next_page()
        st.rerun()




#page 1 cookbook

def cookbook_page():
    st.title("Your Cookbook")

    AllRecipes = st.session_state.AllRecipes
    RecipeKeys = st.session_state.RecipeKeys

    if not RecipeKeys:
        st.info("No recipes are currently available.")
        return

    st.subheader("Your available recipes")
    options = search_recipes(AllRecipes, RecipeKeys)
    if not options:
        st.warning("No recipes match your search.")
        return
    selected_recipe = st.selectbox("Choose a recipe:", options)

    if st.session_state.get("recipe") != selected_recipe:
        st.session_state.recipe = selected_recipe
        st.session_state.recipe_step = 0
    current = st.session_state.recipe_step
    recipe = AllRecipes[RecipeKeys[selected_recipe]]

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
    if c1.button("🔊 Read current step aloud"):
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
        st.session_state.step = 0

    add_css()

    if st.session_state.step == 0:
        requirements_page()
    elif st.session_state.step == 1:
        cookbook_page()
