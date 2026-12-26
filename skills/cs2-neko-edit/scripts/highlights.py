"""Shortlist local gameplay excerpts by activity. No kill or player recognition."""

import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import numpy as np


_HZ = 4  # Timeline bins per second. Keep just a few numbers per bin.
_PIXELS = 80 * 46
_SAMPLES = 8000 // _HZ


def _binary(ffmpeg):
    if ffmpeg:
        return os.fspath(ffmpeg)
    if found := shutil.which("ffmpeg"):
        return found
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _blocks(command, block_size):
    """Drain stdout in batches. Never retain whole frames or PCM for the match."""
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=errors, stdin=subprocess.DEVNULL
    ) as process:
        try:
            while data := process.stdout.read(64 * block_size):
                yield data
            if process.wait():
                errors.seek(0)
                raise RuntimeError(errors.read(1600).decode("utf-8", "replace").strip()
                                   or "FFmpeg could not scan this file.")
        finally:
            if process.poll() is None:
                process.kill()


def _vision(command, *, color=False):
    # Keep transitions into and out of black from looking like camera motion.
    args = ["-map", "0:V:0", "-vf",
            f"fps={_HZ}:start_time=0:round=up,scale=80:46:flags=fast_bilinear",
            "-pix_fmt", "rgb24" if color else "gray", "-f", "rawvideo", "pipe:1"]
    batches, chroma = [], []
    previous = None
    for raw in _blocks(command + args, _PIXELS * (3 if color else 1)):
        data = np.frombuffer(raw, np.uint8)
        if color:
            rgb = data.reshape(-1, _PIXELS, 3)
            chroma.append(np.ptp(rgb, axis=2).mean(axis=1) / 255.)
            frames = rgb.astype(np.float32) @ np.array([.299, .587, .114], np.float32)
        else:
            frames = data.reshape(-1, _PIXELS).astype(np.float32)
        if previous is None:
            previous = frames[:1]
        delta = np.abs(np.diff(frames, axis=0, prepend=previous)).mean(axis=1)
        previous = frames[-1:].copy()
        visible = (frames > 18).mean(axis=1) > 0.015
        batches.append((visible, delta))
    if not batches:
        raise ValueError("No video frames could be sampled.")
    visible, delta = (np.concatenate(v) for v in zip(*batches))
    motion = np.clip((delta - 0.7) / 15.0, 0, 1)
    motion[~visible | ~np.roll(visible, 1)] = 0
    if color:
        return visible, motion, float(np.median(np.concatenate(chroma)))
    return visible, motion


def _audio_signals(command, size, *, impact):
    """Return sharp onsets and a separate low-frequency activity cue."""
    args = ["-map", "0:a:0", "-af", "aresample=8000:async=1:first_pts=0",
            "-ac", "1", "-f", "s16le", "pipe:1"]
    attacks = np.zeros(size, dtype=np.float32)
    low = np.zeros_like(attacks)
    offset = 0
    last = None
    try:
        for raw in _blocks(command + args, _SAMPLES * 2):
            samples = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
            samples = np.pad(samples, (0, -len(samples) % _SAMPLES))
            power = np.mean(samples.reshape(-1, 200) ** 2, axis=1)
            level = 10 * np.log10(power + 1e-10)
            rise = np.diff(level, prepend=level[0] if last is None else last)
            last = level[-1]
            strength = np.clip((rise - 3) / 10, 0, 1) * np.clip((level + 52) / 22, 0, 1)
            events = np.minimum(1, strength.reshape(-1, 10).sum(axis=1))
            n = min(size - offset, len(events))
            attacks[offset:offset + n] = events[:n]
            # Short averages suppress much of the high-frequency content.
            # Measure within-bin variation so constant DC has no weight.
            if impact:
                blocks = samples.reshape(-1, _SAMPLES // 40, 40).mean(axis=2)
                low[offset:offset + n] = blocks[:n].std(axis=1)
            offset += n
    except RuntimeError:
        # The track may be absent or undecodable. Keep the visual analysis usable.
        attacks.fill(0)
        low.fill(0)
    if not impact:
        return attacks, low
    # Avoid boosting hiss in silent clips or constant background bass.
    scale = float(np.percentile(low, 95))
    if scale < 0.001 or float(np.std(low)) < 0.08 * scale:
        low.fill(0)
    else:
        np.clip(low / scale, 0, 1, out=low)
    return attacks, low


def _mean(values, width):
    prefix = np.cumsum(np.r_[0, values], dtype=np.float64)
    return (prefix[width:] - prefix[:-width]) / width


def _weighted(values, width):
    """Two box filters give a center-weighted window in linear time."""
    half = max(1, width // 2)
    return 0.4 * _mean(values, width) + 0.6 * _mean(_mean(values, half), width - half + 1)


def select_highlights(path, duration, *, count=3, clip_length=8.0, ffmpeg=None, impact=False):
    """Return up to count non-overlapping excerpts in source order, times in seconds.

    Scores measure activity, not confidence or kill counts. Silent video works.
    Entirely black inputs return an empty list. A still image yields at most one
    low-priority fallback when there is no other signal.
    """
    name = os.fspath(path)
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", name) and not Path(name).drive:
        raise ValueError("Expected a local recording, not a media URL.")
    if name.startswith(("//", "\\\\")):
        raise ValueError("Expected a local recording.")
    source = Path(name).expanduser().resolve(strict=True)
    if not source.is_file():
        raise ValueError("Expected a local file.")
    if any(not math.isfinite(v) or v <= 0 for v in (duration, clip_length)):
        raise ValueError("duration and clip_length must be positive finite seconds.")
    if not isinstance(count, int) or count < 0:
        raise ValueError("count must be a non-negative integer.")
    if count == 0:
        return []

    command = [_binary(ffmpeg), "-nostdin", "-v", "error", "-protocol_whitelist",
               "file", "-t", f"{duration:.9f}", "-i", str(source)]
    visible, motion = _vision(command)
    if not visible.any():
        return []
    attacks, low = _audio_signals(command, len(visible), impact=impact)
    attacks *= visible
    low *= visible
    length = min(clip_length, duration, len(visible) / _HZ)
    width = max(1, math.ceil(length * _HZ))
    coverage = _mean(visible, width)
    movement = _weighted(motion, width)
    bursts = _weighted(attacks, width)
    # Favor bursts of action with lead-in and follow-through. Downrank static
    # menus, even when they contain loud notification sounds.
    active = _mean(motion > 0.01, width)
    support = np.clip(active * 4, 0, 1)
    activity = 0.45 * movement + 0.55 * bursts
    # A sustained exchange can have fewer isolated onsets than the run-up.
    # On files without a useful bass signal, preserve the original scores.
    if low.any():
        activity = 0.60 * activity + 0.40 * _weighted(low, width)
    scores = activity * (0.12 + 0.88 * support) * coverage
    if width >= 8:
        # Prefer a quiet boundary to a cut straight through a rapid burst.
        scores *= 1 - 0.08 * (attacks[:len(scores)] + attacks[width - 1:])
    scores[(coverage == 0) | (active < min(0.2, active.max() / 3))] = -1
    if not active.any():
        count = 1
    fallback = scores.max() < 0.001
    if fallback:
        scores = coverage * 0.0001
        count = 1

    selected = []
    threshold = scores.max() * 0.08
    starts = np.minimum(np.arange(len(scores)) / _HZ, duration - length)
    for _ in range(min(count, len(visible) // width)):
        i = int(np.argmax(scores))
        if scores[i] < threshold:
            break
        start = starts[i]
        if fallback:
            reason = "Little activity detected; review manually"
        elif low[i:i + width].any():
            reason = "Audio activity and motion" if movement[i] > 0.005 else "Audio activity"
        elif bursts[i] > 0.005:
            reason = "Audio transients and motion" if movement[i] > 0.005 else "Audio transients"
        else:
            reason = "Visual motion"
        selected.append(dict(path=name, start=float(start), duration=float(length),
                             score=round(float(scores[i]), 6), reason=reason))
        # The last window can shift left by a partial bin at end of file.
        scores[np.abs(starts - start) < length] = -1
    return sorted(selected, key=lambda item: item["start"])
