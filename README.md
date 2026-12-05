# Anchor & Surf — BTC Ledger bot

![BTC Ledger](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)
![Rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Auuuaa/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-entry/rank.svg)
![Reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Auuuaa/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-entry/reward.svg)

A paper-money BTC bot for the [BTC Ledger](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) bounty: it trades ETH, SOL and RAY quoted in BTC, starting from 1 BTC, and tries to finish with the most BTC after the worst drawdown is taken off.

**How it works:** it sits in BTC until both a 6-hour and a 12-hour trend point
up for an asset, enters with 25% of holdings, adds 20% once to a winner, and
protects the ride with a 3% stop-loss and a 3% trailing stop. No dip-chasing,
no reversal whipsaws. Full rules in [STRATEGY.md](STRATEGY.md).

**Dev result (practice window Dec 1–4, exact replay):** score 1.0506 BTC,
final 1.0804 BTC, worst drawdown 2.76%, 7 filled trades, deterministic across
two runs.

Run it with:

```sh
python3 main.py
```

One JSON candle per line on stdin, one JSON decision per line on stdout.
Python 3 standard library only — nothing to install.

Referral: `j8zsssgk`
