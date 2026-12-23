from app.ontology.registry import (
    load_ontology,
    relationship_for,
    required_fields,
    resolve_attributes,
    validate_entity,
)


def test_inherited_attributes_resolved():
    onto = load_ontology("1.0.0")
    attrs = resolve_attributes(onto, "Resident")
    assert {"firstName", "residentId", "id"} <= set(attrs)


def test_inherited_required_fields():
    onto = load_ontology("1.0.0")
    assert set(required_fields(onto, "Resident")) == {"firstName", "lastName", "dateOfBirth"}


def test_medication_reached_through_prescription():
    onto = load_ontology("1.0.0")
    assert relationship_for(onto, "MedicationPrescription") == "hasPrescription"
    assert relationship_for(onto, "Medication") == "prescribesMedication"


def test_abstract_type_refused():
    onto = load_ontology("1.0.0")
    assert validate_entity(onto, "Entity", {"id": "x"}) == [
        "Entity is abstract and cannot be stored directly"
    ]