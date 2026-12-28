import pytest
from dotenv import load_dotenv
load_dotenv()

from app.graph import client
from app.graph.writer import write_fact

PREFIX = "Test_"


@pytest.fixture(scope="module", autouse=True)
def driver():
    client.init_driver()
    with client.get_driver().session() as s:
        s.run(f"MATCH (n) WHERE any(l IN labels(n) WHERE l STARTS WITH '{PREFIX}') DETACH DELETE n")
    yield
    with client.get_driver().session() as s:
        s.run(f"MATCH (n) WHERE any(l IN labels(n) WHERE l STARTS WITH '{PREFIX}') DETACH DELETE n")
    client.close_driver()


def _count_facts(fact_id):
    with client.get_driver().session() as s:
        return s.run(f"MATCH (f:{PREFIX}Fact {{id: $id}}) RETURN count(f) AS c",
                     id=str(fact_id)).single()["c"]


def test_G8_3_approved_fact_is_written():
    created = write_fact(101, resident_id=1, document_id=1, predicate="hasAllergy",
                         value='{"substance": "Penicillin"}', ontology_version="1.0.0",
                         label_prefix=PREFIX)
    assert created is True
    with client.get_driver().session() as s:
        row = s.run(f"MATCH (f:{PREFIX}Fact {{id: '101'}}) RETURN f.predicate AS p, f.value AS v").single()
    assert row["p"] == "hasAllergy"
    assert "Penicillin" in row["v"]


def test_G8_4_write_returns_created_flag_for_caller():
    # The caller uses this to set the candidate to "written" only after success
    created = write_fact(102, resident_id=1, document_id=1, predicate="hasAllergy",
                         value='{"substance": "Sulfa"}', ontology_version="1.0.0",
                         label_prefix=PREFIX)
    assert created is True


def test_G8_5_same_fact_twice_gives_one_node():
    first = write_fact(103, resident_id=1, document_id=1, predicate="hasAllergy",
                       value='{"substance": "Latex"}', ontology_version="1.0.0",
                       label_prefix=PREFIX)
    second = write_fact(103, resident_id=1, document_id=1, predicate="hasAllergy",
                        value='{"substance": "Latex"}', ontology_version="1.0.0",
                        label_prefix=PREFIX)
    assert first is True
    assert second is False
    assert _count_facts(103) == 1