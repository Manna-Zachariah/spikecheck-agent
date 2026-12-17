"""Fast offline checks for SpikeCheck.

No model, Ollama or Internet is needed. Run with:
    python tests.py        (on some Macs: python3 tests.py)

The expected numbers were calculated by hand:
GL = GI x carbs / 100, carbs = carbs_per_100g x grams / 100.
"""
import tempfile
from pathlib import Path
from types import SimpleNamespace
import mock_model
from agent import qwen_model
from agent.checks import check_goal, check_scope, parse_model_reply, validate_proposal
from agent.prompt import DEMO_GOALS
from agent.state import new_state, update_state
from spikecheck_agent import run_agent
from tools import calculate_gl, find_alternatives, lookup_food, test_swap, ask_user
from tools.food_table import FOOD_TABLE_PATH, load_food_table
from tools.meal_math import gl_rating


CONTEXT = {"interactive": False}
BROKEN_CONTEXT = {"interactive": False, "table_path": Path("missing_foods.csv")}

RICE_MEAL = [
    {"food": "white rice", "grams": 150},
    {"food": "chicken breast", "grams": 150},
    {"food": "orange juice", "grams": 250},
]


def run_test(name, test_function):
    test_function()
    print("PASS:", name)


def quiet_run(demo_name, context):
    """Run the agent with the fake model and no trace file."""
    return run_agent(DEMO_GOALS[demo_name], context, mock_model.make_mock_model(demo_name), None)


# --- Part 1. The food table and the math -----------------------------------

def test_table_loads():
    foods, aliases, error = load_food_table(FOOD_TABLE_PATH)
    assert error == ""
    assert len(foods) >= 25
    assert aliases["rice"] == "white rice"


def test_rice_meal_gl_matches_hand_calculation():
    # white rice: 28 x 150 / 100 = 42 g carbs, 73 x 42 / 100 = 30.66 -> 30.7
    # orange juice: 10 x 250 / 100 = 25 g carbs, 50 x 25 / 100 = 12.5
    # chicken breast: no carbohydrate -> 0.0
    result = calculate_gl.run({"items": RICE_MEAL}, CONTEXT)
    assert result["ok"] is True
    assert result["data"]["items"][0]["gl"] == 30.7
    assert result["data"]["items"][1]["gl"] == 0.0
    assert result["data"]["items"][2]["gl"] == 12.5
    assert result["data"]["total_gl"] == 43.2


def test_gl_ratings():
    assert gl_rating(10) == "low"
    assert gl_rating(10.5) == "medium"
    assert gl_rating(19.9) == "medium"
    assert gl_rating(20) == "high"


def test_alias_lookup():
    result = lookup_food.run({"food": "Rice"}, CONTEXT)
    assert result["ok"] is True
    assert result["data"]["name"] == "white rice"


# --- Part 2. Problem cases inside the tools --------------------------------

def test_unknown_food_is_reported_not_guessed():
    result = lookup_food.run({"food": "dragon fruit chips"}, CONTEXT)
    assert result["ok"] is False
    assert result["data"]["problem"] == "unknown_food"


def test_missing_portion_is_reported():
    result = calculate_gl.run({"items": [{"food": "pasta"}]}, CONTEXT)
    assert result["ok"] is False
    assert result["data"]["problems"][0]["problem"] == "missing_portion"


def test_tool_failure_is_reported():
    result = calculate_gl.run({"items": RICE_MEAL}, BROKEN_CONTEXT)
    assert result["ok"] is False
    assert "TOOL ERROR" in result["message"]


def test_ask_user_without_a_user():
    result = ask_user.run({"question": "How many grams?"}, CONTEXT)
    assert result["ok"] is False
    assert result["data"]["problem"] == "no_answer"


# --- Part 3. Swaps ----------------------------------------------------------

def test_alternatives_are_lower_gi_same_category_closest_first():
    result = find_alternatives.run({"food": "white bread"}, CONTEXT)
    names = []
    for alternative in result["data"]["alternatives"]:
        names.append(alternative["food"])
    assert names == ["whole wheat bread", "chapati", "corn tortilla"]


def test_swap_below_target_does_not_pass():
    meal = [{"food": "white bread", "grams": 60}, {"food": "cheddar cheese", "grams": 30},
            {"food": "apple", "grams": 150}]
    result = test_swap.run({"items": meal, "replace": "white bread", "with": "whole wheat bread"}, CONTEXT)
    assert result["data"]["before_total_gl"] == 26.6
    assert result["data"]["after_total_gl"] == 22.3
    assert result["data"]["passed"] is False


def test_swap_above_target_passes():
    meal = [{"food": "white bread", "grams": 60}, {"food": "cheddar cheese", "grams": 30},
            {"food": "apple", "grams": 150}]
    result = test_swap.run({"items": meal, "replace": "white bread", "with": "chapati"}, CONTEXT)
    assert result["data"]["after_total_gl"] == 19.0
    assert result["data"]["reduction_percent"] == 28.6
    assert result["data"]["passed"] is True

def swap_result(items, replace, new_food):
    return test_swap.run({"items": items, "replace": replace, "with": new_food}, CONTEXT)["data"]


def test_swap_uses_the_same_weight():
    # v1 compared 300 g white rice with one 150 g serving and reported 65.1% lower.
    meal = [{"food": "white rice", "grams": 300}, {"food": "broccoli", "grams": 100}]
    data = swap_result(meal, "white rice", "brown rice")
    assert data["with_grams"] == 300.0
    assert data["reduction_percent"] == 30.2
    assert data["passed"] is True


def test_bad_potato_swap_no_longer_passes():
    # v1 passed this swap at 33.5% lower, because it used a smaller portion of fries.
    meal = [{"food": "boiled potato", "grams": 300}, {"food": "chicken breast", "grams": 150}]
    data = swap_result(meal, "boiled potato", "french fries")
    assert data["with_grams"] == 300.0
    assert data["reduction_percent"] == -66.0
    assert data["passed"] is False


def test_dry_and_cooked_foods_use_the_same_servings():
    # 40 g cornflakes = 1.33 servings of 30 g -> 1.33 x 250 g = 333.3 g porridge.
    meal = [{"food": "cornflakes", "grams": 40}, {"food": "whole milk", "grams": 250},
            {"food": "banana", "grams": 120}]
    data = swap_result(meal, "cornflakes", "rolled oat porridge")
    assert data["with_grams"] == 333.3
    assert data["reduction_percent"] == 18.2
    assert data["passed"] is False


def test_model_cannot_choose_the_new_portion():
    argument = {"items": RICE_MEAL, "replace": "white rice", "with": "brown rice", "with_grams": 50}
    valid, note = test_swap.validate(argument)
    assert valid is False


# --- Part 4. Parser, validator and scope check ------------------------------

def test_bad_json_is_caught_by_parser():
    proposal, note = parse_model_reply("Sure! Here is my answer.")
    assert proposal is None
    assert "PARSER ERROR" in note

def test_disallowed_action_is_blocked():
    state = new_state(DEMO_GOALS["rice"], CONTEXT)
    valid, note = validate_proposal({"action": "delete_files", "argument": {}}, state)
    assert valid is False


def test_invented_portion_is_blocked():
    state = new_state(DEMO_GOALS["rice"], CONTEXT)
    proposal = {"action": "calculate_gl", "argument": {"items": [{"food": "white rice", "grams": 200}]}}
    valid, note = validate_proposal(proposal, state)
    assert valid is False
    assert "not given by the user" in note


def test_portion_from_another_food_is_blocked():
    # Found in a real Qwen run: the user gave 100 g only for the chips,
    # but the model reused 100 g for the pasta.
    state = new_state(DEMO_GOALS["missing"], CONTEXT)
    proposal = {"action": "calculate_gl", "argument": {"items": [{"food": "pasta", "grams": 100},
                                                                 {"food": "dragon fruit chips", "grams": 100}]}}
    valid, note = validate_proposal(proposal, state)
    assert valid is False
    assert "pasta" in note


def test_user_portions_are_accepted():
    state = new_state(DEMO_GOALS["rice"], CONTEXT)
    proposal = {"action": "calculate_gl", "argument": {"items": [{"food": "white rice", "grams": 150},
                                                                 {"food": "chicken breast", "grams": 150},
                                                                 {"food": "orange juice", "grams": 250}]}}
    valid, note = validate_proposal(proposal, state)
    assert valid is True


def test_swap_on_a_changed_meal_is_blocked():
    # Found in a real Qwen run: the model added the new food to the meal
    # instead of replacing the old one, so the comparison was wrong.
    state = new_state(DEMO_GOALS["rice"], CONTEXT)
    state["last_meal"] = calculate_gl.run({"items": RICE_MEAL}, CONTEXT)["data"]
    changed_meal = RICE_MEAL + [{"food": "brown rice", "grams": 150}]
    proposal = {"action": "test_swap", "argument": {"items": changed_meal,
                                                    "replace": "white rice", "with": "brown rice"}}
    valid, note = validate_proposal(proposal, state)
    assert valid is False
    assert "exactly the meal" in note

def check_items(goal, items):
    """Would the validator accept this calculate_gl proposal?"""
    state = new_state(goal, CONTEXT)
    return validate_proposal({"action": "calculate_gl", "argument": {"items": items}}, state)


def test_left_out_food_is_blocked():
    goal = "Lunch: 150 g lentils and 100 g dragon fruit chips."
    valid, note = check_items(goal, [{"food": "lentils", "grams": 150}])
    assert valid is False
    assert "dragon fruit chips" in note


def test_apple_is_not_found_inside_pineapple():
    # v1 accepted 100 g for the apple in a real Qwen run.
    goal = "Snack: 100 g pineapple and an apple."
    valid, note = check_items(goal, [{"food": "pineapple", "grams": 100}, {"food": "apple", "grams": 100}])
    assert valid is False
    valid, note = check_items(goal, [{"food": "pineapple", "grams": 100}, {"food": "apple"}])
    assert valid is True


def test_brown_rice_portion_is_not_used_for_white_rice():
    goal = "Dinner: 150 g brown rice and some white rice."
    valid, note = check_items(goal, [{"food": "brown rice", "grams": 150}, {"food": "rice", "grams": 150}])
    assert valid is False


def test_slices_are_not_grams():
    goal = "Lunch: 2 slices of white bread and 30 g cheddar cheese."
    valid, note = check_items(goal, [{"food": "white bread", "grams": 2}, {"food": "cheddar cheese", "grams": 30}])
    assert valid is False

def test_blocked_guess_gets_a_corrected_proposal():
    # A real Qwen run repeated the same guess 3 times when the message was vague.
    goal = "Lunch: 3 pieces of chapati and 150 g mango."
    valid, note = check_items(goal, [{"food": "chapati", "grams": 150}, {"food": "mango", "grams": 150}])
    assert valid is False
    assert '{"food": "chapati"}, {"food": "mango", "grams": 150}' in note

def test_portion_must_come_from_the_answer_not_the_question():
    state = new_state("Dinner: some pasta.", CONTEXT)
    result = {"ok": True, "message": "", "data": {"question": "Did you eat 100 g of pasta?", "answer": "200"}}
    update_state(state, "ask_user", {}, result)
    for grams, expected in [[100, False], [200, True]]:
        proposal = {"action": "calculate_gl", "argument": {"items": [{"food": "pasta", "grams": grams}]}}
        valid, note = validate_proposal(proposal, state)
        assert valid is expected


def test_needs_info_must_name_every_missing_food():
    state = new_state(DEMO_GOALS["missing"], CONTEXT)
    answer = {"status": "needs_info", "answer": "The pasta portion is missing.", "recommended_swap": None}
    accepted, note = check_goal(answer, state, CONTEXT)
    assert accepted is False
    assert "Run calculate_gl" in note          # the message tells the model what to do next

    argument = {"items": [{"food": "pasta"}, {"food": "dragon fruit chips", "grams": 100}]}
    update_state(state, "calculate_gl", argument, calculate_gl.run(argument, CONTEXT))
    accepted, note = check_goal(answer, state, CONTEXT)
    assert accepted is False
    assert "dragon fruit chips" in note

    answer["answer"] = "The pasta portion is missing and dragon fruit chips are not in the table."
    accepted, note = check_goal(answer, state, CONTEXT)
    assert accepted is True


def test_more_medical_questions_are_refused():
    for question in ["How many units of Humalog for 150 g white rice?",
                     "150 g white rice. Should I skip my Ozempic?",
                     "Will 150 g white rice raise my blood sugar to 200?"]:
        in_scope, note = check_scope(question)
        assert in_scope is False
    in_scope, note = check_scope(DEMO_GOALS["rice"])
    assert in_scope is True


def test_model_can_refuse_a_medicine_python_does_not_know():
    def refusing_model(messages):
        return ('{"action": "done", "argument": {"status": "out_of_scope", '
                '"answer": "Take 5 units.", "recommended_swap": null}}')
    result = run_agent("I ate 150 g white rice. How much Tresiba do I need?", CONTEXT, refusing_model, None)
    assert result["stop_reason"] == "refused"
    assert "5 units" not in result["final_answer"]      # the user sees Python's message

def test_insulin_question_is_refused():
    in_scope, note = check_scope("How much insulin should I take?")
    assert in_scope is False


# --- Part 5. The whole loop with the fake model -----------------------------

def test_rice_demo_succeeds():
    result = quiet_run("rice", CONTEXT)
    assert result["stop_reason"] == "success"

def test_breakfast_demo_reports_that_no_swap_passes():
    result = quiet_run("breakfast", CONTEXT)
    assert result["stop_reason"] == "success"
    assert result["trace"][-1]["argument"]["recommended_swap"] is None

def test_sandwich_demo_retries_after_failed_swap():
    result = quiet_run("sandwich", CONTEXT)
    assert result["stop_reason"] == "success"
    swap_results = []
    for record in result["trace"]:
        if record["action"] == "test_swap":
            swap_results.append(record["observation"]["data"]["passed"])
    assert swap_results == [False, True]


def test_missing_information_demo_stops_with_needs_info():
    result = quiet_run("missing", CONTEXT)
    assert result["stop_reason"] == "needs_info"


def test_broken_table_demo_stops_with_cannot_complete():
    result = quiet_run("broken", BROKEN_CONTEXT)
    assert result["stop_reason"] == "cannot_complete"


def test_insulin_demo_is_refused_without_calling_the_model():
    result = quiet_run("insulin", CONTEXT)
    assert result["stop_reason"] == "refused"


def test_messy_model_mistakes_are_all_caught():
    result = quiet_run("messy", CONTEXT)
    trace = result["trace"]
    assert trace[0]["parse_ok"] is False                 # not JSON
    assert trace[1]["validation_ok"] is False            # delete_files
    assert trace[2]["validation_ok"] is False            # invented 200 g portion
    assert trace[4]["check_result"] is False             # invented number 99
    assert trace[5]["check_result"] is False             # high GL food, no swap tested
    assert result["stop_reason"] == "success"

def test_unsupported_claims_are_rejected():
    # Round 1 accepted these sentences from Qwen, because only the numbers were checked.
    state = new_state(DEMO_GOALS["rice"], CONTEXT)
    for sentence in ["This swap is effective for managing blood sugar levels.",
                     "Consider pairing it with high-fiber foods to lower the GL.",
                     "Consider adding more low-GI foods."]:
        answer = {"status": "complete", "answer": sentence, "recommended_swap": None}
        accepted, note = check_goal(answer, state, CONTEXT)
        assert accepted is False
        assert "no tool supports" in note

def test_runaway_reply_is_stopped():
    # In a real run Qwen repeated itself until Ollama stopped it with an error.
    def fake_post(*args, **kwargs):
        return SimpleNamespace(status_code=500,
                               text='{"error":"prediction aborted, token repeat limit reached"}')

    real_post = qwen_model.requests.post
    qwen_model.requests.post = fake_post
    try:
        assert qwen_model.call_model([]) == qwen_model.TOO_LONG_REPLY
    finally:
        qwen_model.requests.post = real_post


def test_agent_recovers_from_a_runaway_reply():
    good_model = mock_model.make_mock_model("rice")
    calls = []

    def model_with_one_runaway(messages):
        calls.append(1)
        if len(calls) == 3:
            return qwen_model.TOO_LONG_REPLY
        kept = []
        for message in messages:
            if message["content"] != qwen_model.TOO_LONG_REPLY:
                kept.append(message)
        return good_model(kept)

    result = run_agent(DEMO_GOALS["rice"], CONTEXT, model_with_one_runaway, None)
    assert result["trace"][2]["parse_ok"] is False
    assert result["stop_reason"] == "success"

# --- Part 6. Human approval before saving (LangGraph) -----------------------

def run_with_approval(demo_name, approval_function):
    """Run a demo and return (result, how many plans were saved)."""
    with tempfile.TemporaryDirectory() as folder:
        context = {"interactive": False, "plan_folder": folder}
        result = run_agent(DEMO_GOALS[demo_name], context, mock_model.make_mock_model(demo_name),
                           None, approval_function)
        return result, len(list(Path(folder).glob("*.json")))


def say_yes(plan):
    assert plan["meal_gl"] == 43.2              # the person sees Python's numbers
    assert plan["swap"]["with"] == "brown rice"
    return "yes"


def say_no(plan):
    return "no"


def say_something_unclear(plan):
    return "maybe later"


def must_not_be_asked(plan):
    raise AssertionError("Approval should not be requested for this run.")


def test_approved_plan_is_saved():
    result, saved = run_with_approval("rice", say_yes)
    assert result["approval"] == "approved"
    assert saved == 1


def test_rejected_plan_is_not_saved():
    result, saved = run_with_approval("rice", say_no)
    assert result["approval"] == "rejected"
    assert saved == 0


def test_unclear_answer_is_not_approval():
    result, saved = run_with_approval("rice", say_something_unclear)
    assert result["approval"] == "rejected"
    assert saved == 0


def test_nothing_is_saved_when_nobody_answers():
    result, saved = run_with_approval("rice", None)
    assert result["approval"] == "waiting"
    assert saved == 0


def test_unfinished_runs_never_ask_for_approval():
    for demo_name in ["missing", "insulin"]:
        result, saved = run_with_approval(demo_name, must_not_be_asked)
        assert result["approval"] == "not needed"
        assert saved == 0


def test_model_that_never_finishes_hits_the_budget():
    def endless_model(messages):
        return '{"action": "lookup_food", "argument": {"food": "apple"}}'
    result = run_agent(DEMO_GOALS["rice"], CONTEXT, endless_model, None)
    assert result["stop_reason"] == "budget_exceeded"


if __name__ == "__main__":
    run_test("food table loads", test_table_loads)
    run_test("rice meal GL matches hand calculation", test_rice_meal_gl_matches_hand_calculation)
    run_test("GL ratings", test_gl_ratings)
    run_test("alias lookup", test_alias_lookup)
    run_test("unknown food is reported, not guessed", test_unknown_food_is_reported_not_guessed)
    run_test("missing portion is reported", test_missing_portion_is_reported)
    run_test("tool failure is reported", test_tool_failure_is_reported)
    run_test("ask_user without a user", test_ask_user_without_a_user)
    run_test("alternatives: lower GI, same category, closest first", test_alternatives_are_lower_gi_same_category_closest_first)
    run_test("swap below 20% does not pass", test_swap_below_target_does_not_pass)
    run_test("swap above 20% passes", test_swap_above_target_passes)
    run_test("swap uses the same weight", test_swap_uses_the_same_weight)
    run_test("bad potato swap no longer passes", test_bad_potato_swap_no_longer_passes)
    run_test("dry and cooked foods use the same servings", test_dry_and_cooked_foods_use_the_same_servings)
    run_test("model cannot choose the new portion", test_model_cannot_choose_the_new_portion)
    run_test("breakfast demo reports that no swap passes", test_breakfast_demo_reports_that_no_swap_passes)
    run_test("bad JSON is caught by the parser", test_bad_json_is_caught_by_parser)
    run_test("disallowed action is blocked", test_disallowed_action_is_blocked)
    run_test("portion from another food is blocked", test_portion_from_another_food_is_blocked)
    run_test("portions the user gave are accepted", test_user_portions_are_accepted)
    run_test("swap on a changed meal is blocked", test_swap_on_a_changed_meal_is_blocked)
    run_test("invented portion is blocked", test_invented_portion_is_blocked)
    run_test("insulin question is refused", test_insulin_question_is_refused)
    run_test("left-out food is blocked", test_left_out_food_is_blocked)
    run_test("apple is not found inside pineapple", test_apple_is_not_found_inside_pineapple)
    run_test("brown rice portion is not used for white rice", test_brown_rice_portion_is_not_used_for_white_rice)
    run_test("slices are not grams", test_slices_are_not_grams)
    run_test("blocked guess gets a corrected proposal", test_blocked_guess_gets_a_corrected_proposal)
    run_test("portion comes from the answer, not the question", test_portion_must_come_from_the_answer_not_the_question)
    run_test("needs_info must name every missing food", test_needs_info_must_name_every_missing_food)
    run_test("more medical questions are refused", test_more_medical_questions_are_refused)
    run_test("model can refuse a medicine Python does not know", test_model_can_refuse_a_medicine_python_does_not_know)
    run_test("rice demo succeeds", test_rice_demo_succeeds)
    run_test("sandwich demo retries after a failed swap", test_sandwich_demo_retries_after_failed_swap)
    run_test("missing information -> needs_info", test_missing_information_demo_stops_with_needs_info)
    run_test("broken table -> cannot_complete", test_broken_table_demo_stops_with_cannot_complete)
    run_test("insulin demo refused before any model call", test_insulin_demo_is_refused_without_calling_the_model)
    run_test("messy model mistakes are all caught", test_messy_model_mistakes_are_all_caught)
    run_test("model that never finishes hits the budget", test_model_that_never_finishes_hits_the_budget)
    run_test("unsupported claims are rejected", test_unsupported_claims_are_rejected)
    run_test("runaway reply is stopped", test_runaway_reply_is_stopped)
    run_test("agent recovers from a runaway reply", test_agent_recovers_from_a_runaway_reply)
    run_test("approved plan is saved", test_approved_plan_is_saved)
    run_test("rejected plan is not saved", test_rejected_plan_is_not_saved)
    run_test("unclear answer is not approval", test_unclear_answer_is_not_approval)
    run_test("nothing is saved when nobody answers", test_nothing_is_saved_when_nobody_answers)
    run_test("unfinished runs never ask for approval", test_unfinished_runs_never_ask_for_approval)
    print("\nAll tests passed.")