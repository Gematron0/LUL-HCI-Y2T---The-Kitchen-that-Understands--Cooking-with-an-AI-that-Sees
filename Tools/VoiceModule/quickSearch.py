# this file contains AI (for specifically downloading the model)

from transformers import pipeline
import logging
import time
import re
import streamlit as st

import Tools.getAllItems as getAllItems
import convertRecipesIntoClass


# downloading the model
_classifier = None

SEARCH_FILLER = {
    "search", "find", "look", "show", "me", "for", "a", "an", "the",
    "some", "recipe", "recipes", "please", "can", "you", "i", "want",
    "to", "cook", "make", "lets", "let", "us", "need", "would", "like",
}


@st.cache_resource(show_spinner=False)
def _get_classifier():
    """Lazy-loads the model once so it doesn't reload on every run()."""
    global _classifier
    if _classifier is None:
        _classifier = pipeline(
            "zero-shot-classification", model="facebook/bart-large-mnli"
        )
    return _classifier


@st.cache_resource(show_spinner=False)
def downlodeQuickUnderstand():
    _get_classifier()


def set_intents(intents: list[str]):
    """Updates the default intents list in quickSearch."""
    global SCANNED_INTENTS
    SCANNED_INTENTS = list(intents)


# running the model
def run(sentence: str) -> str:
    logging.info("started calculating what the person wants")
    startTime = time.time()

    global SCANNED_INTENTS
    try:
        SCANNED_INTENTS  # type: ignore
    except NameError:
        logging.error(
            "Scanned interests is not defined, therefore there can be no query, VOIDED"
        )
        return ""
    if len(SCANNED_INTENTS) == 1:
        return str(SCANNED_INTENTS[0])

    classifier = _get_classifier()
    result = classifier(sentence, SCANNED_INTENTS)
    top_intent = result["labels"][0]  # type: ignore
    confidence = result["scores"][0]  # type: ignore

    logging.info(f"Intent: {top_intent} ({confidence:.2%})")
    logging.debug(f"time: {time.time() - startTime}")
    return str(top_intent)


# Info extraction
def infoExtraction(type, sentence: str):

    CleanSentence = re.sub(r"[^\w\s]", "", sentence.lower())

    match type:
        case None:
            return None

        case "Needing help with the recepy":
            return "Ask LLM"

        case "List of allergens":
            FoundItems = set()
            allergens = getAllItems.getAllAllergen(
                convertRecipesIntoClass.get_recipes()
            )

            for item in allergens:
                item = item.lower().strip()
                # Match complete words, including multi-word allergens.
                pattern = rf"(?<!\w){re.escape(item)}(?!\w)"

                logging.debug(
                    f"Comparing allergen '{item}' with sentence '{CleanSentence}'"
                )

                if re.search(pattern, CleanSentence):
                    FoundItems.add(item)

            logging.info(f"Found allergens: {FoundItems}")
            return FoundItems

        case "List of ingredients":
            FoundItems = set()
            ingredients = getAllItems.getAllIngredient(
                convertRecipesIntoClass.get_recipes()
            )

            for item in ingredients:
                item = item.lower().strip()
                # whole words, also accepts simple plurals ("eggs" finds "egg")
                pattern = rf"(?<!\w){re.escape(item)}(?:s|es)?(?!\w)"

                if re.search(pattern, CleanSentence):
                    FoundItems.add(item)

            logging.info(f"Found ingredients: {FoundItems}")
            return FoundItems

        case "List of kitchen equipment":
            FoundItems = set()
            equipment = getAllItems.getAllEquipment(
                convertRecipesIntoClass.get_recipes()
            )

            for item in equipment:
                item = item.lower().strip()
                pattern = rf"(?<!\w){re.escape(item)}(?:s|es)?(?!\w)"

                if re.search(pattern, CleanSentence):
                    FoundItems.add(item)

            logging.info(f"Found kitchen equipment: {FoundItems}")
            return FoundItems

        case "Go back a step":
            return None

        case "Go forward a step":
            return None

        case "Ask for recipe instructions":
            return None

        case "Set a timer":
            numbers = [int(num) for num in re.findall(r'-?\d+', sentence)]
            return numbers

        case "Search for a recipe":
            words = [w for w in CleanSentence.split()
                     if w not in SEARCH_FILLER]
            return " ".join(words) or None

        case "Clear the search":
            return None

        case "Back to searching a recipe":
            return None

        case "Select a recipe":
            recipes = convertRecipesIntoClass.get_recipes()
            # first try to find a full recipe name inside the sentence
            for recipe in recipes:
                name = recipe.get_name().lower().strip()
                pattern = rf"(?<!\w){re.escape(name)}(?!\w)"
                if re.search(pattern, CleanSentence):
                    return recipe.get_name()
            # otherwise fall back to any word of a recipe name (e.g. "omelette")
            words = set(CleanSentence.split())
            for recipe in recipes:
                name_words = set(
                    re.sub(r"[^\w\s]", " ", recipe.get_name().lower()).split()
                )
                if name_words & words:
                    return recipe.get_name()
            return None

        case _:
            logging.warning(f"Unknown extraction type: {type}")

            return None
