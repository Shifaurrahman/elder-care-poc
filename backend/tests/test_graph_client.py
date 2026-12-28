from dotenv import load_dotenv
load_dotenv()

import pytest

from app.graph import client


@pytest.fixture(scope="module", autouse=True)
def driver():
    client.init_driver()
    yield
    client.close_driver()


def test_G8_1_driver_connects():
    assert client.ping() is True


def test_G8_2_constraints_exist_and_rerun_is_safe():
    client.close_driver()
    client.init_driver()  # runs CREATE ... IF NOT EXISTS again, must not fail
    with client.get_driver().session() as s:
        names = {r["name"] for r in s.run("SHOW CONSTRAINTS YIELD name RETURN name")}
    assert {"resident_id_unique", "document_id_unique", "fact_id_unique"} <= names