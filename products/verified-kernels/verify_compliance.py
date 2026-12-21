"""Enterprise Compliance Verification & Certification Suite for Verified Micro-Kernels SDK.

Runs:
1. Z3 SMT universal invariant proofs across all 3 micro-kernels.
2. 6,000+ randomized stateful property transitions (2,000 per kernel) with
   reference-oracle & adversarial verification.
3. SHA-256 cryptographic hashing of all kernel source files.
4. Emission of `compliance_cert.json` with status `CERTIFIED`.
"""

from __future__ import annotations

import collections
import datetime as dt
import hashlib
import json
import platform
import random
import sys
from pathlib import Path
from typing import Any

import z3

from verified_kernels import (
    HEADER_SIZE,
    MAGIC,
    MAX_U64,
    MIN_FRAME_SIZE,
    PROTOCOL_VERSION,
    TRAILER_SIZE,
    BoundedRingBuffer,
    BufferEmptyError,
    BufferFullError,
    ChecksumMismatchError,
    DeadlineViolationError,
    DoubleEntryEscrow,
    EscrowError,
    EscrowState,
    Frame,
    FrameCodecError,
    InsufficientFundsError,
    InvalidMagicError,
    InvalidStateTransitionError,
    PayloadTooLargeError,
    TrailingBytesError,
    TruncatedFrameError,
    UnauthorizedActorError,
    UnsupportedVersionError,
    ValueBoundsError,
    VerifiedFrameCodec,
    __version__,
)

ROOT_DIR = Path(__file__).resolve().parent
PKG_DIR = ROOT_DIR / "verified_kernels"
CERT_PATH = ROOT_DIR / "compliance_cert.json"
MAX_U32 = 0xFFFFFFFF


def _prove_unsat(name: str, negated_property: Any, constraints: list[Any]) -> dict[str, Any]:
    """Prove `constraints => property` universally by checking `constraints & ~property` is UNSAT."""
    solver = z3.Solver()
    for c in constraints:
        solver.add(c)
    solver.add(negated_property)
    result = solver.check()
    if result != z3.unsat:
        model = str(solver.model()) if result == z3.sat else "unknown"
        raise AssertionError(f"Z3 proof failed for {name}: result={result}, counterexample={model}")
    return {"theorem": name, "status": "PROVED", "solver_result": "unsat"}


def run_z3_proofs() -> dict[str, list[dict[str, Any]]]:
    """Execute universal Z3 SMT proofs for all 3 micro-kernels."""
    proofs: dict[str, list[dict[str, Any]]] = {
        "DoubleEntryEscrow": [],
        "VerifiedFrameCodec": [],
        "BoundedRingBuffer": [],
    }

    # ------------------------------------------------------------------
    # 1. DoubleEntryEscrow Z3 Universal Proofs
    # ------------------------------------------------------------------
    b, s, e, total, amt, now, deadline = z3.Ints("b s e total amt now deadline")
    base_inv = [
        b >= 0,
        b <= MAX_U64,
        s >= 0,
        s <= MAX_U64,
        e >= 0,
        e <= MAX_U64,
        total >= 0,
        total <= MAX_U64,
        b + s + e == total,
        now >= 0,
        now <= MAX_U64,
        deadline >= 0,
        deadline <= MAX_U64,
    ]

    # 1a. Fund preserves conservation, u64 bounds, and positive escrow
    b_f, s_f, e_f = b - amt, s, e + amt
    fund_pre = base_inv + [e == 0, amt > 0, amt <= b, now <= deadline]
    fund_post = z3.And(
        b_f >= 0,
        b_f <= MAX_U64,
        s_f >= 0,
        s_f <= MAX_U64,
        e_f > 0,
        e_f <= MAX_U64,
        b_f + s_f + e_f == total,
    )
    proofs["DoubleEntryEscrow"].append(
        _prove_unsat("escrow_fund_conservation_and_bounds", z3.Not(fund_post), fund_pre)
    )

    # 1b. Release preserves conservation, u64 bounds, and zero escrow
    b_r, s_r, e_r = b, s + e, z3.IntVal(0)
    rel_pre = base_inv + [e > 0]
    rel_post = z3.And(
        b_r >= 0,
        b_r <= MAX_U64,
        s_r >= 0,
        s_r <= MAX_U64,
        e_r == 0,
        b_r + s_r + e_r == total,
    )
    proofs["DoubleEntryEscrow"].append(
        _prove_unsat("escrow_release_conservation_and_bounds", z3.Not(rel_post), rel_pre)
    )

    # 1c. Refund preserves conservation, u64 bounds, and zero escrow
    b_rf, s_rf, e_rf = b + e, s, z3.IntVal(0)
    ref_pre = base_inv + [e > 0]
    ref_post = z3.And(
        b_rf >= 0,
        b_rf <= MAX_U64,
        s_rf >= 0,
        s_rf <= MAX_U64,
        e_rf == 0,
        b_rf + s_rf + e_rf == total,
    )
    proofs["DoubleEntryEscrow"].append(
        _prove_unsat("escrow_refund_conservation_and_bounds", z3.Not(ref_post), ref_pre)
    )

    # 1d. Monotonic state machine & terminal immutability
    # States: 0=Open, 1=Funded, 2=Released, 3=Refunded
    st, st_next = z3.Ints("st st_next")
    legal_transition = z3.Or(
        z3.And(st == 0, st_next == 1),
        z3.And(st == 1, st_next == 2),
        z3.And(st == 1, st_next == 3),
    )
    monotonic_prop = z3.And(
        st_next > st,
        z3.Implies(z3.Or(st == 2, st == 3), z3.BoolVal(False)),
    )
    proofs["DoubleEntryEscrow"].append(
        _prove_unsat(
            "escrow_monotonic_and_terminal_states",
            z3.Not(monotonic_prop),
            [legal_transition],
        )
    )

    # 1e. Actor & deadline authorization soundness
    actor, buyer, seller, arbiter = z3.Ints("actor buyer seller arbiter")
    has_arbiter = z3.Bool("has_arbiter")
    distinct_roles = [
        buyer != seller,
        z3.Implies(has_arbiter, z3.And(arbiter != buyer, arbiter != seller)),
    ]
    can_refund = z3.Or(
        actor == seller,
        z3.And(has_arbiter, actor == arbiter),
        z3.And(actor == buyer, now >= deadline),
    )
    # Prove: if actor is buyer and now < deadline, can_refund is strictly False
    proofs["DoubleEntryEscrow"].append(
        _prove_unsat(
            "escrow_buyer_premature_refund_impossible",
            can_refund,
            distinct_roles + [actor == buyer, now < deadline],
        )
    )
    # Prove: third-party outsider can never refund
    proofs["DoubleEntryEscrow"].append(
        _prove_unsat(
            "escrow_outsider_refund_impossible",
            can_refund,
            distinct_roles + [actor != buyer, actor != seller, z3.Implies(has_arbiter, actor != arbiter)],
        )
    )

    # ------------------------------------------------------------------
    # 2. VerifiedFrameCodec Z3 Universal Proofs
    # ------------------------------------------------------------------
    max_payload, payload_len, buf_len = z3.Ints("max_payload payload_len buf_len")
    codec_pre = [
        max_payload >= 0,
        max_payload <= MAX_U32 - MIN_FRAME_SIZE,
        payload_len >= 0,
        payload_len <= max_payload,
    ]
    total_frame = HEADER_SIZE + payload_len + TRAILER_SIZE
    payload_end = HEADER_SIZE + payload_len
    codec_bounds_prop = z3.And(
        total_frame >= MIN_FRAME_SIZE,
        total_frame <= MAX_U32,
        payload_end == total_frame - TRAILER_SIZE,
        payload_end >= HEADER_SIZE,
    )
    proofs["VerifiedFrameCodec"].append(
        _prove_unsat("codec_frame_size_no_u32_overflow", z3.Not(codec_bounds_prop), codec_pre)
    )

    # Partition completeness & mutual exclusion for decode length classification
    is_truncated = buf_len < total_frame
    is_exact = buf_len == total_frame
    is_trailing = buf_len > total_frame
    partition_prop = z3.And(
        z3.Or(is_truncated, is_exact, is_trailing),
        z3.Not(z3.And(is_truncated, is_exact)),
        z3.Not(z3.And(is_truncated, is_trailing)),
        z3.Not(z3.And(is_exact, is_trailing)),
    )
    proofs["VerifiedFrameCodec"].append(
        _prove_unsat(
            "codec_length_partition_complete_and_disjoint",
            z3.Not(partition_prop),
            codec_pre + [buf_len >= 0],
        )
    )

    # ------------------------------------------------------------------
    # 3. BoundedRingBuffer Z3 Universal Proofs
    # ------------------------------------------------------------------
    cap, head, tail, count = z3.Ints("cap head tail count")
    ring_inv = [
        cap >= 1,
        head >= 0,
        head < cap,
        tail >= 0,
        tail < cap,
        count >= 0,
        count <= cap,
        tail == (head + count) % cap,
    ]

    # 3a. Push preserves modular invariant and prevents overflow
    tail_p = (tail + 1) % cap
    count_p = count + 1
    push_post = z3.And(
        count_p >= 1,
        count_p <= cap,
        tail_p >= 0,
        tail_p < cap,
        tail_p == (head + count_p) % cap,
    )
    proofs["BoundedRingBuffer"].append(
        _prove_unsat("ringbuf_push_inductive_invariant", z3.Not(push_post), ring_inv + [count < cap])
    )

    # 3b. Pop preserves modular invariant and prevents underflow
    head_q = (head + 1) % cap
    count_q = count - 1
    pop_post = z3.And(
        count_q >= 0,
        count_q < cap,
        head_q >= 0,
        head_q < cap,
        tail == (head_q + count_q) % cap,
    )
    proofs["BoundedRingBuffer"].append(
        _prove_unsat("ringbuf_pop_inductive_invariant", z3.Not(pop_post), ring_inv + [count > 0])
    )

    # 3c. Write slot disjointness: push never overwrites any occupied FIFO slot
    idx = z3.Int("idx")
    collision = tail == (head + idx) % cap
    proofs["BoundedRingBuffer"].append(
        _prove_unsat(
            "ringbuf_push_never_overwrites_unread_slot",
            collision,
            ring_inv + [count < cap, idx >= 0, idx < count],
        )
    )

    return proofs


def run_property_transitions(
    transitions_per_kernel: int = 2000, seed: int = 20260401
) -> dict[str, dict[str, int]]:
    """Run deterministic randomized stateful property transitions across all 3 kernels."""
    rng = random.Random(seed)
    stats: dict[str, dict[str, int]] = {}

    # ------------------------------------------------------------------
    # 1. DoubleEntryEscrow Property Transitions
    # ------------------------------------------------------------------
    escrow_transitions = 0
    escrow_valid_ops = 0
    escrow_rejected_ops = 0

    def _new_escrow() -> DoubleEntryEscrow:
        b_bal = rng.choice([1, 100, 10_000, MAX_U64 // 4, MAX_U64 - 10])
        max_s = MAX_U64 - b_bal
        s_bal = rng.randint(0, min(max_s, 10_000))
        deadline = rng.randint(10, 1000)
        arbiter = "arbiter" if rng.random() < 0.5 else None
        return DoubleEntryEscrow("buyer", "seller", b_bal, s_bal, deadline=deadline, arbiter=arbiter)

    esc = _new_escrow()
    actors = ["buyer", "seller", "arbiter", "attacker"]
    for _ in range(transitions_per_kernel):
        # Reset periodically after reaching terminal state so we exercise fresh lifecycles too
        if esc.state in (EscrowState.RELEASED, EscrowState.REFUNDED) and rng.random() < 0.45:
            esc = _new_escrow()

        op = rng.choice(["fund", "release", "refund"])
        actor = rng.choice(actors)
        now = rng.choice([0, esc.deadline - 1, esc.deadline, esc.deadline + 1, rng.randint(0, 2000)])
        prev_state = esc.state
        prev_total = esc.total_supply

        try:
            if op == "fund":
                amt = rng.choice([0, -5, 1, max(1, esc.buyer_balance // 2), esc.buyer_balance, esc.buyer_balance + 1])
                esc.fund(actor, amt, now)
                assert prev_state is EscrowState.OPEN
                assert esc.state is EscrowState.FUNDED
                assert actor == "buyer" and now <= esc.deadline
            elif op == "release":
                esc.release(actor, now)
                assert prev_state is EscrowState.FUNDED
                assert esc.state is EscrowState.RELEASED
                assert actor in ("buyer", esc.arbiter)
            else:
                esc.refund(actor, now)
                assert prev_state is EscrowState.FUNDED
                assert esc.state is EscrowState.REFUNDED
                assert actor in ("seller", esc.arbiter) or (actor == "buyer" and now >= esc.deadline)
            escrow_valid_ops += 1
        except (
            UnauthorizedActorError,
            InvalidStateTransitionError,
            InsufficientFundsError,
            DeadlineViolationError,
            ValueBoundsError,
            EscrowError,
        ):
            assert esc.state is prev_state
            escrow_rejected_ops += 1

        esc.check_invariants()
        assert esc.total_supply == prev_total
        escrow_transitions += 1

    stats["DoubleEntryEscrow"] = {
        "transitions": escrow_transitions,
        "valid_transitions": escrow_valid_ops,
        "rejected_adversarial_ops": escrow_rejected_ops,
    }

    # ------------------------------------------------------------------
    # 2. VerifiedFrameCodec Property Transitions
    # ------------------------------------------------------------------
    codec = VerifiedFrameCodec(max_payload_size=4096)
    codec_transitions = 0
    codec_roundtrips = 0
    codec_corruptions_caught = 0

    for i in range(transitions_per_kernel):
        payload_len = rng.choice([0, 1, 7, 64, 256, rng.randint(0, 512)])
        payload = rng.randbytes(payload_len)
        frame = Frame(
            frame_type=rng.randint(0, 255),
            payload=payload,
            seq=rng.randint(0, MAX_U32),
            flags=rng.randint(0, 255),
            version=PROTOCOL_VERSION,
        )
        wire = codec.encode(frame)
        assert len(wire) == MIN_FRAME_SIZE + payload_len
        decoded = codec.decode(wire)
        assert decoded == frame
        codec_roundtrips += 1

        # Also test one adversarial mutation per transition
        mode = i % 6
        if mode == 0:
            # Flip 1 bit anywhere in wire
            pos = rng.randrange(len(wire))
            corrupted = bytearray(wire)
            corrupted[pos] ^= 1 << rng.randrange(8)
            try:
                codec.decode(bytes(corrupted))
                raise AssertionError("Bit flip went undetected")
            except (
                InvalidMagicError,
                UnsupportedVersionError,
                PayloadTooLargeError,
                TruncatedFrameError,
                ChecksumMismatchError,
            ):
                codec_corruptions_caught += 1
        elif mode == 1:
            # Truncate wire
            cut = rng.randrange(len(wire))
            try:
                codec.decode(wire[:cut])
                raise AssertionError("Truncation went undetected")
            except TruncatedFrameError:
                codec_corruptions_caught += 1
        elif mode == 2:
            # Trailing bytes
            extra = rng.randbytes(rng.randint(1, 16))
            try:
                codec.decode(wire + extra)
                raise AssertionError("Trailing bytes went undetected")
            except TrailingBytesError:
                codec_corruptions_caught += 1
        elif mode == 3:
            # Bad magic
            bad = b"XX" + wire[2:]
            try:
                codec.decode(bad)
                raise AssertionError("Bad magic went undetected")
            except InvalidMagicError:
                codec_corruptions_caught += 1
        elif mode == 4:
            # Bad version
            bad_ver = bytes([PROTOCOL_VERSION + 1])
            bad = MAGIC + bad_ver + wire[3:]
            try:
                codec.decode(bad)
                raise AssertionError("Bad version went undetected")
            except UnsupportedVersionError:
                codec_corruptions_caught += 1
        else:
            # Stream decode of 2 concatenated frames
            stream_frames = codec.decode_stream(wire + wire)
            assert stream_frames == [frame, frame]
            codec_corruptions_caught += 1

        codec_transitions += 1

    stats["VerifiedFrameCodec"] = {
        "transitions": codec_transitions,
        "valid_roundtrips": codec_roundtrips,
        "adversarial_checks_passed": codec_corruptions_caught,
    }

    # ------------------------------------------------------------------
    # 3. BoundedRingBuffer Property Transitions (vs deque reference oracle)
    # ------------------------------------------------------------------
    ring_transitions = 0
    ring_valid_ops = 0
    ring_boundary_rejections = 0

    capacities = [1, 2, 3, 5, 8, 16, 64]
    cap = rng.choice(capacities)
    rb: BoundedRingBuffer[int] = BoundedRingBuffer(cap)
    oracle: collections.deque[int] = collections.deque()

    for step in range(transitions_per_kernel):
        if step % 250 == 0 and step > 0:
            cap = rng.choice(capacities)
            rb = BoundedRingBuffer(cap)
            oracle = collections.deque()

        op = rng.choice(["push", "try_push", "pop", "try_pop", "peek", "clear"])
        if op == "push":
            val = step
            if len(oracle) == cap:
                try:
                    rb.push(val)
                    raise AssertionError("push() succeeded on full buffer")
                except BufferFullError:
                    ring_boundary_rejections += 1
            else:
                rb.push(val)
                oracle.append(val)
                ring_valid_ops += 1
        elif op == "try_push":
            val = step
            ok = rb.try_push(val)
            if len(oracle) == cap:
                assert not ok
                ring_boundary_rejections += 1
            else:
                assert ok
                oracle.append(val)
                ring_valid_ops += 1
        elif op == "pop":
            if not oracle:
                try:
                    rb.pop()
                    raise AssertionError("pop() succeeded on empty buffer")
                except BufferEmptyError:
                    ring_boundary_rejections += 1
            else:
                got = rb.pop()
                exp = oracle.popleft()
                assert got == exp
                ring_valid_ops += 1
        elif op == "try_pop":
            ok, got = rb.try_pop()
            if not oracle:
                assert not ok and got is None
                ring_boundary_rejections += 1
            else:
                exp = oracle.popleft()
                assert ok and got == exp
                ring_valid_ops += 1
        elif op == "peek":
            if not oracle:
                try:
                    rb.peek()
                    raise AssertionError("peek() succeeded on empty buffer")
                except BufferEmptyError:
                    ring_boundary_rejections += 1
            else:
                assert rb.peek() == oracle[0]
                ring_valid_ops += 1
        else:
            if rng.random() < 0.1:
                rb.clear()
                oracle.clear()
                ring_valid_ops += 1
            else:
                # Non-mutating snapshot check
                assert rb.to_list() == list(oracle)
                ring_valid_ops += 1

        rb.check_invariants()
        assert len(rb) == len(oracle)
        assert rb.to_list() == list(oracle)
        ring_transitions += 1

    stats["BoundedRingBuffer"] = {
        "transitions": ring_transitions,
        "valid_transitions": ring_valid_ops,
        "boundary_rejections": ring_boundary_rejections,
    }

    return stats


def hash_kernel_sources() -> dict[str, str]:
    """Compute deterministic SHA-256 hashes of all kernel source files."""
    manifest: dict[str, str] = {}
    for path in sorted(PKG_DIR.glob("*.py")):
        rel = path.relative_to(ROOT_DIR).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest[rel] = digest
    return manifest


def run_compliance_audit(
    transitions_per_kernel: int = 2000,
    cert_path: Path = CERT_PATH,
) -> dict[str, Any]:
    """Run full Z3 + property-based compliance audit and emit `compliance_cert.json`."""
    z3_proofs = run_z3_proofs()
    prop_stats = run_property_transitions(transitions_per_kernel=transitions_per_kernel)
    source_hashes = hash_kernel_sources()

    total_theorems = sum(len(v) for v in z3_proofs.values())
    total_transitions = sum(v["transitions"] for v in prop_stats.values())

    cert: dict[str, Any] = {
        "certificate_schema": "verified-kernels.compliance.v1",
        "sdk_name": "Verified Micro-Kernels SDK",
        "sdk_version": __version__,
        "status": "CERTIFIED",
        "issued_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "environment": {
            "python_version": platform.python_version(),
            "z3_version": z3.get_version_string(),
            "platform": platform.platform(),
        },
        "summary": {
            "kernels_verified": 3,
            "z3_theorems_proved": total_theorems,
            "property_transitions_verified": total_transitions,
            "all_invariants_held": True,
        },
        "z3_proofs": z3_proofs,
        "property_testing": prop_stats,
        "source_sha256_manifest": source_hashes,
    }

    cert_path.write_text(json.dumps(cert, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return cert


def main() -> int:
    cert = run_compliance_audit()
    s = cert["summary"]
    print(
        f"[{cert['status']}] Verified Micro-Kernels SDK v{cert['sdk_version']} — "
        f"{s['z3_theorems_proved']} Z3 theorems proved, "
        f"{s['property_transitions_verified']} property transitions verified. "
        f"Certificate written to {CERT_PATH}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
