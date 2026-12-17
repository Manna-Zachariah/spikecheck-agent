"""Reading the user's own words: which foods and portions did they type?

Python uses these functions to check the model's proposals against what the
user really wrote.
"""

import re

from tools.food_table import find_food


# ---------------------------------------------------------------------------
# Part 1. Small text helpers
# ---------------------------------------------------------------------------

def numbers_in_text(text):
    """All numbers written in a piece of text, as floats."""
    found = []
    for match in re.findall(r"\d+(?:\.\d+)?", text):
        found.append(float(match))
    return found


def grams_in_text(text):
    """Only the numbers followed by g, gram, grams or ml.
    "2 slices" gives nothing, because 2 slices is not 2 grams."""
    found = []
    for match in re.findall(r"(\d+(?:\.\d+)?)\s*(?:grams|gram|g|ml)\b", text.lower()):
        found.append(float(match))
    return found


def has_word(name, text):
    """Whole words only, so "apple" is not found inside "pineapple"."""
    return re.search(r"\b" + re.escape(name.lower().strip()) + r"(s|es)?\b", text.lower()) is not None


def split_into_parts(text):
    """Split the user's meal into parts, so "150 g white rice, 250 ml orange juice"
    becomes ["150 g white rice", "250 ml orange juice"]. A portion only counts
    for a food in the same part."""
    parts = re.split(r",|;| and | with | plus ", text.lower())
    cleaned = []
    for part in parts:
        if part.strip() != "":
            cleaned.append(part.strip())
    return cleaned


# ---------------------------------------------------------------------------
# Part 2. Which foods does a text mention?
# ---------------------------------------------------------------------------

def foods_in_text(text, foods, aliases):
    """The table foods mentioned in a text. The longest name wins, so
    "brown rice" means brown rice, and not also "rice" (white rice)."""
    found_names = []
    for name in list(foods) + list(aliases):
        if has_word(name, text):
            found_names.append(name)

    found_foods = []
    for name in found_names:
        inside_longer_name = False
        for other in found_names:
            if other != name and has_word(name, other):
                inside_longer_name = True
        if not inside_longer_name:
            main_name = find_food(name, foods, aliases)["name"]
            if main_name not in found_foods:
                found_foods.append(main_name)
    return found_foods


def text_mentions(food_name, text, foods, aliases):
    """True if the text mentions this food, by any name the table knows."""
    food = find_food(food_name, foods, aliases)
    if food is None:
        return has_word(food_name, text)        # not in the table: compare the words
    return food["name"] in foods_in_text(text, foods, aliases)


# ---------------------------------------------------------------------------
# Part 3. Checks used by the validator and the stopping rule
# ---------------------------------------------------------------------------

def portion_was_given(food_name, grams, state, foods, aliases):
    """True if the user wrote this many grams in the same part as this food,
    for example "150 g white rice", or in an answer about this food."""
    for text in state["portion_texts"]:
        if text_mentions(food_name, text, foods, aliases) and float(grams) in grams_in_text(text):
            return True
    return False


def has_any_portion(food_name, state, foods, aliases):
    """True if the user gave some portion in grams for this food."""
    for text in state["portion_texts"]:
        if text_mentions(food_name, text, foods, aliases) and len(grams_in_text(text)) > 0:
            return True
    return False


def left_out_parts(items, state, foods, aliases):
    """Parts of the user's meal that no item covers.

    A part describes a food if it has a portion in grams or names a food in
    the table. "a sandwich" has neither, so it is not counted.
    """
    left_out = []
    for part in state["goal_parts"]:
        if len(grams_in_text(part)) == 0 and len(foods_in_text(part, foods, aliases)) == 0:
            continue
        covered = False
        for item in items:
            if text_mentions(item["food"], part, foods, aliases):
                covered = True
        if not covered:
            left_out.append(part)
    return left_out


def missing_foods(state, foods, aliases):
    """Foods from the user's meal that tools reported as unknown or without a
    portion, and that are still missing now."""
    missing = []
    for problem in state["problems"]:
        food = problem["food"]
        if food == "" or food in missing or not text_mentions(food, state["goal"], foods, aliases):
            continue
        if problem["problem"] == "unknown_food":
            missing.append(food)
        if problem["problem"] == "missing_portion" and not has_any_portion(food, state, foods, aliases):
            missing.append(food)
    return missing