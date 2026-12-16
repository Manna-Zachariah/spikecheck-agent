"""Did moving to LangGraph change how the agent behaves?

plain_loop.py is the hand-written loop. It uses the SAME tools and checks as
the LangGraph version, so the loop is the only difference. Both loops get the
same fixed model replies, and their traces must be identical.

The replies come from two places:
    the perfect fake model, and the real replies Qwen gave in the v1 runs.

Run:
    python3 evaluation/compare_loops.py
"""

import contextlib
import io
import json
import sys
from pathlib import Path

EVALUATION_FOLDER = Path(__file__).parent
sys.path.insert(0, str(EVALUATION_FOLDER.parent))

import plain_loop
import spikecheck_agent
from expected import all_expected
from meals import MEALS
from perfect_model import make_perfect_model


def make_replay_model(replies):
    """A fake model that repeats recorded replies in order."""
    def replay_model(messages):
        answered = 0
        for message in messages:
            if message["role"] == "assistant":
                answered = answered + 1
        if answered >= len(replies):
            return "no more recorded replies"
        return replies[answered]
    return replay_model


def recorded_replies(meal_id):
    run = json.loads((EVALUATION_FOLDER / "results" / "v1" / (meal_id + "_run1.json")).read_text(encoding="utf-8"))
    replies = []
    for record in run["trace"]:
        if record["step"] > 0:
            replies.append(record["raw_reply"])
    return replies


def same_behaviour(goal, model_function):
    context = {"interactive": False}
    with contextlib.redirect_stdout(io.StringIO()):
        plain = plain_loop.run_agent(goal, context, model_function, None)
        graph = spikecheck_agent.run_agent(goal, context, model_function, None)
    for name in ["stop_reason", "final_answer", "verified_summary", "steps_used", "trace"]:
        if plain[name] != graph[name]:
            print("  DIFFERENT:", name, "for", goal)
            return False
    return True


def main():
    answers = all_expected()
    same = 0
    total = 0
    for meal in MEALS:
        models = [make_perfect_model(meal, answers[meal["id"]]),
                  make_replay_model(recorded_replies(meal["id"]))]
        for model_function in models:
            total = total + 1
            if same_behaviour(meal["goal"], model_function):
                same = same + 1
    print("Identical traces:", same, "of", total)


if __name__ == "__main__":
    main()