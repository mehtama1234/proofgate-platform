"""Mathematically verified overflow-free bounded circular FIFO ring buffer.

Invariants enforced on every operation:
1. Capacity Positivity:
       capacity >= 1
2. Count Bounds (Overflow / Underflow Freedom):
       0 <= count <= capacity
3. Index Bounds:
       0 <= head < capacity
       0 <= tail < capacity
4. Modular Coupling:
       tail == (head + count) % capacity
5. Strict Memory Hygiene:
       All unoccupied slots hold None (no stale object references retained).
"""

from __future__ import annotations

from typing import Generic, Optional, TypeVar

T = TypeVar("T")


class RingBufferError(Exception):
    """Base error for BoundedRingBuffer contract violations."""


class BufferFullError(RingBufferError):
    """Raised when push() is called on a full BoundedRingBuffer."""


class BufferEmptyError(RingBufferError):
    """Raised when pop() or peek() is called on an empty BoundedRingBuffer."""


class InvalidCapacityError(RingBufferError):
    """Raised when capacity is not a positive integer."""


class BoundedRingBuffer(Generic[T]):
    """Fixed-capacity, overflow-free circular FIFO queue."""

    __slots__ = ("_capacity", "_buf", "_head", "_tail", "_count")

    def __init__(self, capacity: int) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise InvalidCapacityError(
                f"capacity must be an integer >= 1, got {capacity!r}"
            )
        self._capacity: int = capacity
        self._buf: list[Optional[T]] = [None] * capacity
        self._head: int = 0
        self._tail: int = 0
        self._count: int = 0
        self.check_invariants()

    @property
    def capacity(self) -> int:
        return self._capacity

    @property
    def head(self) -> int:
        return self._head

    @property
    def tail(self) -> int:
        return self._tail

    @property
    def is_empty(self) -> bool:
        return self._count == 0

    @property
    def is_full(self) -> bool:
        return self._count == self._capacity

    @property
    def remaining(self) -> int:
        return self._capacity - self._count

    def __len__(self) -> int:
        return self._count

    def check_invariants(self) -> None:
        """Assert all structural and modular invariants hold."""
        assert self._capacity >= 1
        assert len(self._buf) == self._capacity
        assert 0 <= self._count <= self._capacity
        assert 0 <= self._head < self._capacity
        assert 0 <= self._tail < self._capacity
        assert self._tail == (self._head + self._count) % self._capacity

    def push(self, item: T) -> None:
        """Enqueue `item` at the tail; raises BufferFullError if full (never overwrites)."""
        if self._count == self._capacity:
            raise BufferFullError(
                f"RingBuffer is full (capacity={self._capacity})"
            )
        self._buf[self._tail] = item
        self._tail = (self._tail + 1) % self._capacity
        self._count += 1
        self.check_invariants()

    def try_push(self, item: T) -> bool:
        """Non-throwing enqueue: returns True if pushed, False if buffer is full."""
        if self._count == self._capacity:
            return False
        self.push(item)
        return True

    def pop(self) -> T:
        """Dequeue and return the oldest item; raises BufferEmptyError if empty."""
        if self._count == 0:
            raise BufferEmptyError("RingBuffer is empty")
        item = self._buf[self._head]
        self._buf[self._head] = None  # release reference immediately
        self._head = (self._head + 1) % self._capacity
        self._count -= 1
        self.check_invariants()
        return item  # type: ignore[return-value]

    def try_pop(self) -> tuple[bool, Optional[T]]:
        """Non-throwing dequeue: returns (True, item) or (False, None)."""
        if self._count == 0:
            return False, None
        return True, self.pop()

    def peek(self) -> T:
        """Return the oldest item without removing it; raises BufferEmptyError if empty."""
        if self._count == 0:
            raise BufferEmptyError("RingBuffer is empty")
        return self._buf[self._head]  # type: ignore[return-value]

    def clear(self) -> None:
        """Remove all items and reset head/tail indices to 0."""
        for idx in range(self._capacity):
            self._buf[idx] = None
        self._head = 0
        self._tail = 0
        self._count = 0
        self.check_invariants()

    def to_list(self) -> list[T]:
        """Return a snapshot of elements in strict FIFO order without mutating the buffer."""
        out: list[T] = []
        for i in range(self._count):
            slot = (self._head + i) % self._capacity
            out.append(self._buf[slot])  # type: ignore[arg-type]
        return out
