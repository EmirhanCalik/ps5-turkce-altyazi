import json
from pathlib import Path

import httpx
import pytest

from altyazi.config import ProviderConfig, Settings
from altyazi.translate import (
    AllProvidersFailed,
    AuthError,
    RateLimited,
    TranslationCache,
    TranslationError,
    TranslatorChain,
)
from altyazi.translate.chain import AUTH_COOLDOWN_S, ERROR_COOLDOWN_S, RATE_LIMIT_COOLDOWN_S
from altyazi.translate.factory import build_chain
from altyazi.translate.openai_compat import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    OpenAICompatTranslator,
    build_messages,
    clean_reply,
)
from fakes import FakeTranslator

# --- prompt and reply helpers -------------------------------------------------


def test_build_messages_without_context():
    messages = build_messages("Run!", [])
    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1]["content"] == "Translate this line:\nRun!"


def test_build_messages_keeps_last_eight_context_lines():
    # The UI lets the user pick up to eight context lines; all of them must reach the model.
    context = [f"line {i}" for i in range(10)]
    user = build_messages("Now.", context)[1]["content"]
    assert "- line 1\n" not in user
    assert "- line 2" in user and "- line 9" in user
    assert user.endswith("Translate this line:\nNow.")


def test_prompt_asks_for_natural_not_literal_turkish():
    assert "not translated word for word" in SYSTEM_PROMPT
    assert "idioms" in SYSTEM_PROMPT


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("  Koş!  ", "Koş!"),
        ('"Koş!"', "Koş!"),
        ("“Koş!”", "Koş!"),
        ("Türkçe: Koş!", "Koş!"),
        ('Translation: "Koş!"', "Koş!"),
        ("'Bekle' dedi", "'Bekle' dedi"),
    ],
)
def test_clean_reply(reply, expected):
    assert clean_reply(reply) == expected


# --- OpenAI-compatible HTTP translator ---------------------------------------


def _translator(handler, **kwargs) -> OpenAICompatTranslator:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenAICompatTranslator(
        "groq:abcd",
        "https://api.example.test/v1/",
        "secret-key",
        "model-x",
        client=client,
        **kwargs,
    )


def _ok(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_http_translator_sends_request_and_parses_reply():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return _ok(' "Yakınımda kal." ')

    t = _translator(handler, extra={"reasoning_effort": "low"})
    assert t.translate("Stay close to me.", ["Hello."]) == "Yakınımda kal."
    assert seen["url"] == "https://api.example.test/v1/chat/completions"
    assert seen["auth"] == "Bearer secret-key"
    body = seen["body"]
    assert body["model"] == "model-x"
    assert body["reasoning_effort"] == "low"
    assert body["temperature"] == 0.2
    assert "Stay close to me." in body["messages"][1]["content"]
    assert "- Hello." in body["messages"][1]["content"]


def test_http_rate_limit_reads_retry_after():
    t = _translator(lambda r: httpx.Response(429, headers={"retry-after": "12"}))
    with pytest.raises(RateLimited) as info:
        t.translate("x", [])
    assert info.value.retry_after == 12.0


def test_http_rate_limit_without_usable_header():
    t = _translator(lambda r: httpx.Response(429, headers={"retry-after": "soon"}))
    with pytest.raises(RateLimited) as info:
        t.translate("x", [])
    assert info.value.retry_after is None


@pytest.mark.parametrize("status", [401, 403])
def test_http_auth_errors(status):
    with pytest.raises(AuthError):
        _translator(lambda r: httpx.Response(status)).translate("x", [])


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": None}}]}),
        httpx.Response(200, json={"choices": [{"message": {"content": '  ""  '}}]}),
    ],
)
def test_http_bad_responses_raise_translation_error(response):
    with pytest.raises(TranslationError) as info:
        _translator(lambda r: response).translate("x", [])
    assert not isinstance(info.value, (RateLimited, AuthError))
    assert "groq:abcd" in str(info.value)


def test_http_timeout_and_network_errors():
    def timeout(request):
        raise httpx.ReadTimeout("slow", request=request)

    def refused(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(TranslationError, match="timeout"):
        _translator(timeout).translate("x", [])
    with pytest.raises(TranslationError, match="ConnectError"):
        _translator(refused).translate("x", [])


def test_error_messages_never_contain_the_key():
    t = _translator(lambda r: httpx.Response(401))
    with pytest.raises(AuthError) as info:
        t.translate("x", [])
    assert "secret-key" not in str(info.value)


# --- cache --------------------------------------------------------------------


def test_cache_roundtrip_uses_normalized_key(tmp_path: Path):
    path = tmp_path / "sub" / "cache.sqlite"
    cache = TranslationCache(path)
    assert cache.get("Stay close!") is None
    cache.put("Stay close!", "Yakın dur!", "groq")
    assert cache.get("stay close") == ("Yakın dur!", "groq")
    assert len(cache) == 1
    cache.close()
    reopened = TranslationCache(path)  # persisted on disk
    assert reopened.get("STAY CLOSE!") == ("Yakın dur!", "groq")
    reopened.close()


def test_cache_versions_are_separate(tmp_path: Path):
    path = tmp_path / "cache.sqlite"
    old = TranslationCache(path, version="v1")
    old.put("Son of a bitch!", "Seni pislik!", "groq")
    old.close()
    new = TranslationCache(path, version="v2")
    assert new.get("Son of a bitch!") is None
    new.put("Son of a bitch!", "Orospu çocuğu!", "groq")
    assert new.get("son of a bitch") == ("Orospu çocuğu!", "groq")
    new.close()
    again = TranslationCache(path, version="v1")
    assert again.get("Son of a bitch!") == ("Seni pislik!", "groq")
    again.close()


def test_prompt_asks_for_uncensored_profanity():
    assert "never soften, censor or skip" in SYSTEM_PROMPT
    assert "orospu çocuğu" in SYSTEM_PROMPT
    assert len(PROMPT_VERSION) == 8


def test_cache_ignores_empty_values():
    cache = TranslationCache()
    cache.put("", "boş", "x")
    cache.put("hello", "", "x")
    assert len(cache) == 0
    assert cache.get("!!!") is None


# --- chain --------------------------------------------------------------------


def test_chain_uses_first_working_translator(clock, broken_translator):
    good = FakeTranslator("good")
    chain = TranslatorChain([broken_translator, good], clock=clock)
    result = chain.translate("Hello there.", ["Before."])
    assert result.text == "TR: Hello there."
    assert result.provider == "good"
    assert result.cached is False
    assert good.calls == [("Hello there.", ["Before."])]
    assert chain.names == ["broken", "good"]
    assert chain.available() == ["good"]


def test_chain_cache_hit_skips_translators(clock):
    cache = TranslationCache()
    t = FakeTranslator("groq")
    chain = TranslatorChain([t], cache=cache, clock=clock)
    first = chain.translate("Hello there.")
    second = chain.translate("hello there")
    assert first.cached is False
    assert second.cached is True
    assert second.text == first.text
    assert second.provider == "groq"
    assert len(t.calls) == 1


def test_rate_limit_cooldown_uses_retry_after(clock):
    limited = FakeTranslator("limited", fail_with=RateLimited("429", retry_after=5))
    backup = FakeTranslator("backup")
    chain = TranslatorChain([limited, backup], clock=clock)
    assert chain.translate("a").provider == "backup"
    assert chain.available() == ["backup"]
    clock.advance(4.9)
    chain.translate("b")
    assert len(limited.calls) == 1  # still cooling down
    clock.advance(0.2)
    assert chain.available() == ["limited", "backup"]


def test_rate_limit_default_cooldown(clock):
    limited = FakeTranslator("limited", fail_with=RateLimited("429"))
    chain = TranslatorChain([limited, FakeTranslator("backup")], clock=clock)
    chain.translate("a")
    clock.advance(RATE_LIMIT_COOLDOWN_S - 1)
    assert "limited" not in chain.available()
    clock.advance(2)
    assert "limited" in chain.available()


def test_auth_error_disables_key_for_an_hour(clock):
    bad = FakeTranslator("bad", fail_with=AuthError("401"))
    chain = TranslatorChain([bad, FakeTranslator("ok")], clock=clock)
    chain.translate("a")
    clock.advance(AUTH_COOLDOWN_S - 1)
    assert chain.available() == ["ok"]
    clock.advance(2)
    assert chain.available() == ["bad", "ok"]


def test_error_cooldown_grows_with_failures_and_resets_on_success(clock):
    flaky = FakeTranslator("flaky", fail_with=TranslationError("500"))
    chain = TranslatorChain([flaky, FakeTranslator("ok")], clock=clock)

    chain.translate("a")  # 1st failure: 10 s
    clock.advance(ERROR_COOLDOWN_S + 0.1)
    chain.translate("b")  # 2nd failure: 20 s
    clock.advance(ERROR_COOLDOWN_S + 0.1)
    assert "flaky" not in chain.available()
    clock.advance(ERROR_COOLDOWN_S)
    assert "flaky" in chain.available()

    flaky.fail_with = None
    assert chain.translate("c").provider == "flaky"
    flaky.fail_with = TranslationError("500")
    chain.translate("d")  # counter was reset: back to 10 s
    clock.advance(ERROR_COOLDOWN_S + 0.1)
    assert "flaky" in chain.available()


def test_error_cooldown_is_capped(clock):
    flaky = FakeTranslator("flaky", fail_with=TranslationError("500"))
    chain = TranslatorChain([flaky, FakeTranslator("ok")], clock=clock)
    for i in range(10):
        chain.translate(f"line {i}")
        clock.advance(ERROR_COOLDOWN_S * 6 + 0.1)
    assert len(flaky.calls) == 10  # never cooled down longer than 60 s


def test_unexpected_exception_does_not_stop_chain(clock):
    crashing = FakeTranslator("crash", fail_with=ZeroDivisionError())
    chain = TranslatorChain([crashing, FakeTranslator("ok")], clock=clock)
    assert chain.translate("a").provider == "ok"
    assert chain.available() == ["ok"]


def test_all_failed_raises_with_details(clock, broken_translator):
    chain = TranslatorChain([broken_translator], clock=clock)
    with pytest.raises(AllProvidersFailed, match="boom"):
        chain.translate("a")
    with pytest.raises(AllProvidersFailed, match="no translator available"):
        chain.translate("b")  # broken one is cooling down


def test_failed_translation_is_not_cached(clock, broken_translator):
    cache = TranslationCache()
    chain = TranslatorChain([broken_translator], cache=cache, clock=clock)
    with pytest.raises(AllProvidersFailed):
        chain.translate("a")
    assert len(cache) == 0


# --- factory ------------------------------------------------------------------


def _settings(tmp_path: Path, providers=()) -> Settings:
    return Settings(
        providers=list(providers),
        offline_model_dir=str(tmp_path / "no-model"),
        cache_path=str(tmp_path / "cache.sqlite"),
    )


def test_factory_builds_one_translator_per_key(tmp_path: Path):
    providers = [
        ProviderConfig("groq", "https://g.test/v1", "m", "key-1111"),
        ProviderConfig(
            "gemini", "https://x.test/v1", "m", "key-2222", (("reasoning_effort", "low"),)
        ),
    ]
    chain = build_chain(_settings(tmp_path, providers), use_offline=False, cache=TranslationCache())
    assert chain.names == ["groq:1111", "gemini:2222"]


def test_factory_skips_missing_offline_model(tmp_path: Path, caplog):
    providers = [ProviderConfig("groq", "https://g.test/v1", "m", "key-1111")]
    chain = build_chain(_settings(tmp_path, providers), cache=TranslationCache())
    assert chain.names == ["groq:1111"]
    assert "Offline translation disabled" in caplog.text


def test_factory_without_any_translator_fails(tmp_path: Path):
    with pytest.raises(RuntimeError, match="No translator configured"):
        build_chain(_settings(tmp_path))
    with pytest.raises(RuntimeError, match="No translator configured"):
        build_chain(
            _settings(tmp_path, [ProviderConfig("groq", "https://g.test", "m", "k")]),
            use_online=False,
        )


def test_factory_creates_cache_file(tmp_path: Path):
    providers = [ProviderConfig("groq", "https://g.test/v1", "m", "key-1111")]
    build_chain(_settings(tmp_path, providers), use_offline=False)
    assert (tmp_path / "cache.sqlite").is_file()


def test_censored_prompt_and_glossary():
    from altyazi.translate.openai_compat import build_system_prompt, prompt_version

    clean = build_system_prompt(uncensored=False, glossary={"Pinkertons": "Pinkerton ajanları"})
    assert "family-friendly" in clean
    assert "orospu" not in clean
    assert '"Pinkertons" -> "Pinkerton ajanları"' in clean
    assert build_system_prompt(glossary={" ": "x", "a": ""}) == SYSTEM_PROMPT  # blanks ignored
    assert prompt_version(clean) != PROMPT_VERSION


def test_translator_uses_custom_system_prompt():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return _ok("Tamam")

    _translator(handler, system_prompt="CUSTOM").translate("ok", [])
    assert seen["body"]["messages"][0]["content"] == "CUSTOM"


def test_factory_cache_version_follows_settings(tmp_path: Path):
    providers = [ProviderConfig("groq", "https://g.test/v1", "m", "key-1111")]
    s1 = _settings(tmp_path, providers)
    chain = build_chain(s1, use_offline=False)
    chain._cache.put("Hello", "Merhaba", "groq")
    s2 = _settings(tmp_path, providers)
    s2.uncensored = False
    chain2 = build_chain(s2, use_offline=False)
    assert chain2._cache.get("Hello") is None  # different prompt, different cache space
    assert build_chain(s1, use_offline=False)._cache.get("Hello") == ("Merhaba", "groq")
