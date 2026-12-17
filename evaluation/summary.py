"""Grade saved traces and print a results table. No model is needed.

Run:
    python3 evaluation/summary.py v1
"""

import csv
import json
import sys
from pathlib import Path

from expected import all_expected
from graders import grade_run
from fresh_meals import FRESH_MEALS
from meals import MEALS


RESULTS_FOLDER = Path(__file__).parent / "results"


def grade_folder(folder_name):
    """Grade every saved run. Returns a list of rows, one for each run."""
    answers = all_expected()
    rows = []
    for meal in MEALS + FRESH_MEALS:
        for trace_file in sorted((RESULTS_FOLDER / folder_name).glob(meal["id"] + "_run*.json")):
            run = json.loads(trace_file.read_text(encoding="utf-8"))
            grade = grade_run(run, answers[meal["id"]], meal)
            row = {"meal": meal["id"], "type": meal["type"], "run": run["run_number"],
                   "correct": grade["correct"], "fully_correct": grade["fully_correct"],
                   "all_checks": grade["all_checks"]}
            for name in grade["checks"]:
                row["check_" + name] = grade["checks"][name]
            for name in ["stop_reason", "swap", "reported_percent", "fair_percent", "steps", "rejections"]:
                row[name] = grade[name]
            row["seconds"] = run["seconds"]
            rows.append(row)
    return rows


def count_true(rows, column):
    """Returns (how many are True, how many the check applied to)."""
    right = 0
    applied = 0
    for row in rows:
        if row[column] is not None:
            applied = applied + 1
            if row[column] is True:
                right = right + 1
    return right, applied


def score(rows, column):
    right, applied = count_true(rows, column)
    if applied == 0:
        return "-"
    return str(right) + "/" + str(applied) + " (" + str(round(100 * right / applied)) + "%)"


def average(rows, column):
    total = 0
    for row in rows:
        total = total + row[column]
    return round(total / len(rows), 1)


def print_summary(folder_name, rows):
    print("\nRESULTS FOR", folder_name, "-", len(rows), "runs")

    print("\nOverall")
    print("  Correct outcome:                    ", score(rows, "correct"))
    print("  Correct outcome and fair percentage:", score(rows, "fully_correct"))
    print("  Both, and no unsupported claims:    ", score(rows, "all_checks"))
    print("  Python rejections per run:          ", average(rows, "rejections"))
    print("  Steps per run:                      ", average(rows, "steps"))
    print("  Seconds per run:                    ", average(rows, "seconds"))

    print("\nBy check")
    for name in ["ending", "gl", "swap", "numbers", "missing", "percent", "claims"]:
        print("  " + name.ljust(10), score(rows, "check_" + name))

    print("\nBy type of meal (correct outcome | with fair percentage)")
    types = []
    for row in rows:
        if row["type"] not in types:
            types.append(row["type"])
    for meal_type in types:
        group = []
        for row in rows:
            if row["type"] == meal_type:
                group.append(row)
        print("  " + meal_type.ljust(20), score(group, "correct").ljust(13), "|", score(group, "fully_correct"))

    print("\nRuns with a problem")
    for row in rows:
        if row["all_checks"]:
            continue
        failed = []
        for name in ["ending", "gl", "swap", "numbers", "missing", "percent", "claims"]:
            if row["check_" + name] is False:
                failed.append(name)
        line = "  " + row["meal"] + " run " + str(row["run"]) + ": " + ", ".join(failed)
        line = line + " | ended: " + row["stop_reason"] + " | swap: " + row["swap"]
        if row["reported_percent"] is not None:
            line = line + " | said " + str(row["reported_percent"]) + "%, fair " + str(row["fair_percent"]) + "%"
        print(line)


def main():
    if len(sys.argv) < 2 or not (RESULTS_FOLDER / sys.argv[1]).exists():
        print(__doc__)
        return
    folder_name = sys.argv[1]
    rows = grade_folder(folder_name)
    if len(rows) == 0:
        print("No saved runs in", folder_name)
        return
    print_summary(folder_name, rows)

    csv_file = RESULTS_FOLDER / (folder_name + "_results.csv")
    with open(csv_file, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print("\nSaved:", csv_file.name)


if __name__ == "__main__":
    main()