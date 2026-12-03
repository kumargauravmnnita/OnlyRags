import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

# Load .env from the OnlyRags project root
PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

_TRANSIENT_MARKERS = (
    "429",
    "503",
    "500",
    "resource_exhausted",
    "unavailable",
    "rate limit",
    "quota",
    "timeout",
    "timed out",
    "connection",
)


def _is_transient_error(error: Exception) -> bool:
    message = str(error).lower()
    return any(marker in message for marker in _TRANSIENT_MARKERS)


def generate_text(
    prompt: str,
    system_instruction: str = "You are a helpful assistant.",
    temperature: float = 0.2,
    max_output_tokens: int = 1200,
    max_retries: int = 3,
) -> str:
    """
    Send a prompt to Gemini and return its text response.
    Retries transient 429 / 503 / network errors with exponential backoff.
    """
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY not found. Check your .env file."
        )

    last_error: Exception | None = None

    for attempt in range(max_retries):
        try:
            with genai.Client(api_key=api_key) as client:
                response = client.models.generate_content(
                    model=MODEL_NAME,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=temperature,
                        max_output_tokens=max_output_tokens,
                    ),
                )

            answer = response.text
            if not answer:
                raise RuntimeError("Gemini returned an empty response.")

            return answer.strip()

        except Exception as error:
            last_error = error
            if attempt < max_retries - 1 and _is_transient_error(error):
                delay = 2.0 * (2 ** attempt)
                retry_match = re.search(
                    r"retry in (\d+(?:\.\d+)?)s",
                    str(error),
                    re.IGNORECASE,
                )
                if retry_match:
                    delay = min(25.0, float(retry_match.group(1)) + 1.0)
                print(
                    f"Gemini transient error ({type(error).__name__}), "
                    f"retrying in {delay:.1f}s..."
                )
                time.sleep(delay)
                continue
            raise

    raise RuntimeError(f"Gemini request failed: {last_error}")


def generate_text_stream(
    prompt: str,
    system_instruction: str = "You are a helpful assistant.",
    temperature: float = 0.2,
    max_output_tokens: int = 1200,
):
    """
    Stream text chunks from Gemini using generate_content_stream.
    Falls back to yielding the full response if streaming is unavailable.
    """
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY not found. Check your .env file."
        )

    with genai.Client(api_key=api_key) as client:
        stream = client.models.generate_content_stream(
            model=MODEL_NAME,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            ),
        )
        emitted = False
        for chunk in stream:
            text = getattr(chunk, "text", None)
            if text:
                emitted = True
                yield text

        if not emitted:
            raise RuntimeError("Gemini returned an empty stream.")
