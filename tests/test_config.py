import os

import pytest

from arkivism_mcp.config import Settings, config_dir, default_session_file, load_or_create_session


def test_defaults(monkeypatch):
    for name in ("ARKIVISM_BASE_URL", "ARKIVISM_SESSION", "ARKIVISM_TIMEOUT", "ARKIVISM_MAX_IMAGE_BYTES"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings.from_env()
    assert settings.base_url == "https://arkivism.com"
    assert settings.session  # a session id always resolves
    assert settings.timeout == 30


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("ARKIVISM_BASE_URL", "http://127.0.0.1:9000/")
    monkeypatch.setenv("ARKIVISM_SESSION", "fixed-session")
    monkeypatch.setenv("ARKIVISM_TIMEOUT", "3")
    settings = Settings.from_env()
    assert settings.base_url == "http://127.0.0.1:9000"
    assert settings.session == "fixed-session"
    assert settings.timeout == 3


def test_trailing_slash_base_url(monkeypatch):
    monkeypatch.setenv("ARKIVISM_BASE_URL", "https://example.com///")
    assert Settings.from_env().base_url == "https://example.com"


def test_bad_timeout_is_a_config_error(monkeypatch):
    monkeypatch.setenv("ARKIVISM_TIMEOUT", "soon")
    with pytest.raises(Exception):
        Settings.from_env()


def test_session_env_wins_over_file(monkeypatch, tmp_path):
    monkeypatch.setenv("ARKIVISM_SESSION", "from-env")
    assert load_or_create_session() == "from-env"


def test_session_file_round_trip(monkeypatch, tmp_path):
    monkeypatch.delenv("ARKIVISM_SESSION", raising=False)
    monkeypatch.setattr("arkivism_mcp.config.default_session_file", lambda: tmp_path / "session")
    first = load_or_create_session()
    assert first
    assert (tmp_path / "session").read_text().strip() == first
    assert load_or_create_session() == first  # stable across runs
    import os as _os
    assert (oct(_os.stat(tmp_path / "session").st_mode)[-3:]) == "600"


def test_config_dir_respects_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert config_dir() == tmp_path / "arkivism-mcp"
    assert default_session_file() == tmp_path / "arkivism-mcp" / "session"
