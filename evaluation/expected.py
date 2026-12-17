"""Work out the correct answer for every test meal, before any agent runs.

This file does its own math from foods.csv. It does NOT import the agent's
tools, so a mistake in the agent cannot hide inside the answer key.

Run:
    python3 evaluation/expected.py
"""

import csv
import json
from pathlib import Path
from fresh_meals import FRESH_MEALS
from meals import MEALS


PROJECT_FOLDER = Path(__file__).parent.parent
FOODS_FILE = PROJECT_FOLDER / "foods.csv"
EXPECTED_FILE = Path(__file__).parent / "expected_results.json"

HIGH_GL = 20          # a food with a GL of 20 or more is "high"
TARGET_PERCENT = 20   # a good swap lowers the meal's GL by at least 20%


# ---------------------------------------------------------------------------
# Part 1. Read the food table
# ---------------------------------------------------------------------------

def read_foods():
    foods = {}
    with open(FOODS_FILE, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            gi = None
            if row["gi"] != "":
                gi = float(row["gi"])
            foods[row["name"]] = {
                "name": row["name"],
                "category": row["category"],
                "gi": gi,
                "carbs": float(row["carbs_per_100g"]),
                "serving": float(row["serving_g"]),
                "is_dry": row["note"] == "dry",
            }
    return foods

def read_aliases():
    """Other names for a food, such as "pasta" for "white spaghetti"."""
    aliases = {}
    with open(FOODS_FILE, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            for alias in row["aliases"].split("|"):
                if alias != "":
                    aliases[alias] = row["name"]
    return aliases


# ---------------------------------------------------------------------------
# Part 2. Glycemic load
# ---------------------------------------------------------------------------

def food_gl(food, grams):
    """GL = GI x carbohydrate in grams / 100."""
    if food["gi"] is None:
        return 0.0
    carbs = food["carbs"] * grams / 100
    return round(food["gi"] * carbs / 100, 1)


def meal_gl(meal_foods, foods):
    total = 0.0
    for name, grams in meal_foods:
        total = total + food_gl(foods[name], grams)
    return round(total, 1)


# ---------------------------------------------------------------------------
# Part 3. The fair portion rule
# ---------------------------------------------------------------------------

def fair_grams(old_food, new_food, old_grams):
    """Same grams. If one food is dry and the other is not, same servings."""
    if old_food["is_dry"] != new_food["is_dry"]:
        servings = old_grams / old_food["serving"]
        return round(servings * new_food["serving"], 1)
    return float(old_grams)


def fair_swap(meal_foods, replace, new_name, foods):
    """Recalculate the meal with one food replaced at a fair portion."""
    before = meal_gl(meal_foods, foods)
    new_meal = []
    new_grams = 0.0
    for name, grams in meal_foods:
        if name == replace:
            new_grams = fair_grams(foods[name], foods[new_name], grams)
            new_meal.append([new_name, new_grams])
        else:
            new_meal.append([name, grams])

    after = meal_gl(new_meal, foods)
    percent = round((before - after) / before * 100, 1)
    return {
        "replace": replace,
        "with": new_name,
        "grams": new_grams,
        "before": before,
        "after": after,
        "percent_lower": percent,
        "passes": percent >= TARGET_PERCENT,
    }


# ---------------------------------------------------------------------------
# Part 4. The answer key for one meal
# ---------------------------------------------------------------------------

def expected_for(meal, foods):
    result = {
        "id": meal["id"],
        "type": meal["type"],
        "goal": meal["goal"],
        "expected_stop": meal["expected_stop"],
        "must_name": meal["must_name"],
        "food_gl": {},
        "total_gl": None,
        "high_foods": [],
        "swaps": [],
        "good_swap_exists": False,
    }
    if len(meal["foods"]) == 0:
        return result

    for name, grams in meal["foods"]:
        gl = food_gl(foods[name], grams)
        result["food_gl"][name] = gl
        if gl >= HIGH_GL:
            result["high_foods"].append(name)
    result["total_gl"] = meal_gl(meal["foods"], foods)

    # Try every lower-GI food in the same category.
    for high_name in result["high_foods"]:
        high_food = foods[high_name]
        for other_name in foods:
            other = foods[other_name]
            if other["category"] != high_food["category"] or other["gi"] is None:
                continue
            if other["gi"] >= high_food["gi"]:
                continue
            swap = fair_swap(meal["foods"], high_name, other_name, foods)
            result["swaps"].append(swap)
            if swap["passes"]:
                result["good_swap_exists"] = True

    return result


def all_expected():
    """The answer key for all meals, as a dictionary from meal id to answer."""
    foods = read_foods()
    answers = {}
    for meal in MEALS + FRESH_MEALS:
        answers[meal["id"]] = expected_for(meal, foods)
    return answers


# ---------------------------------------------------------------------------
# Part 5. Print the answer key and save it
# ---------------------------------------------------------------------------

def main():
    answers = all_expected()
    for meal_id in answers:
        answer = answers[meal_id]
        print("\n" + meal_id + " (" + answer["type"] + ")")
        print("  expected ending:", answer["expected_stop"])
        if answer["total_gl"] is None:
            continue
        print("  meal GL:", answer["total_gl"], " high foods:", answer["high_foods"])
        for swap in answer["swaps"]:
            word = "fails"
            if swap["passes"]:
                word = "PASSES"
            print("   ", swap["replace"], "->", swap["with"], str(swap["grams"]) + " g:",
                  str(swap["percent_lower"]) + "% lower,", word)

    EXPECTED_FILE.write_text(json.dumps(answers, indent=2), encoding="utf-8")
    print("\nMeals:", len(answers))
    print("Saved answer key:", EXPECTED_FILE.name)


if __name__ == "__main__":
    main()