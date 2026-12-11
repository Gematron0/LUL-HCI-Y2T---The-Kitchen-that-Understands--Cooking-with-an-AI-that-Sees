import json


def AddExtraIngredient():
    """
    Add one or more extra ingredients to the already made ingredient database.

    Prompts the user for the ingredient name and category, checks whether
    the ingredient already exists, generates a new ID, and saves the
    ingredient to ingredients.json.

    Parameters:
        None

    Returns:
        None
    """

    try:
        with open(
            "ingredients.json", "r"
        ) as file:  # open json file that contains our Ingredients in read mode
            Ingredients_known = json.load(file)
    except FileNotFoundError:  # no database yet: start an empty one
        Ingredients_known = {}
    Ingredients_known.setdefault("product", {})

    try:
        Ingredients_num = int(
            input("How many ingredients do you want to add? ")
        )  # get ingredients number
    except ValueError:
        print("That is not a number")
        return

    for i in range(
        Ingredients_num
    ):  # a loop to get Ingredient name and category (may change category part later), every ingredient is checked and added
        Ingredient_name = input("Input ingredient name: ").strip()
        Ingredient_category = input("Input ingredient category: ").strip()

        if not Ingredient_name:
            print("An ingredient needs a name")
            continue

        if any(
            products["name"].casefold() == Ingredient_name.casefold()
            for products in Ingredients_known["product"].values()
        ):  # compare values in json file and the one written, if it is already there it is not added again
            print("Ingredient already exists")
            continue

        New_ID = str(
            max(map(int, Ingredients_known["product"].keys()), default=0) + 1
        )  # assigns new id to ingredients we don't know

        # Add the ingredient
        Ingredients_known["product"][New_ID] = {
            "name": Ingredient_name,
            "category": Ingredient_category,
        }

    with open("ingredients.json", "w") as file:
        json.dump(Ingredients_known, file, indent=2)  # add the ingredient in json file


if __name__ == "__main__":  # it only runs when the file is started, not when it is imported
    AddExtraIngredient()
