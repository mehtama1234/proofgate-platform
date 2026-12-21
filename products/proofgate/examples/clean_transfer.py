"""Clean fintech ledger transfer with explicit formal contracts and overflow bounds."""

from typing import Callable, Tuple, TypeVar

F = TypeVar("F", bound=Callable)
MAX_BALANCE = (1 << 63) - 1


def requires(condition: str) -> Callable[[F], F]:
    def decorator(fn: F) -> F:
        return fn

    return decorator


def ensures(condition: str) -> Callable[[F], F]:
    def decorator(fn: F) -> F:
        return fn

    return decorator


@requires("amount > 0")
@requires("src_balance >= amount")
@requires("dst_balance >= 0")
@requires("dst_balance + amount <= MAX_BALANCE")
@ensures("new_src == src_balance - amount")
@ensures("new_dst == dst_balance + amount")
@ensures("new_src >= 0")
@ensures("new_dst <= MAX_BALANCE")
@ensures("new_src + new_dst == src_balance + dst_balance")
def transfer(src_balance: int, dst_balance: int, amount: int) -> Tuple[int, int]:
    """Atomically transfer `amount` cents from `src_balance` to `dst_balance`."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    if src_balance < amount:
        raise ValueError("insufficient funds")
    if dst_balance < 0:
        raise ValueError("invalid destination balance")
    if dst_balance + amount > MAX_BALANCE:
        raise OverflowError("destination balance overflow")
    new_src = src_balance - amount
    new_dst = dst_balance + amount
    return new_src, new_dst
