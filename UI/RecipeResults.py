import html
import logging
import os
import re
from typing import Callable, Iterable, Optional

import streamlit as st
import tempfile

try:
    import Tools.ingredientScanner as ingredientScanner
except Exception:
    logging.exception("the image scanner could not be loaded")
    ingredientScanner = None


def FormatTime(Time) -> str:
    """{"Days": 0, "Hours": 1, "Minutes": 30} -> "1 h 30 min", or "" if the recipe has no time."""
    if not isinstance(Time, dict):
        return ""

    Parts = []
    for Key, Label in (("Days", "d"), ("Hours", "h"), ("Minutes", "min")):
        try:
            Value = int(Time.get(Key) or 0)
        except (TypeError, ValueError):
            Value = 0
        if Value > 0:
            Parts.append(f"{Value} {Label}")
    return " ".join(Parts)


def FormatQuantity(Quantity, Unit) -> str:
    """800.0, "g" -> "800 g"    0.5, "tbs" -> "0.5 tbs"    3.0, "" -> "3" """
    Amount = str(int(Quantity)) if float(
        Quantity).is_integer() else str(round(float(Quantity), 2))
    return f"{Amount} {Unit}".strip()


def CleanText(Text) -> str:
    """The steps have markers like "[soy sauce, 33%]", this keeps only "soy sauce"."""
    return re.sub(r"\[([^,\]]+),[^\]]*\]", r"\1", str(Text))


def GetRecipeInfo(Recipe) -> dict:
    """Reads everything we show out of one Recipes object."""
    Servings = Recipe.getNumberOfServings()
    if isinstance(Servings, bool) or not isinstance(Servings, (int, float)) or Servings <= 0:
        Servings = None

    Steps = []
    for Index in range(Recipe.GetTotalSteps()):
        Step = Recipe.Get_step(Index)
        Steps.append(
            (Step.getStepTitle(), CleanText(Step.getStepInstructions())))

    return {
        "ID": Recipe.get_recipe_id(),
        "Name": Recipe.get_name(),
        "Time": FormatTime(Recipe.get_RecipeExpectedTime()),
        "Servings": Servings,
        "Steps": Steps,
        "Allergens": list(Recipe.get_Allergies()),
        "Equipment": list(Recipe.get_Equipment()),
        "Ingredients": [FormatQuantity(I.getQuantity(), I.getUnit()) + " " + I.getIngredient() for I in Recipe.Get_Ingredients()],
        "ImagePath": Recipe.GetImagePath(),
    }


def FindAllergens(Recipe, AvoidAllergens: Iterable = ()) -> list:
    """The allergens of the recipe that the user avoids, like ["Milk"], an empty list if the recipe is safe."""
    Avoid = {str(Allergen).lower() for Allergen in AvoidAllergens}
    return [str(Allergen) for Allergen in Recipe.get_Allergies() if str(Allergen).lower() in Avoid]


def PickRecipes(RecipeIDs, RecipesClass, AvoidAllergens: Iterable = ()) -> tuple:
    """
    Turns the list of IDs into Recipes objects, in the same order (i[0] is the best match).

    Parameters:
    RecipeIDs (list): recipe IDs, like the list that searchRecipes gives back
    RecipesClass (list): every Recipes object (the AllRecipes of the app)
    AvoidAllergens (list): recipes that contain one of these are left out

    Returns:
    tuple: (recipes to show, recipes hidden because of an allergy, IDs that do not exist)
    """
    if not isinstance(RecipeIDs, (list, tuple)):
        logging.error(f"RecipeIDs must be a list; got: {type(RecipeIDs)}")
        raise ValueError("RecipeIDs must be a list.")

    if not isinstance(RecipesClass, list):
        logging.error(
            f"RecipesClass must be a list; got: {type(RecipesClass)}")
        raise ValueError("RecipesClass must be a list.")

    if isinstance(AvoidAllergens, str) or not isinstance(AvoidAllergens, (list, tuple, set, frozenset)):
        logging.error(
            f"AvoidAllergens must be a list of str; got: {type(AvoidAllergens)}")
        raise ValueError("AvoidAllergens must be a list of str.")

    ById = {Recipe.get_recipe_id(): Recipe for Recipe in RecipesClass}

    Picked, Hidden, Unknown, Seen = [], [], [], set()
    for RecipeID in RecipeIDs:
        if isinstance(RecipeID, bool) or not isinstance(RecipeID, int) or RecipeID not in ById:
            logging.warning(
                f"Skipped recipe ID that does not exist: {RecipeID!r}")
            Unknown.append(RecipeID)
            continue

        if RecipeID in Seen:
            continue
        Seen.add(RecipeID)

        Recipe = ById[RecipeID]
        if FindAllergens(Recipe, AvoidAllergens):
            logging.debug(
                f"Hidden {Recipe.get_name()}, it has an allergen the user avoids")
            Hidden.append(Recipe)
            continue

        Picked.append(Recipe)

    return Picked, Hidden, Unknown


def _ShowMore(CountKey: str, Step: int) -> None:
    st.session_state[CountKey] = st.session_state.get(CountKey, Step) + Step


def _DrawCard(Info: dict, Rank: int, Ranked: bool, Key: str, ShowOpenButton: bool, OnOpen: Optional[Callable]) -> bool:
    """Draws one recipe, gives back True if its "Open this recipe" button was pressed."""
    with st.container(border=True):
        if Ranked:
            st.caption("🥇 Best match" if Rank == 0 else f"#{Rank + 1}")
        st.subheader(Info["Name"])

        if Info["ImagePath"] and os.path.isfile(Info["ImagePath"]):
            st.image(Info["ImagePath"])

        Facts = []
        if Info["Time"]:
            Facts.append(f"⏱ {Info['Time']}")
        if Info["Servings"]:
            Facts.append(
                f"🍽 {Info['Servings']:g} {'serving' if Info['Servings'] == 1 else 'servings'}")
        Facts.append(
            f"📝 {len(Info['Steps'])} {'step' if len(Info['Steps']) == 1 else 'steps'}")
        st.write("  ·  ".join(Facts))

        if Info["Allergens"]:
            Chips = "".join(
                f'<span class="chip">{html.escape(str(Allergen))}</span>' for Allergen in Info["Allergens"])
            st.markdown("Allergens: " + Chips, unsafe_allow_html=True)
        else:
            st.caption("No allergens listed in the recipe data")

        with st.expander("Ingredients", expanded=(Rank == 0)):
            for Line in Info["Ingredients"]:
                st.write("- " + Line)

        if Info["Equipment"]:
            st.write("**Equipment:** " + ", ".join(Info["Equipment"]))

        with st.expander(f"Steps ({len(Info['Steps'])})"):
            for Number, (Title, Text) in enumerate(Info["Steps"], start=1):
                st.write(f"**{Number}. {Title}**  \n{Text}")

        if not ShowOpenButton:
            return False
        return st.button("Open this recipe", key=f"{Key}-open-{Info['ID']}", type="primary" if Rank == 0 else "secondary",
                         on_click=OnOpen, args=(Info["ID"],) if OnOpen else None)


def DisplayRecipes(RecipeIDs, RecipesClass, AvoidAllergens: Iterable = (), MaxResults: int = 5, Ranked: bool = True,
                   Key: str = "recipe-results", ShowOpenButton: bool = True, OnOpen: Optional[Callable] = None) -> Optional[int]:
    """
    Shows the recipes of a search to the user, in the order of the list.

    Parameters:
    RecipeIDs (list): recipe IDs with i[0] the most likely match (what searchRecipes gives back)
    RecipesClass (list): every Recipes object (the AllRecipes of the app)
    AvoidAllergens (list): recipes with one of these allergens are not shown
    MaxResults (int): how many recipes are shown at first, "Show more" adds this many again
    Ranked (bool): False when the list is not a real search (nothing was searched), then nobody gets the "Best match" label
    Key (str): only needed if the function is used twice on the same page
    ShowOpenButton (bool): False = only show the recipes, without an "Open this recipe" button
    OnOpen (function): called as OnOpen(recipe_id) when a button is pressed, BEFORE the page runs again. Use it to
        change widgets (like the recipe selectbox), that is not possible later in the same run.

    Returns:
    int or None: the ID of the recipe whose "Open this recipe" button was pressed in this run, otherwise None

    It uses expanders, so it can not be called inside of another st.expander.
    """
    if isinstance(MaxResults, bool) or not isinstance(MaxResults, int) or MaxResults < 1:
        logging.error(
            f"MaxResults must be a positive int; got: {MaxResults!r}")
        raise ValueError("MaxResults must be a positive int.")

    if OnOpen is not None and not callable(OnOpen):
        logging.error(f"OnOpen must be a function; got: {type(OnOpen)}")
        raise ValueError("OnOpen must be a function.")

    Picked, Hidden, _ = PickRecipes(RecipeIDs, RecipesClass, AvoidAllergens)

    if Hidden:
        st.caption(
            f"Hidden because of your allergies: {', '.join(Recipe.get_name() for Recipe in Hidden)}")

    if not Picked:
        if Hidden:
            st.info(
                "Every recipe has an allergen you chose to avoid, so none can be shown.")
        else:
            st.info("No recipes found. Try other words.")
        return None

    CountKey = f"{Key}-count"
    Signature = (tuple(RecipeIDs), tuple(sorted(str(Allergen).lower()
                 for Allergen in AvoidAllergens)))
    if st.session_state.get(f"{Key}-signature") != Signature:
        st.session_state[f"{Key}-signature"] = Signature
        st.session_state[CountKey] = MaxResults
    Count = st.session_state.get(CountKey, MaxResults)

    Opened = None
    for Rank, Recipe in enumerate(Picked[:Count]):
        if _DrawCard(GetRecipeInfo(Recipe), Rank, Ranked, Key, ShowOpenButton, OnOpen):
            Opened = Recipe.get_recipe_id()

    Left = len(Picked) - Count
    if Left > 0:
        st.button(f"Show {min(Left, MaxResults)} more", key=f"{Key}-more",
                  on_click=_ShowMore, args=(CountKey, MaxResults))

    return Opened


def _ScanUploadedIngredients(AllIngredients):
    """Scan the uploaded image and update the Ingredients I have selection."""

    UploadedImage = st.session_state.get("ingredient-image-upload")

    if UploadedImage is None:
        return

    ImagePath = None

    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=os.path.splitext(UploadedImage.name)[1]
        ) as TempFile:
            TempFile.write(UploadedImage.getvalue())
            ImagePath = TempFile.name

        if ingredientScanner is None:
            raise RuntimeError("the image scanner is not available")

        with st.spinner("Detecting ingredients..."):
            FoundIngredients = ingredientScanner.ImageToIngredientScanner(
                ImagePath,
                AllIngredients
            )

        FoundIngredients = set(FoundIngredients)

        # Only keep ingredients that exist in the multiselect options
        FoundIngredients &= set(AllIngredients)

        # Save detected ingredients
        st.session_state["scanned_ingredients"] = FoundIngredients

        # Add detected ingredients to existing selections
        ExistingHave = set(st.session_state.get("have", []))

        SelectedIngredients = (
            ExistingHave | FoundIngredients
        ) & set(AllIngredients)

        st.session_state["have"] = sorted(SelectedIngredients)

        st.session_state["ingredient_scan_message"] = (
            f"Found {len(FoundIngredients)} ingredients!"
        )
        st.session_state["ingredient_scan_found"] = sorted(FoundIngredients)
        st.session_state["ingredient_scan_error"] = None

    except Exception as Error:
        logging.exception("Ingredient scanning failed")
        st.session_state["ingredient_scan_error"] = (
            f"Could not scan image: {Error}"
        )

    finally:
        if ImagePath and os.path.exists(ImagePath):
            os.remove(ImagePath)


def _Demo() -> Optional[int]:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import convertRecipesIntoClass
    import Tools.getAllItems as getAllItems
    import Tools.searchRecipes as searchRecipes

    class NoBar:
        def progress(self, *Args, **Kwargs):
            pass

    st.title("Recipe results")

    AllRecipes, _ = convertRecipesIntoClass.ConvertRecipesIntoClass(NoBar())

    AllIngredients = sorted(getAllItems.getAllIngredient(AllRecipes))

    if "scanned_ingredients" not in st.session_state:
        st.session_state["scanned_ingredients"] = set()

    Query = st.text_input(
        "Recipe name", placeholder="e.g. pasta", key="results_query")

    # Ingredients I have
    Have = st.multiselect(
        "Ingredients I have",
        AllIngredients,
        key="have"
    )

    # Allergies to avoid
    Avoid = st.multiselect(
        "Allergies to avoid",
        sorted(getAllItems.getAllAllergen(AllRecipes)),
        key="avoid"
    )

    # Equipment needed
    Have2 = st.multiselect(
        "Equipment needed",
        sorted(getAllItems.getAllEquipment(AllRecipes)),
        key="have2"
    )

    # --------------------------------------------------
    # Image scanner (kept BELOW equipment selection)
    # --------------------------------------------------

    st.subheader("Find recipes from an image")

    UploadedImage = st.file_uploader(
        "Upload an image of your ingredients",
        type=["jpg", "jpeg", "png", "webp"],
        key="ingredient-image-upload"
    )

    st.button(
        "Scan image and find recipes",
        type="primary",
        disabled=UploadedImage is None,
        on_click=_ScanUploadedIngredients,
        args=(AllIngredients,)
    )

    # Show scanning results
    if st.session_state.get("ingredient_scan_error"):
        st.error(st.session_state["ingredient_scan_error"])

    if st.session_state.get("ingredient_scan_message"):
        st.success(st.session_state["ingredient_scan_message"])

        Found = st.session_state.get("ingredient_scan_found", [])

        if Found:
            st.write("Detected ingredients:")
            st.write(", ".join(Found))

    # --------------------------------------------------
    # Recipe search
    # --------------------------------------------------

    Clean = searchRecipes.CleanSearchText(Query, AllRecipes)

    if Clean["Changes"]:
        st.caption(
            "Searching for: " + ", ".join(sorted(Clean["Text"])) +
            " (fixed " +
            ", ".join(f'"{Old}"' for Old in Clean["Changes"]) + ")"
        )

    Search = {
        "Text": Clean["Text"],
        "Ingredient": set(Have) | Clean["Ingredient"],
        "Allergen": set(Avoid),
        "Equipment": set(Have2)
    }

    IDs = searchRecipes.searchRecipes(Search, AllRecipes)
    Matches = searchRecipes.findMatches(Search, AllRecipes)

    if (Search["Text"] or Search["Ingredient"] or Search["Equipment"]) and not Matches:
        st.info("No recipe matches your search. The other recipes are shown below.")

    Opened = DisplayRecipes(
        IDs,
        AllRecipes,
        AvoidAllergens=Avoid,
        MaxResults=max(1, len(IDs)),
        Ranked=bool(Matches)
    )

    return Opened


if __name__ == "__main__":
    _Demo()
