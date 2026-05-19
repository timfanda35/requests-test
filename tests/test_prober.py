from __future__ import annotations

import socket
from unittest.mock import patch

import pytest
import requests
from requests.exceptions import (
    ConnectTimeout,
    ConnectionError as RequestsConnectionError,
    ProxyError,
    ReadTimeout,
    SSLError,
)

from debug_requests.prober import probe


class _FakeResponse:
    def __init__(self, status_code: int, url: str = "https://example.com/", headers: dict | None = None, history: list | None = None):
        self.status_code = status_code
        self.url = url
        self.headers = headers or {"Content-Type": "text/plain"}
        self.history = history or []

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 400


@pytest.fixture
def session():
    s = requests.Session()
    yield s
    s.close()


def _patch_get(session, side_effect=None, return_value=None):
    if side_effect is not None:
        return patch.object(session, "get", side_effect=side_effect)
    return patch.object(session, "get", return_value=return_value)


def test_probe_ok_2xx(session):
    with _patch_get(session, return_value=_FakeResponse(200)):
        r = probe("https://example.com", timeout=5, session=session)
    assert r.ok is True
    assert r.classification == "ok"
    assert r.status_code == 200
    assert "Reachable" in r.diagnostic_hint


def test_probe_http_error_4xx(session):
    with _patch_get(session, return_value=_FakeResponse(404)):
        r = probe("https://example.com/missing", timeout=5, session=session)
    assert r.ok is False
    assert r.classification == "http_error"
    assert r.status_code == 404


def test_probe_connect_timeout_is_firewall(session):
    with _patch_get(session, side_effect=ConnectTimeout("connect timeout")):
        r = probe("https://10.255.255.1", timeout=1, session=session)
    assert r.ok is False
    assert r.classification == "firewall_suspected"
    assert "firewall" in r.diagnostic_hint.lower()
    assert r.error_type == "ConnectTimeout"


def test_probe_read_timeout_is_firewall(session):
    with _patch_get(session, side_effect=ReadTimeout("read timeout")):
        r = probe("https://slow.example.com", timeout=1, session=session)
    assert r.classification == "firewall_suspected"


def test_probe_proxy_403_is_proxy_denied(session):
    # The exact message urllib3 surfaces when a CONNECT tunnel is refused.
    exc = ProxyError("Cannot connect to proxy.", OSError("Tunnel connection failed: 403 Forbidden"))
    with _patch_get(session, side_effect=exc):
        r = probe("https://blocked.example.com", timeout=5, session=session)
    assert r.classification == "proxy_denied"
    assert "proxy" in r.diagnostic_hint.lower()
    assert "403" in r.diagnostic_hint or "ACL" in r.diagnostic_hint


def test_probe_proxy_403_in_message_alone(session):
    # Some versions surface the message at the top level
    exc = ProxyError("HTTPSConnectionPool: Tunnel connection failed: 403 Forbidden")
    with _patch_get(session, side_effect=exc):
        r = probe("https://blocked.example.com", timeout=5, session=session)
    assert r.classification == "proxy_denied"


def test_probe_other_proxy_error(session):
    exc = ProxyError("Cannot connect to proxy")
    with _patch_get(session, side_effect=exc):
        r = probe("https://example.com", timeout=5, session=session)
    assert r.classification == "proxy_error"


def test_probe_dns_error(session):
    inner = socket.gaierror("Name or service not known")
    exc = RequestsConnectionError(inner)
    with _patch_get(session, side_effect=exc):
        r = probe("https://does-not-exist.invalid", timeout=5, session=session)
    assert r.classification == "dns_error"
    assert "dns" in r.diagnostic_hint.lower()


def test_probe_connection_refused(session):
    exc = RequestsConnectionError("HTTPConnectionPool: Connection refused")
    with _patch_get(session, side_effect=exc):
        r = probe("http://localhost:1", timeout=5, session=session)
    assert r.classification == "connection_error"
    assert "refused" in r.diagnostic_hint.lower()


def test_probe_ssl_error(session):
    exc = SSLError("certificate verify failed")
    with _patch_get(session, side_effect=exc):
        r = probe("https://expired.example.com", timeout=5, session=session)
    assert r.classification == "ssl_error"
    assert "TLS" in r.diagnostic_hint or "tls" in r.diagnostic_hint.lower()


def test_probe_records_proxies_from_env(monkeypatch, session):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.com:8080")
    monkeypatch.delenv("NO_PROXY", raising=False)
    with _patch_get(session, return_value=_FakeResponse(200)):
        r = probe("https://example.com", timeout=5, session=session)
    assert r.proxies_used is not None
    assert any("proxy.example.com:8080" in v for v in r.proxies_used.values())


def test_probe_redirect_not_followed(session):
    with _patch_get(session, return_value=_FakeResponse(301, headers={"Location": "https://example.com/new", "Content-Type": "text/plain"})):
        r = probe("https://example.com/old", timeout=5, session=session)
    assert r.ok is True
    assert r.classification == "redirect"
    assert r.status_code == 301
    assert "https://example.com/new" in r.diagnostic_hint


def test_probe_to_dict_is_serializable(session):
    with _patch_get(session, return_value=_FakeResponse(200)):
        r = probe("https://example.com", timeout=5, session=session)
    d = r.to_dict()
    assert d["url"] == "https://example.com"
    assert d["classification"] == "ok"
    assert d["status_code"] == 200
