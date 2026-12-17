import json
from app.ontology.registry import relationship_for


RULES = [
    "Use only the entity types and fields listed below. Do not invent types or fields.",
    "Extract only what the document states. Do not guess or add details.",
    "Return one fact per item. If one sentence lists several things (for example likes and dislikes), return one item for each.",
    "If a fact does not fit any listed type, use entity_type \"Other\" and put the original wording in values as \"text\".",
    "\"excerpt\" must be copied exactly from the document, under 200 characters.",
    "\"confidence\" is a number from 0 to 1 for how clearly the document states the fact.",
    "Do not put an item under a type listed in its \"Do NOT use for\" examples.",
    "Return only JSON in the format below. No commentary and no markdown.",
]

EXAMPLE = (
    '{"facts": [{"entity_type": "Allergy", '
    '"values": {"substance": "Penicillin", "reaction": "rash"}, '
    '"excerpt": "allergic to penicillin, causing a rash", "page": 1, "confidence": 0.95}]}'
)


def _catalogue(ontology: dict) -> list[str]:
    lines = []
    for name, spec in ontology["entityTypes"].items():
        if relationship_for(ontology, name) is None:
            continue  # only types a Resident can have
        attrs = spec.get("attributes", {})
        required = [a for a, rule in attrs.items() if rule.get("required")]
        optional = [a for a, rule in attrs.items() if not rule.get("required")]
        line = (
            f"- {name}: {spec.get('description', '')}. "
            f"Required fields: {', '.join(required) or 'none'}. "
            f"Optional fields: {', '.join(optional) or 'none'}."
        )
        if spec.get("notThis"):
            line += f" Do NOT use for: {', '.join(spec['notThis'])}."
        lines.append(line)
    return lines


def build_prompt(ontology: dict, source_text: str) -> str:
    parts = [
        "You extract facts from a care document for an elderly care record.",
        "",
        "Entity types and fields:",
        *_catalogue(ontology),
        "",
        "Rules:",
        *[f"- {rule}" for rule in RULES],
        "",
        "Format example:",
        EXAMPLE,
        "",
        "DOCUMENT TEXT:",
        "<<<",
        source_text,
        ">>>",
    ]
    return "\n".join(parts)