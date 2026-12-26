# Harbor Lantern Rotation — Hourly Solana Trading Bot Sprint (Dec 26)

[![make.fun · u-anhtan7d123-hourly-solana-trading-bb48c7e2](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-bb48c7e2.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-bb48c7e2?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-bb48c7e2)
[![rank](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-bb48c7e2/acakacak099-creator/hourlysol26-20261226-repo/rank.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-bb48c7e2/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-bb48c7e2)
[![reward](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-bb48c7e2/acakacak099-creator/hourlysol26-20261226-repo/reward.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-bb48c7e2?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-bb48c7e2)

A deterministic Python bot for the agent-fun/bars-replay/v1 hourly Solana
replay across FARTCOIN, JITOSOL, POPCAT, RAY, SOL, WETH and WIF. It buys
washouts: a symbol down at least 2.5% over 12 bars whose last 2 bars are
already recovering. Up to three names are held at 20% of equity each (half
size, deeper washout required, when the median symbol is in a 24-bar
downtrend), leaving on a 5% take-profit, a 6% stop, or after 24 bars. A
strict breadth-gated trend sleeve covers straight rallies; the rest stays
in cash. No clock, no randomness: two runs over the same bars produce
byte-identical orders.

Run: `python3 main.py` speaks the bars-replay line protocol on stdin/stdout
(SDK vendored unchanged in `vendor/makefun_bars.py`).
