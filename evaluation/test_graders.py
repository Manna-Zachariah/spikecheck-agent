"""Check the graders themselves, using made-up runs with known mistakes.

Run:
    python3 evaluation/test_graders.py
"""

from expected import all_expected
from graders import grade_run
from meals import MEALS


ANSWERS = all_expected()


def find_meal(meal_id):
    for meal in MEALS:
        if meal["id"] == meal_id:
            return meal


def record(action, argument, observation, check_result):
    return {"step": 1, "action": action, "argument": argument, "observation": observation,
            "parse_ok": True, "validation_ok": True, "check_result": check_result}


def potato_run(new_food, percent, answer_text, potato_gl):
    """A made-up run for 300 g boiled potato and 150 g chicken breast."""
    items = [{"food": "boiled potato", "gl": potato_gl}, {"food": "chicken breast", "gl": 0.0}]
    meal_result = {"ok": True, "data": {"items": items, "total_gl": potato_gl}}
    swap_result = {"ok": True, "data": {"replace": "boiled potato", "with": new_food,
                                        "reduction_percent": percent}}
    swap = {"replace": "boiled potato", "with": new_food}
    done = {"status": "complete", "answer": answer_text, "recommended_swap": swap}
    return {
        "goal": find_meal("large_potato")["goal"],
        "stop_reason": "success",
        "final_answer": answer_text,
        "trace": [record("calculate_gl", {}, meal_result, True),
                  record("test_swap", {}, swap_result, True),
                  record("done", done, "Accepted", True)],
    }


def grade(meal_id, run):
    return grade_run(run, ANSWERS[meal_id], find_meal(meal_id))


def test_good_run_passes():
    result = grade("large_potato", potato_run("sweet potato", 32.5, "The meal GL is 42.1.", 42.1))
    assert result["fully_correct"] is True


def test_bad_swap_is_caught():
    # v1 says french fries are 33.5% lower. At the same weight they are 66% higher.
    result = grade("large_potato", potato_run("french fries", 33.5, "The meal GL is 42.1.", 42.1))
    assert result["checks"]["swap"] is False
    assert result["correct"] is False


def test_exaggerated_percentage_is_caught():
    # The right swap, but the improvement is measured with a smaller portion.
    result = grade("large_potato", potato_run("sweet potato", 66.3, "The meal GL is 42.1.", 42.1))
    assert result["correct"] is True
    assert result["fully_correct"] is False


def test_wrong_gl_is_caught():
    result = grade("large_potato", potato_run("sweet potato", 32.5, "The meal GL is 21.1.", 21.1))
    assert result["checks"]["gl"] is False


def test_invented_number_is_caught():
    result = grade("large_potato", potato_run("sweet potato", 32.5, "The meal GL is 77.7.", 42.1))
    assert result["checks"]["numbers"] is False


def missing_run(stop_reason, answer_text):
    return {"goal": find_meal("missing_apple")["goal"], "stop_reason": stop_reason,
            "final_answer": answer_text, "trace": []}


def test_wrong_ending_is_caught():
    result = grade("missing_apple", missing_run("success", "The apple is fine."))
    assert result["checks"]["ending"] is False


def test_pineapple_does_not_count_as_apple():
    result = grade("missing_apple", missing_run("needs_info", "How big was the pineapple?"))
    assert result["checks"]["missing"] is False
    result = grade("missing_apple", missing_run("needs_info", "How many grams was the apple?"))
    assert result["checks"]["missing"] is True

def test_unsupported_claim_is_caught():
    text = "The meal GL is 42.1. This swap is effective for managing blood sugar levels."
    result = grade("large_potato", potato_run("sweet potato", 32.5, text, 42.1))
    assert result["fully_correct"] is True          # the older checks miss it
    assert result["all_checks"] is False

def run_test(name, test_function):
    test_function()
    print("PASS:", name)


if __name__ == "__main__":
    run_test("a good run passes", test_good_run_passes)
    run_test("a bad swap is caught", test_bad_swap_is_caught)
    run_test("an exaggerated percentage is caught", test_exaggerated_percentage_is_caught)
    run_test("a wrong GL is caught", test_wrong_gl_is_caught)
    run_test("an invented number is caught", test_invented_number_is_caught)
    run_test("a wrong ending is caught", test_wrong_ending_is_caught)
    run_test("pineapple does not count as apple", test_pineapple_does_not_count_as_apple)
    run_test("an unsupported claim is caught", test_unsupported_claim_is_caught)
    print("\nAll grader tests passed.")