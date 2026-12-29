import os

import anthropic

from app.extraction.parsing import ExtractionParseError

# Output limit for one extraction reply. Raise it in .env if long summaries are cut off.
MAX_OUTPUT_TOKENS = int(os.getenv("EXTRACTION_MAX_TOKENS", "16000"))


def model_name() -> str:
    return os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")


def call_claude(prompt: str) -> str:
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    message = client.messages.create(
        model=model_name(),
        max_tokens=MAX_OUTPUT_TOKENS,
        messages=[{"role": "user", "content": prompt}],
    )
    if message.stop_reason == "max_tokens":
        raise ExtractionParseError(
            "The model reply was cut off (output limit reached). "
            "Increase EXTRACTION_MAX_TOKENS, or split the document into smaller parts."
        )
    return "".join(b.text for b in message.content if getattr(b, "type", "") == "text")