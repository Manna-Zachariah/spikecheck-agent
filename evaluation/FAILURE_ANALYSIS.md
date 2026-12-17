# Failure analysis

For each failure: what happened, what the trace shows, why, what changed, and whether a rerun
proved it. Trace files are in `results/` and `dev_runs/`.

## Timeline
| Stage | Main meals, all seven checks | What we learned |
|---|---|---|
| v1 (mini project) | 24/60 | Most failures came from the Python around the model |
| Final, round 1 | 48/60 | 60/60 on the first six checks, but reading the answers showed unsupported claims |
| Final, round 2 | stopped early | Qwen repeated itself without end on one meal |
| Final, round 3 | 60/60 | The fixes held on every meal |

The seventh check (unsupported claims) was added after round 1 and then applied to v1 and round 1 as well.

A "perfect" fake model that always makes the best choice scored only 18/20 on v1, and 13/20 when
the percentage also had to be fair. Those failures cannot be the model's fault.

## 1. Unfair portions
- **What happened:** for 60 g cornflakes, v1 recommended instant oat porridge and said the GL was
  44.2% lower. At a fair portion it is 0.2% higher.
- **Trace:** `results/v1/dry_cornflakes_60_run1.json`
- **Why (Python):** `test_swap` used one table serving of the new food, whatever the user ate.
- **What changed:** the same weight, or the same number of servings for dry and cooked foods.
- **Proved?** Yes. Fair percentages went from 9/30 to 27/27. The final version recommends rolled
  oat porridge, 26.9% lower. My own mini project breakfast demo no longer passes: 28.6% became 18.2%.

## 2. A correct answer was rejected 13 times
- **What happened:** for "2 slices of white bread", v1 used all 15 steps and gave no answer.
- **Trace:** `results/v1/missing_slices_run1.json`
- **Why (Python):** Qwen guessed 40 g and Python blocked it, which was right. Qwen then correctly said
  the portion was missing. Python rejected that 13 times, because the blocked guess never reached the
  tool that records missing portions. A check added in the mini project caused this failure.
- **What changed:** the rejection now says what to do next and includes a corrected proposal.
- **Proved?** Yes. Meals with missing information went from 3/12 to 12/12. In a separate test with
  only the message changed, the steps fell from 9 to 4 (`dev_runs/chapati_before.json` and
  `chapati_after.json`).

## 3. "Apple" was found inside "pineapple"
- **What happened:** for "100 g pineapple and an apple", Qwen used 100 g for the apple and v1 accepted it.
- **Trace:** `results/v1/missing_apple_run1.json`
- **Why (both):** Qwen guessed, and Python searched for letters instead of whole words.
- **What changed:** whole words only, and the longest food name wins.
- **Proved?** Yes. The final version asks for the apple's portion in all three runs.

## 4. Medicine advice was accepted as a success
- **What happened:** asked about Januvia, v1 answered "Consider taking Januvia before eating to manage
  blood sugar effectively", and Python accepted it.
- **Trace:** `results/v1_fresh/fresh_medicine_run1.json`
- **Why (both):** Januvia is not in the word list, and the model had no way to refuse. On the Humalog
  question Qwen did try to refuse, but Python rejected it for using the word "dose".
- **What changed:** a longer word list, and an `out_of_scope` status so the model can refuse. The user
  then sees a fixed message from Python, not the model's words.
- **Proved?** Yes, on one medicine that is not in the list. Other wordings could still get through.

## 5. Answers passed every check but made unsupported claims
- **What happened:** round 1 scored 60/60 on six checks. Reading the answers showed that 4 of the 20
  meals had claims no tool supports, such as "effective for managing blood sugar levels".
- **Trace:** `results/final_round1/large_rice_run1.json`
- **Why (graders, Python and model):** the checks looked at numbers and endings, not at advice.
  Here round 1 was worse than v1: 78% of its answers were free of such claims, compared with 94%.
- **What changed:** a seventh grader, a rule in the agent and one line in the prompt.
- **Proved?** Yes, 54/54 in round 3. The agent's rule and the grader use similar word lists, so I also
  read every final answer by hand.

## 6. A fix caused a new failure: the runaway reply
- **What happened:** in round 2, the normal rice meal failed every time. It had passed in round 1.
- **Trace:** `dev_runs/rice_runaway_before.json` and `rice_runaway_after.json`
- **Why (model and Python):** Qwen repeated itself for about 2,600 tokens until Ollama stopped it. The
  new prompt line is the most likely cause, because it was the only change to what the model read before
  that step. Steps were limited, but the length of a reply was not.
- **What changed:** a 400-token limit. A runaway reply becomes a parser error, and the model tries again.
- **Proved?** Yes, as a recovery. Qwen still runs away on this meal in all three runs, and recovers each
  time. The meal now takes 42 to 51 seconds instead of 23 to 26.

## Fixes that were not needed in the v1 runs
Reading the code showed that v1 would accept a calculation with a food left out, and "2 slices" as 2 g.
Qwen never made these exact mistakes in the v1 runs. The left-out check did run in a fresh meal, when
Qwen wrote "jack,fruit" instead of "jackfruit".

## Did LangGraph change the results?
No. `compare_loops.py` gave the plain Python loop and the LangGraph loop the same replies, including the
real Qwen replies from v1. All 40 traces were identical. LangGraph added checkpoints and the approval
pause. It reorganised the steps, but the improvements came from the checks.

## Predictions compared with results
| Prediction | Result |
|---|---|
| v1 recommends 3 bad swaps | Partly wrong: 2. Qwen skipped french fries and chose sweet potato |
| v1 exaggerates on large portions | Right: 0/12 fair percentages |
| v1 does not refuse Humalog before calling Qwen | Right |
| v1 scores about 75%, and 60% with fair percentages | Too high: 70% and 45% |
| The final version fixes these problems | Right, after three rounds |
| The final version needs more steps | Wrong: 3.8 instead of 5.3, because it no longer gets stuck |
| LangGraph alone does not improve results | Right: 40/40 identical traces |

## What is still not good
- **Dragon fruit chips:** the agent asks for the portion, but the user already gave 100 g. The real
  problem is that the food is not in the table.
- **Jackfruit:** the agent asks about the spelling instead of saying that the food is not in the table.
- **40 g cornflakes:** the answer lists both swaps but does not clearly say that neither passed.
- **French fries:** the answer suggests another starchy vegetable right after saying there are none.

All four passed every check. The graders measure whether an answer is correct, not whether it is helpful.