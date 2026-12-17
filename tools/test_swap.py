"""Tool: test_swap

Argument: {"items": [...the meal...], "replace": "white bread", "with": "chapati"}

Python recalculates the meal with one food replaced and compares totals.
The new food gets a FAIR PORTION (see fair_portion in meal_math.py), so a
swap cannot look better just because the new portion is smaller.
A swap PASSES only if meal GL drops by at least SWAP_TARGET_PERCENT (20%).
"""

from tools.argument_checks import validate_items
from tools.food_table import (find_food, load_food_table, table_path_from,
                              tool_error_result, unknown_food_result)
from tools.meal_math import calculate_meal, change_text, fair_portion, LOW_GL_MAX, SWAP_TARGET_PERCENT


def validate(argument):
    if type(argument) != dict:
        return False, "Argument must be a dictionary."
    for key in argument:
        if key not in ["items", "replace", "with"]:
            return False, ("Unexpected key: " + str(key) + ". Use only items, replace and with. "
                           "Python chooses the fair portion.")
    for key in ["items", "replace", "with"]:
        if key not in argument:
            return False, "Argument needs items, replace and with."
    for key in ["replace", "with"]:
        if type(argument[key]) != str or argument[key].strip() == "":
            return False, key + " must be a food name."
    return validate_items(argument["items"])


def run(argument, context):
    valid, note = validate(argument)
    if not valid:
        return {"ok": False, "message": note, "data": {}}

    foods, aliases, error = load_food_table(table_path_from(context))
    if error != "":
        return tool_error_result(error)

    target = SWAP_TARGET_PERCENT
    if "swap_target_percent" in context:
        target = context["swap_target_percent"]

    old_food = find_food(argument["replace"], foods, aliases)
    new_food = find_food(argument["with"], foods, aliases)
    if new_food is None:
        return unknown_food_result(argument["with"],
                                   argument["with"] + " is not in the food table, so the swap cannot be tested.")

    before = calculate_meal(argument["items"], foods, aliases)
    if len(before["problems"]) > 0:
        return {
            "ok": False,
            "message": "The original meal has unknown foods or missing portions, so the swap cannot be compared.",
            "data": {"problem": before["problems"][0]["problem"], "problems": before["problems"]},
        }

    # Build the new meal: the same list, with one food replaced.
    new_items = []
    replaced = False
    new_grams = 0.0
    grams_note = ""
    for item in argument["items"]:
        item_food = find_food(item["food"], foods, aliases)
        if not replaced and old_food is not None and item_food["name"] == old_food["name"]:
            new_grams, grams_note = fair_portion(old_food, new_food, float(item["grams"]))
            new_items.append({"food": new_food["name"], "grams": new_grams})
            replaced = True
        else:
            new_items.append(item)

    if not replaced:
        return {
            "ok": False,
            "message": argument["replace"] + " is not one of the foods in this meal.",
            "data": {"problem": "not_in_meal", "problems": [{"food": argument["replace"], "problem": "not_in_meal"}]},
        }

    after = calculate_meal(new_items, foods, aliases)

    reduction = round(before["total_gl"] - after["total_gl"], 1)
    if before["total_gl"] > 0:
        reduction_percent = round(reduction / before["total_gl"] * 100, 1)
    else:
        reduction_percent = 0.0
    passed = reduction_percent >= target

    new_item = None
    for item in after["items"]:
        if item["food"] == new_food["name"]:
            new_item = item

    data = {
        "replace": old_food["name"],
        "with": new_food["name"],
        "with_grams": new_grams,
        "grams_note": grams_note,
        "before_total_gl": before["total_gl"],
        "after_total_gl": after["total_gl"],
        "reduction": reduction,
        "reduction_percent": reduction_percent,
        "target_percent": target,
        "passed": passed,
        "new_item_gl": new_item["gl"],
        "new_item_rating": new_item["rating"],
        "new_item_is_low": new_item["gl"] <= LOW_GL_MAX,
    }

    change = (new_food["name"] + " at " + str(new_grams) + " g: meal GL goes from "
              + str(before["total_gl"]) + " to " + str(after["total_gl"]) + " ("
              + change_text(reduction_percent) + ", target " + str(target) + "% lower).")
    if passed:
        message = "Swap PASSED. " + change
    else:
        message = "Swap did NOT reach the target. " + change + " Try another alternative."

    return {"ok": True, "message": message, "data": data}