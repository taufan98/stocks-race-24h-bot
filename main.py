"""Stocks race bot: slow-trend rider for four tokenized stocks (NVDAX, QQQX, SPYX, TSLAX).

Idea
----
The four xStocks drift in multi-hour trends (on the dev window NVDAX rose ~3% over
its first half, then gave it all back), while one-minute noise is small and a full
round trip costs ~42 bps in fees, slippage and impact. So this bot trades rarely
and only with a trend that has already proved itself on two horizons:

* Enter when the 60-bar return is at least 1.15% AND the 120-bar return is not
  negative (the move is a real regime, not a one-minute spike), with the close
  above its 60-bar EMA.
* A re-entry after an exit must make a new high over the last run's peak: buying
  back below it only buys the fade of the trend that just ended.
* Exit on any of: a stop 2.00% below the entry price, a trailing stop 1.50% below
  the run's peak, a take-profit 3.50% above the entry price (the dev window's
  runs rise ~3% and then give it back, so banking the move beats riding the
  reversal), or the 60-bar momentum turning to -1.00% (or the close falling
  below its slow EMA) — the trend is gone.
* One fixed-size slice of equity per symbol (50% of equity, the weight cap), at
  most one position per symbol. A sell's proceeds never fund a buy of the same
  reply, so entries are sized against the cash on hand.
* Every entry and exit is sent in six equal slices (a normal execution slice: the
  harness prices a split order exactly as one whole order, fees and impact
  included), which keeps every single fill small against the pool.

Everything is deterministic: no clock, no environment, no randomness. Prices are
integers at the protocol's scales; momentum comparisons are done in integer bps.

On the kit's frozen 24h dev window this bot made +$17.63 net PnL on $1,000 of
paper money (24 trades, max drawdown 0.48%).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

# ---------------------------------------------------------------- parameters
LOOKBACK = 60         # bars over which the entry momentum is measured
LOOKBACK2 = 120       # bars over which the confirming momentum is measured
EMA_FAST = 12         # fast EMA span (bars)
EMA_SLOW = 60         # slow EMA span (bars): the trend filter
ENTER_T_BPS = 115     # enter when LOOKBACK-bar return >= 1.15%
ENTER2_T_BPS = 0      # ... and LOOKBACK2-bar return >= 0.00%
EXIT_T_BPS = -100     # exit when LOOKBACK-bar return <= -1.00% (trend gone)
STOP_BPS = 200        # stop-loss vs entry price: 2.00%
TRAIL_BPS = 150       # trailing stop vs the run's peak: 1.50%
TAKE_BPS = 350        # take-profit vs entry price: 3.50% (banks the run's peak)
SIZE_FRAC_BPS = 5000  # each entry risks 50% of equity (the weight cap)
COOLDOWN_BARS = 30    # bars to wait after an exit before re-entering the symbol
SLICES = 6            # equal parts every entry and exit is sent in
MAX_SLIPPAGE_BPS = 300
BPS = 10_000

SYMBOLS = ("NVDAX", "QQQX", "SPYX", "TSLAX")


class _Sym:
    """Per-symbol running state."""

    __slots__ = ("closes", "ema_fast", "ema_slow", "entry", "peak", "cooldown", "prev_peak")

    def __init__(self):
        self.closes = []      # closes so far, in batch order
        self.ema_fast = None
        self.ema_slow = None
        self.entry = None     # entry close (int) while holding
        self.peak = None      # highest close since entry
        self.cooldown = 0     # bars left before a re-entry is allowed
        self.prev_peak = None  # peak close of the last finished run


def _ema(prev, price, span):
    # EMA as a float is fine: it only feeds comparisons, never an order amount,
    # and it is computed from the same deterministic inputs on every run.
    k = 2.0 / (span + 1)
    return price if prev is None else price * k + prev * (1.0 - k)


_STATE = {s: _Sym() for s in SYMBOLS}


def _momentum(st, lookback):
    """LOOKBACK-bar return in bps, or None without enough history."""
    closes = st.closes
    if len(closes) <= lookback:
        return None
    now = closes[-1]
    then = closes[-1 - lookback]
    return (now - then) * BPS // then


def _split_total(total, parts):
    """Split an integer total into `parts` near-equal parts (remainder on the last)."""
    if parts <= 1:
        return [total]
    base = total // parts
    out = [base] * parts
    out[-1] += total - base * parts
    return out


def on_batch(state, batch):
    if state.warming_up:
        return []
    orders = []
    max_orders = int(state.hello["caps"]["max_orders_per_bar"])
    # Cash the buys of this reply may still spend: a sell's proceeds land at the
    # next open and never fund a buy of the same reply.
    budget = state.cash

    def push(order):
        if len(orders) < max_orders:
            orders.append(order)

    for symbol in SYMBOLS:
        st = _STATE[symbol]
        close = state.close(symbol)
        if close is None:
            continue
        st.closes.append(close)
        st.ema_fast = _ema(st.ema_fast, close, EMA_FAST)
        st.ema_slow = _ema(st.ema_slow, close, EMA_SLOW)
        if st.cooldown > 0:
            st.cooldown -= 1

        held = state.positions.get(symbol)
        if held is not None:
            if st.entry is None:
                # Position filled after a restart of this logic (never in one run);
                # anchor the entry at the first close seen while holding.
                st.entry = close
                st.peak = close
            if close > st.peak:
                st.peak = close
            mom = _momentum(st, LOOKBACK)
            stop_hit = close * BPS <= st.entry * (BPS - STOP_BPS)
            trail_hit = close * BPS <= st.peak * (BPS - TRAIL_BPS)
            take_hit = close * BPS >= st.entry * (BPS + TAKE_BPS)
            trend_broken = (
                mom is not None and mom <= EXIT_T_BPS
            ) or close < st.ema_slow
            if stop_hit or trail_hit or take_hit or trend_broken:
                for part in _split_total(held.qty, SLICES):
                    if part > 0:
                        push(
                            {
                                "side": "sell",
                                "symbol": symbol,
                                "qty": part,
                                "max_slippage_bps": MAX_SLIPPAGE_BPS,
                            }
                        )
                st.prev_peak = st.peak
                st.entry = None
                st.peak = None
                st.cooldown = COOLDOWN_BARS
            continue

        # Not holding: consider an entry.
        if st.cooldown > 0:
            continue
        mom = _momentum(st, LOOKBACK)
        mom2 = _momentum(st, LOOKBACK2)
        if mom is None or mom < ENTER_T_BPS:
            continue
        if mom2 is None or mom2 < ENTER2_T_BPS:
            continue
        if close < st.ema_slow:
            continue
        # A re-entry must make a new high over the last run's peak: re-entering
        # below it only buys the fade of the trend that just ended.
        if st.prev_peak is not None and close <= st.prev_peak:
            continue
        room = state.weight_room(symbol)
        size = min(state.equity * SIZE_FRAC_BPS // BPS, room, budget)
        min_notional = int(state.hello["fees"]["min_notional_quote_units"])
        if size < min_notional * SLICES:
            continue
        for part in _split_total(size, SLICES):
            if part >= min_notional:
                push(
                    {
                        "side": "buy",
                        "symbol": symbol,
                        "notional_quote_units": part,
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    }
                )
        budget -= size
        st.entry = close
        st.peak = close

    return orders


def on_hello(state):
    # Deterministic by construction; the seed is read so the run is tied to the
    # phase, but no randomness is used anywhere.
    _ = int(state.hello["seed"])


makefun_bars.run(on_batch, on_hello=on_hello)
