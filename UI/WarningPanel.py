import logging
import os
import tempfile
import time
import streamlit as st

import Tools.textToSpeech as textToSpeech
import Tools.timers as timers
import Tools.warningSystem as warningSystem
import UI.UserSettings as UserSettings

SPEECH_SECONDS = 8
SPEECH_FILE = os.path.join(tempfile.gettempdir(), "kitchen_warning_speech.wav")


def GetEngine() -> warningSystem.WarningSystem:
    if "KitchenWarner" not in st.session_state:
        st.session_state.KitchenWarner = warningSystem.WarningSystem(UseYolo=False)
        st.session_state.KitchenShown = []
    return st.session_state.KitchenWarner


def HandOverToUserTimer(Warner: warningSystem.WarningSystem) -> None:
    """The user started a timer for this step (Tools/timers.py), then ours stays quiet, or both would announce the same time."""
    StepKey = st.session_state.get("KitchenStepKey")
    Current = StepKey[1] if StepKey else st.session_state.get("recipe_step", 0)
    Name = f"Step {Current + 1}"
    if any(Timer["name"] == Name for Timer in timers.Timers.values()):
        st.session_state.KitchenOwnTimerOff = StepKey
    Warner.UseTimers = st.session_state.get("KitchenOwnTimerOff") != StepKey


def Sync(Recipe, Current: int, Avoid: list) -> None:
    """Tells the engine when the recipe, the step or the allergies changed."""
    Warner = GetEngine()
    RecipeKey = (Recipe.get_recipe_id(), tuple(sorted(Avoid)))
    if st.session_state.get("KitchenRecipeKey") != RecipeKey:
        st.session_state.KitchenRecipeKey = RecipeKey
        st.session_state.KitchenStepKey = None
        st.session_state.KitchenShown.clear()
        st.session_state.pop("KitchenSpokenAt", None)
        Warner.SetUserAllergens(Avoid)
        Warner.StartRecipe(Recipe)

    Total = Recipe.GetTotalSteps()
    if Total == 0:
        return
    Current = min(Current, Total - 1)

    if st.session_state.get("KitchenStepKey") != (RecipeKey, Current):
        st.session_state.KitchenStepKey = (RecipeKey, Current)
        st.session_state.pop("KitchenSpokenAt", None)
        st.session_state.KitchenShown[:] = [W for W in st.session_state.KitchenShown if W.Source == "recipe"]
        Text = Recipe.Get_step(Current).getStepInstructions()
        NextText = Recipe.Get_step(Current + 1).getStepInstructions() if Current + 1 < Recipe.GetTotalSteps() else None
        Warner.StartStep(Text, StepLabel=f"step {Current + 1}", NextStepText=NextText)


def Speak(Text: str) -> None:
    try:
        textToSpeech.TextToSpeech(Text, SPEECH_FILE)
        UserSettings.apply_volume(SPEECH_FILE)
        st.session_state.KitchenSpokenAt = time.time()
    except Exception as Error:
        logging.warning(f"Text to speech failed, showing a message instead: {Error}")
        st.toast(Text, icon="🔊")


@st.fragment(run_every=2)
def Panel():
    """Reruns by itself every 2 seconds, so the warnings also come without clicking."""
    Warner = GetEngine()
    HandOverToUserTimer(Warner)
    Shown = st.session_state.KitchenShown
    AudioSlot = st.empty()

    for W in Warner.Update():
        Shown[:] = [Old for Old in Shown if Old.Code != W.Code]
        Shown.insert(0, W)
        if W.ShouldSpeak:
            Speak(W.SpokenMessage)
    del Shown[6:]

    SpokenAt = st.session_state.get("KitchenSpokenAt")
    if SpokenAt and time.time() - SpokenAt < SPEECH_SECONDS:
        try:
            with AudioSlot.container():
                textToSpeech.PlayAudio(SPEECH_FILE)
        except Exception as Error:
            logging.warning(f"Could not play the audio: {Error}")

    warningSystem.RenderWarnings(st, Shown)
    if Shown and st.button("Clear warnings", key="kitchen-clear"):
        Shown.clear()


def Run(Container, Recipe=None, Current: int = 0) -> None:
    """Call it after the cooking screen was drawn. Container is an st.container() that was made before the screen.
    Without Recipe, the recipe and the step are read from session_state (recipe and recipe_step)."""
    State = st.session_state
    if Recipe is None:
        if not all(Key in State for Key in ("AllRecipes", "RecipeKeys", "recipe", "recipe_step")):
            return
        if State.recipe not in State.RecipeKeys:
            return

        Recipe = State.AllRecipes[State.RecipeKeys[State.recipe]]
        Current = State.recipe_step

    Sync(Recipe, Current, State.get("avoid", []))
    with Container:
        Panel()
