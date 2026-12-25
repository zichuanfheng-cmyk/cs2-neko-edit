"""Turn local recordings into an MP4 and editable cut list, or rerender a list."""

import argparse
import json
import math
import os
from pathlib import Path
import sys

from render_montage import find_ffmpeg, render

VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}
STYLES = {"fast": 4.0, "balanced": 7.5, "cinematic": 12.0}
SIZES = {"1080p": (1920, 1080), "720p": (1280, 720), "4:3": (1440, 1080),
         "9:16": (1080, 1920)}


def number(value, *, zero=False):
    if isinstance(value, bool):
        raise ValueError("Expected seconds, not a boolean")
    value = float(value)
    if not math.isfinite(value) or value < 0 or (not zero and value == 0):
        raise ValueError("Expected positive finite seconds" if not zero else "Expected a nonnegative number")
    return value


def local(value, base=None):
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ValueError("Provide a local file path")
    if "://" in str(value) or str(value).startswith(("//", "\\\\")):
        raise ValueError("Only local files are supported")
    path = Path(value).expanduser()
    return ((base or Path.cwd()) / path).resolve(strict=True)


def media_info(path, kind="video"):
    import av
    if not path.is_file() or path.suffix.lower() not in (VIDEO if kind == "video" else AUDIO | VIDEO):
        raise ValueError(f"Unsupported {kind} input: {path.name}. For .dem, record a replay first.")
    with av.open(str(path), options={"protocol_whitelist": "file"}) as c:
        if kind == "audio":
            if not c.streams.audio:
                raise ValueError(f"No audio in {path.name}")
            return
        if not c.streams.video:
            raise ValueError(f"No video in {path.name}")
        stream = c.streams.video[0]
        duration = (float(stream.duration * stream.time_base)
                    if stream.duration and stream.time_base else (c.duration or 0) / av.time_base)
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError(f"Unknown video duration: {path.name}. Remux to MP4 first.")
        if not c.streams.audio:
            print(f"No sound track. Using visual activity only: {path.name}", flush=True)
        return duration


def recordings(values):
    seen = set()
    for value in values:
        path = local(value)
        items = ([path] if not path.is_dir() else
                 sorted((p for p in path.iterdir() if p.is_file() and not p.is_symlink()
                         and p.suffix.lower() in VIDEO and not p.with_suffix(".cuts.json").exists()),
                        key=lambda p: p.name.casefold()))
        for item in items:
            if item not in seen:
                seen.add(item)
                yield item


def automatic(files, seconds, style, ffmpeg):
    from highlights import select_highlights
    # Aim for natural shot lengths. Avoid a tiny last cut just to hit a target.
    target_count = max(1, round(seconds / STYLES[style]))
    clip_length = seconds / target_count
    choices, durations = [], {}
    for order, path in enumerate(files):
        print(f"Scanning {order + 1}/{len(files)}  {path.name}", flush=True)
        duration = durations[order] = media_info(path)
        picks = select_highlights(path, duration, count=target_count + 1,
                                  clip_length=clip_length, ffmpeg=ffmpeg)
        if not picks:
            print(f"No visible activity in {path.name}", flush=True)
        for pick in picks:
            choices.append((order, pick))
    selected = []
    remaining = seconds
    for order, pick in sorted(choices, key=lambda pair: -pair[1]["score"]):
        if remaining < 0.001:
            break
        if pick["duration"] > remaining + 0.001:
            if remaining < 0.5 * pick["duration"]:
                continue
            # Keep the central action if the last excerpt needs trimming.
            pick["start"] += (pick["duration"] - remaining) / 2
            pick["duration"] = remaining
        selected.append((order, pick))
        remaining -= pick["duration"]
    # Spend a small remainder on context around strong excerpts rather than
    # splicing in a very short additional fragment. Respect adjacent cuts.
    if 0.001 < remaining < clip_length * 0.5:
        for order, pick in selected:
            start, length = pick["start"], pick["duration"]
            before, after = 0.0, durations[order]
            for other_order, other in selected:
                if other_order != order or other is pick:
                    continue
                if other["start"] < start:
                    before = max(before, other["start"] + other["duration"])
                else:
                    after = min(after, other["start"])
            room = max(0, after - (start + length))
            left = min(max(0, start - before), max(remaining / 2, remaining - room))
            right = min(room, remaining - left)
            pick.update(start=start - left, duration=length + left + right)
            remaining -= left + right
            if remaining < 0.001:
                break
    selected.sort(key=lambda pair: (pair[0], pair[1]["start"]))
    return [s for _, s in selected]


def from_list(path, fps):
    content = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(content, dict) or not isinstance(content.get("segments"), list):
        raise ValueError('Expected {"segments": [{"path": "round.mp4", "start": 2, "duration": 5}]}')
    segments, durations = [], {}
    for i, entry in enumerate(content["segments"], 1):
        if not isinstance(entry, dict) or not {"path", "start", "duration"} <= entry.keys():
            raise ValueError(f"Cut {i}: expected path, start and duration")
        source = local(entry["path"], path.parent)
        if source not in durations:
            durations[source] = media_info(source)
        start = number(entry["start"], zero=True)
        duration = number(entry["duration"])
        if start + duration > durations[source] + 0.5 / fps or start >= durations[source]:
            raise ValueError(f"Cut {i} exceeds {source.name} ({durations[source]:.3f}s)")
        segments.append(dict(path=str(source), start=start, duration=duration, reason="Explicit cut"))
    return segments


def relative(path, folder):
    try:
        return Path(os.path.relpath(path, folder)).as_posix()
    except ValueError:  # Windows drives may differ.
        return str(path)


def save_list(path, segments, args, bed):
    rows = []
    elapsed = 0.0
    for cut in segments:
        start, duration = cut["start"], cut["duration"]
        rows.append(dict(cut, path=relative(cut["path"], path.parent),
                         start=round(start, 9), duration=round(duration, 9),
                         source_end=round(start + duration, 9),
                         timeline_start=round(elapsed, 9)))
        elapsed += duration
    data = {
        "version": 1, "seconds": round(elapsed, 9),
        "export": {"size": args.size, "fps": args.fps,
                   "music": relative(bed, path.parent) if bed else None,
                   "music_gain": args.music_gain, "game_gain": args.game_gain},
        "segments": rows,
    }
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    print(f"Cut list: {path}", flush=True)


def check_export(output, duration, fps, size):
    import av
    with av.open(str(output), options={"protocol_whitelist": "file"}) as c:
        v = c.streams.video[0]
        ctx = v.codec_context
        if (ctx.width, ctx.height) != size or v.average_rate != fps or not c.streams.audio:
            raise ValueError("Unexpected tracks or video settings in output")
        if abs(v.frames - round(duration * fps)) > 1:
            raise ValueError("Unexpected video frame count")
        frame = next(c.decode(video=0), None)
        if frame is None or frame.is_corrupt:
            raise ValueError("Cannot decode first frame")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="*", help="Local videos or folders (non-recursive)")
    parser.add_argument("-o", "--output", required=True, help="New .mp4 path, or .json with --plan-only")
    parser.add_argument("--style", choices=STYLES, default="balanced", help="Average excerpt length")
    parser.add_argument("--seconds", type=number, default=30.0, help="Approximate automatic runtime")
    parser.add_argument("--size", choices=SIZES, default="1080p", help="Canvas, fit with padding")
    parser.add_argument("--fps", type=int, choices=[24, 25, 30, 50, 60], default=60)
    parser.add_argument("--music", help="Local user-supplied soundtrack, played once")
    parser.add_argument("--music-gain", type=float, default=0.24)
    parser.add_argument("--game-gain", type=float, default=1.0)
    parser.add_argument("--cuts", help="Use explicit segments from a local JSON file instead of scanning")
    parser.add_argument("--plan-only", action="store_true", help="Only produce the cut list")
    args = parser.parse_args(argv)
    if bool(args.inputs) == bool(args.cuts):
        parser.error("Choose either local recordings or --cuts EDIT.json")
    try:
        out = Path(args.output).expanduser().absolute()
        if str(out).startswith(("//", "\\\\")) or "://" in args.output:
            raise ValueError("Choose a local output")
        if out.suffix.lower() != (".json" if args.plan_only else ".mp4"):
            raise ValueError("Use -o NAME.mp4 or --plan-only -o NAME.json")
        plan = out if args.plan_only else out.with_suffix(".cuts.json")
        if os.path.lexists(out) or os.path.lexists(plan):
            raise FileExistsError(f"Choose new names. Already exists: {out if os.path.lexists(out) else plan}")
        args.music_gain = number(args.music_gain, zero=True)
        args.game_gain = number(args.game_gain, zero=True)
        bed = local(args.music) if args.music else None
        if bed:
            media_info(bed, "audio")
        exe = find_ffmpeg()
        if args.cuts:
            segments = from_list(local(args.cuts), args.fps)
        else:
            files = list(recordings(args.inputs))
            if not files:
                raise ValueError("No recordings. Choose MP4, MKV, MOV, M4V, AVI or WebM.")
            segments = automatic(files, args.seconds, args.style, exe)
        if not segments:
            raise ValueError("No usable pictures found. Check for black frames or an empty cut list.")
        if any(s["duration"] < 0.5 / args.fps for s in segments):
            raise ValueError("A segment is shorter than half an output frame")
        out.parent.mkdir(parents=True, exist_ok=True)
        total = sum(s["duration"] for s in segments)
        print(f"{len(segments)} cuts, {total:.2f}s. Review action and player identity.", flush=True)
        if not args.plan_only:
            width, height = SIZES[args.size]
            render(segments, out, width=width, height=height, fps=args.fps, music=bed,
                   music_gain=args.music_gain, game_gain=args.game_gain, ffmpeg=exe)
            check_export(out, total, args.fps, (width, height))
            print(f"MP4: {out}", flush=True)
        save_list(plan, segments, args, bed)
        return 0
    except ImportError as exc:
        print(f"{exc}. Run python -m pip install -r requirements.txt in the skill folder.", file=sys.stderr)
    except (ValueError, TypeError, OSError, RuntimeError, OverflowError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
