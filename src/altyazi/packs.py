"""Game subtitle packs: human translations looked up instead of asking an API.

A pack maps English game lines to Turkish lines. It is built from two string
tables that share ids (Rockstar style: English from the game, Turkish from a
fan patch) or from a two-column text file. A lookup normalizes the OCR line
and finds the English line exactly, or with fuzzy matching for OCR mistakes
("You're ajerk" still finds "You're a jerk").

Packs are imported by the user from files they downloaded; none ship with the app.
"""

from __future__ import annotations

import gzip
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from rapidfuzz import fuzz, process

from altyazi.translate.base import NotFound

PACK_SUFFIX = ".pack.json.gz"
FORMAT_VERSION = 1

# Rockstar text markup: ~z~ (subtitle), ~n~ (new line), ~rp~, ~COLOR_RED~,
# ~sl:0.0:3.5~ (subtitle timing) ...
_MARKUP_RE = re.compile(r"~[A-Za-z0-9_:.,]*~")
# ~sl~ splits one voice line into subtitles that appear one after another.
_SEGMENT_RE = re.compile(r"~sl[0-9:.,]*~")
_TAG_RE = re.compile(r"<[^>]{1,40}>")
_SPACES_RE = re.compile(r"\s+")
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def clean_game_text(text: str) -> str:
    """Strip game markup and collapse spaces; keeps the visible words."""
    text = text.replace("~n~", " ")
    text = _SEGMENT_RE.sub(" ", text)
    text = _MARKUP_RE.sub("", text)
    text = _TAG_RE.sub("", text)
    return _SPACES_RE.sub(" ", text).strip()


def match_key(text: str) -> str:
    """Lowercase letters and digits only.

    OCR often merges words ("ajerk", "freakedout") or drops punctuation, so
    spaces and punctuation are left out of the key entirely.
    """
    text = unicodedata.normalize("NFKC", clean_game_text(text)).casefold()
    return "".join(ch for ch in text if ch.isalnum())


def slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = _SLUG_RE.sub("-", ascii_name.lower()).strip("-")
    if not slug:
        raise ValueError("Pack name needs at least one letter or digit")
    return slug[:40]


def parse_string_table(data: str | bytes) -> dict[str, str]:
    """<StringTable><String id="0x1234ABCD">text</String>...</StringTable> -> {id: text}.

    Ids are compared case-insensitively ("0xabcd" == "0xABCD").
    """
    if isinstance(data, bytes):
        data = data.decode("utf-8-sig")
    data = data.lstrip("﻿")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"Not a valid string table XML: {exc}") from exc
    table: dict[str, str] = {}
    for node in root.iter("String"):
        key = node.get("id") or node.get("label")
        if key and node.text:
            table[key.strip().lower()] = node.text
    if not table:
        raise ValueError("No <String id=...> entries found")
    return table


def split_segments(text: str) -> list[str]:
    """Pieces of a line that the game shows as separate subtitles (~sl~ marks)."""
    pieces = (clean_game_text(part) for part in _SEGMENT_RE.split(text))
    return [p for p in pieces if p]


def pair_tables(english: dict[str, str], turkish: dict[str, str]) -> list[tuple[str, str]]:
    """English/Turkish line pairs for ids present in both, untranslated lines skipped.

    A line split by ~sl~ marks is on screen one piece at a time, so its pieces
    are paired too when both languages have the same number of them.
    """
    pairs = []
    for key, en in english.items():
        tr = turkish.get(key)
        if tr is None:
            continue
        candidates = [(clean_game_text(en), clean_game_text(tr))]
        en_parts, tr_parts = split_segments(en), split_segments(tr)
        if len(en_parts) > 1 and len(en_parts) == len(tr_parts):
            candidates += zip(en_parts, tr_parts, strict=True)
        for en_clean, tr_clean in candidates:
            # "~1$~" and "~ları~" are filled in by the game (names, numbers):
            # the screen never shows them, so such lines cannot be looked up as is.
            if "~" in en_clean or "~" in tr_clean:
                continue
            if en_clean and tr_clean and en_clean != tr_clean:
                pairs.append((en_clean, tr_clean))
    return pairs


def parse_tsv(text: str) -> list[tuple[str, str]]:
    """'English<TAB>Turkish' per line; blank lines and # comments skipped."""
    pairs = []
    for raw in text.lstrip("﻿").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        en, sep, tr = raw.partition("\t")
        if not sep:
            raise ValueError(f"Line has no tab between English and Turkish: {raw[:60]!r}")
        if en.strip() and tr.strip():
            pairs.append((clean_game_text(en), clean_game_text(tr)))
    return pairs


@dataclass(frozen=True)
class PackMatch:
    turkish: str
    english: str
    score: float  # 100 = exact


class SubtitlePack:
    """English key -> Turkish line, with exact and fuzzy lookup."""

    def __init__(self, name: str, entries: dict[str, tuple[str, str]], source: str = ""):
        self.name = name
        self.source = source
        # key -> (english, turkish)
        self.entries = entries
        self._by_length: dict[int, list[str]] = defaultdict(list)
        for key in entries:
            self._by_length[len(key)].append(key)

    def __len__(self) -> int:
        return len(self.entries)

    @classmethod
    def from_pairs(cls, name: str, pairs: list[tuple[str, str]], source: str = "") -> SubtitlePack:
        """Build from (english, turkish) pairs. The same English line can have several
        Turkish versions in a patch; the most common one wins."""
        options: dict[str, Counter[str]] = defaultdict(Counter)
        english_for: dict[str, str] = {}
        for en, tr in pairs:
            key = match_key(en)
            if len(key) < 2 or not tr:
                continue
            options[key][tr] += 1
            english_for.setdefault(key, en)
        entries = {key: (english_for[key], c.most_common(1)[0][0]) for key, c in options.items()}
        if not entries:
            raise ValueError("The files have no usable English/Turkish pairs")
        return cls(name, entries, source)

    def lookup(
        self, text: str, min_score: float = 88.0, min_fuzzy_len: int = 10
    ) -> PackMatch | None:
        key = match_key(text)
        if not key:
            return None
        hit = self.entries.get(key)
        if hit is not None:
            return PackMatch(hit[1], hit[0], 100.0)
        if len(key) < min_fuzzy_len:
            return None  # short lines ("Now.") only match exactly
        # Only keys of similar length can reach the score; this keeps search fast.
        # ratio = 2*matches/(len_a+len_b), so a longer key can still reach the score.
        spread = max(2, int(len(key) * (200 / min_score - 2)) + 1)
        candidates = [
            k
            for length in range(len(key) - spread, len(key) + spread + 1)
            for k in self._by_length.get(length, ())
        ]
        if not candidates:
            return None
        best = process.extractOne(key, candidates, scorer=fuzz.ratio, score_cutoff=min_score)
        if best is None:
            return None
        english, turkish = self.entries[best[0]]
        return PackMatch(turkish, english, float(best[1]))

    # --- files ------------------------------------------------------------------

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "format": FORMAT_VERSION,
            "name": self.name,
            "source": self.source,
            "entries": [[k, en, tr] for k, (en, tr) in self.entries.items()],
        }
        tmp = path.with_suffix(path.suffix + ".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        tmp.replace(path)
        meta = {"name": self.name, "source": self.source, "entries": len(self)}
        _meta_path(path).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> SubtitlePack:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            payload = json.load(f)
        if payload.get("format") != FORMAT_VERSION:
            raise ValueError(f"Unsupported pack format in {path.name}")
        entries = {k: (en, tr) for k, en, tr in payload["entries"]}
        return cls(payload["name"], entries, payload.get("source", ""))


class PackTranslator:
    """Translator backed by a pack. Unknown lines raise NotFound so the chain
    moves on to the next provider without putting the pack on cooldown."""

    def __init__(self, pack: SubtitlePack, min_score: float = 88.0):
        self.pack = pack
        self.min_score = min_score
        self.name = f"paket:{pack.name}"

    def translate(self, text: str, context: list[str]) -> str:
        match = self.pack.lookup(text, self.min_score)
        if match is None:
            raise NotFound(f"{self.name}: not in pack")
        return match.turkish


# --- pack folder ----------------------------------------------------------------


def _meta_path(path: Path) -> Path:
    return path.with_name(path.name[: -len(PACK_SUFFIX)] + ".meta.json")


def pack_file(folder: Path, pack_id: str) -> Path:
    return folder / f"{slugify(pack_id)}{PACK_SUFFIX}"


def remove_pack(folder: Path, pack_id: str) -> None:
    path = pack_file(folder, pack_id)
    if not path.is_file():
        raise ValueError(f"No such pack: {pack_id}")
    path.unlink()
    _meta_path(path).unlink(missing_ok=True)


def list_packs(folder: Path) -> list[dict[str, object]]:
    """Name, entry count and size of every pack, from the small meta files."""
    out = []
    for path in sorted(folder.glob(f"*{PACK_SUFFIX}")):
        try:
            meta = json.loads(_meta_path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append(
            {
                "id": path.name[: -len(PACK_SUFFIX)],
                "name": meta.get("name", ""),
                "source": meta.get("source", ""),
                "entries": int(meta.get("entries", 0)),
                "size": path.stat().st_size,
            }
        )
    return out
