import pytest

from altyazi.textclean import (
    clean_lines,
    is_meaningful,
    normalize_key,
    same_subtitle,
    similarity,
)


def test_joins_lines_and_collapses_spaces():
    out = clean_lines(["We need to find  shelter", "  before nightfall. "])
    assert out.text == "We need to find shelter before nightfall."
    assert out.speaker is None


def test_extracts_speaker_name():
    out = clean_lines(["ARTHUR: I don't trust him."])
    assert out.speaker == "ARTHUR"
    assert out.text == "I don't trust him."
    assert out.full == "ARTHUR: I don't trust him."


def test_two_word_speaker():
    out = clean_lines(["Lara Croft: Over here!"])
    assert out.speaker == "Lara Croft"
    assert out.text == "Over here!"


def test_sentence_with_colon_later_is_not_a_speaker():
    out = clean_lines(["I told you this: run"])
    assert out.speaker is None
    assert out.text == "I told you this: run"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("l'm coming", "I'm coming"),
        ("| know", "I know"),
        ("and l said no", "and I said no"),
        ("Hello ,  friend !", "Hello, friend!"),
        ("some- thing", "something"),
        ("“Quoted” ‘text’", "\"Quoted\" 'text'"),
        ("-- Run! --", "Run!"),
    ],
)
def test_ocr_fixes(raw, expected):
    assert clean_lines([raw]).text == expected


def test_empty_input():
    out = clean_lines(["", "   ", "---"])
    assert out.text == ""
    assert out.speaker is None


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("Stay close.", True),
        ("OK", True),
        ("a", False),
        ("", False),
        ("#### || ##", False),
        ("12 34 56", False),
        ("x1 #$%^&*", False),
    ],
)
def test_is_meaningful(text, ok):
    assert is_meaningful(text) is ok


def test_normalize_key_ignores_case_and_punctuation():
    assert normalize_key("Stay close, ok?!") == normalize_key("stay close ok")
    assert normalize_key("  ") == ""


def test_similarity_and_same_subtitle():
    a = "We need to find shelter before nightfall."
    assert similarity(a, a) == 1.0
    assert same_subtitle(a, "We need to find shelter before nightfal.")  # one OCR slip
    assert not same_subtitle(a, "Where did you get that weapon?")
    assert not same_subtitle(None, a)
    assert not same_subtitle(a, "")
