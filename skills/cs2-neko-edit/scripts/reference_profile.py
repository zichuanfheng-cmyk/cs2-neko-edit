"""Measure broad style cues from a local reference. Keep no frames, music or beat map."""

import math
import os
from pathlib import Path
import re

import av
import numpy as np

from highlights import _blocks


_HZ = 25
_PIXELS = 64 * 36
_SAMPLES = 8000 // _HZ


def _layout_breaks(previous, values, delta, change):
    """Reject same-palette jumps explained by a translation of the existing view."""
    breaks = np.zeros(len(values), dtype=bool)
    indices = np.flatnonzero((change <= .25) & (delta > 24))
    if not len(indices):
        return breaks
    # Compare only large jumps. Correlation on 32x18 thumbnails tests all
    # translations together, including a rapid pan across a batch boundary.
    before = values[indices - 1]
    if indices[0] == 0:
        before[0] = previous[0]
    pair = np.stack([before, values[indices]]).reshape(2, -1, 18, 2, 32, 2, 3).mean(axis=(3, 5))
    pair -= pair.mean(axis=(2, 3), keepdims=True)
    left, right = np.fft.rfft2(pair, axes=(2, 3))
    corr = np.fft.irfft2(np.sum(left.conj() * right, axis=-1))
    norm = np.sqrt(np.prod(np.sum(pair**2, axis=(2, 3, 4)), axis=0))
    breaks[indices] = corr.max(axis=(1, 2)) < .62 * norm
    return breaks


def _picture(command):
    """Keep summary values per sample. Discard pixels after each batch."""
    args = ["-map", "0:V:0", "-vf",
            f"fps={_HZ}:start_time=0:round=up,scale=64:36:flags=area",
            "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"]
    batches = []
    prev = hist_prev = None
    for data in _blocks(command + args, 3 * _PIXELS):
        rgb = np.frombuffer(data, np.uint8).reshape(-1, _PIXELS, 3)
        values = rgb.astype(np.float32)
        luma = values @ np.array([.299, .587, .114], dtype=np.float32)
        # A pan can change nearly every pixel while preserving the colour histogram.
        codes = (rgb >> 5) + np.arange(3) * 8 + np.arange(len(rgb))[:, None, None] * 24
        hist = np.bincount(codes.ravel(), minlength=len(rgb) * 24).reshape(-1, 24)
        if prev is None:
            prev, hist_prev = values[:1], hist[:1]
        delta = np.abs(np.diff(values, axis=0, prepend=prev)).mean(axis=(1, 2))
        change = np.abs(np.diff(hist, axis=0, prepend=hist_prev)).sum(axis=1) / (6 * _PIXELS)
        layout = _layout_breaks(prev, values, delta, change)
        chroma = (values.max(axis=2) - values.min(axis=2)).mean(axis=1) / 255
        prev, hist_prev = values[-1:].copy(), hist[-1:].copy()
        batches.append((luma.mean(axis=1), luma.std(axis=1), delta, change, layout, chroma))
    if not batches:
        raise ValueError("No video samples in reference.")
    return [np.concatenate(x) for x in zip(*batches)]


def _transitions(light, delta, change, layout=None):
    # Brief whole-frame brightening with a return to baseline is one accent,
    # not two new scenes. Ignore sustained changes of exposure.
    flash_mask = np.zeros(len(light), dtype=bool)
    count = 0
    for start in np.flatnonzero(np.diff(light) > 22) + 1:
        if flash_mask[start]:
            continue
        before = light[start - 1]
        for end in range(start + 1, min(start + 5, len(light))):
            if abs(light[end] - before) < 15 and light[end - 1] - light[end] > 18:
                count += 1
                flash_mask[start:end + 1] = True
                break
    # Require an isolated jump above nearby movement.
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(delta, 4, mode="edge"), 9)
    floor = np.median(windows, axis=1)
    # A quick turn usually spreads across several samples. Require a sharper
    # discontinuity than either immediate neighbour, even on a quiet background.
    neighbours = np.maximum(windows[:, 3], windows[:, 5])
    evidence = change > .25
    if layout is not None:
        evidence |= layout & (delta > 3.2 * floor + 4) & (delta > 3.5 * neighbours)
    peaks = (~flash_mask & evidence & (delta > np.maximum(18, 2.1 * floor + 4))
             & (delta > 2.5 * neighbours)
             & (delta >= windows.max(axis=1)))
    cuts = []
    for i in np.flatnonzero(peaks):
        if not cuts or i - cuts[-1] >= 5:
            cuts.append(i)
    return np.asarray(cuts, dtype=int), count


def _level(command, length):
    args = ["-map", "0:a:0", "-af", "aresample=8000:async=1:first_pts=0",
            "-ac", "1", "-f", "s16le", "pipe:1"]
    power = np.zeros(length)
    start = 0
    for data in _blocks(command + args, 2 * _SAMPLES):
        wave = np.frombuffer(data, "<i2").astype(np.float32) / 32768
        wave = np.pad(wave, (0, -len(wave) % _SAMPLES))
        means = np.mean(wave.reshape(-1, _SAMPLES) ** 2, axis=1)
        n = min(len(means), length - start)
        power[start:start + n] = means[:n]
        start += n
    return np.clip(10 * np.log10(power + 1e-10), -55, 0)


def _sections(values):
    # Always return eight bins, even for a sub-second clip.
    return np.array([part.mean() for part in np.array_split(
        np.pad(values, (0, max(8 - len(values), 0)), mode="edge"), 8)])


def _relative(values, minimum_span):
    lo, hi = np.percentile(values, [10, 90])
    return np.clip(.5 + .84 * (values - (lo + hi) / 2) / max(minimum_span, hi - lo), 0, 1)


def analyze_reference(path, ffmpeg):
    """Estimate pacing, eight relative energy levels and light effects from one file.

    Cut density is in candidates/second for each eighth of the video. Colour
    is the median frame's mean RGB range / 255. Contrast is median luma
    deviation / 90. Flash reaches 1 at one accent per
    eight seconds. Confidence describes usable variation, not semantic accuracy.
    """
    name = os.fspath(path)
    if (name.startswith(("//", "\\\\")) or "://" in name or
            (re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", name) and not Path(name).drive)):
        raise ValueError("Expected a local reference video.")
    source = Path(name).expanduser().resolve(strict=True)
    if not source.is_file():
        raise ValueError("Expected a local reference video.")
    with av.open(str(source), options={"protocol_whitelist": "file"}) as c:
        if not c.streams.video:
            raise ValueError("No video stream in reference.")
        video = c.streams.video[0]
        duration = (float(video.duration * video.time_base)
                    if video.duration and video.time_base else (c.duration or 0) / av.time_base)
        has_audio = bool(c.streams.audio)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Unknown reference duration.")

    command = [os.fspath(ffmpeg), "-nostdin", "-v", "error", "-protocol_whitelist", "file",
               "-t", f"{duration:.9f}", "-i", str(source)]
    light, spread, delta, change, layout, chroma = _picture(command)
    cuts, flashes = _transitions(light, delta, change, layout)
    density = np.histogram(cuts / _HZ, bins=8, range=(0, duration))[0] * (8 / duration)
    motion = _sections(np.clip((delta - .7) / 32, 0, 1))
    energy = _relative(motion, .14)
    audio_used = False
    if has_audio:
        try:
            level = _level(command, len(light))
        except RuntimeError:
            level = None
        if level is not None and np.percentile(level, 95) > -51:
            # A steady tone should not flatten the visual arc.
            levels = _sections(level)
            weight = .4 * min(1, np.ptp(levels) / 5)
            energy = (1 - weight) * energy + weight * _relative(levels, 5)
            audio_used = bool(weight > .01)

    # Very short inserts can dominate a plain median even when most screen
    # time is sustained action. Give longer shots more weight, capped at 14 s.
    lengths = np.clip(np.diff(np.r_[0, cuts / _HZ, duration]), 0, 14)
    shot = np.average(lengths, weights=np.sqrt(lengths))
    moving = np.mean(delta > 2.0)
    if duration < 3 or np.mean(light > 16) < .25 or (moving < .03 and not len(cuts)):
        confidence, shot = "low", 7.5
    elif duration >= 10 and len(cuts) >= 2 and moving > .1:
        confidence = "high"
    else:
        confidence = "medium"
    return {
        "duration": round(duration, 6),
        "shot_seconds": round(float(np.clip(shot, 2.5, 14)), 3),
        "energy": [round(float(x), 3) for x in energy],
        "cut_density": density.round(6).tolist(),
        "flash": round(min(1., 8 * flashes / duration), 3),
        "contrast": round(float(np.clip(np.median(spread) / 90, 0, 1)), 3),
        "colorfulness": round(float(np.median(chroma)), 3),
        "cut_count": len(cuts), "has_audio": has_audio,
        "confidence": confidence, "audio_used": audio_used,
    }
