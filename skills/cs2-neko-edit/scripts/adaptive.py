"""Local edit decisions from broad dynamics, never from the reference's media."""
import math
from dataclasses import dataclass

import numpy as np

from highlights import _HZ, _audio_signals, _binary, _mean, _vision, _weighted

# A short opening, more space in the middle, and room for a final push.
DEFAULT_ARC = [.81, .62, .43, .69, .76, .30, .63, .95]


@dataclass
class Activity:
    path: str
    seconds: float
    visible: np.ndarray
    motion: np.ndarray
    energy: np.ndarray
    colorfulness: float | None = None


def scan(path, seconds, ffmpeg, *, color=False):
    command = [_binary(ffmpeg), "-nostdin", "-v", "error", "-protocol_whitelist",
               "file", "-t", f"{seconds:.9f}", "-i", str(path)]
    visible, motion, *chroma = _vision(command, color=color)
    attacks, low = _audio_signals(command, len(visible), impact=True)
    result = activity(path, seconds, visible, motion, attacks, low)
    if chroma:
        result.colorfulness = chroma[0]
    return result


def activity(path, seconds, visible, motion, attacks, low):
    # Don't let sustained commentary beat a burst of fire just because it has
    # frequent syllables. A silent recording can still qualify on motion.
    if low.any():
        energy = .61 * low + .18 * attacks + .21 * motion
    elif attacks.any():
        energy = .45 * attacks + .55 * motion
    else:
        energy = .62 * motion
    return Activity(str(path), seconds, visible, motion, energy * visible)


def default_seconds(durations, reference=None):
    """Leave room for more actions as the number and length of inputs grow."""
    total = sum(durations)
    # Don't stretch three short rounds to fill the length of a whole tournament.
    useful = sum(min(d, max(3.5, d * .64), max(10, 1.6 * math.sqrt(d)))
                 for d in durations)
    if reference and reference["confidence"] != "low":
        return min(total, 180.0, useful * 1.12, reference["duration"])
    return min(150.0, total, useful)


def _shape(energy, count):
    # Resample broad sections, not the timing of individual hits or music beats.
    if count == 1:
        return np.array([max(energy)])
    # Keep the release after a quiet build even in a three-shot edit.
    values = np.interp(np.linspace(0, len(energy) - 1, count),
                       np.arange(len(energy)), energy)
    if 3 <= count < len(energy):
        for i, region in enumerate(np.array_split(np.asarray(energy)[1:-1], count - 2), 1):
            values[i] = (region.min() if region.mean() < np.mean(energy)
                         else region.max())
    return values


def _lengths(arc, target, count, profile):
    energy = _shape(arc, count)
    weights = 1.25 - .46 * energy
    if profile and "cut_density" in profile:
        # Fast cuts and tension are independent. A long hold can be very loud.
        density = _shape(profile["cut_density"], count)
        pressure = (density - density.mean()) / max(.25, float(density.mean()))
        weights *= 1 - .22 * np.clip(pressure, -1, 1)
    return energy, target * weights / weights.sum()


def _options(track, length):
    length = min(length, track.seconds)
    width = min(len(track.visible), max(1, math.ceil(_HZ * length)))
    starts = np.minimum(np.arange(len(track.visible) - width + 1) / _HZ,
                        track.seconds - length)
    coverage = _mean(track.visible, width)
    active = _mean(track.motion > .02, width)
    signal = track.energy
    # Center-weighting leaves the approach and the confirmation on opposite
    # sides of a dense burst. Penalize edits in the middle of a burst.
    # Score the exchange itself and reserve up to a second for its aftermath.
    tail = min(_HZ, width // 6)
    score = _weighted(signal, width - tail)[:len(starts)]
    # A distinct exchange should beat continuously loud, busy footage.
    scores = score + .55 * np.maximum(0, score - np.mean(signal))
    if width >= 10:
        left = _mean(signal, 2)[:len(starts)]
        right = _mean(signal, 2)[width - tail - 2:][:len(starts)]
        scores *= 1 - .13 * (left + right)
    scores *= coverage * (.08 + .92 * np.minimum(1, 3 * active))
    scores[coverage < .5] = -1
    return starts, scores, length


def _best(track, length, used):
    starts, scores, length = _options(track, length)
    for cut in used:
        a = cut["start"]
        b = a + cut["duration"]
        scores[(starts < b - 1e-7) & (starts + length > a + 1e-7)] = -1
    i = int(np.argmax(scores))
    if scores[i] < 0:
        return None
    return dict(path=track.path, start=float(starts[i]), duration=float(length),
                score=round(float(scores[i]), 6), reason="Activity with lead-in and follow-through")


def _rounds(tracks, target):
    """Short captures often already bracket one play. Keep its peaks together."""
    use_all = target >= sum(t.seconds for t in tracks.values()) - 1e-7
    rows = []
    for track in tracks.values():
        values = track.energy
        if not track.motion.any() or not values.any():
            return []
        peaks = np.flatnonzero(values >= .78 * values.max())
        first, last = peaks[0] / _HZ, (peaks[-1] + 1) / _HZ
        if use_all:
            left, right = 0., track.seconds
        else:
            left = max(0., first - 1.)
            right = min(track.seconds, last + 1.25)
        if np.mean(track.visible[round(left * _HZ):math.ceil(right * _HZ)]) < .85:
            return []
        # Spend the quiet time between multiple peaks on the same engagement.
        strength = float(np.mean(values[peaks[0]:peaks[-1]+1]))
        rows.append(dict(path=track.path, start=float(left), duration=float(right-left),
                         score=round(strength, 6), reason="Short recording, grouped activity"))
    excess = sum(r["duration"] for r in rows) - target
    if excess > 0:
        # Shorten lead-ins before touching actions. If they won't fit, rank
        # candidates normally so a very short user request still wins.
        room = [min(.7, max(0., r["duration"] - 2.)) if r["start"] > 0 else 0.
                for r in rows]
        available = sum(room)
        if available < excess:
            return []
        for row, spare in zip(rows, room):
            trim = excess * spare / available
            row["start"] += trim
            row["duration"] -= trim
    return rows


def _extend(selected, tracks, remaining):
    """Give unused time to context. Never overlap or reverse a previous action."""
    # Split extra context over the selected plays before padding one long tail.
    for index, cut in enumerate(sorted(selected, key=lambda s: -s["score"])):
        if remaining < .001:
            break
        start = cut["start"]
        end = start + cut["duration"]
        before, after = 0., tracks[cut["path"]].seconds
        for other in selected:
            if other["path"] != cut["path"] or other is cut:
                continue
            if other["start"] < start:
                before = max(before, other["start"] + other["duration"])
            else:
                after = min(after, other["start"])
        # Keep more of the end when there is spare time for the result.
        allowance = min(remaining / (len(selected) - index), cut["duration"])
        right = max(0., after - end)
        left = min(max(0., start - before), max(allowance * .4, allowance - right))
        right = min(right, allowance - left)
        cut.update(start=start - left, duration=cut["duration"] + left + right)
        remaining -= left + right


def _accent(track, cut, energy, profile):
    # Prefer a distinct local peak. Never pulse to an arbitrary point in silence.
    start, duration = cut["start"], cut["duration"]
    i = math.ceil((start + min(1., duration * .2)) * _HZ)
    stop = math.floor((start + duration - .35) * _HZ)
    # A cut ending before .35s must not index backwards from the recording's end.
    values = track.energy[i:max(i, stop)]
    accent = {}
    if profile:
        scale = 1 + (profile["contrast"] - .5) * .17
        accent["contrast"] = round(max(.94, min(1.08, scale)), 4)
        if "colorfulness" in profile and track.colorfulness is not None:
            value = profile["colorfulness"]
            ratio = (value + .02) / (track.colorfulness + .02)
            # Match an explicitly monochrome guide. Otherwise keep game cues legible.
            accent["saturation"] = 0. if value < .009 else round(min(1.18, max(.72, ratio ** .5)), 4)
    if len(values) >= 4 and energy >= .48:
        peaks = _mean(values, 2)
        k = int(np.argmax(peaks))
        if peaks[k] > .30 and peaks[k] - np.mean(values) > .06:
            accent["at"] = round((i + k + 1) / _HZ - start, 5)
            accent["punch"] = round(.038 * energy, 5)
            if profile and profile["flash"] > .08:
                accent["lift"] = round(.052 * energy * profile["flash"], 5)
    return accent


def arrange(scans, target, *, profile=None, pace=None, clean=False):
    """Place sustained windows against an intensity arc, preserving source order within a file."""
    tracks = {t.path: t for t in scans if t.visible.any()}
    if not tracks:
        return []
    profile = profile if profile and profile["confidence"] != "low" else None
    typical = pace or 10.
    if profile and not pace:
        shot = profile["shot_seconds"]
        # A camera change is not necessarily a new engagement. Leave room for
        # setup and payoff on longer recordings. Short clips are already trimmed.
        if max(t.seconds for t in tracks.values()) > 15:
            typical = min(14., shot + min(4., .7 * shot))
        else:
            typical = shot
    arc = profile["energy"] if profile else DEFAULT_ARC
    target = min(target, sum(t.seconds for t in tracks.values()))
    count = max(1, round(target / typical))
    capacities = sorted((t.seconds for t in tracks.values()), reverse=True)
    # A six-second target may require three separate two-second files.
    room = 0.
    for n, seconds in enumerate(capacities, 1):
        room += seconds
        if room >= target - 1e-7:
            count = max(count, n)
            break
    if not pace and capacities[0] <= 15:
        count = max(count, min(len(tracks), max(1, round(target / 5))))
    energy, lengths = _lengths(arc, target, count, profile)
    used = {path: [] for path in tracks}
    selected = _rounds(tracks, target) if capacities[0] <= 15 and count == len(tracks) else []
    remaining = target - sum(c["duration"] for c in selected)
    for cut in selected:
        used[cut["path"]].append(cut)
    order = [] if selected else np.argsort(-energy, kind="stable")
    for index in order:
        candidates = []
        requested = min(remaining, float(lengths[index]))
        for path, track in tracks.items():
            if used[path] and not track.motion.any():
                continue
            candidate = _best(track, requested, used[path])
            if candidate:
                # Prefer a fresh round over a second excerpt of the same one.
                adjusted = (candidate["score"] * min(1, candidate["duration"] / requested)
                            / (1 + .38 * len(used[path])))
                candidates.append((adjusted, candidate))
        if not candidates:
            continue
        best, cut = max(candidates, key=lambda pair: pair[0])
        if best <= .001 and selected:
            break
        used[cut["path"]].append(cut)
        selected.append(cut)
        remaining -= cut["duration"]
        if remaining < .001:
            break
    _extend(selected, tracks, remaining)
    # Material may run short. Fit the whole arc to the available actions.
    levels = _shape(arc, len(selected)) if selected else []
    slots = [None] * len(selected)
    for slot, cut in zip(np.argsort(-np.asarray(levels), kind="stable"),
                         sorted(selected, key=lambda s: -s["score"])):
        slots[slot] = cut["path"]
    for queue in used.values():
        queue.sort(key=lambda s: -s["start"])
    result = []
    for path, level in zip(slots, levels):
        cut = used[path].pop()
        cut["target_energy"] = round(float(level), 4)
        if not clean:
            accent = _accent(tracks[path], cut, float(level), profile)
            if accent:
                cut["accent"] = accent
        result.append(cut)
    return result
