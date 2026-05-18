from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from .config import ConfigError, load_config
from .logging_setup import configure as configure_logging
from .prober import probe

log = logging.getLogger("debug_requests.api")


@asynccontextmanager
async def _lifespan(app: FastAPI):
    try:
        cfg = load_config()
        configure_logging(cfg.log_level)
        log.info(
            "debug-requests API ready; targets=%d timeout=%.1fs",
            len(cfg.targets),
            cfg.timeout,
        )
    except ConfigError as exc:
        configure_logging("INFO")
        log.warning("startup with bad config (%s) — /debug will return 500 until fixed", exc)
    yield


app = FastAPI(title="debug-requests", version="0.1.0", lifespan=_lifespan)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/debug")
def debug() -> dict:
    try:
        cfg = load_config()
    except ConfigError as exc:
        log.error("debug request failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    log.info("trigger /debug; probing %d target(s)", len(cfg.targets))
    results = [probe(url, cfg.timeout) for url in cfg.targets]
    payload = {
        "ok": all(r.ok for r in results),
        "count": len(results),
        "passed": sum(1 for r in results if r.ok),
        "failed": sum(1 for r in results if not r.ok),
        "results": [r.to_dict() for r in results],
    }
    log.info(
        "trigger /debug complete: %d/%d ok",
        payload["passed"],
        payload["count"],
    )
    return payload
