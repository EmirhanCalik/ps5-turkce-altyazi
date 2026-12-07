"""Clean OCR output and compare subtitle lines."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

# "ARTHUR:" or "Lara Croft:" at the start of a line.
_SPEAKER_RE = re.compile(r"^\s*([A-Z][A-Za-z.'\- ]{0,24}?)\s*:\s+(?=\S)")
_SPACES_RE = re.compile(r"\s+")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([,.!?;:])")
_JUNK_EDGE_RE = re.compile(r"^[\s\-_~|=*•·]+|[\s\-_~|=*•·]+$")
# A leading "|" before a lowercase word is a misread "I" ("| know"), not junk.
_LEADING_PIPE_I_RE = re.compile(r"^\s*\|(?=\s+[a-z])")

# Common OCR confusions in subtitle fonts.
_WORD_FIXES = {
    "|": "I",
    "l'm": "I'm",
    "l'll": "I'll",
    "l've": "I've",
    "l'd": "I'd",
    "0K": "OK",
}


@dataclass(frozen=True)
class CleanText:
    speaker: str | None
    text: str

    @property
    def full(self) -> str:
        return f"{self.speaker}: {self.text}" if self.speaker else self.text


def _fix_words(text: str) -> str:
    words = text.split(" ")
    fixed = []
    for word in words:
        fixed.append(_WORD_FIXES.get(word, word))
    out = " ".join(fixed)
    # Lone lowercase "l" between words is almost always "I".
    return re.sub(r"(?<=\s)l(?=\s)|^l(?=\s)", "I", out)


def clean_lines(lines: list[str]) -> CleanText:
    """Join OCR lines of one subtitle into a single clean sentence."""
    parts = []
    for line in lines:
        line = unicodedata.normalize("NFKC", line)
        line = line.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
        line = _LEADING_PIPE_I_RE.sub("I", line)
        line = _JUNK_EDGE_RE.sub("", line)
        if line:
            parts.append(line)
    text = _SPACES_RE.sub(" ", " ".join(parts)).strip()
    # Hyphenated line break: "some- thing" -> "something"
    text = re.sub(r"(\w)- (\w)", r"\1\2", text)
    text = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", text)
    text = _fix_words(text)

    speaker = None
    match = _SPEAKER_RE.match(text)
    if match and len(match.group(1).split()) <= 3:
        speaker = match.group(1).strip()
        text = text[match.end() :].strip()
    return CleanText(speaker, text)


def is_meaningful(text: str) -> bool:
    """Reject OCR noise: needs a few letters and mostly letters."""
    letters = sum(ch.isalpha() for ch in text)
    if letters < 2:
        return False
    visible = sum(not ch.isspace() for ch in text)
    return letters / max(visible, 1) >= 0.5


def normalize_key(text: str) -> str:
    """Cache key: lowercase, letters/digits only, single spaces."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"[^\w\s]", "", text)
    return _SPACES_RE.sub(" ", text).strip()


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, normalize_key(a), normalize_key(b)).ratio()


def same_subtitle(a: str | None, b: str | None, threshold: float = 0.85) -> bool:
    if not a or not b:
        return False
    return similarity(a, b) >= threshold
