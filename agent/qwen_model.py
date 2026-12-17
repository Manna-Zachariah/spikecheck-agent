"""Calling the language model: Qwen3 8B, served locally by Ollama.

This is the ONLY file that talks to the model. The rest of the program
never needs to know which model is used.

Before running SpikeCheck, start Ollama (open the Ollama app, or run
`ollama serve`) and make sure the model is downloaded (`ollama pull qwen3:8b`).
"""

import requests


OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "qwen3:8b"

# The longest normal reply in our test runs was 386 characters. In one real run
# Qwen repeated itself for about 2,600 tokens until Ollama gave up, so every
# reply now has a limit.
MAX_REPLY_TOKENS = 400
TOO_LONG_REPLY = "(The reply was stopped because it was too long.)"


def call_model(messages):
    """Send the whole conversation to Qwen and return its reply text.

    The model does not remember earlier calls, so every call sends all
    messages: the system prompt, the goal, every model reply and every
    tool result so far.

    A runaway reply is replaced by TOO_LONG_REPLY. That is not valid JSON, so
    the parser rejects it and asks the model to try again.
    """
    request_body = {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": False,
        "think": False,          # Qwen3: answer directly, without a long reasoning section
        "format": "json",        # ask Ollama for JSON; the parser still checks it
        "options": {"temperature": 0, "num_predict": MAX_REPLY_TOKENS},
    }
    response = requests.post(OLLAMA_URL, json=request_body, timeout=300)
    if response.status_code == 500 and "repeat limit" in response.text:
        return TOO_LONG_REPLY
    response.raise_for_status()
    data = response.json()
    if data.get("done_reason") == "length":
        return TOO_LONG_REPLY
    return data["message"]["content"]