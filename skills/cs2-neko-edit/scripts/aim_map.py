"""Local POV retiming in seconds. No file writes or audio processing.
Run with a JSON input path to emit frame source times and event anchors as JSON.
"""
import json
import math
import sys
from pathlib import Path


class AimMap:
    def __init__(self, duration, ramps, shots, fps=60):
        self.duration = float(duration)
        self.fps = float(fps)
        if not all(math.isfinite(x) and x > 0 for x in [self.duration, self.fps]):
            raise ValueError("Expected positive, finite duration and fps")
        self.shots = sorted(map(float, shots))
        if any(not 0 <= s < self.duration for s in self.shots):
            raise ValueError("Shot outside the source clip")
        self.windows = []
        saved = previous = 0.0
        for a, b, peak in ramps:
            a, b, peak = map(float, (a, b, peak))
            if not (previous <= a < b <= self.duration and math.isfinite(peak) and peak > 1):
                raise ValueError("Use sorted, disjoint source intervals with peak > 1")
            if any(a - 1/self.fps <= s <= b + 1/self.fps for s in self.shots):
                raise ValueError("Ramp touches a shot. Shorten or omit this ramp.")
            length = 2 * (b - a) / (1 + peak)
            if length < 2 / self.fps:
                raise ValueError("Fewer than two output frames. Reduce peak or omit this ramp.")
            self.windows.append((a, b, a - saved, length, peak))
            saved += b - a - length
            previous = b
        self.out_duration = self.duration - saved

    def source_at(self, t):
        """Integrate 1 + (peak - 1) * sin(pi * u)^2 inside each window."""
        if not 0 <= t <= self.out_duration:
            raise ValueError("Time outside the output clip")
        saved = 0.0
        for a, b, start, length, peak in self.windows:
            if t < start:
                break
            if t < start + length:
                u = (t - start) / length
                return a + length * (u + (peak - 1) * (u/2 - math.sin(math.tau*u)/(2*math.tau)))
            saved += b - a - length
        return t + saved

    def output_at(self, source):
        """Inverse for markers and audio anchors, in continuous seconds."""
        if not 0 <= source <= self.duration:
            raise ValueError("Time outside the source clip")
        saved = 0.0
        for a, b, start, length, _ in self.windows:
            if source < a:
                break
            if source < b:
                lo, hi = start, start + length
                for _ in range(48):
                    mid = (lo + hi) / 2
                    if self.source_at(mid) < source:
                        lo = mid
                    else:
                        hi = mid
                return (lo + hi) / 2
            saved += b - a - length
        return source - saved

    def report(self):
        frames = range(round(self.fps * self.out_duration))
        return {"duration_s": self.out_duration,
                "source_s_by_frame": [self.source_at(i/self.fps) for i in frames],
                "shots_source_output_s": [[s, self.output_at(s)] for s in self.shots]}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python aim_map.py clip.json")
    params = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    print(json.dumps(AimMap(**params).report(), allow_nan=False))
