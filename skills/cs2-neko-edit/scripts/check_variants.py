"""Read-only checks for constant-rate exports. Requires Python 3.10+ and PyAV.
python check_variants.py [--quick] [--same-audio] original.mp4 [revision.mp4 ...]
Packet equality tests compressed bytes and timing, not perceived sound or mix quality.
"""
import argparse
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

import av


def seconds(ticks, time_base):
    return None if ticks is None else ticks * Fraction(time_base)


def stamp(value):
    return "?" if value is None else f"{float(value):.6f}s"


class Track:
    def __init__(self, stream):
        self.video = stream.type == "video"
        self.tag = f"{stream.type}#{stream.index}"
        self.start = seconds(stream.start_time, stream.time_base)
        self.duration = seconds(stream.duration, stream.time_base)
        self.frames = stream.frames or None
        self.count = 0
        self.end = None
        self.packets = []
        ctx = stream.codec_context
        self.codec = ctx.name
        if self.video:
            self.size = (ctx.width, ctx.height)
            self.rate = Fraction(stream.guessed_rate or stream.average_rate or 0)
            self.sar = stream.sample_aspect_ratio or ctx.sample_aspect_ratio
            if not all(self.size) or self.rate <= 0:
                raise ValueError("Invalid video dimensions or frame rate")
            ctx.thread_type, ctx.thread_count = "AUTO", 4
        else:
            self.format = (ctx.name, ctx.sample_rate, ctx.layout.name)
            self.config = ctx.extradata

    def record(self, packet):
        if packet.pts is None or packet.dts is None:
            raise ValueError(f"{self.tag} packet {len(self.packets)} missing PTS/DTS")
        times = tuple(seconds(n, packet.time_base)
                      for n in (packet.pts, packet.dts, packet.duration))
        self.packets.append((times, sha256(packet).digest()))

    def decode(self, packet):
        for f in packet.decode():
            t = seconds(f.pts, f.time_base)
            if t is None or f.is_corrupt:
                raise ValueError(f"{self.tag} frame {self.count} missing PTS or corrupt")
            if self.video and (f.width, f.height) != self.size:
                raise ValueError(f"{self.tag} frame {self.count} changed dimensions")
            if not self.count:
                self.start = t
            else:
                delta = t - self.end
                tol = Fraction(f.time_base)
                if self.video:
                    tol = min(tol, Fraction(1, 2) / self.rate)
                if t <= self.previous or abs(delta) > tol:
                    raise ValueError(f"{self.tag} frame {self.count} PTS {stamp(t)}, "
                                     f"expected {stamp(self.end)}, offset {stamp(delta)}")
            self.count += 1
            self.previous = t
            self.end = (self.start + self.count / self.rate if self.video else
                        t + Fraction(f.samples, f.sample_rate))

    def report(self, quick):
        if not quick:
            if not self.count:
                raise ValueError(f"{self.tag} empty stream")
            if self.video and self.frames and self.frames != self.count:
                raise ValueError(f"Decoded {self.count} video frames, header {self.frames}")
            self.frames, self.duration = self.count, self.end - self.start
        if self.video:
            w, h = self.size
            desc = f"{self.codec} {w}x{h} SAR {self.sar or '?'} {self.rate} fps"
        else:
            desc = "{} {}Hz {}".format(*self.format)
        print(f"  {self.tag} {desc}, frames {self.frames or '?'}, "
              f"start {stamp(self.start)}, duration {stamp(self.duration)}")


def inspect(path, args):
    if not path.is_file():
        raise ValueError(f"Missing local file: {path}")
    with av.open(str(path), "r", options={"protocol_whitelist": "file"}) as c:
        if len(c.streams.video) != 1 or not c.streams.audio:
            raise ValueError("Expected one video and at least one audio stream")
        video = c.streams.video[0]
        audio = list(c.streams.audio)
        streams = [video] + audio
        tracks = {s.index: Track(s) for s in streams}
        if not args.quick or args.same_audio:
            for packet in c.demux(*(audio if args.quick else streams)):
                tr = tracks[packet.stream.index]
                if args.same_audio and not tr.video and packet.size:
                    tr.record(packet)
                if not args.quick:
                    tr.decode(packet)  # Include the final decoder flush.
        v, *sounds = tracks.values()
        for tr in tracks.values():
            tr.report(args.quick)
        for tr in sounds:
            if args.same_audio and not tr.packets:
                raise ValueError(f"{tr.tag} no audio packets")
            if tr.start is not None and v.start is not None:
                print(f"  {tr.tag} A/V start offset {stamp(tr.start - v.start)}")
        return v, sounds


def compare(reference, current, exact):
    a, old = reference
    b, new = current
    errors = []
    for field in ("frames", "rate", "start", "duration"):
        x, y = getattr(a, field), getattr(b, field)
        if x != y:
            delta = f" (delta {float(y-x):+.6f})" if None not in (x, y) else ""
            errors.append(f"video {field}: {x} -> {y}{delta}")
    if len(old) != len(new):
        errors.append(f"audio track count: {len(old)} -> {len(new)}")
    for x, y in zip(old, new):
        if x.format != y.format:
            errors.append(f"{y.tag} format: {x.format} -> {y.format}")
        if not exact:
            continue
        if x.config != y.config:
            errors.append(f"{y.tag} codec configuration differs")
        if len(x.packets) != len(y.packets):
            errors.append(f"{y.tag} packets: {len(x.packets)} -> {len(y.packets)}")
        for i, ((t, p), (u, q)) in enumerate(zip(x.packets, y.packets)):
            if t != u or p != q:
                errors.append(f"{y.tag} first difference at packet {i}, "
                              f"payload {'same' if p == q else 'different'}, "
                              f"PTS/DTS/duration {tuple(map(stamp, t))} -> {tuple(map(stamp, u))}")
                break
        else:
            if len(x.packets) == len(y.packets):
                print(f"  {y.tag} {len(y.packets)} packet payloads and times match")
    for error in errors:
        print("  FAIL", error)
    return not errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--quick", action="store_true", help="Read headers only, plus audio packets if requested")
    parser.add_argument("--same-audio", action="store_true", help="Compare all audio packet hashes and timestamps")
    args = parser.parse_args()
    if args.same_audio and len(args.files) < 2:
        parser.error("--same-audio needs a reference and a revision")
    print("QUICK (no frame decoding)" if args.quick else "FULL (CFR decode)")
    ok = True
    for i, path in enumerate(args.files):
        print(path, flush=True)
        try:
            data = inspect(path, args)
            if i == 0:
                reference = data
            else:
                ok = compare(reference, data, args.same_audio) and ok
        except (av.error.FFmpegError, ValueError, OSError) as exc:
            print("  FAIL", exc)
            ok = False
            if i == 0:
                break
    print("PASS" if ok else "REVIEW")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
