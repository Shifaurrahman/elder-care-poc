import os

from neo4j import GraphDatabase

_driver = None

CONSTRAINTS = [
    "CREATE CONSTRAINT resident_id_unique IF NOT EXISTS "
    "FOR (r:Resident) REQUIRE r.resident_id IS UNIQUE",
    "CREATE CONSTRAINT document_id_unique IF NOT EXISTS "
    "FOR (d:Document) REQUIRE d.document_id IS UNIQUE",
    "CREATE CONSTRAINT fact_id_unique IF NOT EXISTS "
    "FOR (f:Fact) REQUIRE f.id IS UNIQUE",
]


def init_driver() -> None:
    """Create one driver for the whole app, check the connection, and create constraints."""
    global _driver
    if _driver is not None:
        return
    _driver = GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        auth=(os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "")),
    )
    _driver.verify_connectivity()
    with _driver.session() as session:
        for statement in CONSTRAINTS:
            session.run(statement)


def close_driver() -> None:
    global _driver
    if _driver is not None:
        _driver.close()
        _driver = None


def get_driver():
    if _driver is None:
        raise RuntimeError("Neo4j driver is not initialised")
    return _driver


def ping() -> bool:
    """True if Neo4j answers. Never raises, so the status endpoint always works."""
    try:
        get_driver().verify_connectivity()
        return True
    except Exception:
        return False