# SpikeCheck: a supervised glycemic load agent

CSYE 7374 Agentic AI, final project. Manna Meriah Zachariah (individual project).

SpikeCheck reads a meal, estimates its **glycemic load (GL)**, finds the food that raises it
most, and tests whether a **fair** food swap lowers the meal's GL by at least 20%.

- **Qwen3 8B** (a local model, through Ollama) proposes one action at a time.
- **Python** does every calculation, checks every proposal and checks the evidence.
- **The user** decides whether the final plan is saved.

> SpikeCheck gives an educational estimate from a small food table. It does **not** predict
> blood sugar and gives **no** insulin, medication or other clinical advice.

## Purpose

**Why I built it.** Many people with high insulin levels or insulin resistance are told to watch the
carbohydrate in their meals, but it is hard to see which food matters most, or whether a swap really makes
a difference. I wanted a tool that shows this clearly. It looks only at the food. It does not measure or
predict insulin.

**The problem.** Foods with carbohydrate affect a meal differently. Glycemic load (GL) combines how
quickly a food raises blood sugar in general (its glycemic index) with how much carbohydrate is on the
plate. Working it out for every food, and for every possible swap, is slow by hand. It is also easy to
get wrong: a swap can look better only because the new portion is smaller.

**Who could use it**
- People who want to learn how the foods in a meal compare, including people who have been told to watch
  their carbohydrates and want to prepare questions for their doctor or dietitian
- Students learning about glycemic index, glycemic load and portion size
- Developers who want a small example of an agent whose claims are checked by code

**Example.** You type "Dinner: 300 g white rice and 150 g chicken breast". SpikeCheck reports a meal GL
of 61.3, tests brown rice at the same 300 g, finds the meal 30.2% lower, and asks before saving the plan.

**Not for** choosing medicine, managing a health condition or predicting anyone's blood sugar.

## The agent's contract

| | |
|---|---|
| **It handles** | One meal, typed with portions in grams or ml |
| **"High GL" means** | A food with a GL of 20 or more |
| **"Better swap" means** | The meal's GL is at least 20% lower at a fair portion |
| **A good result contains** | A GL calculated by Python, and only swaps that were tested |
| **It must ask when** | A portion is missing |
| **It must say so when** | A food is not in the table, or no swap passes |
| **It must refuse when** | The question is about medicine or predicting blood sugar |
| **It never** | Guesses a portion, or saves a plan without approval |

## Results

The mini project (v1) and the final version ran on the same meals with the same model.

| | v1 (mini project) | Final version |
|---|---|---|
| 20 main meals x 3 runs: correct outcome | 42/60 (70%) | 60/60 (100%) |
| ... and a fair percentage | 27/60 (45%) | 60/60 (100%) |
| ... and no unsupported claims | 24/60 (40%) | 60/60 (100%) |
| Recommended swaps that pass at a fair portion | 24/30 (80%) | 27/27 (100%) |
| 8 fresh meals: all checks | 1/8 | 8/8 |
| Python rejections per run (main meals) | 2.2 | 0.5 |
| Steps per run (main meals) | 5.3 | 3.8 |

Please read these numbers with care:
- At temperature 0 the three runs of each meal were identical, so this is 20 results
  repeated three times, not 60 independent results.
- The fixes were designed after seeing v1 fail on the 20 main meals. The 8 fresh meals were
  written after the first fixes, to test them on meals they were not designed for.
- Passing every check does not make every answer helpful.

The full story, including what failed on the way, is in
[evaluation/FAILURE_ANALYSIS.md](evaluation/FAILURE_ANALYSIS.md).

## What changed since the mini project

| Change | Why |
|---|---|
| Swaps use a fair portion | v1 compared 300 g of rice with one 150 g serving, so eating less looked like a better food |
| The loop is a LangGraph graph with an approval pause | Nothing is saved unless a person says yes |
| Python checks that no food is left out | The model could skip a food it did not know |
| Food names match whole words | v1 found "apple" inside "pineapple" and reused its portion |
| Only numbers in g or ml count as portions | "2 slices" is not 2 grams |
| The model can refuse medical questions too | A list of medicine names can never be complete |
| Rejections tell the model what to do next | v1 rejected a correct answer 13 times in one run |
| Health claims and untested advice are rejected | Found by reading answers that had passed every check |
| Replies have a length limit | Qwen once repeated itself for about 2,600 tokens |

The mini project is kept unchanged in `v1/`.

## How to run

You need Python 3.10 or newer.

```bash
git clone https://github.com/Manna-Zachariah/spikecheck-agent.git
cd spikecheck-agent
python3 -m pip install -r requirements.txt
```

### Without a model (about one minute)
```bash
python3 tests.py                                  # 47 offline tests
python3 spikecheck_agent.py --demo rice --mock    # a scripted fake model
```

### With Qwen
Install [Ollama](https://ollama.com), open it, then run:
```bash
ollama pull qwen3:8b
python3 spikecheck_agent.py --demo sandwich
python3 spikecheck_agent.py "Dinner: 300 g white rice and 150 g chicken breast."
```
Give portions in grams (1 ml of a drink counts as 1 g). When the agent has a plan, it pauses
and asks `Save this plan? (yes/no)`. Approved plans are saved in `saved_plans/`.

Demos: `rice`, `breakfast`, `sandwich`, `missing`, `insulin`, `broken` (the food table is
missing) and `messy` (use it with `--mock`).

## How to repeat the evaluation

```bash
# Grade the saved traces again (no model needed)
python3 evaluation/summary.py v1
python3 evaluation/summary.py final
python3 evaluation/summary.py v1_fresh
python3 evaluation/summary.py final_fresh

# Check the graders, and check that LangGraph did not change the behaviour
python3 evaluation/test_graders.py
python3 evaluation/compare_loops.py
```

To run Qwen again (about 20 minutes for each version), first move or rename the folder you want
to replace in `evaluation/results/`, because finished runs are skipped:
```bash
python3 evaluation/run_eval.py v1
python3 evaluation/run_eval.py final
python3 evaluation/run_eval.py final --fresh
```

## How the agent works

```
user's meal
   |
scope_check ------ medical question? ------> refuse (the model is never called)
   |
ask_model <-------------------------------+
   |   Qwen proposes one action           |
check_proposal --- not allowed -----------+
   |                                      |
   +-- a tool --> run_tool ---------------+
   |                                      |
   +-- "done" --> check_done -- rejected -+
                     |
                  accepted
                     |
                ask_approval   PAUSE: a person answers yes or no
                     |
                save_plan      only after yes
```

The run stops after 15 steps at most. Stop reasons: `success`, `needs_info`,
`cannot_complete`, `refused`, `model_error` and `budget_exceeded`.

### Tools
| Tool | What it does |
|---|---|
| `lookup_food` | Finds one food in the table |
| `calculate_gl` | GL for each food and the whole meal; reports unknown foods and missing portions |
| `find_alternatives` | Lower-GI foods in the same category |
| `test_swap` | Recalculates the meal with one food replaced at a fair portion |
| `ask_user` | Asks for missing information |

### The fair portion rule
**GL = GI x carbohydrate in grams / 100.** A swap passes only if the meal's GL drops by at least 20%.

- Normally both foods have the **same weight**: 300 g white rice is compared with 300 g brown rice.
- If one food is weighed dry and the other cooked, they have the **same number of servings**:
  40 g cornflakes is 1.33 servings, so it is compared with 333 g of cooked porridge.

## Project structure
```
spikecheck_agent.py     command line; runs the graph and asks for approval
agent/graph.py          the LangGraph loop: state, nodes and routes
agent/checks.py         scope check, parser, validator and stopping rule
agent/meal_text.py      reads the user's own words: foods and portions
agent/state.py          records what the tools really returned
agent/prompt.py         system prompt and demo meals
agent/qwen_model.py     the only file that talks to the model
tools/                  the five tools and the GL math
foods.csv               the food table (33 foods)
mock_model.py           scripted fake model
tests.py                47 offline tests
sample_traces/          example runs of the final agent
v1/                     the mini project, unchanged
evaluation/
  meals.py, fresh_meals.py   the 20 main meals and the 8 fresh meals
  expected.py                works out the answer key with its own math
  graders.py                 seven checks for each run
  run_eval.py, summary.py    run the meals and print the results
  perfect_model.py           fake model that always makes the best choice
  compare_loops.py           plain Python loop compared with LangGraph
  PREDICTIONS.md             written before the Qwen runs
  FAILURE_ANALYSIS.md        what failed, why, and what changed
  results/, dev_runs/        every saved trace
```

## Limitations
- The order in which foods are eaten is not considered. GL describes the foods, not a person's response.
- The table has only 33 foods, and carbohydrate values are approximate.
- The word lists for medical questions and health claims cannot catch every wording.
- The graders check facts, not whether an answer is helpful.
- "Same category" does not mean nutritionally equal. For example, orange juice is accepted as a swap for cola.
- Checkpoints are kept in memory, so a paused plan is lost if the program closes.
- Only one model was tested, at temperature 0.

## Data sources
GI values are based on the International Tables of Glycemic Index (Atkinson, Foster-Powell and
Brand-Miller, *Diabetes Care*, 2008). Carbohydrate values are approximate and based on typical
USDA FoodData Central values. All meals are fictional.

## AI assistance
I used Claude to help plan, write and review the code and documentation. I ran the tests and the
Qwen evaluations myself on my own computer.