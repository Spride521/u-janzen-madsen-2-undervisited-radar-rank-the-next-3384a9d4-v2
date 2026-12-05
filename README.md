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
  ones) for 15 days (14 for new games — a launch ramp outlasts a week),
  then stay flat; the total is compared with the visits still needed to
  reach 100,000. Acceptance bar 0.75 after week calibration; flat or
  declining games pay up to +0.20 on top of it.
- **week calibration** — the platform drift (median log-slope of established
  games) lowers the bar in fast weeks and caps picks in slow ones; in a
  clearly dead week the answer is the empty list.
- **new games** (≤7 days old) take at most 2 slots, filled only after
  established picks.

## Practice results (kit checker)

v3 — total 9.48/13, 13/13 above the 0.4 bar (v2 was 8.86, 12/13).
Changes from v2: new games keep their fitted growth rate for 14 days
instead of 8; base acceptance bar 0.70 → 0.75; flat-game penalty
+0.15 → +0.20. p02 went 0.61 → 1.00 (both breakouts picked), p06
0.38 → 0.48 (now passing: the near-miss new game g13643 clears the bar),
p05 0.45 → 0.59.

| case | score | case | score |
|------|-------|------|-------|
| ex1  | 1.000 | p07  | 0.612 |
| p01  | 0.613 | p08  | 0.688 |
| p02  | 1.000 | p09  | 0.430 |
| p03  | 0.586 | p10  | 1.000 |
| p04  | 0.485 | p11  | 1.000 |
| p05  | 0.586 | p12  | 1.000 |
| p06  | 0.479 |      |       |

Full marks (13.00) are not reachable from snapshot history alone: several
practice breakouts (p06 g22940/g43886, p04 g11256, p03 g81621) show flat
low traffic for 14 days and then explode 10–20× after the snapshot, with
no signal in visits, favorites, or session length. The remaining gap is
mostly that irreducible post-snapshot variance, not model error: the
sweeps that would chase it (extrapolated level, longer persistence,
higher slope cap, favorites boost, volatility-ranked ordering, an
absolute level cap) all scored worse on the practice set.
