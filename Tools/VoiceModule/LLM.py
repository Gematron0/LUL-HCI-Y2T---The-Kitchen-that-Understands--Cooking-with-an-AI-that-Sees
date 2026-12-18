import ollama
import logging
import time
from tqdm import tqdm
import convertRecipesIntoClass as RecepyClass
import Tools.recipeText as recipeText


def _pull(Model: str) -> None:
    """
    Downloads an Ollama model, with a progress bar in the terminal.
    It never raises: the app has to start also when Ollama is not installed or not running (the voice help just does not work then).
    A stream does not turn httpx.ConnectError into ConnectionError (only normal requests do), so every error is caught here.
    """
    Start = time.time()
    logging.info(f"Installing the Ollama model {Model}")
    try:
        progressbar = None
        for chunk in ollama.pull(Model, stream=True):
            if total := chunk.get("total"):
                progressbar = progressbar or tqdm(
                    total=total, unit="B", unit_scale=True
                )
                progressbar.update(chunk.get("completed", 0) - progressbar.n)
        if progressbar:
            progressbar.close()
    except Exception as Error:
        logging.error(
            f"Could not download the Ollama model {Model} ({type(Error).__name__}). "
            "Install Ollama, start it with 'ollama serve' and restart the app."
        )
        return

    logging.info(f"Compleat: {time.time() - Start}")


def downlodeTextLLM():
    _pull("llama3.2")


def downlodeImageLLM():
    _pull("qwen2.5vl")


# to the person that will be reading this code, yes i am lazy, and yes i didn't want to use a class
IMAGE_PATH = None


def setCurrentImage(image_path: str) -> None:
    global IMAGE_PATH
    IMAGE_PATH = image_path
    logging.debug(f"updated image path to {image_path}")


def getCurrentImage() -> str | None:
    global IMAGE_PATH
    return IMAGE_PATH


def resetCurrentImage() -> str | None:
    global IMAGE_PATH
    IMAGE_PATH = None


def runImageDescriber(image_path: str | None, help_needs: str = "No discription given") -> str:
    if image_path is None:
        image_path = getCurrentImage()

    if image_path is None:
        logging.warning("no image found to send thru LLM")
        return "No image was provided."

    logging.debug("sending image to vision LLM")

    response = ollama.chat(
        model="qwen2.5vl",
        messages=[
            {
                "role": "user",
                "content": (
                    "Describe the cooking workspace, ingredients, and tools visible in this image. "
                    "Briefly state what cooking action or step the person appears to be doing. "
                    f"also specificly explane for: {help_needs} that a text baced LLM can help with"
                ),
                "images": [image_path],
            }
        ],
        options={
            "temperature": 0.0  # Keeps output deterministic and prevents creative rambling
        },
    )

    logging.debug(f"{response}")
    return response["message"]["content"]


# again same thing, i am lazy so lazy implementation agian, srry
# Global tracking variables
RECEPYID = None
STEPNUMBER = None
SERVINGS = None


def setRecepySelection(
        RecepyID: int, StepNumber: int, Servings=None) -> None:
    global STEPNUMBER, RECEPYID, SERVINGS
    RECEPYID = RecepyID
    STEPNUMBER = StepNumber
    SERVINGS = Servings
    logging.debug(
        f"updated LLM recepy selection to: {RECEPYID} @ step {STEPNUMBER}"
    )


def resetRecepySelection() -> None:
    global STEPNUMBER, RECEPYID, SERVINGS
    STEPNUMBER = None
    RECEPYID = None
    SERVINGS = None


def runLLM(user_prompt: str, immage_discription: str, expected_help: str) -> str:
    recipe_context = "No recipe is currently selected."

    AllRecipes = RecepyClass.get_recipes()

    # Check if a valid recipe and step are currently active
    if RECEPYID is not None and 0 <= RECEPYID < len(AllRecipes):
        current_recipe = AllRecipes[RECEPYID]
        servings = recipeText.chosen_servings(current_recipe, SERVINGS)
        factor = recipeText.servings_factor(current_recipe, SERVINGS)

        # Format ingredients
        ingredients_list = [
            f"- {recipeText.ingredient_text(ing, factor)}"
            for ing in current_recipe.Get_Ingredients()
        ]
        ingredients_text = "\n".join(ingredients_list)

        # Format ALL steps, highlighting the current one
        all_steps_list = []
        for idx, step_obj in enumerate(current_recipe.Steps):
            marker = " <-- [USER IS CURRENTLY ON THIS STEP]" if idx == STEPNUMBER else ""
            instructions = recipeText.make_instruction_readable(
                step_obj.getStepInstructions(), current_recipe, SERVINGS
            )
            all_steps_list.append(
                f"Step {idx + 1}: {step_obj.getStepTitle()}{marker}\n"
                f"Instructions: {instructions}"
            )
        steps_text = "\n\n".join(all_steps_list)

        recipe_context = (
            f"Current Recipe: {current_recipe.get_name()} "
            f"(Servings: {servings}, every amount below is for "
            f"{servings} servings)\n\n"
            f"Ingredients:\n{ingredients_text}\n\n"
            f"All Recipe Steps:\n{steps_text}"
        )

    # Combine your instructions with the active recipe data
    system_instruction = (
        f"You are an assistant for a cookbook. Explain what the person should do, "
        f"but keep it short. What we expected the user to have asked: {expected_help}\n\n"
        f"--- ACTIVE RECIPE CONTEXT ---\n{recipe_context}"
    )

    combined_content = (
        f"Image Description:\n{immage_discription}\n\n"
        f"User Prompt:\n{user_prompt}"
    )

    logging.info(f"LLM input (1/2): {system_instruction}")
    logging.info(f"LLM input (2/2): {combined_content}")

    response = ollama.chat(
        model="llama3.2",
        messages=[
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": combined_content},
        ],
    )

    return response["message"]["content"]
