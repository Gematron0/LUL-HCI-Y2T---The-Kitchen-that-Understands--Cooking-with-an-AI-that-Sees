import re

SIZE_UNITS = ("g", "kg", "mg", "ml", "l", "cl")


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def chosen_servings(recipe, servings):
    """The servings the user cooks for: the chosen ones, else the recipe's."""
    if is_number(servings) and servings > 0:
        return servings
    return recipe.getNumberOfServings()


def servings_factor(recipe, servings) -> float:
    """How much more (or less) than the recipe says the user is cooking."""
    base = recipe.getNumberOfServings()
    if is_number(servings) and servings > 0 and is_number(base) and base > 0:
        return servings / base
    return 1.0


def round_amount(value: float) -> float:
    """12.4 -> 12, 7.92 -> 8, 0.99 -> 1, 0.15 -> 0.15, 2.333 -> 2.3"""
    nearest = round(value)
    if nearest >= 1 and abs(value - nearest) <= 0.02 * nearest:
        return float(nearest)
    if value >= 10:
        return float(nearest)
    return float(f"{value:.2g}")


def quantity_text(ingredient, share: float = 1.0) -> str:
    """The quantity of an ingredient times share, as text: 400.0 -> 400"""
    quantity = ingredient.getQuantity()
    if abs(share - 1) > 1e-9:
        quantity = round_amount(quantity * share)
    return f"{quantity:g}"


def amount_text(quantity: str, unit: str) -> str:
    """'800', 'g' -> '800g'    '2', 'tbsp' -> '2 tbsp'    '3', '' -> '3'"""
    unit = unit.strip()
    if unit.lower() in SIZE_UNITS:
        return f"{quantity}{unit}"
    if unit:
        return f"{quantity} {unit}"
    return quantity


def ingredient_text(ingredient, share: float = 1.0) -> str:
    """'800g chicken breast', '3 egg'"""
    quantity = quantity_text(ingredient, share)
    amount = amount_text(quantity, ingredient.getUnit())
    return f"{amount} {ingredient.getIngredient()}"


def make_instruction_readable(
        instruction: str, recipe, servings=None) -> str:
    """Turns '[egg, 100%]' into '3 eggs', for the servings that were chosen."""
    ingredients = recipe.Get_Ingredients()
    factor = servings_factor(recipe, servings)

    def replace_ingredient(match):
        ingredient_name = match.group(1).strip()
        share = float(match.group(2)) / 100 * factor

        for ingredient in ingredients:
            stored_name = ingredient.getIngredient()

            if ingredient_name.casefold() == " ".join(
                    stored_name.split()).casefold():
                quantity = quantity_text(ingredient, share)
                unit = ingredient.getUnit().strip()
                amount = amount_text(quantity, unit)

                if unit:
                    return f"{amount} of {stored_name}"

                name = stored_name
                if quantity != "1" and not name.endswith("s"):
                    name += "s"

                return f"{amount} {name}"

        return ingredient_name

    instruction = re.sub(
        r"\[([^,\]]+),\s*(\d+(?:\.\d+)?)\s*%\]",
        replace_ingredient,
        instruction
    )

    instruction = re.sub(r"\s+", " ", instruction).strip()

    if instruction:
        instruction = instruction[0].upper() + instruction[1:]

    if instruction and instruction[-1] not in ".!?":
        instruction += "."

    return instruction
