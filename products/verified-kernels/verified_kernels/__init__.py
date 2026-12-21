"""Verified Micro-Kernels SDK — Drop-In Mathematically Verified Building Blocks."""

from .codec import (
    DEFAULT_MAX_PAYLOAD_SIZE,
    HEADER_SIZE,
    MAGIC,
    MIN_FRAME_SIZE,
    PROTOCOL_VERSION,
    TRAILER_SIZE,
    ChecksumMismatchError,
    Frame,
    FrameCodecError,
    InvalidFieldError,
    InvalidMagicError,
    PayloadTooLargeError,
    TrailingBytesError,
    TruncatedFrameError,
    UnsupportedVersionError,
    VerifiedFrameCodec,
)
from .escrow import (
    MAX_U64,
    DeadlineViolationError,
    DoubleEntryEscrow,
    EscrowError,
    EscrowState,
    InsufficientFundsError,
    InvalidStateTransitionError,
    LedgerEntry,
    UnauthorizedActorError,
    ValueBoundsError,
)
from .ringbuf import (
    BoundedRingBuffer,
    BufferEmptyError,
    BufferFullError,
    InvalidCapacityError,
    RingBufferError,
)

__version__ = "1.0.0"

__all__ = [
    "__version__",
    # Escrow kernel
    "MAX_U64",
    "DoubleEntryEscrow",
    "EscrowState",
    "LedgerEntry",
    "EscrowError",
    "UnauthorizedActorError",
    "InvalidStateTransitionError",
    "InsufficientFundsError",
    "DeadlineViolationError",
    "ValueBoundsError",
    # Frame codec kernel
    "MAGIC",
    "PROTOCOL_VERSION",
    "HEADER_SIZE",
    "TRAILER_SIZE",
    "MIN_FRAME_SIZE",
    "DEFAULT_MAX_PAYLOAD_SIZE",
    "Frame",
    "VerifiedFrameCodec",
    "FrameCodecError",
    "InvalidMagicError",
    "UnsupportedVersionError",
    "TruncatedFrameError",
    "TrailingBytesError",
    "PayloadTooLargeError",
    "ChecksumMismatchError",
    "InvalidFieldError",
    # Ring buffer kernel
    "BoundedRingBuffer",
    "RingBufferError",
    "BufferFullError",
    "BufferEmptyError",
    "InvalidCapacityError",
]
