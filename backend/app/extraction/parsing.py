import json


class ExtractionParseError(ValueError):
    pass


def parse_model_output(raw: str) -> dict:
    """
    Find the JSON object in Claude's reply. Text before it, markdown fences
    and trailing commentary are skipped. A reply cut off by the output limit
    gets a clear message instead of a parser error.
    """
    if raw is None or not raw.strip():
        raise ExtractionParseError("The model returned an empty reply.")

    start = raw.find("{")
    if start == -1:
        raise ExtractionParseError(
            f"The model reply has no JSON object. Reply starts with: {raw.strip()[:120]!r}"
        )

    try:
        obj, _ = json.JSONDecoder().raw_decode(raw, start)
    except json.JSONDecodeError as e:
        if e.msg.startswith("Unterminated string") or e.pos >= len(raw.rstrip()) - 2:
            raise ExtractionParseError(
                "The model reply was cut off (output limit reached). "
                "Increase EXTRACTION_MAX_TOKENS, or split the document into smaller parts."
            ) from e
        raise ExtractionParseError(f"The model reply is not valid JSON: {e.msg} at character {e.pos}") from e

    if not isinstance(obj, dict) or not isinstance(obj.get("facts"), list):
        raise ExtractionParseError('The model reply has no "facts" list.')
    return obj