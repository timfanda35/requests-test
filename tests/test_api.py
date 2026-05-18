from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from debug_requests import api as api_mod
from debug_requests.prober import ProbeResult


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("TARGET_ENDPOINTS", "https://example.com,https://example.org")
    monkeypatch.setenv("TIMEOUT_SECONDS", "5")
    with TestClient(api_mod.app) as c:
        yield c


def test_healthz(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_debug_all_ok(client):
    def fake_probe(url, timeout, session=None):
        return ProbeResult(
            url=url,
            ok=True,
            classification="ok",
            diagnostic_hint="Reachable; HTTP 200.",
            status_code=200,
            elapsed_ms=12.3,
        )

    with patch.object(api_mod, "probe", side_effect=fake_probe):
        resp = client.post("/debug")

    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["count"] == 2
    assert body["passed"] == 2
    assert body["failed"] == 0
    assert len(body["results"]) == 2
    assert all(r["classification"] == "ok" for r in body["results"])


def test_debug_mixed_results(client):
    def fake_probe(url, timeout, session=None):
        if "example.org" in url:
            return ProbeResult(
                url=url,
                ok=False,
                classification="firewall_suspected",
                diagnostic_hint="Connect timed out.",
                error_type="ConnectTimeout",
                error_message="connect timeout",
                elapsed_ms=1000.0,
            )
        return ProbeResult(url=url, ok=True, classification="ok", diagnostic_hint="ok", status_code=200, elapsed_ms=5.0)

    with patch.object(api_mod, "probe", side_effect=fake_probe):
        resp = client.post("/debug")

    body = resp.json()
    assert resp.status_code == 200
    assert body["ok"] is False
    assert body["failed"] == 1
    fw = next(r for r in body["results"] if r["url"].endswith("example.org"))
    assert fw["classification"] == "firewall_suspected"
    assert fw["error_type"] == "ConnectTimeout"


def test_debug_returns_500_when_no_targets(monkeypatch):
    monkeypatch.delenv("TARGET_ENDPOINTS", raising=False)
    with TestClient(api_mod.app) as c:
        resp = c.post("/debug")
    assert resp.status_code == 500
    assert "TARGET_ENDPOINTS" in resp.json()["detail"]
