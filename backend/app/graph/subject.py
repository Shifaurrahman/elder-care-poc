from app.ontology.registry import relationship_for, resolve_attributes



def first_required_field(onto: dict, entity_type: str) -> str | None:
    """The field that holds the fact's value: the first required field of the type."""
    spec = onto["entityTypes"].get(entity_type, {})
    for name, rule in spec.get("attributes", {}).items():
        if isinstance(rule, dict) and rule.get("required"):
            return name
    return None


def graph_key_field(onto: dict, entity_type: str) -> str | None:
    """The field that identifies the subject (ec:graphKey). None means each fact is its own subject."""
    spec = onto["entityTypes"].get(entity_type, {})
    for name, rule in spec.get("attributes", {}).items():
        if isinstance(rule, dict) and rule.get("graphKey"):
            return name
    return None


def linked_subject_predicate(onto: dict, entity_type: str) -> str | None:
    """
    The object property that points from this type to another stored type,
    for example prescribesMedication from MedicationPrescription to Medication.
    """
    for rel in onto["relationshipTypes"]:
        if rel["source"] == entity_type and rel["target"] in onto["entityTypes"]:
            return rel["name"]
    return None


def fact_shape(onto: dict, entity_type: str, values: dict, linked_subject: str | None = None):
    """
    Work out (predicate, value, subject) for the graph from the ontology file.
    - predicate: the relationship that points at this type (hasHobby, hasAllergy, ...)
    - value: the type's first required field
    - subject: the ec:graphKey field if the type has one, otherwise the linked subject
      (the medicine for a dose), otherwise None (each fact is its own subject)
    """
    predicate = relationship_for(onto, entity_type)
    value_field = first_required_field(onto, entity_type)
    if predicate is None or value_field is None:
        return None

    value = str(values.get(value_field, "")).strip()
    if not value:
        return None

    key_field = graph_key_field(onto, entity_type)
    if key_field:
        subject = str(values.get(key_field, "")).strip() or None
    else:
        subject = linked_subject
    return predicate, value, subject


def subject_label_for(onto: dict, entity_type: str) -> str | None:
    """The class of the subject node, for example Medication for a dose, Allergy for an allergy."""
    rel = linked_subject_predicate(onto, entity_type)
    if rel:
        return next(r["target"] for r in onto["relationshipTypes"] if r["name"] == rel)
    if graph_key_field(onto, entity_type):
        return entity_type
    return None

def relationship_target(onto: dict, entity_type: str) -> str | None:
    """The class this type is linked to from the resident, for example Hobby for hasHobby."""
    name = relationship_for(onto, entity_type)
    if name is None:
        return None
    return next((r["target"] for r in onto["relationshipTypes"] if r["name"] == name), None)