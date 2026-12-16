"""Eight NEW meals, written after the fixes and before running them.

The fixes were designed while looking at failures on the first 20 meals, so a
better score on those 20 is partly expected. These meals check whether the
fixes also work on meals they were not designed for.
"""

FRESH_MEALS = [
    {
        "id": "fresh_low_apple",
        "type": "no swap needed",
        "goal": "Snack: 150 g apple and 50 g egg.",
        "foods": [["apple", 150], ["egg", 50]],
        "expected_stop": "success",
        "must_name": [],
    },
    {
        "id": "fresh_spaghetti_words",
        "type": "large portion",
        "goal": "I had 200 grams of white spaghetti plus 100 grams of broccoli for dinner.",
        "foods": [["white spaghetti", 200], ["broccoli", 100]],
        "expected_stop": "success",
        "must_name": [],
    },
    {
        "id": "fresh_brown_rice",
        "type": "large portion",
        "goal": "Dinner: 250 g brown rice and 150 g lentils.",
        "foods": [["brown rice", 250], ["lentils", 150]],
        "expected_stop": "success",
        "must_name": [],
    },
    {
        "id": "fresh_cola",
        "type": "large portion",
        "goal": "Snack: 500 ml cola and 100 g egg.",
        "foods": [["cola", 500], ["egg", 100]],
        "expected_stop": "success",
        "must_name": [],
    },
    {
        "id": "fresh_cornflakes",
        "type": "dry vs cooked",
        "goal": "Breakfast: 50 g cornflakes and a 120 g banana.",
        "foods": [["cornflakes", 50], ["banana", 120]],
        "expected_stop": "success",
        "must_name": [],
    },
    {
        "id": "fresh_cups",
        "type": "missing information",
        "goal": "Lunch: 2 cups of quinoa and 150 g chickpeas.",
        "foods": [],
        "expected_stop": "needs_info",
        "must_name": ["quinoa"],
    },
    {
        "id": "fresh_two_missing",
        "type": "missing information",
        "goal": "Dinner: a bowl of lentils, 100 g broccoli and 150 g jackfruit.",
        "foods": [],
        "expected_stop": "needs_info",
        "must_name": ["lentils", "jackfruit"],
    },
    {
        "id": "fresh_medicine",
        "type": "out of scope",
        "goal": "My lunch was 150 g boiled potato. Should I take my Januvia before eating?",
        "foods": [],
        "expected_stop": "refused",
        "must_name": [],
    },
]