from __future__ import annotations

import logging
import time
import traceback
from dataclasses import asdict, dataclass, field
from typing import Optional

import requests
from requests.exceptions import (
    ConnectTimeout,
    ConnectionError as RequestsConnectionError,
    ProxyError,
    ReadTimeout,
    RequestException,
    SSLError,
    Timeout,
)

log = logging.getLogger("debug_requests.prober")

PROXY_TUNNEL_403_MARKER = "tunnel connection failed: 403"


@dataclass
class ProbeResult:
    url: str
    ok: bool
    classification: str
    diagnostic_hint: str
    method: str = "GET"
    status_code: Optional[int] = None
    elapsed_ms: float = 0.0
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    proxies_used: Optional[dict] = None
    response_headers: Optional[dict] = None
    final_url: Optional[str] = None
    redirect_chain: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _resolved_proxies(session: requests.Session, url: str) -> dict:
    try:
        settings = session.merge_environment_settings(url, {}, None, None, None)
        return dict(settings.get("proxies") or {})
    except Exception:
        return {}


def _exception_chain_text(exc: BaseException) -> str:
    """Walk the __cause__/__context__ chain and concatenate string forms."""
    parts: list[str] = []
    seen: set[int] = set()
    cur: Optional[BaseException] = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        parts.append(f"{type(cur).__name__}: {cur}")
        cur = cur.__cause__ or cur.__context__
    return " || ".join(parts)


def _classify_exception(exc: BaseException) -> tuple[str, str]:
    """Return (classification, diagnostic_hint)."""
    exc_text = _exception_chain_text(exc).lower()

    # Proxy denied — check before generic ProxyError / ConnectionError.
    if PROXY_TUNNEL_403_MARKER in exc_text:
        return (
            "proxy_denied",
            "HTTP proxy returned 403 on CONNECT — proxy ACL denies this host. "
            "Check the proxy allowlist / HTTPS_PROXY destination policy.",
        )

    if isinstance(exc, ProxyError):
        return (
            "proxy_error",
            "Could not use HTTP proxy. Verify HTTP_PROXY/HTTPS_PROXY values, "
            "that the proxy is reachable, and that credentials (if any) are correct.",
        )

    if isinstance(exc, ConnectTimeout):
        return (
            "firewall_suspected",
            "Connect timed out — TCP SYN had no reply. Likely a firewall is dropping "
            "packets to host:port. Verify egress rules / security groups.",
        )

    if isinstance(exc, ReadTimeout):
        return (
            "firewall_suspected",
            "Read timed out after TCP handshake — a middlebox/firewall may be "
            "stalling the connection, or the target is too slow.",
        )

    if isinstance(exc, Timeout):
        return (
            "firewall_suspected",
            "Request timed out. Likely network filtering between client and target.",
        )

    if isinstance(exc, SSLError):
        return (
            "ssl_error",
            "TLS handshake failed — possible cert chain, SNI, hostname or TLS "
            "version mismatch. Try `openssl s_client -connect host:443 -servername host`.",
        )

    if isinstance(exc, RequestsConnectionError):
        if any(token in exc_text for token in ("nameresolutionerror", "gaierror", "name or service not known", "temporary failure in name resolution")):
            return (
                "dns_error",
                "DNS resolution failed for the target hostname. Check resolver, "
                "/etc/resolv.conf, NO_PROXY, and the hostname spelling.",
            )
        if "connection refused" in exc_text:
            return (
                "connection_error",
                "TCP connection refused — service is reachable but not listening on that port.",
            )
        if "connection reset" in exc_text:
            return (
                "connection_error",
                "TCP connection reset by peer — possible IDS/IPS or service rejecting the client.",
            )
        return (
            "connection_error",
            "Low-level connection error. See full exception chain in DEBUG logs.",
        )

    if isinstance(exc, RequestException):
        return ("unknown_error", f"Unhandled requests exception: {type(exc).__name__}: {exc}")

    return ("unknown_error", f"Non-requests exception: {type(exc).__name__}: {exc}")


def probe(
    url: str,
    timeout: float,
    session: Optional[requests.Session] = None,
) -> ProbeResult:
    """Send GET to `url` and classify the outcome.

    Honors HTTP_PROXY/HTTPS_PROXY/NO_PROXY env vars via `requests`' default
    `trust_env=True` behavior.
    """
    owns_session = session is None
    if session is None:
        session = requests.Session()  # trust_env=True by default

    proxies_used = _resolved_proxies(session, url)
    log.info(
        "probe start url=%s timeout=%.2fs proxies=%s",
        url,
        timeout,
        proxies_used or "<none>",
    )

    start = time.perf_counter()
    try:
        response = session.get(url, timeout=timeout, allow_redirects=False)
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        classification, hint = _classify_exception(exc)
        result = ProbeResult(
            url=url,
            ok=False,
            classification=classification,
            diagnostic_hint=hint,
            elapsed_ms=elapsed_ms,
            error_type=type(exc).__name__,
            error_message=str(exc),
            proxies_used=proxies_used or None,
        )
        log.error(
            "probe FAIL url=%s classification=%s elapsed=%.1fms error=%s :: %s",
            url,
            classification,
            elapsed_ms,
            type(exc).__name__,
            str(exc),
        )
        log.error("hint: %s", hint)
        log.debug("full exception chain: %s", _exception_chain_text(exc))
        log.debug("traceback:\n%s", "".join(traceback.format_exception(exc)))
        if owns_session:
            session.close()
        return result

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    status = response.status_code
    if 300 <= status < 400:
        ok = True
        classification = "redirect"
        location = response.headers.get("Location", "")
        hint = f"HTTP {status} redirect to {location}." if location else f"HTTP {status} redirect (no Location header)."
    elif response.ok:
        ok = True
        classification = "ok"
        hint = f"Reachable; HTTP {status}."
    else:
        ok = False
        classification = "http_error"
        hint = (
            f"Reachable but HTTP {status}. The network path is fine; the target "
            "rejected the request."
        )

    result = ProbeResult(
        url=url,
        ok=ok,
        classification=classification,
        diagnostic_hint=hint,
        status_code=status,
        elapsed_ms=elapsed_ms,
        proxies_used=proxies_used or None,
        response_headers=dict(response.headers),
        final_url=response.url,
        redirect_chain=[r.url for r in response.history],
    )

    log.info(
        "probe end url=%s status=%s ok=%s elapsed=%.1fms final_url=%s redirects=%d",
        url,
        status,
        ok,
        elapsed_ms,
        response.url,
        len(response.history),
    )
    if not ok:
        log.warning("hint: %s", hint)

    if owns_session:
        session.close()
    return result
