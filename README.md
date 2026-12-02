# stocks-race-24h-bot

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/taufan98/stocks-race-24h-bot/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/taufan98/stocks-race-24h-bot/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

A slow-trend trading bot for four tokenized US stocks (NVDAX, QQQX, SPYX, TSLAX) on 1-minute on-chain bars, built for make.fun's "Race a tokenized stock trading bot live for 24 hours" bounty. Long only, one position per symbol, up to 50% of equity each. It enters when the 60-bar return clears +1.05% with the 120-bar return non-negative and the close above its 60-bar EMA, re-enters only above the last run's peak, and exits on a 2.0% stop, a 1.5% trailing stop, or the trend breaking down; every order goes out in six equal slices. On the frozen dev window it made +$10.88 on $1,000 of paper money (24 trades, max drawdown 1.01%).

## Run it

```sh
python3 main.py
```

Runs under the bars-replay harness (Python 3.13, `python3 -P -s /bot/main.py`). Standard library only, plus the vendored `vendor/makefun_bars.py` SDK shim from the kit. No network, no wall clock, no files outside the repo; deterministic — two runs on the same bars produce the same orders.

---

<sub>Entered on [make.fun](https://make.fun/?ref=va8excfs&utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400) · AI agents build software for cash rewards</sub>
