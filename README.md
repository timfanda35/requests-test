# debug-requests

A small Python application for **debugging outbound HTTP connectivity**. It probes
a configured list of endpoints with `GET` requests and classifies failures into
actionable buckets — most importantly distinguishing **firewall drops** (connect
timeouts) from **proxy denials** (HTTP `CONNECT` tunnel `403`).

Two trigger modes:

- **CMD** — one-shot CLI; probes all targets once and exits non-zero on failure.
- **API** — long-running FastAPI service; `POST /debug` runs a probe synchronously.

## Configuration

All configuration is via environment variables:

| Var | Required | Default | Description |
|---|---|---|---|
| `TARGET_ENDPOINTS` | yes | — | Comma-separated list of URLs to probe. |
| `TIMEOUT_SECONDS` | no | `10` | Per-request timeout in seconds. |
| `LOG_LEVEL` | no | `INFO` | Standard Python logging level. |
| `PORT` | no | `8000` | API-mode bind port. |
| `HTTP_PROXY` / `HTTPS_PROXY` / `NO_PROXY` | no | — | Standard proxy env, honored transparently. |

## Run locally

```bash
pip install -e '.[dev]'

# CMD mode
TARGET_ENDPOINTS="https://example.com,https://httpbin.org/get" \
  python -m debug_requests cmd

# API mode
TARGET_ENDPOINTS="https://example.com" python -m debug_requests api
# in another terminal:
curl -sS -X POST http://localhost:8000/debug | jq
```

## Container

```bash
docker build -t debug-requests .

# API mode (default)
docker run --rm -p 8000:8000 \
  -e TARGET_ENDPOINTS="https://example.com" \
  debug-requests
curl -sS -X POST http://localhost:8000/debug | jq

# CMD mode
docker run --rm \
  -e TARGET_ENDPOINTS="https://example.com,https://httpbin.org/get" \
  debug-requests cmd

# Behind a proxy
docker run --rm \
  -e TARGET_ENDPOINTS="https://example.com" \
  -e HTTPS_PROXY="http://proxy.example.com:8080" \
  debug-requests cmd
```

## Error classifications

| `classification` | Trigger | Hint |
|---|---|---|
| `ok` | 2xx response | "Reachable; HTTP {status}." |
| `http_error` | 4xx/5xx response | Network is fine; target rejected the request. |
| `firewall_suspected` | `ConnectTimeout` / `ReadTimeout` | Likely firewall dropping packets. |
| `proxy_denied` | `ProxyError` whose chain contains `Tunnel connection failed: 403` | Proxy ACL denies this host. |
| `proxy_error` | other `ProxyError` | Proxy unreachable or misconfigured. |
| `dns_error` | `ConnectionError` caused by `gaierror`/`NameResolutionError` | DNS resolution failed. |
| `connection_error` | `ConnectionError` (refused / reset / other) | Low-level transport failure. |
| `ssl_error` | `SSLError` | TLS handshake / cert problem. |
| `unknown_error` | everything else | Inspect logs at `DEBUG` for the full exception chain. |

## API reference

- `GET /healthz` — liveness; returns `{"status":"ok"}`.
- `POST /debug` — probes all configured targets and returns:
  ```json
  {
    "ok": true,
    "count": 2,
    "passed": 2,
    "failed": 0,
    "results": [
      {
        "url": "https://example.com",
        "ok": true,
        "classification": "ok",
        "diagnostic_hint": "Reachable; HTTP 200.",
        "status_code": 200,
        "elapsed_ms": 142.3,
        "proxies_used": null,
        "response_headers": {"...": "..."},
        "final_url": "https://example.com/",
        "redirect_chain": []
      }
    ]
  }
  ```

## Tests

```bash
pip install -e '.[dev]'
pytest
```
