import json
import logging
import re
from pathlib import Path

import recipesClass

AllRecipes = []
LoadErrors = []  # one line for every recipe that could not be loaded, the cookbook page shows them

# the files of a recipe that are not steps
_InfoFiles = {"recipeinfo.json", "ingredients.json", "equipment.json", "allergen.json"}
_StepFile = re.compile(r"^Step_(\d+)\.json$", re.IGNORECASE)


class RecipeDataError(Exception):
    """The files of one recipe are wrong. That recipe is skipped, the others still load."""


def _ReadJson(Path_: Path, Required: bool = True):
    if not Path_.is_file():
        if Required:
            raise RecipeDataError(f"{Path_.name} is missing")
        return None
    try:
        with open(Path_, "r", encoding="utf-8") as File:
            return json.load(File)
    except (OSError, ValueError) as Error:
        raise RecipeDataError(f"{Path_.name} can not be read: {Error}") from Error


def _Center(Value, Where: str) -> tuple:
    """ImageCenter is [x, y]. Recipes without a picture may leave it out, then it is (0, 0)."""
    if Value is None:
        return 0, 0
    if isinstance(Value, (list, tuple)) and len(Value) >= 2 and all(isinstance(N, (int, float)) for N in Value[:2]):
        return Value[0], Value[1]
    raise RecipeDataError(f"{Where}: ImageCenter must look like [x, y]; got {Value!r}")


def _StepFiles(RecipeDir: Path) -> list:
    """Step_0.json, Step_1.json ... in the order of their numbers (Step_10 comes after Step_9, not after Step_1)."""
    Found = []
    for File in RecipeDir.iterdir():
        Match = _StepFile.match(File.name)
        if File.is_file() and Match:
            Found.append((int(Match.group(1)), File))
        elif File.is_file() and File.suffix.lower() == ".json" and File.name.lower() not in _InfoFiles:
            logging.warning(f"{File} is not a step file (Step_<number>.json) and is ignored")
    return [File for _, File in sorted(Found, key=lambda Item: Item[0])]


def _LoadRecipe(RecipeDir: Path, Index: int, Names: dict):
    """Reads one recipe folder. Raises RecipeDataError when something in it is wrong."""
    Info = _ReadJson(RecipeDir / "RecipeInfo.json")
    if not isinstance(Info, dict):
        raise RecipeDataError("RecipeInfo.json must be an object")

    if Info.get("DisplayRecipeInSearch") == False:
        logging.info(f"recipe {Info.get('RecipeName')} has been ignored and skipped")
        return None

    RecipeName = Info.get("RecipeName")
    if not isinstance(RecipeName, str) or not RecipeName.strip():
        raise RecipeDataError("RecipeInfo.json has no RecipeName")
    if RecipeName in Names:  # the name is the key of the recipe: a second recipe with it would hide the first one
        Unique = f"{RecipeName} ({RecipeDir.name})"
        logging.warning(f"There is already a recipe called {RecipeName!r}, this one is called {Unique!r}")
        RecipeName = Unique

    X, Y = _Center(Info.get("ImageCenter"), "RecipeInfo.json")
    Recipe = recipesClass.Recipes(
        Index,
        RecipeName,
        Info.get("ImagePath"),
        X,
        Y,
        Info.get("Servings"),
        Info.get("ExpectedTimeInDays"),
        Info.get("ExpectedTimeInHours"),
        Info.get("ExpectedTimeInMinuets"),
    )

    # adding all of the steps
    for Number, File in enumerate(_StepFiles(RecipeDir)):
        Step = _ReadJson(File)
        if not isinstance(Step, dict):
            raise RecipeDataError(f"{File.name} must be an object")
        StepX, StepY = _Center(Step.get("ImageCenter"), File.name)
        Recipe.Add_Step(Number, Step.get("Title") or "", Step.get("Text") or "", Step.get("ImagePath"), StepX, StepY)

    # adding all of the ingredients, the allergens are needed to keep the user safe, so a recipe without them is not shown
    Ingredients = _ReadJson(RecipeDir / "Ingredients.json")
    Allergens = _ReadJson(RecipeDir / "Allergen.json")
    Equipment = _ReadJson(RecipeDir / "Equipment.json", Required=False) or []
    for Name, Value in (("Ingredients.json", Ingredients), ("Allergen.json", Allergens), ("Equipment.json", Equipment)):
        if not isinstance(Value, list):
            raise RecipeDataError(f"{Name} must be a list")

    for Item in Ingredients:
        if not isinstance(Item, dict) or not {"ingredient", "amount", "type"} <= set(Item):
            raise RecipeDataError(f"Ingredients.json: every ingredient needs ingredient, amount and type; got {Item!r}")
        Recipe.Add_Ingredient(Item["ingredient"], Item["amount"], Item["type"])
    for Item in Equipment:
        Recipe.add_Equipment(Item)
    for Item in Allergens:
        Recipe.add_Allergies(Item)

    return Recipe


def ConvertRecipesIntoClass(_subProgressBar, RecipesDir=None):
    """
    Reads every recipe folder (Recipes/<number>/) and turns it into a Recipes object.
    A folder that is wrong (broken json, missing file, ...) is skipped and written to LoadErrors, the rest still loads.

    Parameters:
    _subProgressBar: something with .progress(0..1), it shows how far the loading is
    RecipesDir (Path): the folder with the recipe folders; the Recipes folder next to this file if not given

    Returns:
    (list, dict): all the recipes, and a dict from the name of a recipe to its place in that list
    """
    logging.debug("Starting the conversion of recipes into class format.")
    _subProgressBar.progress(0)

    RecipesDir = Path(RecipesDir) if RecipesDir else Path(__file__).resolve().parent / "Recipes"
    logging.debug(f"Loading recipes from directory: {RecipesDir}")

    global AllRecipes
    AllRecipes = []
    LoadErrors.clear()
    RecipeKeys = {}

    Folders = []
    if RecipesDir.is_dir():
        for Folder in RecipesDir.iterdir():
            if not Folder.is_dir():
                continue
            if Folder.name.isdecimal():
                Folders.append(Folder)
            else:
                logging.warning(f"{Folder} is not a recipe folder (its name must be a number) and is ignored")
    else:
        logging.error(f"The recipe folder {RecipesDir} does not exist")
        LoadErrors.append(f"The recipe folder {RecipesDir} does not exist")
    Folders.sort(key=lambda Folder: int(Folder.name))
    logging.debug(f"Found recipe IDs: {[Folder.name for Folder in Folders]}")

    for Position, Folder in enumerate(Folders):
        _subProgressBar.progress(round(Position / len(Folders), 2))
        logging.debug(f"Checking recipe {Folder.name}")
        try:
            Recipe = _LoadRecipe(Folder, len(AllRecipes), RecipeKeys)
        except RecipeDataError as Error:
            Message = f"Recipe {Folder.name} was not loaded: {Error}"
            logging.error(Message)
            LoadErrors.append(Message)
            continue
        except Exception as Error:  # something nobody thought of: still do not take the whole app down
            Message = f"Recipe {Folder.name} was not loaded: {type(Error).__name__}: {Error}"
            logging.exception(Message)
            LoadErrors.append(Message)
            continue

        if Recipe is None:  # DisplayRecipeInSearch is false
            continue
        if Recipe.GetTotalSteps() == 0:
            logging.warning(f"Recipe {Recipe.get_name()!r} has no steps")

        AllRecipes.append(Recipe)
        RecipeKeys[Recipe.get_name()] = len(AllRecipes) - 1

    _subProgressBar.progress(1.0)
    logging.debug(f"{RecipeKeys}")
    logging.info("Finished converting recipes")

    return AllRecipes, RecipeKeys


def get_recipes():
    return AllRecipes


def get_load_errors() -> list:
    """The recipes that were skipped by the last ConvertRecipesIntoClass, one text for each."""
    return list(LoadErrors)
