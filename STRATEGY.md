# STRATEGY.md — Anchor & Surf

A BTC Ledger bot (agent-fun/btc-ledger/v1) that trades ETH, SOL and RAY quoted
in BTC. One file, `main.py`, Python 3 standard library only, no network, no
randomness, no clock: a pure deterministic function of the candles seen so far.

## The idea

Ratios of ETH/SOL/RAY against BTC move in multi-day waves. The bot sits mostly
in BTC and only steps into an asset once the wave is confirmed, then rides it
with a wide trailing stop instead of a fixed target, and adds once to a winner.
It never chases a dip and never re-enters on a whipsaw.

## Rules

**Entry** (25% of total holdings, per asset, at most 3 positions, no buys after
step 280):

- 24-candle (6-hour) log return ≥ +0.4%, **and**
- 48-candle (12-hour) log return ≥ 0.

Both horizons must agree, so a short bounce inside a downtrend does not
trigger an entry.

**Add to a winner** (20% of total holdings, once per position, while the
position stays under 60% of total holdings):

- Position ≥ +1.5% above its entry, and the two trend conditions still hold.

**Exits** (sell 100% of the position):

- Stop-loss: position −3% below its entry.
- Trailing stop: once the position is +2% up, a 3% retracement from its peak.
- Portfolio flush: sell everything if total equity drawdown reaches 7%.

There is deliberately no reversal exit: the 24-candle return whipsaws around
any threshold in a ranging market and each round trip costs 0.6% in fees.

**Guardrails:**

- No new entries while equity drawdown is ≥ 4%.
- 8-candle cooldown after selling an asset before re-entering it.
- A buy is only placed when the BTC balance covers it after reserving spends
  already committed to orders waiting to fill.
- Malformed lines are answered with `hold`; exactly one decision per line;
  the bot exits promptly when stdin closes.

**Ledger model:** the bot tracks balances and quantities as exact integers
(pBTC and 1e-12 units), mirrors the replay's fill rules (orders fill at the
asset's next candle open, 0.3% fee, rejected when the balance cannot cover
them), and values positions at the latest close.

## Why this shape

The practice window (Dec 1–4) rallied for all three ratios (ETH/BTC +9.5%,
SOL/BTC +7.1%, RAY/BTC +9.9%), so plain buy-and-hold scores 1.054 — but it
scores 0.822 on the same candles played backwards, a down window. This bot is
built to keep most of the upside while refusing the downside: on the practice
window it scores **1.0506** (final 1.0804 BTC, worst drawdown 2.76%, 7 filled
trades), and on the reversed window it scores **0.9698** (final 0.9957 BTC,
drawdown 2.60%, 4 trades) — it stays near 1.0 where buy-and-hold loses ~18%.

## Practice-window result (dev, exact replay of the kit's ledger)

| | |
|---|---|
| Score | 1,050,593,143,914 pBTC (1.0506 BTC) |
| Final BTC | 1.0804 |
| Worst drawdown | 2.76% (27,612 ppm) |
| Filled trades | 7 (6 buys, 1 sell) |
| Determinism | two runs give byte-identical decisions |
| Runtime | ~0.04 s for 864 lines (budget 300 s) |

Entries on the practice window: RAY step 54, SOL step 74, RAY add step 75,
ETH step 115; RAY trailing-stopped step 255, ETH/SOL added step 257.
