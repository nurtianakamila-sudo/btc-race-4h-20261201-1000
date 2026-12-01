"""BTC scalp-race bot for make.fun's btc-race-4h-20261201-1000 bounty.

Long-only cbBTC/USDC scalper on 1-minute bars, $1,000 paper, speaking
agent-fun/bars-replay/v1 through the kit's Python shim (vendor/makefun_bars.py).

Idea: 1-minute BTC prices wiggle tens of basis points around their recent
mean while drifting. The bot holds a $300 core long from the first bar (never
sold) and trades the rest of the cash in $100 slices against the wiggle:
it buys a slice when the close sits clearly below the 20-bar mean of closes
and sells a slice of the sleeve when the close sits clearly above it, so a
round trip is only taken when the move is wide enough to pay the ~26 bps a
full-size round trip costs in fees, slippage and pool impact.

All arithmetic is integer and the bot reads no clock, no files and no network,
so two runs on the same bars produce the same replies.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"

# --- tuned constants (grid-searched on the frozen 24h dev window) ---
LOOKBACK = 30            # bars in the mean of closes
SLICE = 100_000_000      # $100 in quote units: the minimum buy notional
CORE = 300_000_000       # $300 core long, bought on the first bar, never sold
BUY_FIRST_BPS = 20       # buy 1 slice at this far below the mean (bps)
BUY_SECOND_BPS = 60      # buy a 2nd slice at this far below the mean (bps)
SELL_FIRST_BPS = 30      # sell 1 slice at this far above the mean (bps)
SELL_SECOND_BPS = 50     # sell a 2nd slice at this far above the mean (bps)
MAX_SLIP_BPS = 100       # slippage cap on every order, from the latest close

# Running state, kept in module globals so every callback sees the same bot.
_closes = []             # closes seen so far, ints, in bar order
_core_qty = None         # qty of the never-sold core long, once its buy fills


def _qty_for(amount, price):
    """Quantity of the symbol worth `amount` quote units at `price` (truncated)."""
    return amount * 10 ** (8 + 5) // (price * 10 ** 6)


def on_batch(state, batch):
    """Decide this bar's orders. Returns a list of order dicts (possibly empty)."""
    global _core_qty
    if state.warming_up:
        return []

    close = state.close(SYMBOL)
    if close is None:
        return []
    _closes.append(close)

    holding = state.positions.get(SYMBOL)
    qty = holding.qty if holding else 0

    # --- core: buy it once, on the first bar, and remember its quantity ---
    if _core_qty is None:
        if qty == 0:
            if state.cash < CORE:
                return []
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": CORE,
                     "max_slippage_bps": MAX_SLIP_BPS}]
        # The core buy filled: everything held right now is the core.
        _core_qty = qty

    if len(_closes) < LOOKBACK:
        return []

    mean = sum(_closes[-LOOKBACK:]) // LOOKBACK
    if mean <= 0:
        return []
    # Deviation of the close from the mean, in basis points (signed, floored).
    dev = (close - mean) * 10_000 // mean

    orders = []

    # --- sells first: only the sleeve (everything above the core) is sold ---
    sleeve = qty - _core_qty
    if sleeve > 0:
        slices = 0
        if dev >= SELL_FIRST_BPS:
            slices = 1
        if dev >= SELL_SECOND_BPS:
            slices = 2
        if slices:
            sleeve_value = state.value(SYMBOL, sleeve)
            amount = min(slices * SLICE, sleeve_value)
            if amount >= SLICE:
                sell_qty = min(_qty_for(amount, close), sleeve)
                # A $100 sell whose truncated quantity is worth $99.999999 is
                # refused for below_min_notional, so top the quantity up until
                # it is worth at least the $100 minimum.
                while (sell_qty < sleeve
                       and state.value(SYMBOL, sell_qty) < SLICE):
                    sell_qty += 1
                if sell_qty > 0 and state.value(SYMBOL, sell_qty) >= SLICE:
                    orders.append({"side": "sell", "symbol": SYMBOL,
                                   "qty": sell_qty,
                                   "max_slippage_bps": MAX_SLIP_BPS})

    # --- buys: one slice on a dip, a second on a deeper dip ---
    if state.cash >= SLICE:
        slices = 0
        if dev <= -BUY_FIRST_BPS:
            slices = 1
        if dev <= -BUY_SECOND_BPS:
            slices = 2
        if slices:
            amount = min(slices * SLICE, state.cash)
            if amount >= SLICE:
                orders.append({"side": "buy", "symbol": SYMBOL,
                               "notional_quote_units": amount,
                               "max_slippage_bps": MAX_SLIP_BPS})

    return orders


makefun_bars.run(on_batch)
