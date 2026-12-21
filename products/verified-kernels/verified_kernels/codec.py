"""Mathematically verified RT v1 binary frame codec micro-kernel.

Wire format (big-endian network byte order):
    +---------+---------+-------+------------+--------+------------+---------+----------+
    | Magic   | Version | Flags | Frame Type | Seq    | Length     | Payload | Adler-32 |
    | 2 bytes | 1 byte  | 1 B   | 1 byte     | 4 B    | 4 bytes    | N bytes | 4 bytes  |
    | b"RT"   | 0x01    | u8    | u8         | u32    | u32        | bytes   | u32      |
    +---------+---------+-------+------------+--------+------------+---------+----------+

Total frame length = HEADER_SIZE (13) + N + TRAILER_SIZE (4) = 17 + N bytes.
Adler-32 is computed over (header || payload) and masked to 32-bit unsigned.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

MAGIC: bytes = b"RT"
PROTOCOL_VERSION: int = 1
HEADER_FMT: str = "!2sBBBII"
TRAILER_FMT: str = "!I"
HEADER_SIZE: int = struct.calcsize(HEADER_FMT)  # 13 bytes
TRAILER_SIZE: int = struct.calcsize(TRAILER_FMT)  # 4 bytes
MIN_FRAME_SIZE: int = HEADER_SIZE + TRAILER_SIZE  # 17 bytes
DEFAULT_MAX_PAYLOAD_SIZE: int = 65_536
MAX_U8: int = 0xFF
MAX_U32: int = 0xFFFFFFFF


class FrameCodecError(Exception):
    """Base error for all RT v1 binary frame codec failures."""


class InvalidMagicError(FrameCodecError):
    """Raised when the 2-byte magic header is not b'RT'."""


class UnsupportedVersionError(FrameCodecError):
    """Raised when the protocol version byte is not 1."""


class TruncatedFrameError(FrameCodecError):
    """Raised when input bytes are shorter than required for a complete frame."""


class TrailingBytesError(FrameCodecError):
    """Raised by strict decode() when unconsumed bytes follow a valid frame."""


class PayloadTooLargeError(FrameCodecError):
    """Raised when payload length exceeds the codec's configured maximum."""


class ChecksumMismatchError(FrameCodecError):
    """Raised when the Adler-32 trailer does not match header + payload."""


class InvalidFieldError(FrameCodecError):
    """Raised when frame header fields or payload types are out of domain."""


@dataclass(frozen=True)
class Frame:
    """Immutable RT v1 protocol frame."""

    frame_type: int
    payload: bytes
    seq: int = 0
    flags: int = 0
    version: int = PROTOCOL_VERSION


def _validate_uint(value: int, max_val: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidFieldError(f"{name} must be an integer, got {type(value).__name__}")
    if value < 0 or value > max_val:
        raise InvalidFieldError(f"{name} must be in [0, {max_val}], got {value}")
    return value


class VerifiedFrameCodec:
    """Deterministic, total, integrity-checked RT v1 binary frame encoder/decoder."""

    __slots__ = ("_max_payload_size",)

    def __init__(self, max_payload_size: int = DEFAULT_MAX_PAYLOAD_SIZE) -> None:
        _validate_uint(max_payload_size, MAX_U32 - MIN_FRAME_SIZE, "max_payload_size")
        self._max_payload_size = max_payload_size

    @property
    def max_payload_size(self) -> int:
        return self._max_payload_size

    def encode(self, frame: Frame) -> bytes:
        """Encode a validated Frame into an RT v1 wire packet with Adler-32 trailer."""
        if not isinstance(frame, Frame):
            raise InvalidFieldError(f"Expected Frame instance, got {type(frame).__name__}")

        version = _validate_uint(frame.version, MAX_U8, "version")
        if version != PROTOCOL_VERSION:
            raise UnsupportedVersionError(
                f"Unsupported RT protocol version {version}; expected {PROTOCOL_VERSION}"
            )
        flags = _validate_uint(frame.flags, MAX_U8, "flags")
        frame_type = _validate_uint(frame.frame_type, MAX_U8, "frame_type")
        seq = _validate_uint(frame.seq, MAX_U32, "seq")

        if not isinstance(frame.payload, (bytes, bytearray, memoryview)):
            raise InvalidFieldError(
                f"payload must be bytes-like, got {type(frame.payload).__name__}"
            )
        payload = bytes(frame.payload)
        payload_len = len(payload)
        if payload_len > self._max_payload_size:
            raise PayloadTooLargeError(
                f"Payload length {payload_len} exceeds max_payload_size {self._max_payload_size}"
            )

        header = struct.pack(
            HEADER_FMT, MAGIC, version, flags, frame_type, seq, payload_len
        )
        body = header + payload
        checksum = zlib.adler32(body) & MAX_U32
        trailer = struct.pack(TRAILER_FMT, checksum)
        return body + trailer

    def decode_prefix(self, data: bytes | bytearray | memoryview) -> tuple[Frame, int]:
        """Decode one RT v1 frame from the start of `data`, returning (frame, consumed_bytes)."""
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise InvalidFieldError(
                f"Input buffer must be bytes-like, got {type(data).__name__}"
            )
        buf = bytes(data)
        buf_len = len(buf)

        if buf_len < HEADER_SIZE:
            raise TruncatedFrameError(
                f"Buffer too short for RT v1 header: {buf_len} < {HEADER_SIZE}"
            )

        magic, version, flags, frame_type, seq, payload_len = struct.unpack_from(
            HEADER_FMT, buf, 0
        )

        if magic != MAGIC:
            raise InvalidMagicError(f"Invalid magic bytes {magic!r}; expected {MAGIC!r}")
        if version != PROTOCOL_VERSION:
            raise UnsupportedVersionError(
                f"Unsupported RT protocol version {version}; expected {PROTOCOL_VERSION}"
            )
        if payload_len > self._max_payload_size:
            raise PayloadTooLargeError(
                f"Declared payload length {payload_len} exceeds max_payload_size {self._max_payload_size}"
            )

        expected_total = HEADER_SIZE + payload_len + TRAILER_SIZE
        if buf_len < expected_total:
            raise TruncatedFrameError(
                f"Truncated frame: need {expected_total} bytes, got {buf_len}"
            )

        payload_end = HEADER_SIZE + payload_len
        body = buf[:payload_end]
        (received_checksum,) = struct.unpack_from(TRAILER_FMT, buf, payload_end)
        computed_checksum = zlib.adler32(body) & MAX_U32

        if received_checksum != computed_checksum:
            raise ChecksumMismatchError(
                f"Adler-32 mismatch: received 0x{received_checksum:08x}, "
                f"computed 0x{computed_checksum:08x}"
            )

        payload = buf[HEADER_SIZE:payload_end]
        frame = Frame(
            frame_type=frame_type,
            payload=payload,
            seq=seq,
            flags=flags,
            version=version,
        )
        return frame, expected_total

    def decode(self, data: bytes | bytearray | memoryview) -> Frame:
        """Strictly decode a single RT v1 frame, rejecting any trailing bytes."""
        frame, consumed = self.decode_prefix(data)
        total_len = len(data)
        if consumed != total_len:
            raise TrailingBytesError(
                f"Unexpected {total_len - consumed} trailing byte(s) after RT v1 frame"
            )
        return frame

    def decode_stream(self, data: bytes | bytearray | memoryview) -> list[Frame]:
        """Decode zero or more concatenated RT v1 frames from a byte stream."""
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise InvalidFieldError(
                f"Input stream must be bytes-like, got {type(data).__name__}"
            )
        buf = memoryview(data)
        offset = 0
        total = len(buf)
        frames: list[Frame] = []
        while offset < total:
            frame, consumed = self.decode_prefix(buf[offset:])
            frames.append(frame)
            offset += consumed
        return frames
