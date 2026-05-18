from __future__ import annotations

import os
import sys


USAGE = """\
Usage: python -m debug_requests <mode>

Modes:
  cmd    Probe all TARGET_ENDPOINTS once and exit (non-zero if any failed).
  api    Start the FastAPI server on $PORT (default 8000).

Environment:
  TARGET_ENDPOINTS  (required) comma-separated list of URLs to probe.
  TIMEOUT_SECONDS   (default 10) per-request timeout in seconds.
  LOG_LEVEL         (default INFO)
  PORT              (default 8000) — API mode only.
  HTTP_PROXY / HTTPS_PROXY / NO_PROXY — honored automatically.
"""


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if len(argv) < 2:
        print(USAGE, file=sys.stderr)
        return 2
    mode = argv[1].lower()

    if mode == "cmd":
        from .cli import main as cli_main
        return cli_main(argv[2:])

    if mode == "api":
        import uvicorn
        from .config import ConfigError, load_config
        from .logging_setup import configure as configure_logging

        # Pull port/log_level early; fall back to defaults if config invalid
        # so the server can still serve /healthz and report errors on /debug.
        try:
            cfg = load_config()
            port = cfg.port
            log_level = cfg.log_level
        except ConfigError as exc:
            configure_logging("INFO")
            import logging
            logging.getLogger("debug_requests.api").warning(
                "starting API with invalid config: %s", exc
            )
            port = int(os.environ.get("PORT", "8000"))
            log_level = os.environ.get("LOG_LEVEL", "INFO").upper()

        uvicorn.run(
            "debug_requests.api:app",
            host="0.0.0.0",
            port=port,
            log_level=log_level.lower(),
        )
        return 0

    print(f"unknown mode: {mode!r}\n\n{USAGE}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
