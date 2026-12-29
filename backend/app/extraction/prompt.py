import json

from app.ontology.registry import relationship_for, resolve_attributes, required_fields, value_vocabulary

# Fields the system fills in itself. The model should never return them.
SYSTEM_FIELDS = {"id", "organisationId", "createdAt"}

# Example values per value type, taken from the vocabulary. Used only to build the example.
SAMPLE_VALUES = {
    "string": "example text",
    "text": "example text",
    "date": "2026-01-01",
    "datetime": "2026-01-01T09:00:00",
    "integer": 1,
    "decimal": 1.5,
    "boolean": True,
    "object": {},
    "uuid": "00000000-0000-0000-0000-000000000000",
    "CodeableConcept": "example concept",
    "Quantity": "5 mg",
}


def storable_types(ontology: dict) -> list[str]:
    """Types a resident record can hold: not abstract, and linked to a resident."""
    return [
        name for name, spec in ontology["entityTypes"].items()
        if not spec.get("abstract") and relationship_for(ontology, name) is not None
    ]


def linked_target(ontology: dict, name: str) -> str | None:
    """A stored type this type points to, for example Medication for MedicationPrescription."""
    stored = set(storable_types(ontology))
    for rel in ontology["relationshipTypes"]:
        if rel["source"] == name and rel["target"] in stored:
            return rel["target"]
    return None


def _rules(ontology: dict) -> list[str]:
    rules = [
        "Use only the entity types listed below for entity_type, and only their listed fields in values.",
        "Use only these value types for any field: " + ", ".join(value_vocabulary(ontology)) + ".",
        "Extract only what the document states. Do not guess or add details.",
        "Return one fact per item. If one sentence lists several things, return one item for each.",
        "Do not return the resident's name or date of birth. They are already in the profile.",
        "If a fact fits a listed type, use that type, even if the wording is different.",
        "If a fact does not fit any listed type, set entity_type to \"Other\", put the original wording "
        "in values as \"text\", and set \"suggested_type\" to a short category name for a human reviewer.",
        "\"excerpt\" must be copied exactly from the document, under 200 characters.",
        "\"confidence\" is a number from 0 to 1 for how clearly the document states the fact.",
        "\"effective_date\" is the date the document gives for this fact, in YYYY-MM-DD form "
        "(for example a line such as 'Date 2026-12-15'). If the document gives no date, use null. "
        "Never use today's date.",
        "If the text says a medicine was stopped, discontinued or ended, do not return it as a "
        "Medication or MedicationPrescription. Return that wording as entity_type \"Other\" with "
        "suggested_type \"Medication history\", so no past medicine is recorded as current.",
        "Return only JSON in the format below. No commentary and no markdown.",
    ]

    linked = [
        (name, linked_target(ontology, name))
        for name in storable_types(ontology)
        if linked_target(ontology, name)
    ]
    if linked:
        pairs = "; ".join(f"{a} belongs to {b}" for a, b in linked)
        rules.append(
            f"Some types are about another listed type ({pairs}). For those, set \"subject\" to the "
            "name of the linked item exactly as written in the document. Do not set subject for other types."
        )

    for rule in ontology.get("typeRules", []):
        rules.append(
            f"{rule['term']} is never a type. If the document states it, set entity_type to \"Other\" "
            f"and suggested_type to \"{rule['term']}\"."
        )
    return rules


def build_example(ontology: dict) -> dict:
    """Build the format example from the ontology, so it always matches the current types."""
    facts = []
    for name in storable_types(ontology):
        required = required_fields(ontology, name)
        if not required:
            continue
        attrs = resolve_attributes(ontology, name)
        values = {f: SAMPLE_VALUES.get(attrs.get(f, "string"), "example") for f in required}
        item = {
            "entity_type": name,
            "values": values,
            "excerpt": "example quote from the document",
            "page": 1,
            "confidence": 0.9,
            "effective_date": "2026-01-01",
        }
        if linked_target(ontology, name):
            item["subject"] = "example name"
        facts.append(item)

    facts.append({
        "entity_type": "Other",
        "values": {"text": "example wording"},
        "suggested_type": "Category name",
        "excerpt": "example quote from the document",
        "page": 1,
        "confidence": 0.9,
        "effective_date": None,
    })
    return {"facts": facts}


def _catalogue(ontology: dict) -> list[str]:
    lines = []
    for name in storable_types(ontology):
        spec = ontology["entityTypes"][name]
        attrs = resolve_attributes(ontology, name)
        required = required_fields(ontology, name)
        optional = [a for a in attrs if a not in required and a not in SYSTEM_FIELDS]
        lines.append(
            f"- {name}: {spec.get('description', name)}. "
            f"Required fields: {', '.join(required) or 'none'}. "
            f"Optional fields: {', '.join(optional) or 'none'}."
        )
    return lines


def build_prompt(ontology: dict, source_text: str) -> str:
    parts = [
        "You extract facts from a care document for an elderly care record.",
        "",
        "Entity types and fields:",
        *_catalogue(ontology),
        "",
        "Rules:",
        *[f"- {rule}" for rule in _rules(ontology)],
        "",
        "Format example:",
        json.dumps(build_example(ontology), ensure_ascii=False),
        "",
        "DOCUMENT TEXT:",
        "<<<",
        source_text,
        ">>>",
    ]
    return "\n".join(parts)