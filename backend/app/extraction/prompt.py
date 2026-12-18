import json
from app.ontology.registry import relationship_for


RULES = [
    "Use only the entity types listed below for entity_type, and only their listed fields in values.",
    "Extract only what the document states. Do not guess or add details.",
    "Return one fact per item. If one sentence lists several things, return one item for each.",
    "Do not return the resident's name or date of birth. They are already in the profile.",
    "If the document gives an age, return it as entity_type \"Other\" with suggested_type \"Age\", so it can be checked against the date of birth.",
    "If a fact fits a listed type, use that type, even if the wording is different.",
    "If a fact does not fit any listed type, set entity_type to \"Other\", put the original wording in values as \"text\", and set \"suggested_type\" to a short category name (for example Hobby, Appointment, FoodPreference, Occupation). suggested_type is a label for a human reviewer only.",
    "\"excerpt\" must be copied exactly from the document, under 200 characters.",
    "\"confidence\" is a number from 0 to 1 for how clearly the document states the fact.",
    "Do not put an item under a type listed in its \"Do NOT use for\" examples.",
    "Return only JSON in the format below. No commentary and no markdown.",
]

EXAMPLE = (
    '{"facts": [{"entity_type": "Allergy", '
    '"values": {"substance": "Penicillin", "reaction": "rash"}, '
    '"excerpt": "allergic to penicillin, causing a rash", "page": 1, "confidence": 0.95}, '
    '{"entity_type": "Other", "values": {"text": "Reading books"}, '
    '"suggested_type": "Hobby", "excerpt": "Reading books", "page": 1, "confidence": 0.9}]}'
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