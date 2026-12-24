#!/usr/bin/env python3
"""
Proof Cloud — Zero-Setup Cloud Proof Sandbox & Content-Addressed Cache Server.

Product 5 of the Rattle + AnTT Formal Verification Suite.

Endpoints:
  GET  /                    -> Archival cloud sandbox UI (index.html)
  GET  /api/v1/health       -> Service health, uptime, supported engines, rate-limit config
  GET  /api/v1/cache/stats  -> SHA-256 content-addressed cache telemetry (hits, misses, time saved)
  POST /api/v1/prove        -> Multi-engine proof execution with SHA-256 content-addressed caching
                               Engines: vcgen | x86 | opt-elf | cegis
"""

import argparse
import hashlib
import http.server
import json
import os
import socketserver
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, Optional, Tuple

HERE = Path(__file__).resolve().parent
LAB_ROOT = HERE.parent.parent
TOOLS_DIR = LAB_ROOT / "tools"

if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

SUPPORTED_ENGINES = ("vcgen", "x86", "opt-elf", "cegis")


class ProofCache:
    """Thread-safe SHA-256 content-addressed proof result cache."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._store: Dict[str, Dict[str, Any]] = {}
        self._hits: int = 0
        self._misses: int = 0
        self._time_saved_ms: float = 0.0
        self._total_compute_ms: float = 0.0
        self._per_engine: Dict[str, Dict[str, int]] = {
            eng: {"hits": 0, "misses": 0} for eng in SUPPORTED_ENGINES
        }
        self._recent_keys: Deque[str] = deque(maxlen=25)

    @staticmethod
    def compute_key(engine: str, code: str, options: Optional[Dict[str, Any]] = None) -> str:
        opts_json = json.dumps(options or {}, sort_keys=True, separators=(",", ":"))
        payload = f"{engine}\0{opts_json}\0{code}".encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def get(self, key: str, engine: str) -> Optional[Tuple[Dict[str, Any], float]]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            self._hits += 1
            entry["hit_count"] += 1
            saved = float(entry["original_ms"])
            self._time_saved_ms += saved
            self._per_engine.setdefault(engine, {"hits": 0, "misses": 0})["hits"] += 1
            return entry["result"], saved

    def put(self, key: str, engine: str, result: Dict[str, Any], compute_ms: float) -> None:
        with self._lock:
            self._misses += 1
            self._total_compute_ms += compute_ms
            self._per_engine.setdefault(engine, {"hits": 0, "misses": 0})["misses"] += 1
            self._store[key] = {
                "engine": engine,
                "result": result,
                "original_ms": round(compute_ms, 3),
                "cached_at": time.time(),
                "hit_count": 0,
            }
            self._recent_keys.appendleft(key)

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            hit_rate = round((self._hits / total) * 100.0, 2) if total > 0 else 0.0
            return {
                "entries": len(self._store),
                "hits": self._hits,
                "misses": self._misses,
                "total_requests": total,
                "hit_rate_pct": hit_rate,
                "time_saved_ms": round(self._time_saved_ms, 3),
                "total_compute_ms": round(self._total_compute_ms, 3),
                "per_engine": {k: dict(v) for k, v in self._per_engine.items()},
                "recent_keys": list(self._recent_keys),
            }


class RateLimiter:
    """Thread-safe per-API-key sliding-window rate limiter."""

    def __init__(self, max_requests: int = 60, window_s: float = 60.0) -> None:
        self.max_requests = max(1, int(max_requests))
        self.window_s = max(1.0, float(window_s))
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = {}

    def check(self, api_key: str) -> Tuple[bool, int, float]:
        """Returns (allowed, remaining, reset_in_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_s
        with self._lock:
            bucket = self._buckets.setdefault(api_key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(0.1, self.window_s - (now - bucket[0]))
                return False, 0, round(retry_after, 2)
            bucket.append(now)
            remaining = self.max_requests - len(bucket)
            reset_in = self.window_s - (now - bucket[0]) if bucket else self.window_s
            return True, remaining, round(max(0.0, reset_in), 2)


def run_engine(engine: str, code: str, options: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatches a `.rt` source string to the requested Rattle proof engine."""
    if engine == "vcgen":
        import rattle_vcgen as vc
        return vc.verify_rattle_function(code)

    if engine == "x86":
        import rattle_x86_backend as x86
        corrupt = bool(options.get("corrupt_opcode", False))
        return x86.compile_and_prove_x86(code, corrupt_opcode=corrupt)

    if engine == "opt-elf":
        import rattle_opt_elf as opt
        return opt.optimize_and_emit_elf(code)

    if engine == "cegis":
        import rattle_cegis as cegis
        return cegis.cegis_repair(code)

    raise ValueError(f"Unsupported engine: {engine!r}. Choose from {', '.join(SUPPORTED_ENGINES)}")


class ProofCloudServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        handler_cls,
        rate_limit: int = 60,
        rate_window_s: float = 60.0,
    ) -> None:
        self.cache = ProofCache()
        self.rate_limiter = RateLimiter(max_requests=rate_limit, window_s=rate_window_s)
        self.started_at = time.time()
        super().__init__(server_address, handler_cls)


class ProofCloudHandler(http.server.BaseHTTPRequestHandler):
    server: ProofCloudServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:
        # Keep stdout clean for structured logging and subprocess tests
        pass

    def _send_bytes(
        self,
        data: bytes,
        content_type: str,
        status: int = 200,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-API-Key")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(
        self,
        payload: Dict[str, Any],
        status: int = 200,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self._send_bytes(raw, "application/json; charset=utf-8", status=status, extra_headers=extra_headers)

    def _api_key(self) -> str:
        key = (self.headers.get("X-API-Key") or "").strip()
        if key:
            return key
        client_ip = self.client_address[0] if self.client_address else "local"
        return f"anon:{client_ip}"

    def _check_rate_limit(self) -> Tuple[bool, Dict[str, str]]:
        key = self._api_key()
        allowed, remaining, reset_in = self.server.rate_limiter.check(key)
        headers = {
            "X-RateLimit-Limit": str(self.server.rate_limiter.max_requests),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Reset": str(reset_in),
        }
        if not allowed:
            headers["Retry-After"] = str(int(reset_in) + 1)
            self._send_json(
                {
                    "error": "rate_limit_exceeded",
                    "message": f"Rate limit exceeded for API key '{key}'. Retry in {reset_in}s.",
                    "retry_after_s": reset_in,
                },
                status=429,
                extra_headers=headers,
            )
            return False, headers
        return True, headers

    def do_OPTIONS(self) -> None:
        self._send_bytes(b"", "text/plain; charset=utf-8", status=204)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]

        if path in ("/", "/index.html"):
            index_path = HERE / "index.html"
            if not index_path.exists():
                return self._send_json({"error": "index.html not found"}, status=404)
            return self._send_bytes(index_path.read_bytes(), "text/html; charset=utf-8", status=200)

        if path.startswith("/academy/assets/"):
            # The shared fonts and house stylesheet. Read-only, and only files inside academy/assets.
            assets_root = (HERE.parent.parent / "academy" / "assets").resolve()
            asset = (assets_root / path[len("/academy/assets/"):]).resolve()
            types = {".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".js": "text/javascript; charset=utf-8"}
            if asset.is_file() and asset.is_relative_to(assets_root) and asset.suffix in types:
                return self._send_bytes(asset.read_bytes(), types[asset.suffix], status=200)
            return self._send_json({"error": "not found"}, status=404)

        if path == "/api/v1/health":
            return self._send_json(
                {
                    "status": "ok",
                    "service": "proof-cloud",
                    "version": "1.0.0",
                    "engines": list(SUPPORTED_ENGINES),
                    "uptime_s": round(time.time() - self.server.started_at, 3),
                    "rate_limit": {
                        "max_requests": self.server.rate_limiter.max_requests,
                        "window_s": self.server.rate_limiter.window_s,
                    },
                },
                status=200,
            )

        if path == "/api/v1/cache/stats":
            return self._send_json(self.server.cache.stats(), status=200)

        return self._send_json({"error": "not_found", "path": path}, status=404)

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]

        if path != "/api/v1/prove":
            return self._send_json({"error": "not_found", "path": path}, status=404)

        allowed, rl_headers = self._check_rate_limit()
        if not allowed:
            return

        length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            req = json.loads(raw_body) if raw_body.strip() else {}
        except json.JSONDecodeError as exc:
            return self._send_json(
                {"error": "invalid_json", "detail": str(exc)},
                status=400,
                extra_headers=rl_headers,
            )

        engine = str(req.get("engine", "vcgen")).strip().lower()
        code = req.get("code")
        if engine not in SUPPORTED_ENGINES:
            return self._send_json(
                {
                    "error": "invalid_engine",
                    "detail": f"Unsupported engine '{engine}'. Supported: {', '.join(SUPPORTED_ENGINES)}",
                },
                status=400,
                extra_headers=rl_headers,
            )
        if not isinstance(code, str) or not code.strip():
            return self._send_json(
                {"error": "missing_code", "detail": "Field 'code' must be a non-empty Rattle (.rt) string."},
                status=400,
                extra_headers=rl_headers,
            )

        options: Dict[str, Any] = {}
        if engine == "x86" and "corrupt_opcode" in req:
            options["corrupt_opcode"] = bool(req["corrupt_opcode"])
        bypass_cache = bool(req.get("bypass_cache", False))

        cache_key = ProofCache.compute_key(engine, code, options)
        t0 = time.perf_counter()

        if not bypass_cache:
            cached = self.server.cache.get(cache_key, engine)
            if cached is not None:
                result, saved_ms = cached
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                rl_headers["X-Proof-Cache"] = "HIT"
                rl_headers["X-Proof-Hash"] = cache_key
                return self._send_json(
                    {
                        "engine": engine,
                        "cache_key": cache_key,
                        "cache_hit": True,
                        "elapsed_ms": round(elapsed_ms, 4),
                        "time_saved_ms": round(saved_ms, 3),
                        "result": result,
                    },
                    status=200,
                    extra_headers=rl_headers,
                )

        try:
            result = run_engine(engine, code, options)
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return self._send_json(
                {
                    "error": "proof_engine_error",
                    "engine": engine,
                    "detail": str(exc),
                    "elapsed_ms": round(elapsed_ms, 3),
                },
                status=400,
                extra_headers=rl_headers,
            )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.server.cache.put(cache_key, engine, result, elapsed_ms)
        rl_headers["X-Proof-Cache"] = "MISS"
        rl_headers["X-Proof-Hash"] = cache_key

        return self._send_json(
            {
                "engine": engine,
                "cache_key": cache_key,
                "cache_hit": False,
                "elapsed_ms": round(elapsed_ms, 3),
                "time_saved_ms": 0.0,
                "result": result,
            },
            status=200,
            extra_headers=rl_headers,
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Proof Cloud — Zero-Setup Cloud Proof Sandbox Server")
    parser.add_argument(
        "--host",
        default=os.environ.get("PROOF_CLOUD_HOST", "127.0.0.1"),
        help="Bind host (default: 127.0.0.1 or PROOF_CLOUD_HOST)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PROOF_CLOUD_PORT", "8770")),
        help="Bind port (default: 8770 or PROOF_CLOUD_PORT)",
    )
    parser.add_argument(
        "--rate-limit",
        type=int,
        default=int(os.environ.get("PROOF_CLOUD_RATE_LIMIT", "60")),
        help="Max POST /api/v1/prove requests per window per X-API-Key (default: 60)",
    )
    parser.add_argument(
        "--rate-window",
        type=float,
        default=float(os.environ.get("PROOF_CLOUD_RATE_WINDOW", "60")),
        help="Rate-limit sliding window in seconds (default: 60)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    with ProofCloudServer(
        (args.host, args.port),
        ProofCloudHandler,
        rate_limit=args.rate_limit,
        rate_window_s=args.rate_window,
    ) as httpd:
        print(
            f"Proof Cloud listening on http://{args.host}:{args.port} "
            f"(engines: {', '.join(SUPPORTED_ENGINES)}; rate-limit: {args.rate_limit}/{int(args.rate_window)}s)",
            flush=True,
        )
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
