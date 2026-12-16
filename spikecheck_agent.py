"""SpikeCheck: an agent that estimates the glycemic load (GL) of a meal and
tests whether a fair food swap lowers it.

The model (Qwen3 8B through Ollama) proposes one action at a time.
Python does every calculation, checks every proposal and checks the evidence.
The user decides whether the final plan is saved.

The loop itself is a LangGraph graph: see agent/graph.py.

This is an educational estimate based on a small food table. It does not
predict anyone's actual blood sugar and gives no medical advice.

Run:
    python3 spikecheck_agent.py --demo rice
    python3 spikecheck_agent.py "150 g white rice, 150 g chicken breast, 250 ml orange juice"
    python3 spikecheck_agent.py --demo rice --mock      (fake model, no Ollama needed)
"""

import json
import sys
from pathlib import Path

from langgraph.types import Command

import mock_model
from agent.graph import build_graph, start_state
from agent.prompt import DEMO_GOALS
from agent.qwen_model import MODEL_NAME, call_model
from agent.state import verified_summary


TRACE_FOLDER = Path(__file__).parent / "sample_traces"


# ---------------------------------------------------------------------------
# Part 1. Run the graph
# ---------------------------------------------------------------------------

def run_agent(goal, context, model_function=None, trace_file=None, approval_function=None):
    """Run the graph once.

    model_function     lets tests and --mock use a fake model.
    approval_function  shows the plan to a person and returns their answer.
                       Without one, the graph stays paused and nothing is saved.
    """
    if model_function is None:
        model_function = call_model

    graph = build_graph()
    config = {
        "recursion_limit": 100,         # our own limit is MAX_STEPS in graph.py
        "configurable": {"thread_id": "one-run", "model_function": model_function, "context": context},
    }

    print("GOAL:", goal)
    graph.invoke(start_state(goal, context), config)

    # Is the graph paused, waiting for approval?
    paused = graph.get_state(config)
    if paused.next == ("ask_approval",) and approval_function is not None:
        plan = paused.tasks[0].interrupts[0].value
        answer = approval_function(plan)
        graph.invoke(Command(resume=answer), config)

    state = graph.get_state(config).values
    summary = verified_summary(state["evidence"])

    print("\n========================================")
    print("AGENT STOPPED:", state["stop_reason"])
    if state["final_answer"] != "":
        print("\nAGENT ANSWER:\n" + state["final_answer"])
    print("\nVERIFIED BY PYTHON:\n" + summary)
    print("\nPLAN:", state["approval"])
    if state["saved_file"] != "":
        print("Saved plan:", state["saved_file"])

    run_record = {
        "goal": goal,
        "model": MODEL_NAME,
        "stop_reason": state["stop_reason"],
        "final_answer": state["final_answer"],
        "verified_summary": summary,
        "approval": state["approval"],
        "plan_saved": state["saved_file"] != "",
        "steps_used": len(state["trace"]),
        "trace": state["trace"],
    }
    if trace_file is not None:
        Path(trace_file).parent.mkdir(parents=True, exist_ok=True)
        Path(trace_file).write_text(json.dumps(run_record, indent=2, ensure_ascii=False), encoding="utf-8")
        print("Saved trace:", trace_file)

    return run_record


# ---------------------------------------------------------------------------
# Part 2. Ask the person at the keyboard
# ---------------------------------------------------------------------------

def ask_at_keyboard(plan):
    print("\n========================================")
    print("PAUSED: the agent wants to save this plan.")
    print("  Meal:", plan["meal"])
    print("  Meal GL:", plan["meal_gl"])
    if plan["swap"] is None:
        print("  Swap: none")
    else:
        swap = plan["swap"]
        print("  Swap:", swap["replace"], "->", swap["with"], "(" + str(swap["grams"]) + " g)")
        print("  Meal GL after the swap:", swap["meal_gl_after_swap"],
              "(" + str(swap["percent_lower"]) + "% lower)")
    return input("Save this plan? (yes/no): ")


# ---------------------------------------------------------------------------
# Part 3. Command line
# ---------------------------------------------------------------------------

def main():
    arguments = sys.argv[1:]
    use_mock = "--mock" in arguments
    demo_name = ""
    goal = ""

    if "--demo" in arguments:
        position = arguments.index("--demo")
        if position + 1 < len(arguments):
            demo_name = arguments[position + 1]
        if demo_name not in DEMO_GOALS:
            print("Choose a demo:", ", ".join(DEMO_GOALS))
            return
        goal = DEMO_GOALS[demo_name]
    else:
        for argument in arguments:
            if not argument.startswith("--"):
                goal = argument

    if goal == "":
        print(__doc__)
        return

    person_is_here = sys.stdin.isatty()
    context = {"interactive": person_is_here and not use_mock}
    if demo_name == "broken":
        # Simulate a tool failure: point the tools at a food table that does not exist.
        context["table_path"] = str(Path(__file__).parent / "missing_foods.csv")

    model_function = None
    if use_mock:
        if demo_name == "":
            print("--mock only works with --demo, because the fake model follows a script.")
            return
        model_function = mock_model.make_mock_model(demo_name)

    approval_function = None
    if person_is_here:
        approval_function = ask_at_keyboard

    name = demo_name if demo_name != "" else "custom"
    if use_mock:
        name = name + "_mock"
    run_agent(goal, context, model_function, TRACE_FOLDER / (name + "_trace.json"), approval_function)


if __name__ == "__main__":
    main()