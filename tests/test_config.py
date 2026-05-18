from __future__ import annotations

import pytest

from debug_requests.config import ConfigError, load_config


def test_load_config_happy_path(monkeypatch):
    monkeypatch.setenv("TARGET_ENDPOINTS", "https://a.example, https://b.example")
    monkeypatch.setenv("TIMEOUT_SECONDS", "7")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("PORT", "9000")
    cfg = load_config()
    assert cfg.targets == ["https://a.example", "https://b.example"]
    assert cfg.timeout == 7.0
    assert cfg.log_level == "DEBUG"
    assert cfg.port == 9000


def test_load_config_missing_targets(monkeypatch):
    monkeypatch.delenv("TARGET_ENDPOINTS", raising=False)
    with pytest.raises(ConfigError, match="TARGET_ENDPOINTS"):
        load_config()


def test_load_config_blank_targets(monkeypatch):
    monkeypatch.setenv("TARGET_ENDPOINTS", " , , ")
    with pytest.raises(ConfigError, match="TARGET_ENDPOINTS"):
        load_config()


def test_load_config_bad_timeout(monkeypatch):
    monkeypatch.setenv("TARGET_ENDPOINTS", "https://a.example")
    monkeypatch.setenv("TIMEOUT_SECONDS", "not-a-number")
    with pytest.raises(ConfigError, match="TIMEOUT_SECONDS"):
        load_config()


def test_load_config_negative_timeout(monkeypatch):
    monkeypatch.setenv("TARGET_ENDPOINTS", "https://a.example")
    monkeypatch.setenv("TIMEOUT_SECONDS", "-3")
    with pytest.raises(ConfigError, match="TIMEOUT_SECONDS"):
        load_config()


def test_load_config_bad_port(monkeypatch):
    monkeypatch.setenv("TARGET_ENDPOINTS", "https://a.example")
    monkeypatch.setenv("PORT", "abc")
    with pytest.raises(ConfigError, match="PORT"):
        load_config()
