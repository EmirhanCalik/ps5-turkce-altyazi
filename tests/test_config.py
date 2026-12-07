from pathlib import Path

import pytest

from altyazi.config import Settings, build_providers, load_settings, parse_env_file


def test_parse_env_file(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text(
        "# comment\n"
        "GROQ_API_KEYS=k1, k2\n"
        'GEMINI_API_KEY="g1"\n'
        "export NVIDIA_API_KEYS='n1'\n"
        "OPENROUTER_API_KEY=o1 # trailing comment\n"
        "broken line\n",
        encoding="utf-8",
    )
    values = parse_env_file(env)
    assert values == {
        "GROQ_API_KEYS": "k1, k2",
        "GEMINI_API_KEY": "g1",
        "NVIDIA_API_KEYS": "n1",
        "OPENROUTER_API_KEY": "o1",
    }


def test_parse_env_missing_file(tmp_path: Path):
    assert parse_env_file(tmp_path / "nope.env") == {}


def test_build_providers_one_per_key_in_default_order():
    providers = build_providers(
        {
            "GEMINI_API_KEYS": "g1,g2,g3",
            "GROQ_API_KEY": "q1",
            "NVIDIA_API_KEYS": "n1;n2",
        }
    )
    assert [p.name for p in providers] == ["groq", "gemini", "gemini", "gemini", "nvidia", "nvidia"]
    assert [p.api_key for p in providers][:4] == ["q1", "g1", "g2", "g3"]
    assert providers[0].base_url.startswith("https://api.groq.com")
    gemini = providers[1]
    assert dict(gemini.extra) == {"reasoning_effort": "low"}
    assert gemini.label == "gemini:g1"
    assert dict(providers[0].extra) == {"reasoning_effort": "none"}


def test_build_providers_custom_order_model_and_extra():
    providers = build_providers(
        {
            "PROVIDER_ORDER": "openrouter, groq",
            "OPENROUTER_API_KEY": "o1",
            "GROQ_API_KEY": "q1",
            "GEMINI_API_KEY": "ignored-not-in-order",
            "GROQ_MODEL": "my-model",
            "GROQ_EXTRA_JSON": '{"top_p": 0.9}',
            "OPENROUTER_BASE_URL": "https://example.test/v1/",
        }
    )
    assert [p.name for p in providers] == ["openrouter", "groq"]
    assert providers[0].base_url == "https://example.test/v1"
    assert providers[1].model == "my-model"
    assert dict(providers[1].extra) == {"top_p": 0.9}


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"PROVIDER_ORDER": "deepl"}, "Unknown provider"),
        ({"GROQ_API_KEY": "x", "GROQ_EXTRA_JSON": "{bad"}, "not valid JSON"),
        ({"GROQ_API_KEY": "x", "GROQ_EXTRA_JSON": "[1]"}, "JSON object"),
    ],
)
def test_build_providers_errors(env, message):
    with pytest.raises(ValueError, match=message):
        build_providers(env)


def test_no_keys_means_no_providers():
    assert build_providers({}) == []


def test_load_settings_defaults(tmp_path: Path):
    s = load_settings(tmp_path / "none.toml", tmp_path / "none.env", environ={})
    assert s == Settings()


def test_load_settings_toml_and_env(tmp_path: Path):
    cfg = tmp_path / "config.toml"
    cfg.write_text(
        "camera_index = 2\nregion = [0.1, 0.6, 0.9, 0.95]\nfullscreen = false\n"
        'pixel_format = "MJPG"\nmin_ocr_score = 0.7\n',
        encoding="utf-8",
    )
    env = tmp_path / ".env"
    env.write_text("GROQ_API_KEY=fromfile\n", encoding="utf-8")
    s = load_settings(cfg, env, environ={"GEMINI_API_KEY": "fromenv"})
    assert s.camera_index == 2
    assert s.region == (0.1, 0.6, 0.9, 0.95)
    assert s.fullscreen is False
    assert s.pixel_format == "MJPG"
    assert s.min_ocr_score == 0.7
    assert [p.api_key for p in s.providers] == ["fromfile", "fromenv"]  # groq before gemini


def test_environment_overrides_env_file(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text("GROQ_API_KEY=file\n", encoding="utf-8")
    s = load_settings(tmp_path / "none.toml", env, environ={"GROQ_API_KEY": "real"})
    assert [p.api_key for p in s.providers] == ["real"]


@pytest.mark.parametrize(
    ("toml", "message"),
    [
        ("unknown_key = 1\n", "Unknown setting"),
        ("region = [0.5, 0.5]\n", "4 numbers"),
        ("region = [0.9, 0.5, 0.1, 0.6]\n", "x0 < x1"),
        ('fullscreen = "yes"\n', "true or false"),
        ('ocr_model = "huge"\n', "ocr_model"),
    ],
)
def test_load_settings_rejects_bad_toml(tmp_path: Path, toml, message):
    cfg = tmp_path / "config.toml"
    cfg.write_text(toml, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_settings(cfg, tmp_path / "none.env", environ={})


def test_ocr_model_defaults_to_tiny(tmp_path: Path):
    assert Settings().ocr_model == "tiny"
    cfg = tmp_path / "config.toml"
    cfg.write_text('ocr_model = "small"\n', encoding="utf-8")
    assert load_settings(cfg, tmp_path / "none.env", environ={}).ocr_model == "small"


ROOT = Path(__file__).resolve().parent.parent


def test_example_config_matches_defaults(tmp_path: Path):
    s = load_settings(ROOT / "config.example.toml", tmp_path / "none.env", environ={})
    assert s == Settings()


def test_example_env_has_no_keys_but_parses():
    env = parse_env_file(ROOT / ".env.example")
    assert build_providers(env) == []
    assert set(env) >= {"GROQ_API_KEYS", "GEMINI_API_KEYS", "NVIDIA_API_KEYS"}


def test_toml_style_and_glossary(tmp_path: Path):
    cfg = tmp_path / "config.toml"
    cfg.write_text(
        'text_color = "#FFFF00"\nband_opacity = 0.6\nuncensored = false\n'
        '[glossary]\n"Dutch" = "Dutch"\n"Pinkertons" = "Pinkerton ajanları"\n',
        encoding="utf-8",
    )
    s = load_settings(cfg, tmp_path / "none.env", environ={})
    assert s.text_color == "#FFFF00" and s.band_opacity == 0.6 and s.uncensored is False
    assert s.glossary == {"Dutch": "Dutch", "Pinkertons": "Pinkerton ajanları"}


@pytest.mark.parametrize(
    ("toml", "message"),
    [
        ('text_color = "red"\n', "#RRGGBB"),
        ('band_color = "#12345G"\n', "#RRGGBB"),
        ("band_opacity = 0.1\n", "between 0.3 and 1.0"),
        ("glossary = 5\n", "glossary must be"),
    ],
)
def test_bad_style_values(tmp_path: Path, toml, message):
    cfg = tmp_path / "config.toml"
    cfg.write_text(toml, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_settings(cfg, tmp_path / "none.env", environ={})
