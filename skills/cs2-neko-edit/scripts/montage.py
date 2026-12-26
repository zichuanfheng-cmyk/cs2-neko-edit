"""Turn local recordings into an MP4 and editable cut list, or rerender a list."""

import argparse
import json
import math
import os
from pathlib import Path
import sys

from render_montage import find_ffmpeg, render, validate_accent

VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}
STYLES = {"fast": 4.0, "balanced": 7.5, "impact": 7.5, "cinematic": 12.0}
SIZES = {"1080p": (1920, 1080), "720p": (1280, 720), "4:3": (1440, 1080),
         "9:16": (1080, 1920)}
FPS = [24, 25, 30, 50, 60]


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


def same_media(path, ref):
    """Exclude aliases and exact copies of a guide accidentally left in the input folder."""
    if not ref:
        return False
    if path.samefile(ref):
        return True
    if path.stat().st_size != ref.stat().st_size:
        return False
    with path.open("rb") as a, ref.open("rb") as b:
        while chunk := a.read(1024 * 1024):
            if chunk != b.read(len(chunk)):
                return False
    return True


def recordings(values, reference=None):
    seen = set()
    for value in values:
        path = local(value)
        items = ([path] if not path.is_dir() else
                 sorted((p for p in path.iterdir() if p.is_file() and not p.is_symlink()
                         and p.suffix.lower() in VIDEO and not p.with_suffix(".cuts.json").exists()),
                        key=lambda p: p.name.casefold()))
        for item in items:
            if same_media(item, reference):
                print(f"Excluded reference from recordings: {item.name}", flush=True)
                continue
            stat = item.stat()
            identity = (stat.st_dev, stat.st_ino) if stat.st_ino else item
            if identity not in seen:
                seen.add(identity)
                yield item


def automatic(files, seconds, style, ffmpeg, *, durations=None):
    from highlights import select_highlights
    # Aim for natural shot lengths. Avoid a tiny last cut just to hit a target.
    target_count = max(1, round(seconds / STYLES[style]))
    clip_length = seconds / target_count
    choices = []
    durations = durations or [media_info(p) for p in files]
    for order, path in enumerate(files):
        print(f"Scanning {order + 1}/{len(files)}  {path.name}", flush=True)
        duration = durations[order]
        picks = select_highlights(path, duration, count=target_count + 1,
                                  clip_length=clip_length, ffmpeg=ffmpeg, impact=style == "impact")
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
    # Redistribute any shortfall to context, respecting adjacent cuts.
    if remaining > 0.001:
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


def read_list(path):
    content = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(content, dict) or not isinstance(content.get("segments"), list):
        raise ValueError('Expected {"segments": [{"path": "round.mp4", "start": 2, "duration": 5}]}')
    return content


def export_settings(args, path, content):
    settings = content.get("export", {})
    if not args.reuse_export:
        if settings:
            print("Using cuts only. To include saved settings, music, intro and captions, check the list "
                  "then add --reuse-export.", flush=True)
        settings = {}
    if not isinstance(settings, dict):
        raise ValueError("Invalid export settings")
    defaults = {"size": "1080p", "fps": 60, "music_gain": .24, "game_gain": 1.0}
    for key, default in defaults.items():
        if getattr(args, key) is None:
            setattr(args, key, settings.get(key, default))
    if args.size not in SIZES or type(args.fps) is not int or args.fps not in FPS:
        raise ValueError("Invalid output size or frame rate")
    args.music_gain = number(args.music_gain, zero=True)
    args.game_gain = number(args.game_gain, zero=True)
    if args.music:
        return local(args.music)
    if settings.get("music"):
        return local(settings["music"], path.parent)
    return None


def from_list(path, fps, content=None, *, clean=False):
    if content is None:
        content = read_list(path)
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
        segment = dict(path=str(source), start=start, duration=duration, reason="Explicit cut")
        if not clean and "accent" in entry:
            segment["accent"] = validate_accent(entry["accent"], duration)
        segments.append(segment)
    return segments


def relative(path, folder):
    try:
        return Path(os.path.relpath(path, folder)).as_posix()
    except ValueError:  # Windows drives may differ.
        return str(path)


def decoration_settings(args, path, content):
    saved = content.get("export", {}) if args.reuse_export else {}
    captions = None
    if args.captions:
        captions = local(args.captions)
    elif saved.get("captions"):
        captions = local(saved["captions"], path.parent)
    if args.clean:
        return None, captions
    intro = saved.get("intro", {})
    if not isinstance(intro, dict):
        raise ValueError("Invalid saved intro")
    result = {k: intro[k] for k in ("stats", "seconds", "name") if k in intro}
    if args.fire_intro:
        result["portrait"] = str(local(args.fire_intro))
    elif intro.get("portrait"):
        result["portrait"] = str(local(intro["portrait"], path.parent))
    for key in ("stats", "seconds", "name"):
        value = getattr(args, "intro_" + key)
        if value is not None:
            result[key] = value
    return result or None, captions


def save_list(path, segments, args, bed, profile=None, intro=None, captions=None):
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
    if intro:
        settings = dict(intro)
        if "portrait" in settings:
            settings["portrait"] = relative(settings["portrait"], path.parent)
        data["export"]["intro"] = settings
    if captions:
        data["export"]["captions"] = relative(captions, path.parent)
    if profile is not None:
        data["reference"] = profile
    if not args.cuts:
        data["target_seconds"] = round(args.seconds, 6)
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
    parser.add_argument("--style", choices=["auto", *STYLES], default="auto",
                        help="Adaptive by default. An explicit style overrides reference shot length.")
    parser.add_argument("--seconds", type=number, help="Target runtime, inferred when omitted")
    parser.add_argument("--reference", help="Local guide video for pacing and dynamics only")
    parser.add_argument("--clean", action="store_true", help="Remove accents and intro, keep dialogue")
    parser.add_argument("--fire-intro", metavar="CUTOUT.png", help="Transparent foreground for the opening")
    parser.add_argument("--intro-stats", type=int, nargs=2, metavar=("ROUNDS", "ENEMIES"),
                        help="Verified rounds in the magazine and enemies left (bilingual title)")
    parser.add_argument("--intro-seconds", type=number, help="Replace first 0.5-3s of picture (default 1.7)")
    parser.add_argument("--intro-name", help="Short ASCII player name")
    parser.add_argument("--captions", metavar="ZH-EN.srt",
                        help="Bilingual dialogue on output timeline, lowers added music during speech")
    parser.add_argument("--size", choices=SIZES, help="Canvas, fit with padding (default 1080p)")
    parser.add_argument("--fps", type=int, choices=FPS, help="Output frame rate (default 60)")
    parser.add_argument("--music", help="Local user-supplied soundtrack, played once")
    parser.add_argument("--music-gain", type=float, help="Music gain (default 0.24)")
    parser.add_argument("--source-gain", "--game-gain", dest="game_gain", type=float,
                        help="Original audio gain (default 1.0)")
    parser.add_argument("--cuts", help="Use explicit segments from a local JSON file instead of scanning")
    parser.add_argument("--reuse-export", action="store_true",
                        help="Restore export settings, intro, captions and music from a trusted list")
    parser.add_argument("--plan-only", action="store_true", help="Only produce the cut list")
    args = parser.parse_args(argv)
    if bool(args.inputs) == bool(args.cuts):
        parser.error("Choose either local recordings or --cuts EDIT.json")
    if args.cuts and args.reference:
        parser.error("Use --reference for the first cut, then --cuts to replay the saved edit.")
    if args.reuse_export and not args.cuts:
        parser.error("--reuse-export needs --cuts")
    try:
        out = Path(args.output).expanduser().absolute()
        if str(out).startswith(("//", "\\\\")) or "://" in args.output:
            raise ValueError("Choose a local output")
        if out.suffix.lower() != (".json" if args.plan_only else ".mp4"):
            raise ValueError("Use -o NAME.mp4 or --plan-only -o NAME.json")
        plan = out if args.plan_only else out.with_suffix(".cuts.json")
        if os.path.lexists(out) or os.path.lexists(plan):
            raise FileExistsError(f"Choose new names. Already exists: {out if os.path.lexists(out) else plan}")
        source_list = local(args.cuts) if args.cuts else None
        content = read_list(source_list) if source_list else {}
        bed = export_settings(args, source_list, content)
        intro, captions = decoration_settings(args, source_list, content)
        cues = []
        if captions:
            from captions import read_srt
            cues = read_srt(captions)
        if bed:
            media_info(bed, "audio")
        exe = find_ffmpeg()
        profile = None
        if args.cuts:
            segments = from_list(source_list, args.fps, content, clean=args.clean)
        else:
            from adaptive import arrange, default_seconds, scan
            guide = local(args.reference) if args.reference else None
            if guide:
                if not guide.is_file() or guide.suffix.lower() not in VIDEO:
                    raise ValueError("Choose a local reference video.")
                if bed and same_media(bed, guide):
                    raise ValueError("Choose separate music. A reference is never used as audio.")
            files = list(recordings(args.inputs, guide))
            if not files:
                raise ValueError("No recordings. Choose MP4, MKV, MOV, M4V, AVI or WebM.")
            if guide:
                from reference_profile import analyze_reference
                profile = analyze_reference(guide, exe)
                if profile["confidence"] == "low":
                    print("Reference has too little variation. Using automatic pacing.", flush=True)
                else:
                    print(f"Reference: {profile['shot_seconds']}s shots, "
                          f"relative intensity {profile['energy']}", flush=True)
            durations = [media_info(p) for p in files]
            if args.seconds is None:
                args.seconds = default_seconds(durations, profile)
            confident = profile is not None and profile["confidence"] != "low"
            if args.style == "auto" or confident:
                scans = []
                for i, (path, duration) in enumerate(zip(files, durations), 1):
                    print(f"Scanning {i}/{len(files)}  {path.name}", flush=True)
                    scans.append(scan(path, duration, exe, color=confident))
                segments = arrange(scans, args.seconds, profile=profile,
                                   pace=STYLES.get(args.style), clean=args.clean)
            else:
                segments = automatic(files, args.seconds, args.style, exe, durations=durations)
        if args.clean:
            for segment in segments:
                segment.pop("accent", None)
        if not segments:
            raise ValueError("No usable pictures found. Check for black frames or an empty cut list.")
        if any(s["duration"] < 0.5 / args.fps for s in segments):
            raise ValueError("A segment is shorter than half an output frame")
        total = sum(s["duration"] for s in segments)
        if intro:
            from fire_intro import validate
            validate(intro, segments[0]["duration"], args.fps)
        if cues and cues[-1][1] > total + .5 / args.fps:
            raise ValueError("Captions exceed the final edit. Retime the SRT on the output timeline.")
        out.parent.mkdir(parents=True, exist_ok=True)
        print(f"{len(segments)} cuts, {total:.2f}s. Check the cuts, picture and original sound.", flush=True)
        if not args.cuts and abs(total - args.seconds) > .05:
            print(f"Requested {args.seconds:.2f}s, selected {total:.2f}s without repeating footage.")
        if not args.plan_only:
            width, height = SIZES[args.size]
            render(segments, out, width=width, height=height, fps=args.fps, music=bed,
                   music_gain=args.music_gain, game_gain=args.game_gain, ffmpeg=exe,
                   intro=intro, cues=cues)
            check_export(out, total, args.fps, (width, height))
            print(f"MP4: {out}", flush=True)
        save_list(plan, segments, args, bed, profile, intro, captions)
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
