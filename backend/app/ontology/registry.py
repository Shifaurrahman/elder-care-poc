import json
import os
from pathlib import Path

ONTOLOGY_DIR = Path(__file__).resolve().parents[2] / "ontology"


class OntologyError(Exception):
    pass


def ontology_file(version: str, directory: Path = ONTOLOGY_DIR) -> Path:
    return directory / f"elder_care_ontology_v{version}.json"


def active_version() -> str:
    return os.getenv("ONTOLOGY_VERSION", "1.0.0")


def _check_structure(data: dict, name: str) -> None:
    if "ontology" not in data or "entityTypes" not in data or "relationshipTypes" not in data:
        raise OntologyError(f"{name} must contain 'ontology', 'entityTypes' and 'relationshipTypes'")

    entity_names = set(data["entityTypes"].keys())
    for rel in data["relationshipTypes"]:
        for side in ("source", "target"):
            if rel.get(side) not in entity_names:
                raise OntologyError(
                    f"{name}: relationship '{rel.get('name')}' has unknown {side} '{rel.get(side)}'"
                )


def load_ontology(version: str, directory: Path = ONTOLOGY_DIR) -> dict:
    path = ontology_file(version, directory)
    if not path.exists():
        raise OntologyError(f"Ontology file not found: {path}")

    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise OntologyError(f"{path.name} is not valid JSON: {e}")

    _check_structure(data, path.name)

    if data["ontology"].get("version") != version:
        raise OntologyError(
            f"{path.name} declares version {data['ontology'].get('version')}, expected {version}"
        )
    return data


def load_active_ontology(directory: Path = ONTOLOGY_DIR) -> dict:
    return load_ontology(active_version(), directory)


def validate_entity(ontology: dict, entity_type: str, values: dict) -> list[str]:
    """Check one extracted entity. An empty list means valid."""
    spec = ontology["entityTypes"].get(entity_type)
    if spec is None:
        return [f"Unknown entity type: {entity_type}"]

    attrs = spec.get("attributes", {})
    errors = []

    for name, rule in attrs.items():
        if rule.get("required") and not values.get(name):
            errors.append(f"{entity_type} is missing required field '{name}'")

    for name in values:
        if name not in attrs:
            errors.append(f"{entity_type} does not allow field '{name}'")

    return errors


def validate_relationship(ontology: dict, name: str, source: str, target: str) -> list[str]:
    """Check that a relationship exists and connects the right types."""
    for rel in ontology["relationshipTypes"]:
        if rel["name"] == name:
            if rel["source"] != source or rel["target"] != target:
                return [f"{name} must go from {rel['source']} to {rel['target']}"]
            return []
    return [f"Unknown relationship type: {name}"]


def relationship_for(ontology: dict, entity_type: str) -> str | None:
    """Name of the relationship that links a Resident to this entity type, if any."""
    for rel in ontology["relationshipTypes"]:
        if rel["source"] == "Resident" and rel["target"] == entity_type:
            return rel["name"]
    return None