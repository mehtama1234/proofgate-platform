"""Automated test suite for Verified Micro-Kernels SDK & compliance certification."""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

from verified_kernels import (
    HEADER_SIZE,
    MAGIC,
    MAX_U64,
    MIN_FRAME_SIZE,
    PROTOCOL_VERSION,
    BoundedRingBuffer,
    BufferEmptyError,
    BufferFullError,
    ChecksumMismatchError,
    DeadlineViolationError,
    DoubleEntryEscrow,
    EscrowState,
    Frame,
    InsufficientFundsError,
    InvalidCapacityError,
    InvalidFieldError,
    InvalidMagicError,
    InvalidStateTransitionError,
    PayloadTooLargeError,
    TrailingBytesError,
    TruncatedFrameError,
    UnauthorizedActorError,
    UnsupportedVersionError,
    ValueBoundsError,
    VerifiedFrameCodec,
)
import verify_compliance

ROOT_DIR = Path(__file__).resolve().parent


class TestDoubleEntryEscrow(unittest.TestCase):
    def test_fund_and_release_conservation(self) -> None:
        esc = DoubleEntryEscrow("alice", "bob", buyer_balance=1_000, seller_balance=250, deadline=100)
        self.assertEqual(esc.state, EscrowState.OPEN)
        self.assertEqual(esc.total_supply, 1_250)

        e1 = esc.fund("alice", 400, now=50)
        self.assertEqual(esc.state, EscrowState.FUNDED)
        self.assertEqual(esc.buyer_balance, 600)
        self.assertEqual(esc.escrow_balance, 400)
        self.assertEqual(esc.seller_balance, 250)
        self.assertEqual(e1.operation, "fund")

        e2 = esc.release("alice", now=60)
        self.assertEqual(esc.state, EscrowState.RELEASED)
        self.assertEqual(esc.buyer_balance, 600)
        self.assertEqual(esc.escrow_balance, 0)
        self.assertEqual(esc.seller_balance, 650)
        self.assertEqual(e2.operation, "release")
        self.assertEqual(len(esc.ledger), 2)
        esc.check_invariants()

    def test_refund_rules_seller_arbiter_and_buyer_deadline(self) -> None:
        # Buyer cannot refund before deadline, can refund at/after deadline
        esc = DoubleEntryEscrow("alice", "bob", buyer_balance=500, deadline=100, arbiter="judge")
        esc.fund("alice", 300, now=20)
        with self.assertRaises(DeadlineViolationError):
            esc.refund("alice", now=99)
        esc.refund("alice", now=100)
        self.assertEqual(esc.state, EscrowState.REFUNDED)
        self.assertEqual(esc.buyer_balance, 500)
        self.assertEqual(esc.escrow_balance, 0)

        # Seller can refund voluntarily before deadline
        esc2 = DoubleEntryEscrow("alice", "bob", buyer_balance=500, deadline=100)
        esc2.fund("alice", 200, now=10)
        esc2.refund("bob", now=15)
        self.assertEqual(esc2.state, EscrowState.REFUNDED)
        self.assertEqual(esc2.buyer_balance, 500)

        # Arbiter can release or refund
        esc3 = DoubleEntryEscrow("alice", "bob", buyer_balance=500, deadline=100, arbiter="judge")
        esc3.fund("alice", 250, now=10)
        esc3.release("judge", now=12)
        self.assertEqual(esc3.state, EscrowState.RELEASED)
        self.assertEqual(esc3.seller_balance, 250)

    def test_monotonic_state_and_auth_rejections(self) -> None:
        esc = DoubleEntryEscrow("alice", "bob", buyer_balance=500, deadline=100)
        # Cannot release or refund from Open
        with self.assertRaises(InvalidStateTransitionError):
            esc.release("alice", now=10)
        with self.assertRaises(InvalidStateTransitionError):
            esc.refund("bob", now=10)
        # Seller/outsider cannot fund
        with self.assertRaises(UnauthorizedActorError):
            esc.fund("bob", 100, now=10)
        with self.assertRaises(UnauthorizedActorError):
            esc.fund("mallory", 100, now=10)
        # Funding after deadline fails
        with self.assertRaises(DeadlineViolationError):
            esc.fund("alice", 100, now=101)
        # Insufficient funds fails
        with self.assertRaises(InsufficientFundsError):
            esc.fund("alice", 501, now=50)

        esc.fund("alice", 200, now=50)
        # Double fund fails
        with self.assertRaises(InvalidStateTransitionError):
            esc.fund("alice", 100, now=55)
        # Seller cannot release
        with self.assertRaises(UnauthorizedActorError):
            esc.release("bob", now=55)
        # Outsider cannot refund
        with self.assertRaises(UnauthorizedActorError):
            esc.refund("mallory", now=200)

        esc.release("alice", now=60)
        # Terminal state cannot transition further
        with self.assertRaises(InvalidStateTransitionError):
            esc.release("alice", now=61)
        with self.assertRaises(InvalidStateTransitionError):
            esc.refund("bob", now=61)

    def test_zero_overflow_and_value_bounds(self) -> None:
        with self.assertRaises(ValueBoundsError):
            DoubleEntryEscrow("alice", "alice", buyer_balance=100)
        with self.assertRaises(ValueBoundsError):
            DoubleEntryEscrow("alice", "bob", buyer_balance=-1)
        with self.assertRaises(ValueBoundsError):
            DoubleEntryEscrow("alice", "bob", buyer_balance=MAX_U64, seller_balance=1)
        with self.assertRaises(ValueBoundsError):
            DoubleEntryEscrow("alice", "bob", buyer_balance=True)  # type: ignore[arg-type]

        esc = DoubleEntryEscrow("alice", "bob", buyer_balance=MAX_U64, seller_balance=0)
        with self.assertRaises(ValueBoundsError):
            esc.fund("alice", 0, now=0)
        with self.assertRaises(ValueBoundsError):
            esc.fund("alice", -10, now=0)
        esc.fund("alice", MAX_U64, now=0)
        esc.release("alice", now=1)
        self.assertEqual(esc.seller_balance, MAX_U64)
        self.assertEqual(esc.buyer_balance, 0)
        esc.check_invariants()


class TestVerifiedFrameCodec(unittest.TestCase):
    def setUp(self) -> None:
        self.codec = VerifiedFrameCodec(max_payload_size=1024)

    def test_roundtrip_and_stream(self) -> None:
        frames = [
            Frame(frame_type=0, payload=b"", seq=0, flags=0),
            Frame(frame_type=42, payload=b"hello verified world", seq=123456, flags=0x81),
            Frame(frame_type=255, payload=bytes(range(256)), seq=0xFFFFFFFF, flags=0xFF),
        ]
        stream = bytearray()
        for f in frames:
            wire = self.codec.encode(f)
            self.assertEqual(len(wire), MIN_FRAME_SIZE + len(f.payload))
            self.assertEqual(self.codec.decode(wire), f)
            stream.extend(wire)

        decoded_stream = self.codec.decode_stream(bytes(stream))
        self.assertEqual(decoded_stream, frames)

    def test_typed_errors(self) -> None:
        frame = Frame(frame_type=7, payload=b"payload-data", seq=99, flags=3)
        wire = self.codec.encode(frame)

        # Invalid magic
        with self.assertRaises(InvalidMagicError):
            self.codec.decode(b"NO" + wire[2:])

        # Unsupported version (encode & decode)
        with self.assertRaises(UnsupportedVersionError):
            self.codec.encode(Frame(frame_type=1, payload=b"x", version=2))
        with self.assertRaises(UnsupportedVersionError):
            self.codec.decode(MAGIC + bytes([99]) + wire[3:])

        # Truncated header & truncated body
        with self.assertRaises(TruncatedFrameError):
            self.codec.decode(wire[: HEADER_SIZE - 1])
        with self.assertRaises(TruncatedFrameError):
            self.codec.decode(wire[:-1])

        # Trailing bytes
        with self.assertRaises(TrailingBytesError):
            self.codec.decode(wire + b"\x00")

        # Payload too large
        with self.assertRaises(PayloadTooLargeError):
            self.codec.encode(Frame(frame_type=1, payload=b"a" * 1025))

        # Checksum mismatch (header bit flip, payload bit flip, trailer bit flip)
        for flip_pos in (3, HEADER_SIZE, len(wire) - 1):
            bad = bytearray(wire)
            bad[flip_pos] ^= 0x01
            with self.assertRaises(ChecksumMismatchError):
                self.codec.decode(bytes(bad))

        # Invalid field domain
        with self.assertRaises(InvalidFieldError):
            self.codec.encode(Frame(frame_type=256, payload=b""))
        with self.assertRaises(InvalidFieldError):
            self.codec.encode(Frame(frame_type=1, payload="not-bytes"))  # type: ignore[arg-type]


class TestBoundedRingBuffer(unittest.TestCase):
    def test_fifo_wraparound_and_bounds(self) -> None:
        rb: BoundedRingBuffer[int] = BoundedRingBuffer(3)
        self.assertTrue(rb.is_empty)
        self.assertFalse(rb.is_full)
        self.assertEqual(rb.remaining, 3)

        rb.push(10)
        rb.push(20)
        rb.push(30)
        self.assertTrue(rb.is_full)
        self.assertEqual(rb.peek(), 10)
        with self.assertRaises(BufferFullError):
            rb.push(40)
        self.assertFalse(rb.try_push(40))

        self.assertEqual(rb.pop(), 10)
        self.assertEqual(rb.pop(), 20)
        rb.push(40)
        rb.push(50)
        self.assertEqual(rb.to_list(), [30, 40, 50])
        self.assertEqual(rb.pop(), 30)
        self.assertEqual(rb.pop(), 40)
        self.assertEqual(rb.pop(), 50)
        self.assertTrue(rb.is_empty)

        with self.assertRaises(BufferEmptyError):
            rb.pop()
        with self.assertRaises(BufferEmptyError):
            rb.peek()
        self.assertEqual(rb.try_pop(), (False, None))

    def test_capacity_one_and_invalid_capacities(self) -> None:
        rb: BoundedRingBuffer[str] = BoundedRingBuffer(1)
        rb.push("only")
        with self.assertRaises(BufferFullError):
            rb.push("overflow")
        self.assertEqual(rb.pop(), "only")
        rb.push("next")
        rb.clear()
        self.assertTrue(rb.is_empty)
        self.assertEqual(rb.head, 0)
        self.assertEqual(rb.tail, 0)

        for bad in (0, -1, True, False, "4"):
            with self.assertRaises(InvalidCapacityError):
                BoundedRingBuffer(bad)  # type: ignore[arg-type]


class TestComplianceCertification(unittest.TestCase):
    def test_compliance_cert_generation_and_integrity(self) -> None:
        cert = verify_compliance.run_compliance_audit()
        cert_file = ROOT_DIR / "compliance_cert.json"
        self.assertTrue(cert_file.exists())

        loaded = json.loads(cert_file.read_text(encoding="utf-8"))
        self.assertEqual(loaded["status"], "CERTIFIED")
        self.assertEqual(loaded["summary"]["kernels_verified"], 3)
        self.assertGreaterEqual(loaded["summary"]["property_transitions_verified"], 5000)
        self.assertGreaterEqual(loaded["summary"]["z3_theorems_proved"], 10)
        self.assertTrue(loaded["summary"]["all_invariants_held"])

        # Verify every Z3 proof is PROVED
        for kernel_name, proofs in loaded["z3_proofs"].items():
            self.assertGreater(len(proofs), 0, f"No proofs for {kernel_name}")
            for p in proofs:
                self.assertEqual(p["status"], "PROVED")
                self.assertEqual(p["solver_result"], "unsat")

        # Verify SHA-256 manifest matches files on disk
        manifest = loaded["source_sha256_manifest"]
        expected_files = {
            "verified_kernels/__init__.py",
            "verified_kernels/codec.py",
            "verified_kernels/escrow.py",
            "verified_kernels/ringbuf.py",
        }
        self.assertEqual(set(manifest.keys()), expected_files)
        for rel_path, expected_digest in manifest.items():
            actual = hashlib.sha256((ROOT_DIR / rel_path).read_bytes()).hexdigest()
            self.assertEqual(actual, expected_digest)
        self.assertEqual(cert["status"], "CERTIFIED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
