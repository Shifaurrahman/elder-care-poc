from app.graph.queries import group_history


def _row(fid, value, valid_from, valid_to, hub="Medication", key="amlodipine", name="Amlodipine"):
    return {"id": fid, "predicate": "hasPrescription", "value": value, "frequency": None,
            "valid_from": valid_from, "valid_to": valid_to, "subject_key": key,
            "item_key": key, "item_name": name, "hub": hub}


def test_T16_1_dose_change_groups_under_one_item():
    rows = [
        _row(1, "5 mg", "2026-12-01T00:00:00+00:00", "2026-12-15T00:00:00+00:00"),
        _row(2, "10 mg", "2026-12-15T00:00:00+00:00", None),
    ]
    groups = group_history(rows)
    assert len(groups) == 1
    assert groups[0]["name"] == "Amlodipine"
    assert [f["value"] for f in groups[0]["facts"]] == ["5 mg", "10 mg"]
    assert [f["value"] for f in groups[0]["current"]] == ["10 mg"]


def test_T16_2_different_items_are_separate_groups():
    rows = [
        _row(3, "Reading books", "2026-12-01T00:00:00+00:00", None,
             hub="Hobby", key="reading books", name="Reading books"),
        _row(4, "Knitting", "2026-12-01T00:00:00+00:00", None,
             hub="Hobby", key="knitting", name="Knitting"),
    ]
    assert len(group_history(rows)) == 2


def test_T16_3_fact_without_item_falls_back_to_predicate():
    rows = [{"id": 5, "predicate": "hasHobby", "value": "Gardening", "frequency": None,
             "valid_from": None, "valid_to": None, "subject_key": None,
             "item_key": None, "item_name": None, "hub": None}]
    groups = group_history(rows)
    assert groups[0]["hub"] == "hasHobby"
    assert groups[0]["key"] == "gardening"