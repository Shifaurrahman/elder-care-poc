from dotenv import load_dotenv
load_dotenv()

from app.graph import client
from app.graph.writer import _as_iso, write_fact

PREFIX = "Test_"


def _clear():
    with client.get_driver().session() as s:
        s.run(f"MATCH (n) WHERE any(l IN labels(n) WHERE l STARTS WITH '{PREFIX}') DETACH DELETE n")


def setup_module(module):
    client.init_driver()
    _clear()


def teardown_module(module):
    _clear()
    client.close_driver()


def _fact(fid):
    with client.get_driver().session() as s:
        return s.run(f"MATCH (f:{PREFIX}Fact {{id: $id}}) RETURN f.valid_from AS vf, f.valid_to AS vt",
                     id=str(fid)).single()


def _supersedes(new_id, old_id):
    with client.get_driver().session() as s:
        return s.run(f"MATCH (:{PREFIX}Fact {{id: $n}})-[:SUPERSEDES]->(:{PREFIX}Fact {{id: $o}}) "
                     "RETURN count(*) AS c", n=str(new_id), o=str(old_id)).single()["c"]


def test_G8_21_date_order_not_approval_order():
    rid = 961
    write_fact(401, rid, 1, "hasPrescription", "10 mg", "1.0.0", subject="Amlodipine",
               valid_from="2026-12-15", frequency="twice daily", label_prefix=PREFIX)
    write_fact(402, rid, 1, "hasPrescription", "5 mg", "1.0.0", subject="Amlodipine",
               valid_from="2026-12-01", frequency="once daily", label_prefix=PREFIX)

    assert _fact(402)["vt"] == "2026-12-15T00:00:00+00:00"
    assert _fact(401)["vt"] is None
    assert _supersedes(401, 402) == 1


def test_G8_22_earlier_dose_approved_first_then_change():
    rid = 962
    write_fact(411, rid, 1, "hasPrescription", "5 mg", "1.0.0", subject="Amlodipine",
               valid_from="2026-12-01", label_prefix=PREFIX)
    write_fact(412, rid, 1, "hasPrescription", "10 mg", "1.0.0", subject="Amlodipine",
               valid_from="2026-12-15", label_prefix=PREFIX)

    assert _fact(411)["vt"] == "2026-12-15T00:00:00+00:00"
    assert _fact(412)["vt"] is None
    assert _supersedes(412, 411) == 1


def test_G8_23_date_only_becomes_start_of_day():
    assert _as_iso("2026-12-15") == "2026-12-15T00:00:00+00:00"
    assert _as_iso("2026-12-15T04:41:50+00:00") == "2026-12-15T04:41:50+00:00"