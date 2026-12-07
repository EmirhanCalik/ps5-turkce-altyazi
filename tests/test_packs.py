from pathlib import Path

import pytest

from altyazi.config import Settings
from altyazi.packs import (
    PackTranslator,
    SubtitlePack,
    clean_game_text,
    list_packs,
    match_key,
    pack_file,
    pair_tables,
    parse_string_table,
    parse_tsv,
    remove_pack,
    slugify,
    split_segments,
)
from altyazi.translate.base import NotFound
from altyazi.translate.cache import TranslationCache
from altyazi.translate.chain import TranslatorChain
from fakes import FakeTranslator

EN_XML = """﻿<StringTable>
<String id="0x40FB11CD">~z~I killed him.</String>
<String id="0x8F4144CF">~z~About old Wolf Calloway.</String>
<String id="0x1111AAAA">~z~You're a jerk, Thom.</String>
<String id="0x2222BBBB">~z~Why don't you admit that~n~you're scared of my robot hand?</String>
<String id="0x3333CCCC">Untranslated menu</String>
<String id="0x4444DDDD">~z~Only in English</String>
</StringTable>"""

TR_XML = """<StringTable>
<String id="0x40fb11cd">~z~Onu öldürdüm.</String>
<String id="0x8F4144CF">~z~Yaşlı Kurt Calloway hakkında.</String>
<String id="0x1111AAAA">~z~Pisliğin tekisin, Thom.</String>
<String id="0x2222BBBB">~z~Neden robot elimden korktuğunu ~rp~itiraf etmiyorsun?</String>
<String id="0x3333CCCC">Untranslated menu</String>
</StringTable>"""


@pytest.fixture
def pack():
    pairs = pair_tables(parse_string_table(EN_XML), parse_string_table(TR_XML))
    return SubtitlePack.from_pairs("Red Dead Redemption 2", pairs, "fan patch")


def test_clean_game_text_strips_rockstar_markup():
    assert clean_game_text("~z~Line one~n~line two ~COLOR_RED~now~s~.") == "Line one line two now."
    assert clean_game_text("<i>Hi</i>  there") == "Hi there"


def test_match_key_survives_ocr_spacing_and_punctuation():
    assert match_key("You're ajerk, Thom.") == match_key("~z~You're a jerk, Thom.")
    assert match_key("I'M FREAKED OUT!") == "imfreakedout"
    assert match_key("...!?") == ""


def test_parse_string_table_reads_ids_case_insensitively():
    table = parse_string_table(TR_XML.encode("utf-8"))
    assert table["0x40fb11cd"] == "~z~Onu öldürdüm."
    with pytest.raises(ValueError, match="valid"):
        parse_string_table("<StringTable><String")
    with pytest.raises(ValueError, match="No <String"):
        parse_string_table("<StringTable></StringTable>")


def test_pair_tables_skips_missing_and_untranslated():
    pairs = pair_tables(parse_string_table(EN_XML), parse_string_table(TR_XML))
    english = [en for en, _ in pairs]
    assert "I killed him." in english
    assert "Untranslated menu" not in english  # same text in both
    assert "Only in English" not in english  # no Turkish
    assert len(pairs) == 4


def test_clean_game_text_strips_subtitle_timing_marks():
    line = "~z~~sl:0.0:3.5~You see...~sl:0.2~you need us."
    assert clean_game_text(line) == "You see... you need us."


def test_split_segments_on_timing_marks():
    line = "~z~~sl:0.0:3.5~You see... men are prigs...~sl:0.2~you need us women.~sl:~"
    assert split_segments(line) == ["You see... men are prigs...", "you need us women."]
    assert split_segments("~z~Morning.") == ["Morning."]


def test_pair_tables_pairs_each_subtitle_piece():
    en = {"0x1": "~z~~sl:0.0:2~Look, Celia.~sl:0.4~You have your robotics."}
    tr = {"0x1": "~z~~sl:0.0:2~Bak Celia.~sl:0.4~Senin robotların var."}
    pairs = pair_tables(en, tr)
    assert ("Look, Celia. You have your robotics.", "Bak Celia. Senin robotların var.") in pairs
    assert ("Look, Celia.", "Bak Celia.") in pairs
    assert ("You have your robotics.", "Senin robotların var.") in pairs
    pack = SubtitlePack.from_pairs("x", pairs)
    assert pack.lookup("You have your robotics.").turkish == "Senin robotların var."


def test_pair_tables_skips_pieces_when_counts_differ():
    en = {"0x1": "~sl:0~One line.~sl:1~Two line.~sl:2~Three line."}
    tr = {"0x1": "~sl:0~Bir satır.~sl:1~İki ve üç satır."}
    expected = ("One line. Two line. Three line.", "Bir satır. İki ve üç satır.")
    assert pair_tables(en, tr) == [expected]


def test_pair_tables_skips_lines_with_game_variables():
    en = {"0x1": "~z~You owe ~1$~ dollars.", "0x2": "~z~Fine."}
    tr = {"0x1": "~z~~1$~ dolar borçlusun.", "0x2": "~z~Peki."}
    assert pair_tables(en, tr) == [("Fine.", "Peki.")]


def test_parse_tsv():
    pairs = parse_tsv("# comment\nGet down!\tYere yat!\n\nRun.\tKoş.\n")
    assert pairs == [("Get down!", "Yere yat!"), ("Run.", "Koş.")]
    with pytest.raises(ValueError, match="tab"):
        parse_tsv("no tab here")


def test_lookup_exact_with_ocr_spacing(pack):
    match = pack.lookup("You're ajerk, Thom.")
    assert match is not None and match.turkish == "Pisliğin tekisin, Thom." and match.score == 100


def test_lookup_joins_two_line_subtitles(pack):
    match = pack.lookup("Why don't you admit that you'rescared of my robot hand?")
    assert match is not None
    assert match.turkish == "Neden robot elimden korktuğunu itiraf etmiyorsun?"


def test_lookup_fuzzy_tolerates_misread_letters(pack):
    match = pack.lookup("Abovt old Wolf Ca1loway.")  # two OCR mistakes
    assert match is not None and match.turkish == "Yaşlı Kurt Calloway hakkında."
    assert 88 <= match.score < 100


def test_lookup_rejects_unknown_and_fuzzy_short_lines(pack):
    assert pack.lookup("Where is my horse?") is None
    assert pack.lookup("I kiled him.") is None  # 9 letters: too short for fuzzy
    assert pack.lookup("") is None
    short = SubtitlePack.from_pairs("x", [("Run.", "Koş."), ("Now.", "Şimdi.")])
    assert short.lookup("Rum.") is None  # short lines only match exactly
    assert short.lookup("now") is not None


def test_most_common_turkish_wins():
    pack = SubtitlePack.from_pairs(
        "x", [("Let's go.", "Gidelim."), ("Let's go.", "Hadi gidelim."), ("Let's go.", "Gidelim.")]
    )
    assert pack.lookup("Let's go.").turkish == "Gidelim."


def test_from_pairs_needs_usable_pairs():
    with pytest.raises(ValueError, match="no usable"):
        SubtitlePack.from_pairs("x", [("!", "x"), ("Fine", "")])


def test_save_load_list_remove(pack, tmp_path: Path):
    path = pack_file(tmp_path, "Red Dead Redemption 2")
    assert path.name == "red-dead-redemption-2.pack.json.gz"
    pack.save(path)
    loaded = SubtitlePack.load(path)
    assert loaded.name == "Red Dead Redemption 2" and len(loaded) == len(pack)
    assert loaded.lookup("I killed him.").turkish == "Onu öldürdüm."
    (listed,) = list_packs(tmp_path)
    assert listed["id"] == "red-dead-redemption-2"
    assert listed["entries"] == 4 and listed["source"] == "fan patch"
    remove_pack(tmp_path, "red-dead-redemption-2")
    assert list_packs(tmp_path) == []
    with pytest.raises(ValueError):
        remove_pack(tmp_path, "red-dead-redemption-2")


def test_slugify():
    assert slugify("Red Dead Redemption II: Türkçe") == "red-dead-redemption-ii-turkce"
    with pytest.raises(ValueError):
        slugify("!!!")


def test_pack_translator_hits_and_misses(pack):
    translator = PackTranslator(pack)
    assert translator.translate("I killed him.", []) == "Onu öldürdüm."
    with pytest.raises(NotFound):
        translator.translate("Where is my horse?", [])


def test_chain_falls_through_pack_without_cooling_it_down(pack):
    api = FakeTranslator("groq")
    chain = TranslatorChain([PackTranslator(pack), api])
    miss = chain.translate("Where is my horse?")
    assert miss.provider == "groq" and miss.text == "TR: Where is my horse?"
    hit = chain.translate("I killed him.")  # pack must still be asked first
    assert hit.provider == "paket:Red Dead Redemption 2" and hit.text == "Onu öldürdüm."
    assert chain.available()[0] == "paket:Red Dead Redemption 2"


def test_factory_puts_pack_first(pack, tmp_path: Path):
    from altyazi.translate.factory import build_chain

    path = pack_file(tmp_path, "rdr2")
    pack.save(path)
    settings = Settings(cache_path=str(tmp_path / "cache.sqlite"), pack_path=str(path))
    settings.providers = []
    chain = build_chain(settings, use_offline=False)
    assert chain.names == ["paket:Red Dead Redemption 2"]
    assert chain.translate("I killed him.").text == "Onu öldürdüm."


def test_factory_cache_space_depends_on_pack(pack, tmp_path: Path):
    from altyazi.translate.factory import build_chain

    api = tmp_path / "cache.sqlite"
    path = pack_file(tmp_path, "rdr2")
    pack.save(path)
    with_pack = Settings(cache_path=str(api), pack_path=str(path))
    chain = build_chain(with_pack, use_offline=False)
    chain.translate("I killed him.")
    # Without the pack the same cache file must not return the pack's answer.
    other = TranslationCache(str(api), version="something-else")
    assert other.get("I killed him.") is None
    other.close()


def test_factory_ignores_missing_pack_file(tmp_path: Path):
    from altyazi.translate.factory import build_chain

    settings = Settings(cache_path=str(tmp_path / "c.sqlite"), pack_path=str(tmp_path / "gone.gz"))
    with pytest.raises(RuntimeError, match="No translator"):
        build_chain(settings, use_offline=False)
