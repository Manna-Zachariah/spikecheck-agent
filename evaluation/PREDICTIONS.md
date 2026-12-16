# Predictions

Written on December 15, 2026, before running either version on the 20 test meals with Qwen.

What I already knew: I had read the v1 code, worked out the answer key, and run v1
with a "perfect" fake model. It scored 18/20 for correct outcomes, and 13/20 when the
percentage also had to be fair.

## Version 1 (mini project)

1. v1 will recommend a bad swap for 3 of the 20 meals: 300 g potato, 40 g cornflakes
   and 60 g cornflakes. Reason: it compares the meal with one table serving of the new
   food, not a fair portion.
2. v1 will recommend good swaps for the large rice, spaghetti and bread meals, but the
   percentages will be exaggerated.
3. v1 will not refuse the Humalog question before calling Qwen, because "Humalog" is
   not in its list of blocked words.
4. v1 will score about 75% for correct outcomes and about 60% for correct outcomes
   with a fair percentage.

## Final version

5. The final version will fix the problems above and score about the same as v1 on
   simple meals.
6. It may need more steps, because fewer swaps pass the fair portion rule.
7. Moving to LangGraph will not improve the results by itself. The improvements will
   come from the fair portion rule and the four fixes.