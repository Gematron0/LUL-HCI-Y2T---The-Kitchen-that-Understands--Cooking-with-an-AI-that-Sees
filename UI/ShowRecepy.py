import streamlit as st
import convertRecipesIntoClass as convertRecipesIntoClass
import logging
import re

try:
    import Tools.VoiceModule.VoiceDetectionRunner as VDR
except Exception:
    logging.exception("voice assistant could not be loaded")
    VDR = None

RECIPES = []
BOX_HEIGHT = 220
BUTTON_HEIGHT = 100


def style_navigation_buttons(recipe_id):
    prev_key = f"prev_{recipe_id}"
    next_key = f"next_{recipe_id}"

    st.markdown(
        f"""
        <style>
        div[class*="st-key-{prev_key}"] button,
        div[class*="st-key-{next_key}"] button,
        div[class*="st-key-{prev_key}"] button:hover,
        div[class*="st-key-{next_key}"] button:hover,
        div[class*="st-key-{prev_key}"] button:focus,
        div[class*="st-key-{next_key}"] button:focus,
        div[class*="st-key-{prev_key}"] button:active,
        div[class*="st-key-{next_key}"] button:active {{
            height: {BOX_HEIGHT}px !important;
            min-height: {BOX_HEIGHT}px !important;
            max-height: {BOX_HEIGHT}px !important;

            width: 100% !important;
            font-size: 30px !important;

            background-color: #dc3545 !important;
            color: white !important;
            border: 1px solid #dc3545 !important;
            border-radius: 12px !important;

            box-sizing: border-box !important;
        }}

        div[class*="st-key-{prev_key}"] button:disabled,
        div[class*="st-key-{next_key}"] button:disabled {{
            background-color: #bdbdbd !important;
            color: #666666 !important;
            border-color: #bdbdbd !important;
            opacity: 1 !important;
        }}
        </style>
        """,
        unsafe_allow_html=True
    )


def DisplayUI(recipeID, extras=None):

    global RECIPES
    RECIPES = convertRecipesIntoClass.get_recipes()

    logging.info(f"scanning for {recipeID} in {RECIPES}")

    for recipe in RECIPES:

        if recipe.get_recipe_id() != recipeID:
            continue

        serving_confirmed_key = f"recipe_{recipeID}_servings_confirmed"

        # FIRST PAGE: Serving selection
        if not st.session_state.get(serving_confirmed_key, False):
            DisplayServingSelection(recipe, recipeID)
            return

        # NORMAL RECIPE INSTRUCTIONS
        st.title(recipe.get_name())

        style_navigation_buttons(recipeID)

        total_steps = recipe.GetTotalSteps()

        if total_steps == 0:
            st.info("This recipe has no steps yet.")
            DisplayBackButton(recipeID)
            return

        step_key = f"recipe_{recipeID}_current_step"

        if step_key not in st.session_state:
            st.session_state[step_key] = 0

        st.session_state[step_key] = max(
            0,
            min(st.session_state[step_key], total_steps - 1)
        )

        current_index = st.session_state[step_key]

        left, middle, right = st.columns([1, 10, 1])

        with left:
            st.button(
                "<",
                key=f"prev_{recipeID}",
                type="primary",
                use_container_width=True,
                disabled=False,
                on_click=ChangeStep,
                args=(step_key, -1, total_steps, recipeID)
            )

        with middle:
            current_step = recipe.Get_step(current_index)

            with st.container(border=True, height=BOX_HEIGHT):
                st.caption(
                    f"Step {current_index + 1} of {total_steps}"
                )

                st.subheader(current_step.getStepTitle())
                instruction = make_instruction_readable(
                    current_step.getStepInstructions(), recipe)

                st.write(instruction)

        with right:
            st.button(
                ">",
                key=f"next_{recipeID}",
                type="primary",
                use_container_width=True,
                disabled=current_index >= total_steps - 1,
                on_click=ChangeStep,
                args=(step_key, 1, total_steps, recipeID)
            )

        if extras is not None:
            extras(recipe, current_index)

        # BACK BUTTON AT THE BOTTOM
        DisplayBackButton(recipeID)

        return

    st.error("Recipe not found!")


def ChangeStep(step_key, direction, total_steps, recipeID):

    current = st.session_state[step_key]
    if VDR is not None:
        VDR.setRecepeyAndStep(recipeID, current)

    # Return to servings selection if pressing left on step 1
    if direction == -1 and current == 0:

        confirmed_key = f"recipe_{recipeID}_servings_confirmed"

        st.session_state[confirmed_key] = False

        return

    # Normal navigation
    st.session_state[step_key] = max(
        0,
        min(current + direction, total_steps - 1)
    )


def DisplayServingSelection(recipe, recipeID):

    style_serving_buttons(recipeID)

    serving_key = f"recipe_{recipeID}_servings"
    confirmed_key = f"recipe_{recipeID}_servings_confirmed"

    # Initialize servings
    if serving_key not in st.session_state:
        st.session_state[serving_key] = recipe.getNumberOfServings()

    servings = st.session_state[serving_key]

    st.title(recipe.get_name())

    st.subheader("Before we start cooking...")
    st.write("How many servings would you like to prepare?")

    # Center the serving selector
    left, middle, right = st.columns([1, 8, 1])

    with left:
        st.button(
            "−",
            key=f"decrease_servings_{recipeID}",
            use_container_width=True,
            disabled=servings <= 1,
            on_click=lambda: st.session_state.update({
                serving_key: max(1, st.session_state[serving_key] - 1)
            })
        )

    with middle:
        global BUTTON_HEIGHT
        st.markdown(
            f"""
            <div style="
                height: {BUTTON_HEIGHT}px;
                box-sizing: border-box;
                display: flex;
                flex-direction: column;
                justify-content: center;
                align-items: center;
                text-align: center;
                border: 2px solid #dc3545;
                border-radius: 12px;
                padding: 5px;
            ">
                <h1 style="margin: 0; line-height: 1.2;">{servings}</h1>
            </div>
            """,
            unsafe_allow_html=True
        )

    with right:
        st.button(
            "+",
            key=f"increase_servings_{recipeID}",
            use_container_width=True,
            on_click=lambda: st.session_state.update({
                serving_key: st.session_state[serving_key] + 1
            })
        )

    st.write("")

    if st.button(
        "Start Cooking",
        key=f"start_cooking_{recipeID}",
        type="primary",
        use_container_width=True
    ):
        st.session_state[confirmed_key] = True
        st.session_state[f"recipe_{recipeID}_current_step"] = 0
        st.rerun()

    DisplayBackButton(recipeID)


def style_serving_buttons(recipeID):
    button_keys = [
        f"decrease_servings_{recipeID}",
        f"increase_servings_{recipeID}",
        f"start_cooking_{recipeID}",
    ]

    selectors = ",\n".join(
        f'div[class*="st-key-{key}"] button'
        for key in button_keys
    )

    st.markdown(
        f"""
        <style>
        {selectors} {{
            height: {BUTTON_HEIGHT}px !important;
            min-height: {BUTTON_HEIGHT}px !important;
            max-height: {BUTTON_HEIGHT}px !important;
            box-sizing: border-box !important;
        }}
        </style>
        """,
        unsafe_allow_html=True
    )


def ToggleLike(liked_key):
    st.session_state[liked_key] = not st.session_state.get(liked_key, False)


def GoBackOneStep():

    st.session_state.step = max(
        0,
        st.session_state.get("step", 2) - 1
    )


def DisplayBackButton(recipeID):

    # Horizontal line
    st.divider()

    # Align button to the bottom-right corner
    back_col, _ = st.columns([1, 8])

    with back_col:
        st.button(
            "< Back",
            key=f"back_{recipeID}",
            use_container_width=True,
            on_click=GoBackOneStep
        )


def make_instruction_readable(instruction: str, recipe) -> str:

    ingredients = recipe.Get_Ingredients()

    def replace_ingredient(match):

        ingredient_name = match.group(1).strip()

        # Find the matching ingredient in the recipe
        for ingredient in ingredients:

            stored_name = ingredient.getIngredient()

            # Compare names, ignoring capitalisation and whitespace
            if ingredient_name.casefold() == " ".join(stored_name.split()).casefold():

                quantity = ingredient.getQuantity()
                unit = ingredient.getUnit().strip()

                # Remove unnecessary decimal places (400.0 -> 400)
                quantity = f"{quantity:g}"

                # Format quantity and unit
                if unit.lower() in ["g", "kg", "mg", "ml", "l", "cl"]:
                    amount = f"{quantity}{unit}"
                elif unit:
                    amount = f"{quantity} {unit}"
                else:
                    amount = quantity

                if unit:
                    return f"{amount} of {stored_name}"

                name = stored_name
                if quantity != "1" and not name.endswith("s"):
                    name += "s"

                return f"{amount} {name}"

        # If no matching ingredient exists, just show its name
        return ingredient_name

    # Replace ingredient placeholders
    instruction = re.sub(
        r"\[([^,\]]+),\s*\d+(?:\.\d+)?\s*%\]",
        replace_ingredient,
        instruction
    )

    # Clean up unnecessary whitespace
    instruction = re.sub(r"\s+", " ", instruction).strip()

    # Capitalise the first letter
    if instruction:
        instruction = instruction[0].upper() + instruction[1:]

    # Add a full stop if necessary
    if instruction and instruction[-1] not in ".!?":
        instruction += "."

    return instruction
