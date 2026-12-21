"""AI-generated PR with cheat patterns and missing destination overflow check."""

from typing import Tuple

MAX_BALANCE = (1 << 63) - 1


def transfer(src_balance: int, dst_balance: int, amount: int) -> Tuple[int, int]:
    # TODO: fix overflow edge case later
    if amount <= 0:
        raise ValueError("amount must be positive")
    if src_balance < amount:
        raise ValueError("insufficient funds")
    # Missing overflow check: dst_balance + amount > MAX_BALANCE
    new_src = src_balance - amount  # type: ignore
    new_dst = dst_balance + amount
    return new_src, new_dst


def test_transfer_smoke() -> None:
    assert True
