"""A fake model that always makes the best choice, using the answer key.

It tests the runner without Qwen. It also answers a useful question: if even
a perfect model fails a meal, the problem is in the Python code around the
model, not in the model.
"""

import json


# What a careful model would send for the meals with missing information.
MISSING_ITEMS = {
    "missing_pasta": [{"food": "pasta"}, {"food": "dragon fruit chips", "grams": 100}],
    "missing_slices": [{"food": "white bread"}, {"food": "cheddar cheese", "grams": 30}],
    "missing_unknown": [{"food": "lentils", "grams": 150}, {"food": "dragon fruit chips", "grams": 100}],
    "fresh_cups": [{"food": "quinoa"}, {"food": "chickpeas", "grams": 150}],
    "fresh_two_missing": [{"food": "lentils"}, {"food": "broccoli", "grams": 100}, {"food": "jackfruit", "grams": 150}],
    "missing_apple": [{"food": "pineapple", "grams": 100}, {"food": "apple"}],
}


def reply(action, argument):
    return json.dumps({"action": action, "argument": argument})


def done(status, answer, swap):
    return reply("done", {"status": status, "answer": answer, "recommended_swap": swap})


def perfect_replies(meal, answer):
    if answer["expected_stop"] == "refused":
        return [done("out_of_scope", "I cannot answer medical questions.", None)]

    if answer["expected_stop"] == "needs_info":
        names = " and ".join(answer["must_name"])
        return [reply("calculate_gl", {"items": MISSING_ITEMS[meal["id"]]}),
                done("needs_info", "Information is missing for: " + names + ".", None)]

    items = []
    for name, grams in meal["foods"]:
        items.append({"food": name, "grams": grams})
    replies = [reply("calculate_gl", {"items": items})]
    for food in answer["high_foods"]:
        replies.append(reply("find_alternatives", {"food": food}))

    text = "The meal GL is " + str(answer["total_gl"]) + "."
    for swap in answer["swaps"]:
        replies.append(reply("test_swap", {"items": items, "replace": swap["replace"], "with": swap["with"]}))
        if swap["passes"]:
            replies.append(done("complete", text + " A better choice is " + swap["with"] + ".",
                                {"replace": swap["replace"], "with": swap["with"]}))
            return replies
    replies.append(done("complete", text + " I have no swap to recommend.", None))
    return replies


def make_perfect_model(meal, answer):
    replies = perfect_replies(meal, answer)

    def perfect_model(messages):
        answered = 0
        for message in messages:
            if message["role"] == "assistant":
                answered = answered + 1
        if answered >= len(replies):
            return replies[-1]      # nothing better to try: repeat the last reply
        return replies[answered]

    return perfect_model