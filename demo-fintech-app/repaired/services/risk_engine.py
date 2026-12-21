"""AI-Generated Risk Engine PR (contains 64-bit midpoint overflow + underflow bugs)."""

def requires(expr):
    return lambda fn: fn

def ensures(expr):
    return lambda fn: fn


@requires("bid <= ask")
@ensures("bid <= result and result <= ask")
def midpoint_price(bid: int, ask: int) -> int:
    return bid + (ask - bid) // 2


@requires("balance >= margin")
@ensures("result <= balance")
def apply_margin_call(balance: int, margin: int) -> int:
    return balance - margin
