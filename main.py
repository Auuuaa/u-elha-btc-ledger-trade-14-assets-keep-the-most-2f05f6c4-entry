#!/usr/bin/env python3
"""Anchor & Surf — a BTC Ledger bot (agent-fun/btc-ledger/v1).

The idea: ETH, SOL and RAY quoted in BTC move in multi-day waves. The bot sits
mostly in BTC and only steps into an asset once both a 6-hour trend (24 candles)
and a 12-hour trend (48 candles) point up, then rides the wave with a wide
trailing stop instead of a fixed target, and adds once to a winner. A portfolio
drawdown guard stops new entries when equity sags and flushes everything on a
deep sag. Every threshold is round, few, and the same for all three assets —
nothing here is tuned to one window.

Protocol: one JSON candle per line on stdin, one JSON decision per line on
stdout, nothing else. The bot is a pure, deterministic function of the candles
it has seen: no randomness, no clock, no network, no floats in the ledger
itself (balances and quantities are exact integers in pBTC / 1e-12 units; only
the signal ratios use logarithms).

Ledger model the bot keeps (mirrors the replay rules exactly):
- A buy of N% spends floor(equity * N / 100) pBTC and fills at the asset's
  next candle open, less the 0.3% fee; a sell of N% sells that much of the
  position at the latest close (or the whole position) and fills the same way.
- An order decided on the last step, or whose asset has no candle at the next
  step, never fills. Fills are applied when the asset's next line arrives.
- Equity is the BTC balance plus every position at its latest close.
"""
import json
import math
import sys

STEP_MS = 900_000
PBTC = 10 ** 12
FEE_NUM = 9970
FEE_DEN = 10000

# --- strategy constants (round, shared by all three assets) ---
TREND_N = 24          # 6 hours of 15-minute candles
SLOW_N = 48           # 12 hours
ENTRY_RET = 0.004     # 24-candle log return needed to enter
SLOW_MIN = 0.0        # 48-candle log return must not be negative
STOP_LOSS = 0.03      # sell when the position is 3% under its entry
TRAIL_ARM = 0.02      # trailing stop only arms once the position is 2% up
TRAIL_DROP = 0.03     # sell on a 3% retracement from the position peak
BUY_PCT = 25          # percent of total holdings per entry
ADD_PCT = 20          # percent added once to a winning position
ADD_MIN_GAIN = 0.015  # winner must be 1.5% up before adding
ADD_MAX_SHARE = 60    # never let one asset pass 60% of total holdings
COOLDOWN_STEPS = 8    # candles to wait after selling an asset before re-entering
LAST_BUY_STEP = 280   # no new buys in the final stretch (no time to work)
DD_PAUSE = 0.04       # stop new entries past a 4% equity drawdown
DD_FLUSH = 0.07       # sell everything past a 7% equity drawdown
MAX_POSITIONS = 3

HOLD = {"action": "hold"}


def after_fee(x):
    return (x * FEE_NUM) // FEE_DEN


def value_of(qty, price):
    return (qty * price) // PBTC


class Asset:
    """One asset's view: price history, position, and any order awaiting fill."""

    __slots__ = ("closes", "qty", "entry", "peak", "pending", "last_sell", "added")

    def __init__(self):
        self.closes = []        # closes in pBTC, oldest first
        self.qty = 0            # quantity held, in 1e-12 units
        self.entry = 0          # volume-weighted entry price (pBTC)
        self.peak = 0           # highest close seen while holding
        self.pending = None     # (side, amount_pbtc, decided_step, qty) or None
        self.last_sell = -10 ** 9
        self.added = False      # a pyramid add already happened on this position

    def log_return(self, n):
        """Log return over the last n candles, or None if not enough history."""
        if len(self.closes) < n + 1:
            return None
        return math.log(self.closes[-1] / self.closes[-n - 1])


class Bot:
    def __init__(self):
        self.balance = PBTC      # BTC balance in pBTC
        self.peak_equity = PBTC
        self.step = -1           # index of the step being answered
        self.last_t = None
        self.assets = {}

    def asset(self, name):
        a = self.assets.get(name)
        if a is None:
            a = Asset()
            self.assets[name] = a
        return a

    def equity(self):
        total = self.balance
        for a in self.assets.values():
            if a.qty > 0 and a.closes:
                total += value_of(a.qty, a.closes[-1])
        return total

    def reserved_buys(self):
        """pBTC already committed to buy orders that have not filled yet."""
        total = 0
        for a in self.assets.values():
            if a.pending is not None and a.pending[0] == "buy":
                total += a.pending[1]
        return total

    def apply_fill(self, a, line):
        """Apply (or drop) this asset's pending order using the line's open."""
        pend = a.pending
        a.pending = None
        if pend is None:
            return
        side, amount, decided_step, qty = pend
        if self.step != decided_step + 1:
            return  # asset had no candle at the next step: order rejected
        if side == "buy":
            q = (after_fee(amount) * PBTC) // line["open"]
            if q <= 0:
                return  # zero-quantity fill rejected: balance untouched
            self.balance -= amount
            if a.qty == 0:
                a.entry = line["open"]
                a.peak = line["open"]
            else:
                total = a.qty + q
                a.entry = (a.qty * a.entry + q * line["open"]) // total
                a.peak = max(a.peak, line["open"])
            a.qty += q
        else:
            proceeds = after_fee(value_of(qty, line["open"]))
            self.balance += proceeds
            a.qty -= qty
            if a.qty <= 0:
                a.qty = 0
                a.added = False
                a.last_sell = self.step

    def decide(self, line):
        """One decision for one candle line."""
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        name, t, open_s, close_s = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if not isinstance(name, str) or type(t) is not int:
            return HOLD
        if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()
                and isinstance(close_s, str) and close_s.isascii() and close_s.isdigit()):
            return HOLD
        if len(open_s) > 20 or len(close_s) > 20:
            return HOLD
        open_p, close_p = int(open_s), int(close_s)
        if open_p <= 0 or close_p <= 0:
            return HOLD
        if self.last_t is None or t != self.last_t:
            self.step += 1
            self.last_t = t
        a = self.asset(name)
        self.apply_fill(a, {"open": open_p})
        a.closes.append(close_p)
        if a.qty > 0 and close_p > a.peak:
            a.peak = close_p

        eq = self.equity()
        if eq > self.peak_equity:
            self.peak_equity = eq
        drawdown = 1 - eq / self.peak_equity
        ret24 = a.log_return(TREND_N)
        ret48 = a.log_return(SLOW_N)

        # --- exits first: stop-loss, trailing stop, portfolio flush ---
        # No reversal exit on purpose: the 24-candle return whipsaws around
        # any threshold in a ranging market and the round trips cost fees.
        if a.qty > 0:
            gain = close_p / a.entry - 1
            retrace = 1 - close_p / a.peak
            if (gain <= -STOP_LOSS
                    or (gain >= TRAIL_ARM and retrace >= TRAIL_DROP)
                    or drawdown >= DD_FLUSH):
                a.pending = ("sell", 0, self.step, a.qty)
                return {"action": "sell", "pct": 100}
            # --- add once to a winner while the trend still holds ---
            invested = value_of(a.qty, close_p)
            if (not a.added and gain >= ADD_MIN_GAIN and ret24 is not None and ret24 >= ENTRY_RET
                    and (ret48 is None or ret48 >= SLOW_MIN)
                    and invested * 100 // max(eq, 1) < ADD_MAX_SHARE
                    and self.step <= LAST_BUY_STEP):
                spend = (eq * ADD_PCT) // 100
                if spend <= self.balance - self.reserved_buys():
                    a.pending = ("buy", spend, self.step, 0)
                    a.added = True
                    return {"action": "buy", "pct": ADD_PCT}
            return HOLD

        # --- entries: trend confirmed on both horizons, with guardrails ---
        if self.step > LAST_BUY_STEP or drawdown >= DD_PAUSE:
            return HOLD
        if len([x for x in self.assets.values() if x.qty > 0]) >= MAX_POSITIONS:
            return HOLD
        if self.step - a.last_sell < COOLDOWN_STEPS:
            return HOLD
        if ret24 is None or ret48 is None:
            return HOLD
        if ret24 >= ENTRY_RET and ret48 >= SLOW_MIN:
            spend = (eq * BUY_PCT) // 100
            if spend <= self.balance - self.reserved_buys():
                a.pending = ("buy", spend, self.step, 0)
                return {"action": "buy", "pct": BUY_PCT}
        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
