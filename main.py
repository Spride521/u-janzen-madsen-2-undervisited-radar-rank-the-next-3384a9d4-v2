"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot (JSON: {"snapshot_date": ..., "games": [...]}) from a file
and writes {"ranked": [game ids]} to a file. Only games with visits < 25,000
are eligible; a breakout is an eligible game whose visits reach 100,000
within 30 days after the snapshot.

Usage (grader):  python3 main.py            (reads /input/<id>.in, writes /output/<id>.out)
Local:           python3 main.py <in> <out>

Method (tuned on the 12 public practice snapshots):
  * level = median of the last 7 live days (robust to one-day spikes).
  * slope = log-linear growth rate over the live days only: pre-release
    zeros would fake a launch ramp. With 10+ live days the two halves are
    fitted separately and the recent half weighs 0.75, the early half 0.25;
    a sustained step between the halves adds a bounded slope floor (at
    most +0.05/day), because neither half's own slope sees the step.
  * spike-decay trap: a game whose biggest recent day is over 3x its median
    level and whose last day has already fallen below half that peak is
    excluded (a one-day spike that is fading, not growth).
  * projection: daily visits grow at the fitted rate (capped at +15%/day,
    floored at -5%/day for established games, -15%/day for new ones) for
    15 days (14 for games with <= 7 live days), then stay flat; the 30-day
    total is compared with the visits still needed to reach 100,000. A new
    game's launch ramp lasts longer than a week: 8 days of persistence
    clipped new games just as they took off, so v3 gives them 14.
  * week calibration: the platform drift (median log-slope of established
    games) lowers the acceptance bar in fast weeks and caps the number of
    picks in slow ones; drift shrinks toward zero when few games
    contribute, so one game cannot set the week's bar. The acceptance bar
    itself is slope-aware: flat or declining games pay up to +0.20, so a
    flat game must project much closer to the target than a growing one.
    The bar itself is 0.75 after week calibration: the drift adjustment
    already lowers it in fast weeks, so the base bar stays strict.
    In a clearly dead week (drift < -0.015 and no candidate scores above
    1.2) the answer is the empty list, because any pick scores 0 on a
    no-breakout week.
  * at most 2 picks are brand-new games (<= 7 live days): their launches
    are a lottery, so they only fill the last slots, after established picks.

Deterministic: no randomness, no network, no clock. Pure stdlib.
"""
import json
import math
import os
import statistics
import sys

VISITS_CAP = 25000
TARGET = 100000
R_CAP = 0.15
DUR = 15          # days the fitted growth rate persists (established games)
DUR_NEW = 14        # ... and for brand-new games (<= 7 live days): a launch
                    # ramp outlasts a week, so new games keep their fitted
                    # rate as long as established ones do (v3)
THR = 0.75        # minimum projected/needed ratio to pick
FLAT_PENALTY = 0.20  # extra bar for flat/declining games (see game_score)
NEW_MAX = 2       # at most this many brand-new games among the picks
GATE_DRIFT = -0.015
GATE_SCORE = 1.2


def log_slope(vals):
    """OLS slope of log(max(v, 1)) on the day index."""
    n = len(vals)
    if n < 2:
        return 0.0
    xs = list(range(n))
    ys = [math.log(v if v > 1 else 1) for v in vals]
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def _is_int(v, limit):
    """True for a real (non-bool) integer within 0..limit.

    JSON floats are rejected even when integral: the snapshot contract
    promises integer counts, and silently truncating a float (or
    overflowing a float conversion on a huge integer) would corrupt the
    score of a whole snapshot.
    """
    if isinstance(v, bool) or not isinstance(v, int):
        return False
    return 0 <= v <= limit


def clean_game(g):
    """Validate one game record; return a cleaned dict or None to skip it."""
    if not isinstance(g, dict):
        return None
    gid = g.get("id")
    if not isinstance(gid, str) or not gid:
        return None
    visits = g.get("visits")
    if not _is_int(visits, 10 ** 12):
        return None
    daily = g.get("daily_visits")
    if not isinstance(daily, list) or not daily:
        return None
    for v in daily:
        if not _is_int(v, 10 ** 12):
            return None
    days = g.get("days_since_release")
    if not _is_int(days, 10 ** 6):
        return None
    return {
        "id": gid,
        "visits": visits,
        "daily": list(daily),
        "days": days,
    }


def live_days(cg):
    """The game's live days: history right-aligned to the snapshot.

    A game released fewer than 14 days ago has zeros before its release;
    only the last min(days, len(daily)) entries are live. A zero age
    means the release day itself, so only the last carried day is live.
    """
    daily = cg["daily"]
    days = cg["days"]
    if days <= 0:
        return daily[-1:] if daily else []
    return daily[-min(days, len(daily)):] if daily else []


def game_score(cg, thr_eff):
    """Return (score, is_new) for one cleaned eligible game, or None.

    The acceptance bar is slope-aware: a flat or declining game must
    project much closer to the target than a growing one, because its
    ratio already counts a level that will not rise. Growing at least
    5%/day keeps the base bar; flat or declining pays up to FLAT_PENALTY.
    """
    if cg["visits"] >= VISITS_CAP:
        return None
    live = live_days(cg)
    if not live:
        return None
    recent = live[-7:]
    level = statistics.median(recent)
    if level <= 0:
        return None
    # One-day spike that is already fading: not growth.
    peak = max(recent)
    if peak > 3 * level and recent[-1] < 0.5 * peak:
        return None
    # Lone spike on the final day: the peak rule above cannot catch it,
    # because the last day IS the peak. A genuine takeoff ramps over
    # several days; a single huge day after a flat baseline is a spike.
    if (len(recent) >= 2 and recent[-1] > 3 * level
            and recent[-2] < 0.5 * recent[-1]):
        return None
    if len(live) >= 10:
        half = len(live) // 2
        slope = 0.75 * log_slope(live[half:]) + 0.25 * log_slope(live[:half])
        # Sustained level shift between the halves: neither half's own
        # slope sees the step, but a step-up to a new plateau is growth
        # signal. Bound it hard so a single step cannot fake a trend.
        med_early = statistics.median(live[:half])
        med_late = statistics.median(live[half:])
        if med_early > 0 and med_late > 0:
            shift = (math.log(med_late) - math.log(med_early)) / half
            slope = max(slope, min(0.05, shift))
    elif len(live) >= 4:
        slope = log_slope(live)
    else:
        slope = 0.0
    # "New" means the game's age (days_since_release), not how many daily
    # counts the snapshot happens to carry: ex1 games carry only 7 daily
    # counts but are 12 days old, and the tuning was done on age.
    is_new = cg["days"] <= 7
    if is_new:
        r = max(-0.15, min(R_CAP, slope))
        dur = DUR_NEW
    else:
        r = max(-0.05, min(R_CAP, slope))
        dur = DUR
    proj = 0.0
    for t in range(1, 31):
        proj += level * (1.0 + r) ** min(t, dur)
    need = TARGET - cg["visits"]
    if need <= 0:
        return None
    score = proj / need
    if slope < 0.05:
        thr_cand = thr_eff + FLAT_PENALTY * max(0.0, min(1.0, 1.0 - slope / 0.05))
    else:
        thr_cand = thr_eff
    if score < thr_cand:
        return None
    return (score, is_new)


def predict(games):
    """Rank eligible games; return the list of ids to submit."""
    if not isinstance(games, list):
        return []
    cleaned = []
    seen = set()
    for g in games:
        cg = clean_game(g)
        if cg is None:
            continue
        if cg["id"] in seen:
            continue
        seen.add(cg["id"])
        cleaned.append(cg)
    # Platform drift: median log-slope of established games with enough
    # history and a positive baseline.
    slopes = []
    for cg in cleaned:
        if cg["days"] >= 30:
            live = live_days(cg)
            if len(live) >= 10 and statistics.median(live) > 0:
                slopes.append(log_slope(live))
    drift = statistics.median(slopes) if slopes else 0.0
    # Shrink drift toward zero when few games contribute: one game must
    # not set the whole week's threshold, cap, or abstention.
    if len(slopes) < 10:
        drift *= len(slopes) / 10.0
    dn = max(-1.0, min(1.0, drift / 0.03))
    thr_eff = THR * (1.0 - dn * 0.3)
    cap = 4 if drift < 0 else (6 if drift < 0.015 else 10)
    scored = []
    for cg in cleaned:
        try:
            s = game_score(cg, thr_eff)
        except Exception:
            continue
        if s is not None:
            scored.append((s[0], cg["id"], s[1]))
    scored.sort(key=lambda t: (-t[0], t[1]))
    if (drift < GATE_DRIFT and len(slopes) >= 3
            and (not scored or scored[0][0] < GATE_SCORE)):
        return []
    # Established picks first, in score order; then at most NEW_MAX new
    # games, also in score order, filling only the last slots. Games
    # below their own slope-aware bar were already filtered by game_score.
    picks = []
    for score, gid, is_new in scored:
        if is_new:
            continue
        if len(picks) >= cap:
            break
        picks.append(gid)
    new_taken = 0
    for score, gid, is_new in scored:
        if not is_new:
            continue
        if len(picks) >= cap or new_taken >= NEW_MAX:
            break
        new_taken += 1
        picks.append(gid)
    return picks


def find_io():
    """Resolve (input_path, output_path) from /input + /output.

    Auto mode requires exactly one regular .in file under /input.
    Returns (None, None) on failure; the caller reports and exits 1.
    """
    in_dir = "/input"
    out_dir = "/output"
    try:
        names = sorted(os.listdir(in_dir))
    except OSError:
        return None, None
    ins = [n for n in names
           if n.endswith(".in")
           and os.path.isfile(os.path.join(in_dir, n))]
    if len(ins) != 1:
        return None, None
    name = ins[0]
    stem = name[:-3]
    return os.path.join(in_dir, name), os.path.join(out_dir, stem + ".out")


def main():
    args = sys.argv[1:]
    if len(args) not in (0, 2):
        print("usage: main.py [<input> <output>]", file=sys.stderr)
        return 2
    if len(args) == 2:
        in_path, out_path = args
        if not in_path or not out_path:
            print("error: empty input/output path", file=sys.stderr)
            return 2
    else:
        in_path, out_path = find_io()
        if in_path is None:
            print("error: expected exactly one .in file under /input",
                  file=sys.stderr)
            return 1
    ranked = []
    try:
        with open(in_path, "r", encoding="utf-8") as f:
            snap = json.load(f)
    except (OSError, ValueError) as e:
        # Missing/corrupt input: an empty answer, never a crash.
        print(f"error: cannot read input: {e}", file=sys.stderr)
        snap = None
    if snap is not None:
        try:
            games = snap.get("games") if isinstance(snap, dict) else None
            ranked = predict(games)
        except Exception as e:
            # A scoring failure must not masquerade as an abstention:
            # log it, but still write a valid empty answer.
            print(f"error: scoring failed: {e}", file=sys.stderr)
            ranked = []
    try:
        parent = os.path.dirname(out_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"ranked": ranked}) + "\n")
    except OSError as e:
        print(f"error: cannot write output: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
