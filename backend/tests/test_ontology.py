import json
import pytest

from app.ontology.registry import (
    ONTOLOGY_DIR,
    OntologyError,
    load_ontology,
    load_active_ontology,
    validate_entity,
    validate_relationship,
)
from app.ontology.jsonld import read_jsonld, to_jsonld
from app.ontology.registry import ontology_file


@pytest.fixture
def onto():
    return load_ontology("1.0.0")


def test_T4_1_loads_starter(onto):
    assert onto["ontology"]["version"] == "1.0.0"


def test_T4_2_valid_allergy(onto):
    assert validate_entity(onto, "Allergy", {"substance": "Penicillin"}) == []


def test_T4_3_allergy_missing_required(onto):
    errors = validate_entity(onto, "Allergy", {"reaction": "rash"})
    assert any("substance" in e for e in errors)


def test_T4_4_resident_extra_field(onto):
    errors = validate_entity(onto, "Resident", {"full_name": "A", "nickname": "B"})
    assert any("nickname" in e for e in errors)


def test_T4_5_unknown_type(onto):
    errors = validate_entity(onto, "Doctor", {"name": "X"})
    assert errors == ["Unknown entity type: Doctor"]


def test_T4_6_relationship_wrong_source(onto):
    errors = validate_relationship(onto, "hasAllergy", "Medication", "Allergy")
    assert errors and "hasAllergy must go from" in errors[0]


def test_T4_7_missing_file_gives_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("ONTOLOGY_VERSION", "9.9.9")
    with pytest.raises(OntologyError, match="not found"):
        load_active_ontology(directory=tmp_path)


def test_T4_8_new_version_file_loads_without_code_change(tmp_path, monkeypatch):
    data = read_jsonld(ontology_file("1.0.0", ONTOLOGY_DIR))
    data["ontology"]["version"] = "1.0.1"
    (tmp_path / "elder_care_ontology_v1.0.1.jsonld").write_text(
        json.dumps(to_jsonld(data)), encoding="utf-8")

    monkeypatch.setenv("ONTOLOGY_VERSION", "1.0.1")
    onto = load_active_ontology(directory=tmp_path)
    assert onto["ontology"]["version"] == "1.0.1"

def test_invalid_json_gives_clear_error(tmp_path):
    (tmp_path / "elder_care_ontology_v1.0.0.jsonld").write_text("{ not json", encoding="utf-8")
    with pytest.raises(OntologyError, match="not valid JSON"):
        load_ontology("1.0.0", directory=tmp_path)