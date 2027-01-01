import pytest
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Base, User
from app.careplan import service
from app.careplan.models import SkillVersion
from app.careplan.skills import validate

GOOD = """Version: 1.0

# Medication Plan

## Objective
x

## Information to retrieve
- Primary: Allergy

## Rules
x

## Source requirements
x

## Flags for review
x
"""


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    folder = tmp_path / "categories"
    folder.mkdir()
    (folder / "medication.md").write_text(GOOD, encoding="utf-8")

    from app.careplan import skills
    monkeypatch.setattr(skills, "TEMPLATE_DIR", tmp_path)

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    manager = User(name="M", email="m@t.com", password_hash="x", role="manager")
    db.add(manager)
    db.commit()
    return db, manager, folder


def test_T20_1_first_sync_creates_one_draft(ctx, monkeypatch):
    db, manager, folder = ctx
    from app.careplan import skills
    monkeypatch.setattr(service, "load_all",
                        lambda **kw: skills.load_all(directory=folder.parent))
    out = service.sync_from_files(db)
    assert len(out["created"]) == 1
    assert db.query(SkillVersion).one().status == "draft"


def test_T20_2_unchanged_file_creates_nothing(ctx, monkeypatch):
    db, manager, folder = ctx
    from app.careplan import skills
    monkeypatch.setattr(service, "load_all",
                        lambda **kw: skills.load_all(directory=folder.parent))
    service.sync_from_files(db)
    again = service.sync_from_files(db)
    assert again["created"] == []
    assert db.query(SkillVersion).count() == 1


def test_T20_3_edited_file_creates_new_draft_old_untouched(ctx, monkeypatch):
    db, manager, folder = ctx
    from app.careplan import skills
    monkeypatch.setattr(service, "load_all",
                        lambda **kw: skills.load_all(directory=folder.parent))
    service.sync_from_files(db)
    first = db.query(SkillVersion).one()
    service.approve(db, first.id, manager)

    (folder / "medication.md").write_text(GOOD + "\nNew rule.\n", encoding="utf-8")
    service.sync_from_files(db)

    assert db.get(SkillVersion, first.id).status == "approved"
    assert db.query(SkillVersion).count() == 2


def test_T20_4_missing_heading_is_invalid_and_cannot_be_approved(ctx, monkeypatch):
    db, manager, folder = ctx
    from app.careplan import skills
    (folder / "medication.md").write_text("Version: 1.0\n# T\n## Objective\nx\n", encoding="utf-8")
    monkeypatch.setattr(service, "load_all",
                        lambda **kw: skills.load_all(directory=folder.parent))
    service.sync_from_files(db)
    row = db.query(SkillVersion).one()
    assert row.status == "invalid"
    with pytest.raises(service.SkillError) as e:
        service.approve(db, row.id, manager)
    assert e.value.status == 422


def test_T20_5_missing_version_line_is_invalid():
    version, errors = validate("# T\n## Objective\n")
    assert version is None
    assert any("Version" in e for e in errors)


def test_T20_6_approve_supersedes_previous_and_keeps_it(ctx, monkeypatch):
    db, manager, folder = ctx
    from app.careplan import skills
    monkeypatch.setattr(service, "load_all",
                        lambda **kw: skills.load_all(directory=folder.parent))
    service.sync_from_files(db)
    v1 = db.query(SkillVersion).one()
    service.approve(db, v1.id, manager)

    (folder / "medication.md").write_text(GOOD + "\nNew rule.\n", encoding="utf-8")
    service.sync_from_files(db)
    v2 = db.query(SkillVersion).filter_by(status="draft").one()
    service.approve(db, v2.id, manager)

    assert db.get(SkillVersion, v1.id).status == "superseded"
    assert db.get(SkillVersion, v2.id).status == "approved"
    assert db.query(SkillVersion).count() == 2