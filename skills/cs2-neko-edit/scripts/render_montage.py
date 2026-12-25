"""Local, frame-accurate montage export. Requires FFmpeg with libx264."""

import math
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


def find_ffmpeg(ffmpeg=None):
    """Resolve an explicit executable, the system FFmpeg, or imageio's binary."""
    if ffmpeg is not None:
        resolved = shutil.which(os.fspath(ffmpeg))
        if not resolved:
            raise FileNotFoundError(f"Cannot run FFmpeg: {ffmpeg}")
        return resolved
    system = shutil.which("ffmpeg")
    if system:
        return system
    try:
        import imageio_ffmpeg
    except ImportError as exc:
        raise RuntimeError("Install FFmpeg or run python -m pip install imageio-ffmpeg") from exc
    return imageio_ffmpeg.get_ffmpeg_exe()


def _local(path):
    raw = os.fspath(path)
    if raw.startswith(("//", "\\\\")) or "://" in raw:
        raise ValueError("Only local paths are supported")
    return Path(raw).expanduser().absolute()


def _source(path):
    source = _local(path)
    if not source.is_file():
        raise FileNotFoundError(source)
    return str(source)


def _number(value, name):
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite non-negative number")
    return value


def _run(exe, *args):
    result = subprocess.run(
        [exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-n", *args],
        capture_output=True, encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise RuntimeError(f"FFmpeg failed ({result.returncode}): {result.stderr[-2400:].strip()}")
    return result.stdout


def _has_audio(exe, source):
    # A zero-packet stream report avoids ffprobe and human-readable stderr parsing.
    report = _run(
        exe, "-protocol_whitelist", "file", "-i", source,
        "-map", "0:V:0", "-map", "0:a:0?", "-c", "copy",
        "-frames:v", "0", "-frames:a", "0", "-f", "streamhash", "-",
    )
    return any(",a," in line for line in report.splitlines())


def _clip(exe, source, start, has_audio, frames, samples, width, height, fps, target):
    # Seek before decode. Allow a short tail for cuts between source frames.
    inputs = [
        "-protocol_whitelist", "file", "-ss", f"{start:.9f}",
        "-t", f"{frames / fps + 0.1:.9f}", "-i", source,
    ]
    if not has_audio:
        inputs.extend(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"])
    video = (
        f"fps={fps}:start_time=0,tpad=stop_mode=clone:stop_duration=0.1,"
        f"trim=end_frame={frames},"
        f"scale=w='max(2,trunc(min({width},{height}*dar)/2)*2)':"
        f"h='max(2,trunc(min({height},{width}/dar)/2)*2)':flags=lanczos,"
        f"setsar=1,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,format=yuv420p"
    )
    audio = (
        "aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,"
        f"apad=whole_len={samples},atrim=end_sample={samples}"
    )
    progress = _run(
        exe, *inputs, "-map", "0:V:0", "-map", "0:a:0" if has_audio else "1:a:0",
        "-vf", video, "-af", audio, "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "17", "-c:a", "pcm_s16le", "-map_metadata", "-1",
        "-map_chapters", "-1", "-progress", "pipe:1", "-nostats", str(target),
    )
    counts = [int(s[6:]) for s in progress.splitlines() if s.startswith("frame=")]
    if not counts or counts[-1] != frames:
        raise ValueError(f"Segment runs beyond available footage: {source} at {start:g}s")


def _mix(exe, manifest, music, game_gain, music_gain, duration, target):
    inputs = ["-protocol_whitelist", "file", "-f", "concat", "-safe", "1", "-i", str(manifest)]
    audio = f"[0:a:0]aresample=48000:async=1:first_pts=0,volume={game_gain}"
    if music is not None:
        inputs.extend(["-protocol_whitelist", "file", "-i", music])
        fade = min(0.5, duration / 4)
        audio += (
            f"[game];[1:a:0]aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,"
            f"volume={music_gain},afade=t=out:st={duration - fade:.9f}:d={fade:.9f}[bed];"
            "[game][bed]amix=inputs=2:duration=first:normalize=0"
        )
    audio += ",alimiter=limit=0.96:level=0:latency=1[mix]"
    _run(
        exe, *inputs, "-filter_complex", audio, "-map", "0:v:0", "-map", "[mix]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-map_metadata", "-1", "-map_chapters", "-1", "-movflags", "+faststart", str(target),
    )


def render(segments, output, *, music=None, width=1920, height=1080, fps=60,
           ffmpeg=None, music_gain=0.24, game_gain=1.0):
    """Render ordered {path, start, duration} cuts in seconds. Return the new MP4 Path.

    Gain values are linear. A single optional soundtrack runs once from its start.
    Each cut is encoded separately to bound decoder memory and command-line length.
    The intermediate video is stream-copied and audio encoded once at final mux.
    """
    dest = _local(output)
    if os.path.lexists(dest):
        raise FileExistsError(dest)
    if dest.suffix.lower() != ".mp4":
        raise ValueError("Output must have an .mp4 extension")
    if any(type(n) is not int or n <= 0 for n in (width, height, fps)) or width % 2 or height % 2:
        raise ValueError("Use positive integer fps and even positive integer dimensions")
    game_gain = _number(game_gain, "game_gain")
    music_gain = _number(music_gain, "music_gain")
    bed = _source(music) if music is not None else None
    cuts = [
        (_source(s["path"]), _number(s["start"], "start"), _number(s["duration"], "duration"))
        for s in segments
    ]
    if not cuts or any(duration < 0.5 / fps for _, _, duration in cuts):
        raise ValueError("Provide at least one cut and at least one frame per cut")
    exe = find_ffmpeg(ffmpeg)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".neko-", dir=dest.parent) as tmp:
        folder = Path(tmp)
        manifest = folder / "cuts.ffconcat"
        entries = ["ffconcat version 1.0"]
        audio_streams = {}
        seconds, total_frames, total_samples = 0.0, 0, 0
        for i, (source, start, duration) in enumerate(cuts):
            if source not in audio_streams:
                audio_streams[source] = _has_audio(exe, source)
            seconds += duration
            # Round cumulative boundaries, avoiding repeated fractional-frame errors.
            end = max(total_frames + 1, round(seconds * fps))
            samples = round(end * 48000 / fps)
            clip = folder / f"cut-{i}.mov"
            frames = end - total_frames
            _clip(exe, source, start, audio_streams[source], frames, samples - total_samples,
                  width, height, fps, clip)
            entries.extend([f"file {clip.name}", f"duration {frames / fps:.9f}"])
            total_frames, total_samples = end, samples
        manifest.write_text("\n".join(entries) + "\n", encoding="ascii")
        completed = folder / "complete.mp4"
        _mix(exe, manifest, bed, game_gain, music_gain, total_frames / fps, completed)
        # Never overwrite a file that appeared during rendering.
        try:
            os.link(completed, dest)
        except FileExistsError:
            raise
        except OSError:  # FAT/exFAT and some network shares lack hard links.
            with completed.open("rb") as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out)
    return dest
