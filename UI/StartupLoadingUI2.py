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


def add_css():

    st.markdown("""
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

    </style>
    """, unsafe_allow_html=True)

def start_loading(app_ui):
    add_css()
    placeholder= app_ui.empty()
    with placeholder.container():
       st.title("Voice Assistant AI Cooker")
       st.header("Setting things up")

       _, middle,_ = st.columns([1,2,1])

       with middle:
          master_bar = st.progress(0, text="Please wait while we complete some final checks")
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
        photo = st.file_uploader("Take or upload a photo of your ingredients", type=["jpg", "jpeg", "png"], key="ingredient_photo")
        if photo and st.session_state.get("scanned") != photo.name:
            with st.spinner("Looking at your ingredients..."):
                options = getAllItems.getAllIngredient(AllRecipes)
                found = ingredientScanner.ImageToIngredientScanner(save_photo(photo), options)
            st.session_state.scanned = photo.name
            st.session_state.have = sorted(found & options)
        if photo:
            if st.session_state.get("have"):
                st.success("I can see: " + ", ".join(st.session_state.have))
            else:
                st.warning("I couldn't recognise any ingredients, try another photo.")


def check_for_danger():
    with st.expander("⚠️ Check my cooking"):
        photo = st.file_uploader("Take or upload a photo of what you're cooking", type=["jpg", "jpeg", "png"], key="danger_photo")
        if photo and st.session_state.get("checked") != photo.name:
            with st.spinner("Checking..."):
                st.session_state.issues = warningSystem.CheckForIssues(save_photo(photo))
            st.session_state.checked = photo.name
            big = [warningSystem.Issues[i][1] for i, size in st.session_state.issues if size == "big"]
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
    scan_ingredients(AllRecipes)
    with st.expander("Search recipes", expanded=bool(st.session_state.get("have"))):
        query = st.text_input("Recipe name", placeholder="e.g. chicken")
        have = st.multiselect("Ingredients I have", sorted(getAllItems.getAllIngredient(AllRecipes)), key="have")
        avoid = st.multiselect("Allergies to avoid", sorted(getAllItems.getAllAllergen(AllRecipes)))

    if not (query or have or avoid):
        return list(RecipeKeys.keys())

    search = {"Text": {query} if query else set(), "Ingredient": set(have), "Allergen": set(avoid)}
    ids = searchRecipes.searchRecipes(search, AllRecipes)
    names = {r.get_recipe_id(): r.get_name() for r in AllRecipes}
    return [names[i] for i in ids if i in names]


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


def cookbook_page():
 st.title("Your Cookbook")

 AllRecipes = st.session_state.AllRecipes
 RecipeKeys = st.session_state.RecipeKeys

 if not RecipeKeys:
     st.info("No recipes are currently available.")

 else:
     st.subheader("Your available recipes")
     options = search_recipes(AllRecipes, RecipeKeys)
     if not options:
         st.warning("No recipes match your search.")
     selected_recipe = st.selectbox("Choose a recipe:", options)

     if st.session_state.get("recipe") != selected_recipe:
         st.session_state.recipe = selected_recipe
         st.session_state.recipe_step = 0
     current = st.session_state.recipe_step

     if selected_recipe:
         try:
             recipe = AllRecipes[RecipeKeys[selected_recipe]]

             st.subheader(selected_recipe)

             total_steps = recipe.GetTotalSteps()

             st.write(f"Total steps: {total_steps}")

             st.divider()

             st.subheader("Instructions")

             for step_number in range(total_steps): 
                 step = recipe.Get_step(step_number)
                 title = str(step.getStepTitle())
                 if title.lower().startswith("step"):
                     heading = title
                 else:
                     heading = f"Step {step_number + 1}: {title}"
                 text = get_step_text(step)
                 if step_number == current:
                     st.markdown(f"**👉 {heading}**")
                     st.info(f"**{text}**")
                 else:
                     st.markdown(f"**{heading}**")
                     st.write(text)

                 if not text:
                     methods = [m for m in dir(step) if not m.startswith("_")]
                     st.caption(f"No text getter found. Step methods: {methods}")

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

         except Exception as error:
             st.error("Could not display this recipe.")
             st.exception(error)

 st.divider()

 if st.button("Back", key="back-button"):
     if st.session_state.get("recipe_step", 0) > 0:
         st.session_state.recipe_step -= 1
     st.rerun()

 if st.button("Next step", key="next-button"):
     recipe = AllRecipes[RecipeKeys[st.session_state.recipe]] if st.session_state.get("recipe") in RecipeKeys else None
     if recipe and st.session_state.recipe_step < recipe.GetTotalSteps() - 1:
         st.session_state.recipe_step += 1
     st.rerun()

def main():

    if "step" not in st.session_state:
        st.session_state.step = 1

    add_css()

    if st.session_state.step == 1:
        cookbook_page()
