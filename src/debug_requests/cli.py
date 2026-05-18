from __future__ import annotations

import logging

from .config import ConfigError, load_config
from .logging_setup import configure as configure_logging
from .prober import ProbeResult, probe

log = logging.getLogger("debug_requests.cli")


def _summarize(results: list[ProbeResult]) -> None:
    total = len(results)
    passed = sum(1 for r in results if r.ok)
    failed = total - passed
    log.info("=" * 72)
    log.info("Probe summary: %d/%d ok, %d failed", passed, total, failed)
    for r in results:
        status_str = f"HTTP {r.status_code}" if r.status_code is not None else "no response"
        log.info(
            "  - %s [%s] %s (%.1fms) :: %s",
            r.url,
            r.classification,
            status_str,
            r.elapsed_ms,
            r.diagnostic_hint,
        )
    log.info("=" * 72)


def main(argv: list[str] | None = None) -> int:
    try:
        cfg = load_config()
    except ConfigError as exc:
        configure_logging("INFO")
        log.error("configuration error: %s", exc)
        return 2

    configure_logging(cfg.log_level)
    log.info("debug-requests CMD mode starting; targets=%d timeout=%.1fs", len(cfg.targets), cfg.timeout)

    results: list[ProbeResult] = []
    for url in cfg.targets:
        results.append(probe(url, cfg.timeout))

    _summarize(results)

    return 0 if all(r.ok for r in results) else 1
