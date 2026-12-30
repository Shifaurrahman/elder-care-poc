# app/db_migrate.py
from sqlalchemy import inspect, text

from app.auth.models import engine

# Columns added after the first release. Keep this list in step with the models.
NEW_COLUMNS = {
    "residents": {
        "room": "VARCHAR",
    },
    "documents": {
        "document_date": "VARCHAR",
        "source_kind": "VARCHAR",
    },
    "fact_candidates": {
        "effective_date": "VARCHAR",
        "subject_key": "VARCHAR",
    },
}


def add_missing_columns() -> list[str]:
    """
    Add any column listed above that the database does not have yet.
    Existing data is kept. Running it again does nothing.
    Returns the list of columns it added, for example ["documents.source_kind"].
    """
    added = []
    insp = inspect(engine)

    with engine.begin() as conn:
        for table, columns in NEW_COLUMNS.items():
            if not insp.has_table(table):
                continue  # table is created by create_all() on first run
            existing = {c["name"] for c in insp.get_columns(table)}
            for name, sql_type in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))
                    added.append(f"{table}.{name}")

    return added