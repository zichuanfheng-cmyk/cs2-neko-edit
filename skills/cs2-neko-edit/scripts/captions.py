"""Bilingual dialogue cues on the final timeline, with a matching music envelope."""

import math
from pathlib import Path
import re
import wave


def _seconds(stamp):
    match = re.fullmatch(r"(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{3})", stamp)
    if not match:
        raise ValueError(f"Invalid SRT time: {stamp}")
    h, m, s, ms = map(int, match.groups())
    return h * 3600 + m * 60 + s + ms / 1000


def read_srt(path):
    """Only plain UTF-8 Chinese/English pairs. Never evaluate subtitle markup."""
    p = Path(path)
    if p.suffix.lower() != ".srt" or not p.is_file() or p.stat().st_size > 2_000_000:
        raise ValueError("Choose a local bilingual SRT smaller than 2 MB")
    text = p.read_text(encoding="utf-8-sig").strip()
    cues = []
    for i, block in enumerate(re.split(r"\n[ \t]*\n+", text), 1):
        lines = [line.strip() for line in block.splitlines()]
        if len(lines) == 4 and lines[0].isdigit():
            lines = lines[1:]
        if len(lines) != 3 or lines[0].count("-->") != 1:
            raise ValueError(f"SRT cue {i}: expected a timestamp, Chinese line and English line")
        start, end = (_seconds(s.strip()) for s in lines[0].split("-->"))
        zh, en = lines[1:]
        if end - start < .01 or (cues and start < cues[-1][1]):
            raise ValueError(f"SRT cue {i}: invalid or overlapping times")
        if (not re.search(r"[\u3400-\u9fff]", zh) or not re.search("[a-zA-Z]", en)
                or re.search(r"[{}\\<>]", zh + en)):
            raise ValueError(f"SRT cue {i}: use plain Chinese above English, no markup")
        cues.append((start, end, zh, en))
    return cues


def _stamp(seconds):
    whole, cs = divmod(round(seconds * 100), 100)
    mins, secs = divmod(whole, 60)
    return f"{mins // 60}:{mins % 60:02}:{secs:02}.{cs:02}"


def ass_header(w, h):
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
ScaledBorderAndShadow: yes
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Microsoft YaHei,48,&H00FFFFFF,&H00FFFFFF,&H00130F0A,&H88000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def write_dialogue(path, cues, offset, duration, w, h):
    """Clip text to each cut, including cues straddling two adjacent clips."""
    lines = []
    size = round(min(h * .05, w * .041))
    for a, b, zh, en in cues:
        start, end = max(0, a - offset), min(duration, b - offset)
        if end <= start or _stamp(start) == _stamp(end):
            continue
        tag = (rf"{{\an2\pos({w // 2},{round(h * .84)})\bord{max(1, size * .058):.1f}"
               rf"\shad1\fs{size}}}")
        pair = tag + zh + rf"\N{{\fnArial\fs{round(size * .79)}\1c&HEDF5FF&}}" + en
        lines.append(f"Dialogue: 0,{_stamp(start)},{_stamp(end)},Main,,0,0,0,,{pair}\n")
    if lines:
        path.write_text(ass_header(w, h) + "".join(lines), encoding="utf-8")
    return bool(lines)


def write_ducking(path, cues, duration):
    """Smooth -6 dB on the music only. One small control signal for the entire edit."""
    import numpy as np
    rate = 1000
    gain = np.ones(math.ceil(duration * rate) + 100, dtype=np.float32)
    for a, b, *_ in cues:
        lo = max(0, int((a - .14) * rate))
        hi = min(len(gain), math.ceil((b + .35) * rate))
        if hi <= lo:
            continue
        t = np.arange(lo, hi) / rate
        depth = np.clip(np.minimum(1 + (t - a) / .14, 1 + (b - t) / .35), 0, 1)
        gain[lo:hi] = np.minimum(gain[lo:hi], 1 - .5 * depth)
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", ""))
        f.writeframes((gain * 32767).astype("<i2").tobytes())
