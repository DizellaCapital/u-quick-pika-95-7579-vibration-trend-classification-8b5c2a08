"""Vibration trend classification and onset estimation.

Reads one JSON line per file in MAKEFUN_INPUT_DIR, carrying "timestamps"
and "values", and writes one JSON line per file in MAKEFUN_OUTPUT_DIR,
same stem, carrying "label" and "onset_time". Labels: sustained_rise,
step_stable, spike_recovery, no_change, insufficient_data.

How it works, in outline. Amplitudes are handled in log10 space, because
level shifts are multiplicative. The sensor idles near a low floor, so the
readings on the active level are separated from the floor by the widest
gap in the sorted log amplitudes, with a temporal-interleaving test for
floor readings mixed into an active stretch. A median filter smooths the
active series; a robust baseline comes from its first quarter, and a
departure is the first smoothed reading that clears a noise-adaptive
limit, confirmed by the raw readings that follow it. A short tail at the
very end is not enough evidence, a tail that falls back toward the
baseline is a spike, and a tail that keeps climbing is a sustained rise
rather than a step. Pure Python 3.13 standard library.
"""

import bisect
import json
import math
import os
import statistics


def _median(values):
    """Median of a non-empty sequence."""
    return statistics.median(values)


def _floor_active(times, logs):
    """Indices of the readings on the active level; floor readings removed.

    Scans the gaps between consecutive sorted log amplitudes. A gap is a
    candidate floor boundary only when it is at least 0.15 wide and the
    median of the readings below it is under log10(0.2). A wide gap
    (0.5 or more) splits outright; a narrower one splits only when at
    least three low readings fall within 1.5 days of a high reading and
    those hits span more than 14 days, which shows the two levels are
    interleaved in time rather than sequential. If no gap qualifies, every
    reading counts as active.
    """
    n = len(logs)
    ordered = sorted(logs)
    for i in range(n - 1):
        gap = ordered[i + 1] - ordered[i]
        if gap < 0.15:
            continue
        low_median = _median([v for v in logs if v <= ordered[i]])
        if low_median >= math.log10(0.2):
            continue
        if gap >= 0.5:
            return [k for k in range(n) if logs[k] > ordered[i]]
        low_times = sorted(times[k] for k in range(n) if logs[k] <= ordered[i])
        high_times = sorted(times[k] for k in range(n) if logs[k] > ordered[i])
        hits = 0
        first_hit = None
        last_hit = None
        for v in low_times:
            j = bisect.bisect_left(high_times, v)
            near = (j < len(high_times) and high_times[j] - v < 1.5) or \
                   (j > 0 and v - high_times[j - 1] < 1.5)
            if near:
                hits += 1
                if first_hit is None:
                    first_hit = v
                last_hit = v
        if hits >= 3 and last_hit - first_hit > 14:
            return [k for k in range(n) if logs[k] > ordered[i]]
    return list(range(n))


def _smooth(series):
    """Median filter; window is the odd width nearest a third of the data."""
    m = len(series)
    width = max(3, min(9, m // 3))
    if width % 2 == 0:
        width += 1
    half = width // 2
    return [_median(series[max(0, i - half):i + half + 1]) for i in range(m)]


def _departure(smoothed, raw, limit):
    """First index where the smoothed series clears the limit, confirmed.

    A departure only counts when the raw readings after it support it:
    their median clears the limit, or at least three of the next five do.
    Returns the index, or None when there is no confirmed departure.
    """
    for i, v in enumerate(smoothed):
        if v <= limit:
            continue
        ahead = raw[i + 1:i + 11]
        if ahead and (_median(ahead) > limit
                      or sum(1 for x in ahead[:5] if x > limit) >= 3):
            return i
    return None


def analyse(times, values):
    """Classify one series; returns a dict with label and onset_time."""
    logs = [math.log10(v) for v in values]
    active = _floor_active(times, logs)
    at = [times[i] for i in active]
    az = [logs[i] for i in active]
    n = len(active)
    if n < 15 or at[-1] - at[0] < 14:
        return {"label": "insufficient_data", "onset_time": None}
    smoothed = _smooth(az)
    quarter = max(3, n // 4)
    base = _median(smoothed[:quarter])
    span = max(smoothed) - base
    if span < 0.05:
        return {"label": "no_change", "onset_time": None}
    noise = _median([abs(v - base) for v in smoothed[:quarter]]) or 0.02
    limit = base + max(0.04, 0.06 * span, min(3 * noise, 0.25 * span))
    start = _departure(smoothed, az, limit)
    if start is None:
        return {"label": "no_change", "onset_time": None}
    if start == 0:
        onset = at[0]
    else:
        onset = (at[start - 1] + at[start]) / 2.0
    remaining = n - start
    after = smoothed[start:]
    recent = smoothed[max(start, n - max(3, n // 7)):]
    level_now = _median(recent)
    if start > 0:
        before = _median(smoothed[max(0, start - 10):start])
    else:
        before = base
    if remaining < 7 or at[-1] - at[start] < 14:
        if 2 <= remaining <= 5 and at[-1] - onset < 7 \
                and az[-1] >= az[start] - 0.1:
            return {"label": "insufficient_data", "onset_time": None}
        if level_now <= before + 0.05:
            return {"label": "no_change", "onset_time": None}
        return {"label": "insufficient_data", "onset_time": None}
    if level_now <= before + 0.18 and max(after) - level_now >= 0.10:
        high = [k for k in range(start, n) if az[k] > level_now + 0.10]
        if len(high) >= 5 and at[high[-1]] - at[high[0]] >= 2:
            return {"label": "spike_recovery", "onset_time": onset}
    cut = start + int(0.2 * remaining)
    segment = smoothed[cut:]
    if _median(segment) <= before + 0.06:
        return {"label": "no_change", "onset_time": None}
    segment_times = at[cut:]
    if len(segment) >= 4 and segment_times[-1] > segment_times[0]:
        sx = sum(segment_times)
        sy = sum(segment)
        sxx = sum(v * v for v in segment_times)
        sxy = sum(a * b for a, b in zip(segment_times, segment))
        count = len(segment)
        denom = count * sxx - sx * sx
        slope = (count * sxy - sx * sy) / denom if denom else 0.0
        climb = slope * (segment_times[-1] - segment_times[0])
    else:
        climb = 0.0
    if climb >= 0.10:
        return {"label": "sustained_rise", "onset_time": onset}
    return {"label": "step_stable", "onset_time": onset}


def main():
    """Read every .in file, classify it, write the matching .out file."""
    indir = os.getenv("MAKEFUN_INPUT_DIR") or "/input"
    outdir = os.getenv("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(outdir, exist_ok=True)
    for name in sorted(os.listdir(indir)):
        if not name.endswith(".in"):
            continue
        with open(os.path.join(indir, name), encoding="utf-8") as fh:
            payload = json.loads(fh.readline())
        result = analyse(payload["timestamps"], payload["values"])
        stem = name[:-3]
        with open(os.path.join(outdir, stem + ".out"), "w",
                  encoding="utf-8") as fh:
            fh.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
