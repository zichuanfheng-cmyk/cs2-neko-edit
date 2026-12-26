"""Short fire opener for montage.py or an existing constant-rate MP4."""

import argparse
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from captions import ass_header


def _opencv():
    try:
        import cv2
    except ImportError as e:
        raise RuntimeError("Fire opener needs python -m pip install -r requirements-intro.txt") from e
    return cv2


def _read_actor(path):
    cv = _opencv()
    p = Path(path)
    if p.suffix.lower() != ".png" or not p.is_file() or p.stat().st_size > 64_000_000:
        raise ValueError("Use a local transparent PNG cutout up to 64 MB")
    raw = p.read_bytes()
    if (not raw.startswith(b"\x89PNG\r\n\x1a\n") or
            int.from_bytes(raw[16:20], "big") * int.from_bytes(raw[20:24], "big") > 32_000_000):
        raise ValueError("Expected a PNG up to 32 megapixels")
    image = cv.imdecode(np.frombuffer(raw, np.uint8), cv.IMREAD_UNCHANGED)
    if image is None or image.ndim != 3 or image.shape[2] != 4:
        raise ValueError("A cutout needs a transparent background (RGBA PNG)")
    if image.dtype == np.uint16:
        image = (image >> 8).astype(np.uint8)
    alpha = image[:, :, 3]
    if alpha.min() > 24 or alpha.max() < 128:
        raise ValueError("Provide both a visible subject and transparent background")
    x, y, w, h = cv.boundingRect((alpha > 20).astype(np.uint8))
    return image[y:y+h, x:x+w]


def validate(intro, first_duration, fps):
    if not isinstance(intro, dict):
        raise ValueError("Invalid intro settings")
    stats = intro.get("stats")
    if stats is not None and not (isinstance(stats, (list, tuple)) and len(stats) == 2 and
                                  all(type(n) is int for n in stats) and
                                  0 <= stats[0] <= 99 and 1 <= stats[1] <= 5):
        raise ValueError("Use --intro-stats ROUNDS ENEMIES (0..99 and 1..5)")
    name = intro.get("name") or ""
    if not isinstance(name, str) or len(name) > 24 or not name.isascii() or not name.isprintable():
        raise ValueError("Use a short printable ASCII player tag up to 24 characters")
    seconds = intro.get("seconds", 1.7)
    if type(seconds) not in (int, float) or not .5 <= seconds <= 3:
        raise ValueError("Use 0.5 to 3 seconds for the intro")
    if round(seconds * fps) >= round(first_duration * fps):
        raise ValueError("Leave gameplay after the opening. Shorten the intro or extend the first cut.")
    if intro.get("portrait"):
        _read_actor(intro["portrait"])
    elif not stats:
        raise ValueError("Choose --fire-intro CUTOUT.png or --intro-stats ROUNDS ENEMIES")


def _frame(exe, folder, inputs, filters, w, h):
    result = subprocess.run(
        [exe, "-nostdin", "-loglevel", "error", *inputs, "-vf", filters,
         "-frames:v", "1", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"],
        capture_output=True, cwd=folder,
    )
    if result.returncode or len(result.stdout) != w * h * 3:
        raise RuntimeError("Cannot render intro. Check the input, Chinese fonts and FFmpeg libass. "
                           + result.stderr.decode(errors="replace")[-450:])
    return np.frombuffer(result.stdout, np.uint8).reshape(h, w, 3)


def _labels(exe, folder, stats, w, h, portrait):
    """Draw a matte once with libass. No OS-specific font paths or untrusted text."""
    cv = _opencv()
    text = ass_header(w, h)
    ammo, enemies = stats
    left = ("空弹匣", "EMPTY MAG") if not ammo else (
        f"剩 {ammo} 发", f"{ammo} ROUND" + ("S" if ammo != 1 else "") + " LEFT")
    right = (f"{enemies} 个敌人", "1 ENEMY" if enemies == 1 else f"{enemies} ENEMIES")
    stacked = h > w and not portrait
    side_by_side = portrait and h <= w
    width = w * (.69 if stacked else .285 if side_by_side else .36)
    size = min(width / 3.6, h * .22)
    panels = np.zeros((h, w), np.uint8)
    for side, (zh, en) in enumerate((left, right)):
        x = w * (.5 if stacked else ((.18, .82) if side_by_side else (.26, .74))[side])
        y = h * ((.31, .64)[side] if stacked else .17 if h > w else .47)
        if not portrait:
            a, b = w * (.424 if stacked else .207), size * .99
            cy = y + .25 * size
            points = np.int32([[x-a+.20*b, cy-b], [x+a, cy-b],
                               [x+a-.20*b, cy+b], [x-a, cy+b]])
            cv.fillConvexPoly(panels, points, 255, lineType=cv.LINE_AA)
        for row, label in enumerate((zh, en)):
            pos = rf"\pos({round(x)},{round(y + row * size * .81)})"
            style = rf"\fs{round(size)}" if not row else rf"\fnArial\fs{round(size * .34)}\fsp1"
            text += rf"Dialogue: 0,0:00:00.00,0:00:02.00,Main,,0,0,0,,{{{pos}{style}}}{label}" + "\n"
    (folder / "title.ass").write_text(text, encoding="utf-8")
    matte = _frame(exe, folder, ["-f", "lavfi", "-i", f"color=black:s={w}x{h}"],
                   "ass=title.ass", w, h)[:, :, 1]
    return matte, panels


def _smooth(x):
    t = np.clip(x, 0, 1)
    return t * t * (3 - 2 * t)


class Fire:
    """A low-resolution flow field follows the silhouette, not its bounding box."""

    def __init__(self, cv, mask):
        self.cv = cv
        scale = min(640 / mask.shape[1], 400 / mask.shape[0])
        small = cv.resize(mask, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
        self.h, self.w = small.shape
        solid = (small > 115).astype(np.uint8)
        self.d = (cv.distanceTransform(1 - solid, cv.DIST_L2, 5)
                  - cv.distanceTransform(solid, cv.DIST_L2, 5))
        self.y, self.x = np.indices(self.d.shape, dtype=np.float32)
        ys, xs = np.where((self.d > 0) & (self.d < 2.5))
        if not len(xs):
            raise ValueError("No visible outline. Check the transparency and fonts.")
        # The flame sweeps from shoulder height to the top edge.
        self.delay = .06 + .32 * (ys.max() - self.y) / max(1, int(ys.max() - ys.min()))
        self.heat = np.zeros_like(self.d)
        rng = np.random.default_rng(43)
        self.turbulence = []
        for radius in (29, 11, 4):
            grid = rng.standard_normal((self.h * 4 // radius, self.w // radius + 3), dtype=np.float32)
            self.turbulence.append(cv.resize(grid, (self.w + 30, self.h * 4),
                                             interpolation=cv.INTER_CUBIC))
        idx = rng.integers(len(xs), size=115)
        self.sparks = list(zip(xs[idx], ys[idx], rng.random(len(idx)), rng.uniform(-21, 21, len(idx))))

    def step(self, t, fps):
        cv, d = self.cv, self.d
        def flow(field, speed):
            offset = (self.w / 2 + 14 + 5 * math.sin(t * 4), self.h / 2 + 15 + t * speed)
            return cv.getRectSubPix(field, (self.w, self.h), offset)
        a, b, c = [flow(field, speed) for field, speed in zip(self.turbulence, (62, 106, 83))]
        gate = _smooth((t - self.delay + .22 + .044 * b) / .22)
        drift = 60 / fps
        carried = cv.remap(self.heat, self.x + (a + .85*b + .44*c) * drift,
                           self.y + (2.05 + .46*b) * drift, cv.INTER_LINEAR)
        core = _smooth((4.8 + 1.35*b + .85*c - d) / 4) * gate
        self.heat = np.maximum(core, carried * (.883 ** drift)) * _smooth((d + 4) / 3)
        fire = np.maximum(0, self.heat * (1.04 + .17*b + .10*c))
        glow = cv.GaussianBlur(fire, (0, 0), 4) + cv.GaussianBlur(fire, (0, 0), 13)
        for x, y, phase, vx in self.sparks:
            age = (phase + t * 1.6) % 1
            if gate[y, x] > .5:
                sx, sy = round(x + age * vx), round(y - age * 52)
                cv.line(fire, (sx, sy), (sx, sy + 1), math.sin(age * math.pi) * .87, 1)
        light = np.stack((.05*glow + 2.6*fire**3, .52*glow + 2.7*fire**1.65,
                          1.42*glow + 3.8*fire), axis=-1)
        # Keep the face and text solid, with a narrow warm bounce inside the edge.
        light *= (.13 + .87 * _smooth((d + 2) / 3))[:, :, None]
        return np.uint8((1 - np.exp(-light)) * 255)


def _visibility(i, count, fps, fade_in):
    """Return plate and foreground weights. Never dissolve two sharp images together."""
    # Reserve at least half the card for reading, even on a 0.5s insert.
    limit = max(1, count // 4)
    release = min(limit, max(1, round(.26 * fps)))
    phase = (count - 1 - i) / release
    if fade_in:
        attack = min(limit, max(1, round(.18 * fps)))
        phase = min(phase, i / attack)
    return float(_smooth(2 * phase)), float(_smooth(2 * phase - 1))


def render_intro(exe, path, source, start, intro, w, h, fps, *, fade_in=False):
    """start seeks into the source. Only an insert after output frame zero needs an attack."""
    import av
    cv = _opencv()
    actor, stats = intro.get("portrait"), intro.get("stats")
    folder = path.parent
    frame = _frame(exe, folder, ["-protocol_whitelist", "file", "-ss", f"{float(start):.9f}", "-i", str(source),
                                 "-map", "0:V:0"], f"scale={w}:{h}:force_original_aspect_ratio=increase,"
                                 f"crop={w}:{h}", w, h)
    small = cv.resize(frame, (max(w // 12, 1), max(h // 12, 1)), interpolation=cv.INTER_AREA)
    blur = cv.resize(cv.GaussianBlur(small, (0, 0), 1.2), (w, h))
    base = cv.addWeighted(blur, .27, np.full_like(blur, (18, 15, 9)), 1, 0)
    plate = base.copy()
    ink = np.zeros((h, w), np.uint8)
    if stats:
        ink, mask = _labels(exe, folder, stats, w, h, bool(actor))
        if not actor:
            base[mask > 0] = (22, 19, 13)
    else:
        mask = np.zeros((h, w), np.uint8)
    if actor:
        cutout = _read_actor(actor)
        vertical = h > w and bool(stats)
        scale = min(h * (.685 if vertical else .88) / cutout.shape[0],
                    w * (.42 if stats and h <= w else .90) / cutout.shape[1])
        size = tuple(max(1, round(v * scale)) for v in (cutout.shape[1], cutout.shape[0]))
        layer = cv.resize(cutout, size, interpolation=cv.INTER_LINEAR)
        ah, aw = layer.shape[:2]
        left = (w - aw) // 2
        y = h - ah
        mask[:] = 0
        mask[y:, left:left+aw] = layer[:, :, 3]
        alpha = layer[:, :, 3:] / np.float32(255)
        roi = base[y:, left:left+aw]
        roi[:] = layer[:, :, :3] * alpha + roi * (1 - alpha)
    if stats:
        colors = np.empty_like(base)
        colors[:] = (212, 244, 250)
        if h > w and not actor:
            colors[h//2:] = (23, 167, 255)
        else:
            colors[:, w//2:] = (23, 167, 255)
        fraction = ink[:, :, None] / np.float32(255)
        base = np.uint8(colors * fraction + base * (1 - fraction))
    if intro.get("name"):
        tag = "/// " + intro["name"]
        factor = min(w / 1360, h / 760)
        length = cv.getTextSize(tag, cv.FONT_HERSHEY_DUPLEX, factor, 2)[0][0]
        factor *= min(1, .35 * w / length)
        cv.putText(base, tag, (round(w*.045), round(h*.92)), cv.FONT_HERSHEY_DUPLEX,
                   factor, (217, 241, 251), max(1, round(factor * 1.7)), cv.LINE_AA)
    fire = Fire(cv, mask)
    protected = (ink > 0) | (mask >= 128)
    count = round(intro.get("seconds", 1.7) * fps)
    # QuickTime Animation carries straight alpha into FFmpeg's existing overlay.
    # This reveals the live, already fitted/graded frame, never a frozen copy.
    with av.open(str(path), "w", format="mov") as movie:
        stream = movie.add_stream("qtrle", rate=fps)
        ctx = stream.codec_context
        ctx.width, ctx.height, ctx.pix_fmt = w, h, "argb"
        inverse = cv.bitwise_not(base)
        bgra = np.empty((h, w, 4), np.uint8)
        for i in range(count):
            opacity, subject = _visibility(i, count, fps, fade_in)
            light = cv.resize(fire.step(i / float(fps), float(fps)), (w, h), interpolation=cv.INTER_LINEAR)
            light[protected] = 0
            picture = cv.add(base, cv.multiply(inverse, light, scale=1/255))
            if subject < 1:
                picture = cv.addWeighted(plate, 1 - subject, picture, subject, 0)
            bgra[:, :, :3] = picture
            bgra[:, :, 3] = round(255 * opacity)
            for packet in stream.encode(av.VideoFrame.from_ndarray(bgra, format="bgra")):
                movie.mux(packet)
        for packet in stream.encode():
            movie.mux(packet)
    return count


def main(argv=None):
    """Overlay a card without cutting the timeline or remixing the audio."""
    import av
    from render_montage import _local, _run, _source, find_ffmpeg

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("video", help="Local constant-frame-rate MP4")
    parser.add_argument("-o", "--output", required=True, help="New MP4")
    parser.add_argument("--start", type=float, default=0, help="Output seconds, rounded to a frame")
    parser.add_argument("--intro-seconds", type=float, default=1.7, help="Total card time including fades")
    parser.add_argument("--fire-intro", metavar="CUTOUT.png")
    parser.add_argument("--intro-stats", type=int, nargs=2, metavar=("ROUNDS", "ENEMIES"))
    parser.add_argument("--intro-name", help="Short ASCII player tag")
    args = parser.parse_args(argv)
    try:
        source, output = _local(args.video), _local(args.output)
        if source.suffix.lower() != ".mp4" or output.suffix.lower() != ".mp4" or output.exists():
            raise ValueError("Use a local MP4 and a new .mp4 output path")
        with av.open(_source(source), options={"protocol_whitelist": "file"}) as movie:
            if len(movie.streams.video) != 1:
                raise ValueError("Expected one video track")
            video = movie.streams.video[0]
            w, h = video.codec_context.width, video.codec_context.height
            fps, frames = video.average_rate, video.frames
            if (video.start_time != 0 or w % 2 or h % 2 or not frames or not fps
                    or fps != video.guessed_rate):
                raise ValueError("Use a constant-rate export starting at zero with even dimensions")
        if not math.isfinite(args.start) or not 0 <= args.start < frames / fps:
            raise ValueError("--start must fall within the video")
        offset = round(args.start * fps)
        intro = dict(seconds=args.intro_seconds, stats=args.intro_stats, name=args.intro_name,
                     portrait=_source(args.fire_intro) if args.fire_intro else None)
        validate(intro, (frames - offset) / fps, fps)
        exe = find_ffmpeg()
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".neko-", dir=output.parent) as tmp:
            card = Path(tmp) / "intro.mov"
            render_intro(exe, card, source, offset / fps, intro, w, h, fps, fade_in=offset > 0)
            graph = (f"[1:v]settb={fps.denominator}/{fps.numerator},setpts=PTS+{offset}[card];"
                     "[0:v][card]overlay=eof_action=pass:repeatlast=0[out]")
            _run(exe, "-protocol_whitelist", "file", "-i", str(source), "-i", str(card),
                 "-filter_complex", graph, "-map", "[out]", "-map", "0:a?",
                 "-fps_mode:v", "passthrough", "-c:v", "libx264", "-crf", "16",
                 "-c:a", "copy", "-movflags", "+faststart", str(output))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
