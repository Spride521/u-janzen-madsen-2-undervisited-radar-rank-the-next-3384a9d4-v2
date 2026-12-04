# Undervisited Radar

[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/Spride521/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4-v2/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/Spride521/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4-v2/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![bounty](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Rank the next Roblox breakout from a snapshot of game records. Reads one
snapshot JSON and writes the up-to-10 game ids most likely to pass 100,000
visits within 30 days.

## Usage

```sh
python3 main.py            # reads /input/<id>.in, writes /output/<id>.out
python3 main.py in.json out.json
```

## Method

Pure Python 3.13 stdlib, deterministic, no network, no clock.

- **level** — median of the last 7 live days (robust to one-day spikes).
- **slope** — log-linear growth rate over live days only (pre-release zeros
  would fake a launch ramp); with 10+ live days the recent half weighs 0.75.
- **spike-decay trap** — a game whose biggest recent day is over 3x its
  median level and whose last day already fell below half that peak is
  excluded.
- **30-day projection** — daily visits grow at the fitted rate (capped at
  +15%/day, floored at -5%/day for established games, -15%/day for new
  ones) for 15 days (8 for new games), then stay flat; the total is
  compared with the visits still needed to reach 100,000.
- **week calibration** — the platform drift (median log-slope of established
  games) lowers the bar in fast weeks and caps picks in slow ones; in a
  clearly dead week the answer is the empty list.
- **new games** (≤7 days old) take at most 2 slots, filled only after
  established picks.

## Practice results (kit checker)

| case | score | case | score |
|------|-------|------|-------|
| ex1  | 1.000 | p07  | 0.612 |
| p01  | 0.613 | p08  | 0.688 |
| p02  | 0.613 | p09  | 0.430 |
| p03  | 0.586 | p10  | 1.000 |
| p04  | 0.485 | p11  | 1.000 |
| p05  | 0.454 | p12  | 1.000 |
| p06  | 0.381 |      |       |

Total 8.86/13, 12/13 above the 0.4 bar. p06 is the known unpredictable
case (breakouts flat at snapshot time plus new-game lottery).
