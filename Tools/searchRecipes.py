import difflib
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor


def searchRecipes(SearchQuery, RecipesClass) -> list:
    """
    Searches thru a database to get recipes that follow citrin patters

    Parameters:
    SearchQuery (dict): a dict where
        key: the type of search (getPossibleSearchTypes())
        value: an set of all search queuers that should be preformed with that search
    RecipesClass (list): A OOP list of every recipe stored inside of the DB

    Returns:
    list: a list of RecipesID (which are inside of the RecipesClass) with the i[0] being the most likely result and i[-1] being the least likely
    """
    StartTime = time.time()
    logging.info(f"Started Searching, Query: {SearchQuery}")

    WeightedResults = _weighRecipes(SearchQuery, RecipesClass)

    # 5
    # convert the list of elements into a flat array
    SearchResults = _sortByWeight(WeightedResults)

    logging.info(f"Search ended")
    logging.info(f"Time: {time.time()-StartTime}")
    logging.info(f"Search Results: {SearchResults}")
    return SearchResults


def _weighRecipes(SearchQuery, RecipesClass) -> dict:
    """recipe id -> how many of the searches it satisfies (0 for a recipe with an allergen of the search)"""
    # 1
    # validating that the input is right types
    if not isinstance(SearchQuery, dict):
        logging.error(f"SearchQuery must be a dict; got: {type(SearchQuery)}")
        raise ValueError("RecipeID must be an dict.")

    if not isinstance(RecipesClass, list):
        logging.error(f"RecipesClass must be a list; got: {type(RecipesClass)}")
        raise ValueError("RecipeID must be an list.")

    # 2
    # validating that all the input of the SearchQuery to check if they all contain the right info and if we can skip searches
    SearchTypes = _findPossibleSearch(SearchQuery, getPossibleSearchTypes())

    # 3
    # grab the list now for what search types exists and sends it to be searched, give ing a set of recipes names

    Results = []
    BannedResults = []
    for searchType in SearchTypes:
        for searchQuery in SearchQuery[searchType]:

            # banning the result if there is an allergy conflict
            if searchType == "Allergen":
                BannedResults.append(
                    _searchIndividualQuery(RecipesClass, searchType, searchQuery)
                )
            else:
                Results.append(
                    _searchIndividualQuery(RecipesClass, searchType, searchQuery)
                )

            logging.debug(f"Currently on: {searchType}; {searchQuery}")
            logging.debug(f"Results: {Results}")
            logging.debug(f"BannedResults: {BannedResults}")

    # multiline test, this code works, I dont know if its faster since the DB is to small, this is for the future, but currently its slower
    """
    Results = []
    with ThreadPoolExecutor() as executor:
        for searchType in SearchTypes:
            for searchQuery in SearchQuery[searchType]:
                Results.append(executor.submit(_searchIndividualQuery, RecipesClass, searchType, searchQuery))

    Results = [future.result() for future in Results]
    """

    # 4
    # sorting the ID's by most possible recipe (e.g, the more requirements it satisfies the high on the list it is)

    WeightedResults = dict()
    for Recipes in RecipesClass:
        WeightedResults[Recipes.get_recipe_id()] = 0

    for Values in Results:
        if len(Values) == 0:
            logging.debug(f"Contained nothing, next set")
            continue

        for PossibleResult in Values:
            WeightedResults[PossibleResult] += 1
            logging.debug(
                f"Added element for recipe ID: {PossibleResult}: #{WeightedResults[PossibleResult]}"
            )

    for Values in BannedResults:
        if len(Values) == 0:
            logging.debug(f"Contained nothing, next set")
            continue

        for PossibleResult in Values:
            WeightedResults[PossibleResult] = 0
            logging.debug(
                f"reset element for recipe ID: {PossibleResult}: #{WeightedResults[PossibleResult]} because it was a allergen"
            )

    logging.debug(f"Weighted results are: {WeightedResults}")

    return WeightedResults


def _sortByWeight(WeightedResults) -> list:
    """the ids, the highest weight first (the weights of the dict that is given stay as they are)"""
    Remaining = dict(WeightedResults)
    SearchResults = []
    while Remaining:
        HighestKey = max(Remaining, key=lambda key: Remaining[key])
        Remaining.pop(HighestKey)
        SearchResults.append(HighestKey)
    return SearchResults


def findMatches(SearchQuery, RecipesClass) -> list:
    """
    Like searchRecipes, but only the recipes that really match a text or an ingredient of the search, the best first.
    A recipe with an allergen of the search is never in it. Empty when nothing matches (searchRecipes still lists everything then).
    """
    Weights = _weighRecipes(SearchQuery, RecipesClass)
    return [Id for Id in _sortByWeight(Weights) if Weights[Id] > 0]


def _searchIndividualQuery(RecipesClass, searchType, SearchQuery) -> set:

    logging.debug(f"searching for type: {searchType}, query: {SearchQuery}")

    match searchType:
        case "Text":
            return _textSearchType(RecipesClass, SearchQuery)

        case "Ingredient":
            return _ingredientSearchType(RecipesClass, SearchQuery)

        case "Equipment":
            return _equipmentSearchType(RecipesClass, SearchQuery)

        case "Allergen":
            return _allergenSearchType(RecipesClass, SearchQuery)

    logging.error(
        f"Search Type: {searchType} dose not exists, returned an empty result to just continue the code, but search result will not be as accurate as expected"
    )
    return set()


def _allergenSearchType(RecipesClass, SearchQuery) -> set:
    ValidSearchedRecipes = set()

    for Recipes in RecipesClass:
        Allergens = Recipes.get_Allergies()
        logging.debug(f"on {Recipes.get_name()}")

        if len(Allergens) == 0:
            logging.debug(f"on {Recipes.get_name()} dose not have any allergens")

        logging.debug(f"Checking if {SearchQuery} dose not contain {Allergens}")
        if SearchQuery.lower() in [Item.lower() for Item in Allergens]:
            logging.debug(f"match found")
            ValidSearchedRecipes.add(Recipes.get_recipe_id())

    return ValidSearchedRecipes


def _equipmentSearchType(RecipesClass, SearchQuery) -> set:
    ValidSearchedRecipes = set()

    for Recipe in RecipesClass:
        Equipments = Recipe.get_Equipment()
        logging.debug(f"on: {Recipe.get_name()}")

        if len(Equipments) == 0:
            logging.debug(f"{Recipe.get_name()} dose not have any equipment")

        logging.debug(f"scanning if {Equipments} is equal to {SearchQuery}")

        if SearchQuery.lower() in [Item.lower() for Item in Equipments]:
            logging.debug(f"match found")
            ValidSearchedRecipes.add(Recipe.get_recipe_id())

    return ValidSearchedRecipes


def _ingredientSearchType(RecipesClass, SearchQuery) -> set:
    ValidSearchedRecipes = set()

    for Recipe in RecipesClass:
        Ingredients = Recipe.Get_Ingredients()
        logging.debug(f"on: {Recipe.get_name()}")

        # checking if the recipe has any ingredient
        if len(Ingredients) == 0:
            logging.debug(f"{Recipe.get_name()} dose not have any ingredient, skipped")
            continue

        for IngredientObj in Ingredients:
            Ingredient = IngredientObj.getIngredient()
            logging.debug(
                f"Scanning if ingredient: {Ingredient.lower()} is to {SearchQuery.lower()}"
            )
            if Ingredient.lower() == SearchQuery.lower():
                logging.debug(f"Found match: {Ingredient}")
                ValidSearchedRecipes.add(Recipe.get_recipe_id())
                break

    return ValidSearchedRecipes


def _textSearchType(RecipesClass, SearchQuery) -> set:
    ValidSearchedRecipes = set()

    for Recipe in RecipesClass:
        RecipeName = Recipe.get_name()
        logging.debug(
            f"Scanning if recipe: {RecipeName.lower()} is to {SearchQuery.lower()}"
        )

        if SearchQuery.lower() in RecipeName.lower():
            logging.debug(f"Found {RecipeName.lower()}")
            ValidSearchedRecipes.add(Recipe.get_recipe_id())

        else:
            logging.debug(f"Not true")

    return ValidSearchedRecipes


def _findPossibleSearch(SearchQuery, PossibleSearchTypes) -> list:
    SearchTypes = set()

    # go thr the SearchQuery keys, match it with the SearchTypesCalls keys and if true increment the SearchTypesCalls value
    for key in SearchQuery:
        if key not in PossibleSearchTypes:
            logging.error(
                f"Search query contains a key that was not expected; got: {key}, needed to be {PossibleSearchTypes}"
            )
            raise ValueError

        SearchTypes.add(key)

    logging.debug(f"All possible calls and reductions: {SearchTypes}")
    return list(SearchTypes)


def getPossibleSearchTypes() -> list:
    return ["Text", "Ingredient", "Equipment", "Allergen"]


def _singular(Word: str) -> str:
    """eggs -> egg, tomatoes -> tomato, berries -> berry (good enough for a recipe search)"""
    if len(Word) > 3 and Word.endswith("ies"):
        return Word[:-3] + "y"
    if len(Word) > 3 and Word.endswith(("oes", "ches", "shes", "xes", "sses")):
        return Word[:-2]
    if len(Word) > 3 and Word.endswith("s") and not Word.endswith("ss"):
        return Word[:-1]
    return Word


def CleanSearchText(Text, RecipesClass) -> dict:
    """
    Turns what the user typed into the searches for searchRecipes: every word is looked for in the names of the
    recipes (Text), and when it is the name of an ingredient also in the ingredients (Ingredient), so "egg" finds the omelette.
    Plurals and small typing mistakes are fixed ("eggs" -> "egg", "omlet" -> "omelette"), a word that fits nothing stays as it is.

    Returns:
    dict: {"Text": set, "Ingredient": set, "Changes": {typed word: word that is searched}}
    """
    Names = [Recipe.get_name().lower() for Recipe in RecipesClass]
    Ingredients = {Item.getIngredient().lower() for Recipe in RecipesClass for Item in Recipe.Get_Ingredients()}
    Words = {Word for Name in Names + list(Ingredients) for Word in re.findall(r"[a-z0-9]+", Name)}

    Result = {"Text": set(), "Ingredient": set(), "Changes": {}}
    Typed_Words = re.findall(r"[a-z0-9]+", str(Text).lower())
    if " ".join(Typed_Words) in Ingredients:  # the whole text is one ingredient, e.g. "chicken breast"
        Result["Ingredient"].add(" ".join(Typed_Words))
    for Typed in Typed_Words:
        Chosen = Typed
        for Candidate in (Typed, _singular(Typed)):
            # a part of a name is fine too: the user may be still typing "past"
            if Candidate in Words or any(Candidate in Name for Name in Names + list(Ingredients)):
                Chosen = Candidate
                break
        else:
            Close = difflib.get_close_matches(Typed, Words, n=1, cutoff=0.72) if len(Typed) >= 4 else []
            Chosen = Close[0] if Close else Typed

        if Chosen != Typed:
            Result["Changes"][Typed] = Chosen
        Result["Text"].add(Chosen)
        if Chosen in Ingredients:
            Result["Ingredient"].add(Chosen)
    return Result
