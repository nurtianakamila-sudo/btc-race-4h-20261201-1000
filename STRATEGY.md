# Strategy note — BTC scalp-race bot

Long-only cbBTC/USDC scalper on 1-minute bars, $1,000 paper, built for a race
that ranks bots making at least 20 trades of $100 or more on a 4-hour window.

## What the dev window looks like

The frozen 24h dev window (1,440 bars, BTC $59,207 -> $60,926, +2.90%) is
far more active than the previous week's window: every 240-bar block has a
135–224 bps range and drifts between −23 and +174 bps, with a median 1-minute
move of 3.2 bps and 169 flat bars. A full-size round trip costs ~26 bps in
fees (4 bps), slippage (2 bps) and pool impact, so a trade has to catch a move
wider than that. The house baselines prove naive frequency loses here:
ema-cross makes 56 trades and loses $74.32; rsi-bollinger makes 14 trades and
loses $13.57; only buy-and-hold (+$25.32, 1 trade) and momentum (+$19.38,
1 trade) clear the gate.

## The design

A mean-reversion ladder around the 30-bar mean of closes, in $100 slices
(the minimum notional, so pool impact stays near 1 bp a leg):

- Core: buy $300 on the first bar, never sold. It keeps the bot in the drift
  and guarantees the bot is never flat while waiting for a signal.
- Buy one slice when the close is 20 bps or more below the mean, a second
  slice at 60 bps or more below. The 20 bps bar is high enough to stay out of
  the noise: a 15 bps buy threshold earns less (+$21.18) on the same window.
- Sell one slice when the close is 30 bps or more above the mean, two slices
  at 50 bps or more above. Only the sleeve is sold, so the core is never
  touched. The asymmetry is deliberate: on this window the profitable exits
  sit further above the mean than the entries sit below it — symmetric 20/20
  bps thresholds earn less, and a 25 bps sell threshold earns much less
  (+$15.10).
- No fixed take-profit or stop: exits happen on the far side of the mean,
  which is what lets a sustained rally pay for the churn.
- All orders cap slippage at 100 bps from the latest close. A sell whose
  truncated quantity would be worth just under $100 is topped up until it is
  worth at least the $100 minimum, so it is never refused for
  below_min_notional. (Note: the harness values a sell against the latest
  close when deciding that check, not against the fill open — a gap-down open
  does not refuse a sell the close valued at $100 or more.)

## Why this threshold, and the trade-count trade-off

The dev gate only needs PnL > $0; the race's 20-trade bar is the binding
constraint, and it is decided on an unseen 240-bar window. No strategy can
guarantee 20 trades in a quiet block, so the design targets the active regime
instead: it makes 9–25 filled trades in every 240-bar block of the dev window
(100 on the full window) while keeping dev PnL at +$25.21. Neighbouring
thresholds all clear the gate too (N=20/Tb 20/40: +$23.19/94 trades; N=30/Tb
15/60: +$23.66/103; N=20/Tb 20/60: +$23.20/96), so the choice is a plateau,
not a knife-edge; the picked N=30, buy 20/60, sell 30/50 was chosen for the
best combination of gate margin, trade count and per-block trade count
(minimum 9 per block, the highest of the neighbours). A pace-based "force 20
trades" controller was considered and rejected: the bot cannot tell the
1440-bar dev window from the 240-bar race window without using the window's
absolute time, and forcing trades on the dev window would fail the gate.

## Dev window (24h, 1440 bars, protocol-level replay of the real main.py)

- Net PnL +$25.21 (dev gate passes), max drawdown 1.97%, 100 trades,
  fees $4.81, 0 orders rejected.
- Per-240-bar-block trades: [18, 25, 9, 18, 15, 15].
- Two runs of the real main.py produce byte-identical replies (deterministic),
  exit 0.

## Validation notes

- The fill math used for the replay was checked against the kit's own harness
  source (sim/bars/engine.ts) and reproduces the official `grade-local`
  buy-and-hold grade exactly (PnL +$25.315108, fees $0.810291, DD
  0.033054878). The same replay matches the fast backtester to $0.0003 on
  this bot, so the two agree.
- The kit's `grade-local --driver process` cannot run this Python bot on this
  machine (it needs a `python3.13` binary; only python3.12 is installed, and
  Docker is unavailable). The finisher should re-run `grade-local` where
  Python 3.13 exists; the score should match the replay to the micro-USDC.
- A copy of the previous build's protocol simulator initially valued sells
  for the below_min_notional check at the fill open; the harness source shows
  the check uses the latest close at decision time, so the simulator was
  corrected — the uncorrected version wrongly rejected 10 sells and
  understated PnL by $0.82.
