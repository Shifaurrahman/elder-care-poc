from pathlib import Path

import pytest
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS

EC = Namespace("http://example.org/elder-care#")
FILE = Path(__file__).resolve().parents[1] / "ontology" / "elder_care_ontology_v1.0.0.jsonld"

STORABLE = ["Resident", "Allergy", "Medication", "MedicationPrescription"]


@pytest.fixture(scope="module")
def graph():
    g = Graph()
    g.parse(FILE, format="json-ld")
    return g


def test_R1_parses_as_jsonld(graph):
    assert len(graph) > 0


def test_R2_ontology_header_and_version(graph):
    assert (EC.ontology, RDF.type, OWL.Ontology) in graph
    assert (EC.ontology, OWL.versionInfo, Literal("1.0.0")) in graph


def test_R3_expected_classes_declared(graph):
    for name in ["Entity", "Person"] + STORABLE:
        assert (EC[name], RDF.type, OWL.Class) in graph, f"{name} is not an owl:Class"


def test_R4_class_count_matches_file(graph):
    classes = set(graph.subjects(RDF.type, OWL.Class))
    assert len(classes) == 6


def test_R5_inheritance_chain(graph):
    assert (EC.Person, RDFS.subClassOf, EC.Entity) in graph
    assert (EC.Resident, RDFS.subClassOf, EC.Person) in graph
    for name in ["Allergy", "Medication", "MedicationPrescription"]:
        assert (EC[name], RDFS.subClassOf, EC.Entity) in graph


def test_R6_abstract_flag(graph):
    assert (EC.Entity, EC.abstract, Literal(True)) in graph


def test_R7_required_fields_marked(graph):
    assert (EC["Person.firstName"], EC.required, Literal(True)) in graph
    assert (EC["Medication.name"], EC.required, Literal(True)) in graph
    assert (EC["Allergy.substance"], EC.required, Literal(True)) in graph


def test_R8_object_properties_have_domain_and_range(graph):
    expected = {
        "hasAllergy": ("Resident", "Allergy"),
        "hasPrescription": ("Resident", "MedicationPrescription"),
        "prescribesMedication": ("MedicationPrescription", "Medication"),
    }
    for name, (source, target) in expected.items():
        prop = EC[name]
        assert (prop, RDF.type, OWL.ObjectProperty) in graph
        assert (prop, RDFS.domain, EC[source]) in graph
        assert (prop, RDFS.range, EC[target]) in graph


def test_R9_no_dangling_references(graph):
    declared = set(graph.subjects(RDF.type, None))
    ec_prefix = str(EC)
    for _, predicate, obj in graph:
        if predicate in (RDFS.subClassOf, RDFS.domain, RDFS.range) and isinstance(obj, URIRef):
            if str(obj).startswith(ec_prefix):
                assert obj in declared, f"{obj} is referenced but never declared"