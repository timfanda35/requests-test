from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    targets: list[str]
    timeout: float
    log_level: str
    port: int


def _parse_targets(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [t.strip() for t in raw.split(",") if t.strip()]


def load_config() -> Config:
    targets = _parse_targets(os.environ.get("TARGET_ENDPOINTS"))
    if not targets:
        raise ConfigError(
            "TARGET_ENDPOINTS is empty. Set it to a comma-separated list of URLs, "
            "e.g. TARGET_ENDPOINTS='https://example.com,https://httpbin.org/get'."
        )

    timeout_raw = os.environ.get("TIMEOUT_SECONDS", "10")
    try:
        timeout = float(timeout_raw)
    except ValueError as exc:
        raise ConfigError(f"TIMEOUT_SECONDS must be a number, got {timeout_raw!r}") from exc
    if timeout <= 0:
        raise ConfigError(f"TIMEOUT_SECONDS must be > 0, got {timeout}")

    log_level = os.environ.get("LOG_LEVEL", "INFO").upper()

    port_raw = os.environ.get("PORT", "8000")
    try:
        port = int(port_raw)
    except ValueError as exc:
        raise ConfigError(f"PORT must be an integer, got {port_raw!r}") from exc

    return Config(targets=targets, timeout=timeout, log_level=log_level, port=port)
