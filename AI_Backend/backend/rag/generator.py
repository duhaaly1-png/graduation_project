"""
Local LLM generation adapter for UniMate.

Preserves the original generate_ai_response interface
while using the locally installed Qwen model via Ollama.
"""

import os

import requests


OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://127.0.0.1:11434",
).rstrip("/")

OLLAMA_MODEL = "qwen2.5:3b-instruct"

CONTEXT_WINDOW = 4096

MAX_RESPONSE_TOKENS = 128

REQUEST_TIMEOUT = 180


class GenerationError(RuntimeError):
    pass


def generate_ai_response(
    prompt,
    temperature=0.1,
    system_message=None,
):

    prompt = str(prompt or "").strip()

    if not prompt:
        raise ValueError("Question cannot be empty.")

    temperature = float(temperature)

    if not 0 <= temperature <= 1:
        raise ValueError(
            "Temperature must be between 0 and 1."
        )

    messages = []

    if system_message:

        messages.append({
            "role": "system",
            "content": str(system_message),
        })

    messages.append({
        "role": "user",
        "content": prompt,
    })

    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,

        "keep_alive": "2m",

        "options": {
            "temperature": temperature,
            "num_ctx": CONTEXT_WINDOW,
            "num_predict": MAX_RESPONSE_TOKENS,
        },
    }

    try:

        response = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json=payload,
            timeout=(5, REQUEST_TIMEOUT),
        )

        response.raise_for_status()

        result = response.json()

    except requests.exceptions.ConnectionError as exc:

        raise GenerationError(
            "Unable to connect to the local Ollama server."
        ) from exc

    except requests.exceptions.Timeout as exc:

        raise GenerationError(
            "AI response generation timed out."
        ) from exc

    except requests.exceptions.RequestException as exc:

        raise GenerationError(
            "The local language model request failed."
        ) from exc

    except ValueError as exc:

        raise GenerationError(
            "Invalid response received from Ollama."
        ) from exc

    if result.get("error"):

        raise GenerationError(
            "The local language model returned an error."
        )

    answer = str(
        result.get("message", {}).get("content", "")
    ).strip()

    if not answer:

        raise GenerationError(
            "The language model returned an empty answer."
        )

    return answer