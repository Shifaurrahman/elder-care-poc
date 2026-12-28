import pytest
from dotenv import load_dotenv
load_dotenv()

from app.graph import client
from app.graph.writer import write_fact
from app.graph.queries import current_facts, facts_as_of, full_history

PREFIX = "Test_"
RID = 900


def _clear():
    with client.get_driver().session() as s:
        s.run(f"MATCH (n) WHERE any(l IN labels(n) WHERE l STARTS WITH '{PREFIX}') DETACH DELETE n")


@pytest.fixture(scope="module", autouse=True)
def driver():
    client.init_driver()
    _clear()
    # Lakshmi: 5 mg from 10 Dec, then 10 mg from 20 Dec
    write_fact(201, RID, 1, "prescribesMedication", "Amlodipine", "1.0.0",
               subject="Amlodipine", valid_from="2026-12-01T00:00:00+00:00",
               label_prefix=PREFIX)
    write_fact(202, RID, 1, "hasPrescription", '{"dose": "5 mg"}', "1.0.0",
               subject="Amlodipine", valid_from="2026-12-10T00:00:00+00:00",
               label_prefix=PREFIX)
    write_fact(203, RID, 1, "hasPrescription", '{"dose": "10 mg"}', "1.0.0",
               subject="Amlodipine", valid_from="2026-12-20T00:00:00+00:00",
               label_prefix=PREFIX)
    yield
    _clear()
    client.close_driver()


def _doses(rows):
    return [r["value"] for r in rows if r["predicate"] == "hasPrescription"]


def test_G8_6_dose_change_supersedes_old():
    with client.get_driver().session() as s:
        row = s.run(f"MATCH (old:{PREFIX}Fact {{id: '202'}}) RETURN old.valid_to AS vt").single()
        link = s.run(f"MATCH (:{PREFIX}Fact {{id: '203'}})-[:SUPERSEDES]->"
                     f"(:{PREFIX}Fact {{id: '202'}}) RETURN count(*) AS c").single()["c"]
    assert row["vt"] is not None
    assert link == 1


def test_G8_7_current_returns_only_new_dose():
    rows = current_facts(RID, label_prefix=PREFIX)
    assert _doses(rows) == ['{"dose": "10 mg"}']


def test_G8_8_as_of_before_change_returns_old_dose():
    rows = facts_as_of(RID, "2026-12-15T00:00:00+00:00", label_prefix=PREFIX)
    assert _doses(rows) == ['{"dose": "5 mg"}']


def test_G8_9_as_of_after_change_returns_new_dose():
    rows = facts_as_of(RID, "2026-12-25T00:00:00+00:00", label_prefix=PREFIX)
    assert _doses(rows) == ['{"dose": "10 mg"}']


def test_G8_10_full_history_has_both_doses_in_order():
    rows = full_history(RID, label_prefix=PREFIX)
    doses = [r for r in rows if r["predicate"] == "hasPrescription"]
    assert [r["value"] for r in doses] == ['{"dose": "5 mg"}', '{"dose": "10 mg"}']