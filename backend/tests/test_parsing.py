import pytest

from app.extraction.parsing import ExtractionParseError, parse_model_output

GOOD = '{"facts": [{"entity_type": "Hobby", "values": {"text": "Knitting"}}]}'


def test_T17_1_plain_json():
    assert parse_model_output(GOOD)["facts"][0]["entity_type"] == "Hobby"


def test_T17_2_markdown_fence_is_skipped():
    assert parse_model_output("```json\n" + GOOD + "\n```")["facts"]


def test_T17_3_text_before_json_is_skipped():
    assert parse_model_output("Here are the facts:\n" + GOOD)["facts"]


def test_T17_4_cut_off_reply_gives_clear_message():
    with pytest.raises(ExtractionParseError, match="cut off"):
        parse_model_output('{"facts": [{"entity_type": "Hobby", "values": {"text": "Kni')


def test_T17_5_empty_reply_is_refused():
    with pytest.raises(ExtractionParseError, match="empty"):
        parse_model_output("   ")