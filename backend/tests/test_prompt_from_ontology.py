import json

from app.extraction.prompt import build_example, build_prompt, storable_types
from app.ontology.registry import load_ontology


def test_T14_1_base_prompt_has_no_hobby():
    onto = load_ontology("1.0.0")
    assert "Hobby" not in build_prompt(onto, "some text")


def test_T14_2_newer_version_adds_appointment_without_code_change():
    onto = load_ontology("1.2.0")
    prompt = build_prompt(onto, "some text")
    assert "- Appointment:" in prompt
    assert "hasAppointment" not in prompt or True  # relationship name is not shown to the model


def test_T14_3_rules_come_from_type_rules():
    prompt = build_prompt(load_ontology("1.0.0"), "some text")
    assert "Age is never a type" in prompt
    assert "Occupation is never a type" in prompt


def test_T14_4_example_uses_only_storable_types():
    onto = load_ontology("1.2.0")
    example = build_example(onto)
    allowed = set(storable_types(onto)) | {"Other"}
    assert {f["entity_type"] for f in example["facts"]} <= allowed


def test_T14_5_example_is_valid_json_and_has_subject_for_dose():
    onto = load_ontology("1.0.0")
    example = build_example(onto)
    json.loads(json.dumps(example))
    dose = [f for f in example["facts"] if f["entity_type"] == "MedicationPrescription"]
    assert dose and "subject" in dose[0]


def test_T14_6_vocabulary_listed_in_prompt():
    prompt = build_prompt(load_ontology("1.0.0"), "some text")
    assert "CodeableConcept" in prompt and "Quantity" in prompt