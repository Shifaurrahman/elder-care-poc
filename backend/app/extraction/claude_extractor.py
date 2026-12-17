import os
from anthropic import Anthropic


def model_name() -> str:
    return os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")


def call_claude(prompt: str) -> str:
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set in backend/.env")

    client = Anthropic()
    response = client.messages.create(
        model=model_name(),
        max_tokens=4000,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in response.content if block.type == "text")