import os
from pathlib import Path

from .jsonld import JsonLdError, read_jsonld

ONTOLOGY_DIR = Path(__file__).resolve().parents[2] / "ontology"


class OntologyError(Exception):
    pass


def ontology_file(version: str, directory: Path = ONTOLOGY_DIR) -> Path:
    return directory / f"elder_care_ontology_v{version}.jsonld"


def active_version() -> str:
    return os.getenv("ONTOLOGY_VERSION", "1.0.0")


def _check_structure(data: dict, name: str) -> None:
    for key in ("ontology", "entityTypes", "relationshipTypes"):
        if key not in data:
            raise OntologyError(f"{name} must contain '{key}'")

    types = data["entityTypes"]

    for type_name, spec in types.items():
        parent = spec.get("extends")
        if parent and parent not in types:
            raise OntologyError(f"{name}: '{type_name}' extends unknown type '{parent}'")

    for rel in data["relationshipTypes"]:
        for side in ("source", "target"):
            if rel.get(side) not in types:
                raise OntologyError(
                    f"{name}: relationship '{rel.get('name')}' has unknown {side} '{rel.get(side)}'"
                )

    for type_name in data.get("requiredFields", {}):
        if type_name not in types:
            raise OntologyError(f"{name}: requiredFields lists unknown type '{type_name}'")


def load_ontology(version: str, directory: Path = ONTOLOGY_DIR) -> dict:
    path = ontology_file(version, directory)
    if not path.exists():
        raise OntologyError(f"Ontology file not found: {path}")

    try:
        data = read_jsonld(path)
    except JsonLdError as e:
        raise OntologyError(f"{path.name}: {e}") from e

    _check_structure(data, path.name)

    if data["ontology"].get("version") != version:
        raise OntologyError(
            f"{path.name} declares version {data['ontology'].get('version')}, expected {version}"
        )
    return data


def load_active_ontology(directory: Path = ONTOLOGY_DIR) -> dict:
    return load_ontology(active_version(), directory)


def _lineage(ontology: dict, entity_type: str) -> list[str]:
    """The type and its ancestors, child first. Stops on a cycle or unknown type."""
    chain: list[str] = []
    current = entity_type
    while current and current not in chain:
        spec = ontology["entityTypes"].get(current)
        if spec is None:
            break
        chain.append(current)
        current = spec.get("extends")
    return chain


def resolve_attributes(ontology: dict, entity_type: str) -> dict[str, str]:
    """All attributes of a type, including inherited ones, as {name: type}."""
    resolved: dict[str, str] = {}
    for name in reversed(_lineage(ontology, entity_type)):
        for attr, rule in ontology["entityTypes"][name].get("attributes", {}).items():
            resolved[attr] = rule if isinstance(rule, str) else rule.get("type", "any")
    return resolved


def required_fields(ontology: dict, entity_type: str) -> list[str]:
    """Required fields for a type, including inherited ones."""
    required: list[str] = []
    for name in _lineage(ontology, entity_type):
        for field in ontology.get("requiredFields", {}).get(name, []):
            if field not in required:
                required.append(field)
    return required


def validate_entity(ontology: dict, entity_type: str, values: dict) -> list[str]:
    """Check one extracted entity. An empty list means valid."""
    spec = ontology["entityTypes"].get(entity_type)
    if spec is None:
        return [f"Unknown entity type: {entity_type}"]
    if spec.get("abstract"):
        return [f"{entity_type} is abstract and cannot be stored directly"]

    attrs = resolve_attributes(ontology, entity_type)
    errors = []

    for name in required_fields(ontology, entity_type):
        if not values.get(name):
            errors.append(f"{entity_type} is missing required field '{name}'")

    for name in values:
        if name not in attrs:
            errors.append(f"{entity_type} does not allow field '{name}'")

    return errors


def relationship_for(ontology: dict, entity_type: str) -> str | None:
    """
    The relationship that links the resident's record to this type.
    Direct first (Resident -> type). Otherwise through a type a Resident already
    owns (for example Medication is reached via MedicationPrescription).
    """
    rels = ontology["relationshipTypes"]

    for rel in rels:
        if rel["source"] == "Resident" and rel["target"] == entity_type:
            return rel["name"]

    reachable = {rel["target"] for rel in rels if rel["source"] == "Resident"}
    for rel in rels:
        if rel["target"] == entity_type and rel["source"] in reachable:
            return rel["name"]

    return None


def validate_relationship(ontology: dict, name: str, source: str, target: str) -> list[str]:
    """Check that a relationship exists and connects the right types."""
    for rel in ontology["relationshipTypes"]:
        if rel["name"] == name:
            if rel["source"] != source or rel["target"] != target:
                return [f"{name} must go from {rel['source']} to {rel['target']}"]
            return []
    return [f"Unknown relationship type: {name}"]


def type_rule(ontology: dict, term: str) -> dict | None:
    """The rule for a term (for example Age or Occupation), or None if no rule applies."""
    for rule in ontology.get("typeRules", []):
        if rule["term"] == term:
            return rule
    return None


def value_vocabulary(ontology: dict) -> list[str]:
    """The allowed field value types, read from the ontology file."""
    return [v["term"] for v in ontology.get("valueVocabulary", [])]