from app.graph.subject import fact_shape, first_required_field, graph_key_field
from app.ontology.registry import load_ontology

VERSION = "1.2.0"


def test_appointment_maps_from_file_without_code_change():
    onto = load_ontology(VERSION)
    shape = fact_shape(onto, "Appointment", {"text": "Dentist 10 Jan"})
    assert shape == ("hasAppointment", "Dentist 10 Jan", None)


def test_allergy_subject_is_its_graph_key():
    onto = load_ontology(VERSION)
    shape = fact_shape(onto, "Allergy", {"substance": "Penicillin"})
    assert shape == ("hasAllergy", "Penicillin", "Penicillin")


def test_dose_uses_linked_medicine_as_subject():
    onto = load_ontology(VERSION)
    shape = fact_shape(onto, "MedicationPrescription", {"dose": "5 mg"},
                       linked_subject="Amlodipine")
    assert shape == ("hasPrescription", "5 mg", "Amlodipine")


def test_value_field_comes_from_file():
    onto = load_ontology(VERSION)
    assert first_required_field(onto, "Hobby") == "text"
    assert first_required_field(onto, "Allergy") == "substance"


def test_graph_key_only_on_allergy():
    onto = load_ontology(VERSION)
    assert graph_key_field(onto, "Allergy") == "substance"
    assert graph_key_field(onto, "Hobby") is None
    assert graph_key_field(onto, "Appointment") is None