"""Run the 20 meals through one version of SpikeCheck and save every trace.

Run:
    python3 evaluation/run_eval.py v1 --perfect     (fake model, takes seconds)
    python3 evaluation/run_eval.py v1               (Qwen, 3 runs per meal)
    python3 evaluation/run_eval.py final            (Qwen, 3 runs per meal)

If it stops halfway, run the same command again. Finished runs are kept.
"""

import contextlib
import io
import json
import sys
import time
from pathlib import Path

from expected import all_expected
from fresh_meals import FRESH_MEALS
from graders import grade_run
from meals import MEALS
from perfect_model import make_perfect_model


EVALUATION_FOLDER = Path(__file__).parent
PROJECT_FOLDER = EVALUATION_FOLDER.parent
VERSION_FOLDERS = {"v1": PROJECT_FOLDER / "v1", "final": PROJECT_FOLDER}
RUNS_PER_MEAL = 3


def load_agent(version):
    """Import spikecheck_agent.py from the folder of the chosen version."""
    sys.path.insert(0, str(VERSION_FOLDERS[version]))
    import spikecheck_agent
    print("Testing:", spikecheck_agent.__file__)
    return spikecheck_agent.run_agent


def run_once(run_agent, meal, model_function):
    """Run one meal quietly. Nobody is there to answer questions."""
    start = time.time()
    with contextlib.redirect_stdout(io.StringIO()):
        run = run_agent(meal["goal"], {"interactive": False}, model_function, None)
    run["seconds"] = round(time.time() - start, 1)
    return run


def main():
    arguments = sys.argv[1:]
    if len(arguments) == 0 or arguments[0] not in VERSION_FOLDERS:
        print(__doc__)
        return
    version = arguments[0]
    use_perfect = "--perfect" in arguments

    run_agent = load_agent(version)
    answers = all_expected()
    folder_name = version
    runs = RUNS_PER_MEAL
    meals = MEALS
    if "--fresh" in arguments:
        meals = FRESH_MEALS
        folder_name = version + "_fresh"
        runs = 1                    # the v1 runs showed that repeats are identical
    if use_perfect:
        folder_name = folder_name + "_perfect"
        runs = 1                    # the fake model always does the same thing
    trace_folder = EVALUATION_FOLDER / "results" / folder_name
    trace_folder.mkdir(parents=True, exist_ok=True)

    total = len(meals) * runs
    number = 0
    for run_number in range(1, runs + 1):
        for meal in meals:
            number = number + 1
            label = "[" + str(number) + "/" + str(total) + "] " + meal["id"] + " run " + str(run_number)
            trace_file = trace_folder / (meal["id"] + "_run" + str(run_number) + ".json")
            if trace_file.exists() and not use_perfect:
                print(label, "already done")
                continue

            model_function = None       # None means the real Qwen model
            if use_perfect:
                model_function = make_perfect_model(meal, answers[meal["id"]])
            run = run_once(run_agent, meal, model_function)

            if run["stop_reason"] == "model_error":
                print(label, "MODEL ERROR:", run["trace"][-1]["observation"])
                print("This run was not saved. Check that Ollama is open, then run the same command again.")
                return

            run["version"] = version
            run["meal_id"] = meal["id"]
            run["run_number"] = run_number
            if use_perfect:
                run["model"] = "perfect fake model"
            trace_file.write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8")

            grade = grade_run(run, answers[meal["id"]], meal)
            word = "WRONG"
            if grade["correct"]:
                word = "correct"
            print(label, "-", word, "-", run["stop_reason"], "-", grade["swap"], "-", run["seconds"], "s")

    print("\nFinished. Now run: python3 evaluation/summary.py", folder_name)


if __name__ == "__main__":
    main()