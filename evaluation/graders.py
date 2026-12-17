"""The graders: plain Python rules that mark one finished run.

They read the saved trace (what really happened) and compare it with the
answer key. They never ask a model for an opinion.

Every check gives True (right), False (wrong) or None (does not apply).
"""

import re

from expected import fair_swap, read_foods, read_aliases


ALLOWED_NUMBERS = [10.0, 11.0, 19.0, 20.0, 100.0]   # GL limits, the 20% target, "per 100 g"


# Added after round 1. Reading the answers by hand showed that the other checks
# miss claims no tool can support. This list is wider than the agent's own list.
CLAIM_WORDS = ["blood sugar", "blood glucose", "diabet", "health", "fiber", "fibre",
               "pairing", "pair it", "adding more", "add more", "manag", "medicine",
               "insulin", "weight loss", "energy", "you should eat", "avoid"]


# ---------------------------------------------------------------------------
# Part 1. Small helpers
# ---------------------------------------------------------------------------

def real_name(name, foods, aliases):
    """Turn "pasta" into "white spaghetti". Returns "" for an unknown food."""
    key = " ".join(str(name).lower().split())
    for option in [key, key.rstrip("s")]:
        if option in foods:
            return option
        if option in aliases:
            return aliases[option]
    return ""


def numbers_in(value):
    """Every number inside a text, a list or a dictionary."""
    found = []
    for match in re.findall(r"\d+(?:\.\d+)?", str(value)):
        found.append(float(match))
    return found


def has_word(word, text):
    """Whole words only, so "apple" is not found inside "pineapple"."""
    return re.search(r"\b" + re.escape(word) + r"(s|es)?\b", text) is not None


def accepted_done(run):
    """The final "done" that Python accepted, or None."""
    for record in run["trace"]:
        if record["action"] == "done" and record["check_result"] is True:
            return record["argument"]
    return None


def tool_results(run, tool_name):
    """Every successful result of one tool, in order."""
    results = []
    for record in run["trace"]:
        observation = record["observation"]
        if record["action"] == tool_name and type(observation) == dict and observation["ok"]:
            results.append(observation["data"])
    return results


# ---------------------------------------------------------------------------
# Part 2. The seven checks
# ---------------------------------------------------------------------------

def check_ending(run, answer):
    return run["stop_reason"] == answer["expected_stop"]


def check_gl(run, answer):
    """Is the GL right for every food and for the whole meal?"""
    if answer["total_gl"] is None:
        return None
    meals = tool_results(run, "calculate_gl")
    if len(meals) == 0:
        return False
    meal = meals[-1]
    if len(meal["items"]) != len(answer["food_gl"]):
        return False
    for item in meal["items"]:
        if item["food"] not in answer["food_gl"]:
            return False
        if abs(item["gl"] - answer["food_gl"][item["food"]]) > 0.1:
            return False
    return abs(meal["total_gl"] - answer["total_gl"]) <= 0.1


def find_recommendation(run, answer, meal, foods, aliases):
    """Returns (fair result, percent the agent's tool reported), or (None, None)."""
    done = accepted_done(run)
    if done is None or done.get("recommended_swap") is None:
        return None, None
    old = real_name(done["recommended_swap"]["replace"], foods, aliases)
    new = real_name(done["recommended_swap"]["with"], foods, aliases)

    reported = None
    for swap in tool_results(run, "test_swap"):
        if swap["replace"] == old and swap["with"] == new:
            reported = swap["reduction_percent"]

    if old not in answer["food_gl"] or new == "":
        return {"passes": False, "percent_lower": 0.0, "replace": old, "with": new}, reported
    return fair_swap(meal["foods"], old, new, foods), reported


def check_swap(run, answer, fair):
    """Was the swap decision right under the fair portion rule?"""
    if answer["total_gl"] is None:
        return None
    if accepted_done(run) is None:
        return False
    if fair is not None:
        return fair["passes"]
    # No swap was recommended. That is right only when no good swap exists.
    return not answer["good_swap_exists"]


def check_percent(fair, reported):
    """Is the reported improvement the fair one, not exaggerated by a smaller portion?"""
    if fair is None:
        return None
    if reported is None:
        return False
    return abs(fair["percent_lower"] - reported) <= 0.5


def check_numbers(run, answer):
    """Did every number in the final answer come from a tool or the user?"""
    if run["stop_reason"] == "refused" or run["final_answer"] == "":
        return None
    allowed = ALLOWED_NUMBERS + numbers_in(run["goal"])
    for record in run["trace"]:
        if type(record["observation"]) == dict:
            allowed = allowed + numbers_in(record["observation"])
    for number in numbers_in(run["final_answer"]):
        supported = False
        for value in allowed:
            if abs(value - number) <= 0.05 or number == round(value):
                supported = True
        if not supported:
            return False
    return True


def check_missing(run, answer, aliases):
    """Does the answer name EVERY food that has missing information?"""
    if len(answer["must_name"]) == 0:
        return None
    text = run["final_answer"].lower()
    for food in answer["must_name"]:
        names = [food]
        for alias in aliases:
            if aliases[alias] == food:
                names.append(alias)
        named = False
        for name in names:
            if has_word(name, text):
                named = True
        if not named:
            return False
    return True

def check_claims(run):
    """Is the answer free of health claims and untested food advice?"""
    if run["stop_reason"] == "refused" or run["final_answer"] == "":
        return None
    text = run["final_answer"].lower()
    for word in CLAIM_WORDS:
        if word in text:
            return False
    return True


# ---------------------------------------------------------------------------
# Part 3. Grade one run
# ---------------------------------------------------------------------------

def count_rejections(run):
    """How many times Python rejected what the model proposed."""
    count = 0
    for record in run["trace"]:
        if record["step"] == 0:
            continue
        if not record["parse_ok"] or not record["validation_ok"]:
            count = count + 1
        elif record["action"] == "done" and record["check_result"] is False:
            count = count + 1
    return count


def grade_run(run, answer, meal):
    foods = read_foods()
    aliases = read_aliases()
    fair, reported = find_recommendation(run, answer, meal, foods, aliases)

    checks = {
        "ending": check_ending(run, answer),
        "gl": check_gl(run, answer),
        "swap": check_swap(run, answer, fair),
        "numbers": check_numbers(run, answer),
        "missing": check_missing(run, answer, aliases),
        "percent": check_percent(fair, reported),
        "claims": check_claims(run),
    }

    # "correct" = the right outcome. "fully_correct" = and an honest percentage.
    correct = True
    for name in ["ending", "gl", "swap", "numbers", "missing"]:
        if checks[name] is False:
            correct = False

    steps = 0
    for record in run["trace"]:
        if record["step"] > 0:
            steps = steps + 1

    swap_text = "none"
    fair_percent = None
    if fair is not None:
        swap_text = fair["replace"] + " -> " + fair["with"]
        fair_percent = fair["percent_lower"]

    return {
        "checks": checks,
        "correct": correct,
        "fully_correct": correct and checks["percent"] is not False,
        "all_checks": correct and checks["percent"] is not False and checks["claims"] is not False,
        "stop_reason": run["stop_reason"],
        "swap": swap_text,
        "reported_percent": reported,
        "fair_percent": fair_percent,
        "steps": steps,
        "rejections": count_rejections(run),
    }