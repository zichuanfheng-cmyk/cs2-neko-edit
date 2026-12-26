"""Per-cut accents on a synthetic alignment chart and a test tone."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "cs2-neko-edit" / "scripts"))
from render_montage import find_ffmpeg, render, validate_accent


class AccentTest(unittest.TestCase):
    def test_only_finite_numeric_parameters_in_range(self):
        for bad in (None, [], True, "zoom", {"at": True}, {"at": .5, "lift": "0.01,negate"},
                    {"at": float("nan")}, {"at": .5, "punch": float("inf")}, {"at": 1},
                    {"at": -.1}, {"at": .1, "punch": .056}, {"at": .5, "lift": .066},
                    {"at": .1, "punch": -.01}, {"at": .1, "lift": -.01}, {"contrast": 1.09},
                    {"saturation": -.01}, {"saturation": 1.21}, {"saturation": False},
                    {"saturation": "1,hflip"}, {"saturation": float("nan")},
                    {"contrast": .93}, {"punch": .01}, {"lift": .01}, {"filter": "hflip"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_accent(bad, 1)
        for ok in ({}, {"saturation": 0}, {"saturation": 1.2}, {"contrast": .94},
                   {"at": 0, "punch": .055, "lift": .065, "contrast": 1.08}):
            self.assertEqual(validate_accent(ok, 1), ok)

    def test_saturation_changes_chroma_without_affecting_luma(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "color.mp4"
            subprocess.run([find_ffmpeg(), "-nostdin", "-v", "error", "-n",
                            "-f", "lavfi", "-i", "color=0xbc564b:r=24:s=160x90:d=1",
                            "-c:v", "libx264", str(path)], check=True)
            base = dict(path=path, start=.1, duration=.25)
            cuts = [base] + [dict(base, accent={"saturation": s}) for s in (1, 0, .5, 1.2)]
            result = render(cuts, folder / "comparison.mp4", fps=24, width=160, height=90)
            with av.open(str(result)) as c:
                frames = np.stack([f.to_ndarray(format="yuv420p") for f in c.decode(video=0)])
            self.assertEqual(len(frames), 30)
            np.testing.assert_allclose(frames[:, :90].mean(axis=(1, 2)), frames[0, :90].mean(), atol=1)
            chroma = abs(frames[:, 90:].astype(float) - 128).mean(axis=(1, 2))
            self.assertGreater(chroma[0], 20)
            np.testing.assert_allclose(chroma / chroma[0], np.repeat([1, 1, 0, .5, 1.2], 6), atol=.06)

    def test_one_centered_pulse_preserves_timing_audio_and_bars(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "原画.mp4"
            chart = "color=gray:r=60:s=320x180:d=2" + "".join(
                f",drawbox=x={x}:y=0:w=4:h=180:c=black:t=fill" for x in (32, 158, 284))
            subprocess.run([find_ffmpeg(), "-nostdin", "-v", "error", "-n",
                            "-f", "lavfi", "-i", chart,
                            "-f", "lavfi", "-i", "sine=frequency=410:duration=2",
                            "-c:v", "libx264", "-c:a", "aac", str(path)], check=True)
            cuts = [dict(path=path, start=1.4, duration=.5), dict(path=path, start=.2, duration=1)]

            def make(name):
                result = render(cuts, folder / name, fps=60, width=320, height=240)
                with av.open(str(result)) as c:
                    packets = [(p.pts, bytes(p)) for p in c.demux(audio=0) if p.size]
                with av.open(str(result)) as c:
                    values = []
                    for n, f in enumerate(c.decode(video=0)):
                        self.assertEqual(f.pts * f.time_base * 60, n)
                        values.append(f.to_ndarray(format="gray"))
                self.assertEqual(len(values), 90)
                self.assertTrue(packets)
                return packets, np.stack(values).astype(float)

            audio, before = make("before.mp4")
            cuts[1]["accent"] = {"at": .5, "lift": .065, "punch": .055, "contrast": .94}
            revised_audio, after = make("after.mp4")
            self.assertEqual(audio, revised_audio)
            np.testing.assert_allclose(before[:30], after[:30], atol=1)
            self.assertLess(after[:, :20].mean(), 2)
            # A constant contrast adjustment, plus one brief lift in cut two.
            self.assertGreater(after[40, 120, 159], before[40, 120, 159] + 2)
            light = after[:, 120, 60:90].mean(axis=1)
            self.assertGreater(light[60], light[40] + 10)
            self.assertAlmostEqual(light[85], light[40], delta=2)
            self.assertLess(light[:50].max(), light[60] - 8)

            def center(x):
                # Centroid of one dark mark relative to the gray field.
                strip = after[:, 120, x-14:x+14]
                weights = np.maximum(0, light[:, None] - strip - 10)
                return weights @ np.arange(x-14, x+14) / weights.sum(axis=1)

            np.testing.assert_allclose(center(160), 159.5, atol=.65)
            spread = center(286) - center(34)
            self.assertAlmostEqual(spread[60] / spread[40], 1.055, delta=.005)
            self.assertTrue(59 <= spread.argmax() <= 61)
            self.assertAlmostEqual(spread[85], spread[40], delta=.5)
            self.assertTrue(np.all(np.diff(spread[52:61]) > -.5))
            self.assertTrue(np.all(np.diff(spread[60:76]) < .5))
