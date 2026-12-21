#!/usr/bin/env python3
"""
End-to-end test suite for Proof Cloud (`cloud_server.py`).

Spins up `cloud_server.py` in a subprocess on port 8770, exercises:
  1. GET  /api/v1/health
  2. GET  /                      (archival landing UI)
  3. POST /api/v1/prove (vcgen)  -> cache miss, then instant (<5 ms) SHA-256 cache hit
  4. POST /api/v1/prove (x86)    -> certified x86-64 lowering
  5. POST /api/v1/prove (opt-elf)-> verified O3 + ELF64 emission
  6. POST /api/v1/prove (cegis)  -> autonomous counterexample-guided proof repair
  7. GET  /api/v1/cache/stats    -> hits, misses, entries, time_saved_ms
  8. Per-API-Key rate limiting   -> HTTP 429 on exhausted key, 200 on fresh key
And cleanly terminates the server subprocess.
"""

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERVER_SCRIPT = HERE / "cloud_server.py"
PORT = 8771
BASE_URL = f"http://127.0.0.1:{PORT}"
RATE_LIMIT = 8

# Bypass any environment HTTP(S)_PROXY for localhost probes
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

MIDPOINT_SAFE = """#[total]
pub fn midpoint_safe(lo: u64, hi: u64) -> u64
    requires { lo <= hi }
    ensures { result >= lo && result <= hi }
{
    let diff = hi - lo;
    lo + (diff >> 1)
}
"""

MIDPOINT_BUGGY = """#[total]
pub fn midpoint_buggy(lo: u64, hi: u64) -> u64
    requires { lo <= hi }
    ensures { result >= lo && result <= hi }
{
    (lo + hi) / 2
}
"""


def http_get(path: str, headers=None, timeout: float = 15.0):
    req = urllib.request.Request(BASE_URL + path, headers=headers or {}, method="GET")
    with OPENER.open(req, timeout=timeout) as resp:
        return resp.status, dict(resp.headers), resp.read()


def http_post_json(path: str, payload: dict, api_key: str = "test-suite-key"):
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": api_key,
    }
    req = urllib.request.Request(BASE_URL + path, data=data, headers=headers, method="POST")
    try:
        with OPENER.open(req, timeout=30) as resp:
            return resp.status, dict(resp.headers), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = {"raw": body}
        return err.code, dict(err.headers), parsed


def wait_for_server(proc: subprocess.Popen, timeout_s: float = 45.0) -> None:
    deadline = time.time() + timeout_s
    last_err = None
    while time.time() < deadline:
        rc = proc.poll()
        if rc is not None:
            out, err = proc.communicate(timeout=2)
            raise RuntimeError(
                f"Proof Cloud server exited early (code {rc}).\nSTDOUT:\n{out}\nSTDERR:\n{err}"
            )
        try:
            status, _, _ = http_get("/api/v1/health", timeout=2.0)
            if status == 200:
                return
        except Exception as exc:
            last_err = exc
        time.sleep(0.25)
    raise RuntimeError(f"Proof Cloud server did not become ready within {timeout_s}s: {last_err}")


def main() -> None:
    proc = subprocess.Popen(
        [
            sys.executable,
            str(SERVER_SCRIPT),
            "--host",
            "127.0.0.1",
            "--port",
            str(PORT),
            "--rate-limit",
            str(RATE_LIMIT),
            "--rate-window",
            "60",
        ],
        cwd=str(HERE),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        wait_for_server(proc)
        print(f"[1/8] Server started on {BASE_URL}")

        # 1. Health endpoint
        status, _, raw = http_get("/api/v1/health")
        assert status == 200, f"Expected 200 on /api/v1/health, got {status}"
        health = json.loads(raw.decode("utf-8"))
        assert health["status"] == "ok", f"Unexpected health status: {health}"
        assert set(health["engines"]) == {"vcgen", "x86", "opt-elf", "cegis"}, health
        assert health["rate_limit"]["max_requests"] == RATE_LIMIT
        print(f"[2/8] /api/v1/health OK -> engines={health['engines']}")

        # 2. Landing page
        status, headers, raw = http_get("/")
        assert status == 200, f"Expected 200 on /, got {status}"
        html = raw.decode("utf-8")
        assert "Proof Cloud" in html and "/api/v1/prove" in html
        print(f"[3/8] GET / OK -> served archival index.html ({len(raw)} bytes)")

        # 3. VCGen first call -> CACHE MISS
        status, headers, res1 = http_post_json(
            "/api/v1/prove",
            {"engine": "vcgen", "code": MIDPOINT_SAFE},
            api_key="alpha-key",
        )
        assert status == 200, f"vcgen call 1 failed ({status}): {res1}"
        assert res1["cache_hit"] is False, f"Expected cache miss on first call: {res1}"
        assert headers.get("X-Proof-Cache") == "MISS"
        assert res1["result"].get("verdict") == "PROVED", f"Expected PROVED: {res1['result']}"
        key1 = res1["cache_key"]
        assert len(key1) == 64, f"Expected 64-char SHA-256 hex digest: {key1}"
        print(
            f"[4/8] POST /api/v1/prove (vcgen, 1st) -> MISS, verdict=PROVED, "
            f"elapsed={res1['elapsed_ms']:.2f} ms, sha256={key1[:12]}..."
        )

        # 4. VCGen second call on identical code -> INSTANT CACHE HIT (<5 ms)
        status, headers, res2 = http_post_json(
            "/api/v1/prove",
            {"engine": "vcgen", "code": MIDPOINT_SAFE},
            api_key="alpha-key",
        )
        assert status == 200, f"vcgen call 2 failed ({status}): {res2}"
        assert res2["cache_hit"] is True, f"Expected cache hit on second call: {res2}"
        assert headers.get("X-Proof-Cache") == "HIT"
        assert res2["cache_key"] == key1, "SHA-256 cache key mismatch"
        assert res2["elapsed_ms"] < 5.0, f"Cache hit too slow: {res2['elapsed_ms']} ms"
        assert res2["time_saved_ms"] > 0.0, f"Expected positive time_saved_ms: {res2}"
        assert res2["result"] == res1["result"], "Cached result diverged from original"
        print(
            f"[5/8] POST /api/v1/prove (vcgen, 2nd) -> INSTANT HIT in {res2['elapsed_ms']:.4f} ms "
            f"(saved {res2['time_saved_ms']:.2f} ms)"
        )

        # 5. x86 & opt-elf engines
        status, _, res_x86 = http_post_json(
            "/api/v1/prove",
            {"engine": "x86", "code": MIDPOINT_SAFE},
            api_key="alpha-key",
        )
        assert status == 200, f"x86 engine failed ({status}): {res_x86}"
        assert res_x86["cache_hit"] is False
        assert res_x86["result"].get("end_to_end_verified") is True, res_x86["result"]

        status, _, res_elf = http_post_json(
            "/api/v1/prove",
            {"engine": "opt-elf", "code": MIDPOINT_SAFE},
            api_key="alpha-key",
        )
        assert status == 200, f"opt-elf engine failed ({status}): {res_elf}"
        assert res_elf["cache_hit"] is False
        assert res_elf["result"].get("verified") is True, res_elf["result"]
        print(
            f"[6/8] POST /api/v1/prove (x86 & opt-elf) -> both verified "
            f"(x86={res_x86['elapsed_ms']:.1f} ms, opt-elf={res_elf['elapsed_ms']:.1f} ms)"
        )

        # 6. CEGIS engine on buggy midpoint
        status, _, res_cegis = http_post_json(
            "/api/v1/prove",
            {"engine": "cegis", "code": MIDPOINT_BUGGY},
            api_key="alpha-key",
        )
        assert status == 200, f"cegis engine failed ({status}): {res_cegis}"
        assert res_cegis["cache_hit"] is False
        cegis_out = res_cegis["result"]
        assert cegis_out.get("status") == "REPAIRED_AND_PROVED", f"Expected CEGIS REPAIRED_AND_PROVED, got: {cegis_out}"
        assert "diff >> 1" in cegis_out.get("repaired_code", ""), cegis_out
        print(
            f"[7/8] POST /api/v1/prove (cegis) -> status=REPAIRED_AND_PROVED in {res_cegis['elapsed_ms']:.1f} ms"
        )

        # 7. Cache stats
        status, _, raw = http_get("/api/v1/cache/stats")
        assert status == 200
        stats = json.loads(raw.decode("utf-8"))
        assert stats["hits"] >= 1, stats
        assert stats["misses"] >= 4, stats
        assert stats["entries"] >= 4, stats
        assert stats["time_saved_ms"] > 0.0, stats
        assert stats["hit_rate_pct"] > 0.0, stats
        print(
            f"[8/8] /api/v1/cache/stats OK -> entries={stats['entries']}, "
            f"hits={stats['hits']}, misses={stats['misses']}, "
            f"hit_rate={stats['hit_rate_pct']}%, time_saved={stats['time_saved_ms']:.2f} ms"
        )

        # 8. Per-API-Key Rate Limiter check
        for i in range(RATE_LIMIT):
            st, _, _ = http_post_json(
                "/api/v1/prove",
                {"engine": "vcgen", "code": MIDPOINT_SAFE},
                api_key="burst-key",
            )
            assert st == 200, f"Expected 200 on burst call {i + 1}/{RATE_LIMIT}, got {st}"

        st_429, hdr_429, body_429 = http_post_json(
            "/api/v1/prove",
            {"engine": "vcgen", "code": MIDPOINT_SAFE},
            api_key="burst-key",
        )
        assert st_429 == 429, f"Expected 429 after exhausting burst-key, got {st_429}: {body_429}"
        assert body_429.get("error") == "rate_limit_exceeded"
        assert "Retry-After" in hdr_429

        # Separate API key must remain unaffected
        st_other, _, _ = http_post_json(
            "/api/v1/prove",
            {"engine": "vcgen", "code": MIDPOINT_SAFE},
            api_key="fresh-tenant-key",
        )
        assert st_other == 200, f"Expected 200 for independent API key, got {st_other}"
        print(f"[BONUS] Per-API-Key rate limiter OK -> 429 on 'burst-key', 200 on 'fresh-tenant-key'")
        print("\nALL PROOF CLOUD TESTS PASSED (100%).")

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


if __name__ == "__main__":
    main()
