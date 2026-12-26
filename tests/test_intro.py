"""Exercise the intro CLI on temporary geometry, a luma ramp and a test tone."""

from contextlib import redirect_stderr
from importlib.util import find_spec
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "cs2-neko-edit" / "scripts"))
from fire_intro import _visibility, main as insert_card
from montage import main
from render_montage import find_ffmpeg


class TransitionTest(unittest.TestCase):
    def test_no_double_exposure_and_readable_hold(self):
        for fps in (24, 25, 30, 50, 60):
            for seconds in (.5, 1.7, 3):
                n = round(fps * seconds)
                with self.subTest(fps=fps, seconds=seconds):
                    self.assertEqual(_visibility(0, n, fps, False), (1, 1))
                    weights = [_visibility(i, n, fps, True) for i in range(n)]
                    self.assertEqual(weights[0], (0, 0))
                    self.assertEqual(weights[-1], (0, 0))
                    self.assertGreaterEqual(weights.count((1, 1)), n / 2)
                    for plate, title in weights:
                        self.assertTrue(plate == 1 or title == 0)
                    for edge in (weights[:n//2], weights[n//2:][::-1]):
                        self.assertEqual(edge, sorted(edge))
                        for channel in zip(*edge):
                            self.assertTrue(any(0 < x < 1 for x in channel))


@unittest.skipUnless(find_spec("cv2"), "Install requirements-intro.txt to test intro rendering")
class IntroTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import cv2

        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.cuts = cls.root / "镜头 1.json"
        cls.png = cls.root / "几何 图形.png"
        # Changing brightness makes even a single skipped or repeated frame visible.
        subprocess.run([find_ffmpeg(), "-nostdin", "-v", "error", "-n",
                        "-f", "lavfi", "-i", "color=s=320x180:r=30:d=3,geq=lum='70+mod(N*19,108)':cb=128:cr=128",
                        "-f", "lavfi", "-i", "sine=frequency=410:duration=3",
                        "-c:v", "libx264", "-c:a", "aac", "图形.mp4"], cwd=cls.root, check=True)
        cuts = [{"path": "图形.mp4", "start": .5, "duration": 2},
                {"path": "图形.mp4", "start": 0, "duration": .5}]
        cls.cuts.write_text(json.dumps({"segments": cuts}), encoding="utf-8")
        pixels = np.zeros((320, 192, 4), dtype=np.uint8)
        pixels[24:300, 36:156] = [40, 220, 90, 255]
        for path, alpha in [(cls.png, None), (cls.root / "blank.png", 0), (cls.root / "solid.png", 255)]:
            if alpha is not None:
                pixels[:, :, 3] = alpha
            path.write_bytes(cv2.imencode(".png", pixels)[1].tobytes())

    def run_cli(self, cuts, out, *args, ok=True):
        argv = ["--cuts", str(cuts), "-o", str(out), *args]
        if out.suffix == ".json":
            argv.append("--plan-only")
        with redirect_stderr(io.StringIO()) as errors:
            try:
                status = main(argv)
            except SystemExit as exc:  # argparse
                status = exc.code
        self.assertEqual(status == 0, ok, errors.getvalue())
        self.assertEqual(out.exists(), ok)

    def decode(self, path, count=75):
        with av.open(str(path)) as c:
            packets = [(p.pts, p.dts, p.duration, p.time_base, bytes(p))
                       for p in c.demux(audio=0) if p.size]
            self.assertTrue(packets)
        with av.open(str(path)) as c:
            frames = []
            for n, frame in enumerate(c.decode(video=0)):
                self.assertEqual(frame.pts * frame.time_base * 30, n)
                frames.append(frame.reformat(width=160, height=90, format="gray").to_ndarray())
            self.assertEqual(len(frames), count)
        return packets, np.stack(frames).astype(float)

    def test_replay_stats_and_clean_preserve_timeline_and_audio(self):
        plan = self.root / "剪辑 清单" / "保存.json"
        settings = ["--fps", "30", "--size", "720p"]
        stats = ["--intro-stats", "0", "2"]
        self.run_cli(self.cuts, plan, *settings, *stats, "--fire-intro", str(self.png),
                     "--intro-name", "Test7")
        listing = plan.read_text(encoding="utf-8")
        self.assertIn("../" + self.png.name, listing)
        replay, plain, numbers = [self.root / name for name in ("回放.mp4", "clean.mp4", "stats.mp4")]
        self.run_cli(plan, replay, "--reuse-export")
        self.run_cli(plan, plain, "--reuse-export", "--clean")
        self.run_cli(self.cuts, numbers, *settings, *stats, "--intro-seconds", "0.5")
        audio, baseline = self.decode(plain)
        self.assertLess(baseline.std(axis=(1, 2)).max(), 2)
        with av.open(str(plain)) as c:
            self.assertTrue(any(np.abs(f.to_ndarray()).max() > .001 for f in c.decode(audio=0)))
        for path, end in [(replay, 51), (numbers, 15)]:
            with self.subTest(path=path.name):
                sound, frames = self.decode(path)
                self.assertEqual(audio, sound)
                difference = np.abs(frames - baseline).mean(axis=(1, 2))
                # The first source seek is 0.5s, but the title starts on output frame zero.
                self.assertGreater(difference[0], 5)
                self.assertGreater(difference[end // 2], 1)
                self.assertGreater(difference[3 * end // 4], .25)
                self.assertLess(difference[end - 1:].max(), 3)

        # Without explicit reuse, a stale external asset must never be needed.
        plan.write_text(listing.replace(self.png.name, "missing.png"), encoding="utf-8")
        self.run_cli(plan, self.root / "missing.json", "--reuse-export", ok=False)
        ignored = self.root / "cuts-only.json"
        self.run_cli(plan, ignored, *settings)
        self.assertEqual(json.loads(ignored.read_text(encoding="utf-8")),
                         json.loads(plain.with_suffix(".cuts.json").read_text(encoding="utf-8")))

    def test_insert_reveals_live_frames_and_copies_audio(self):
        source, out = self.root / "图形.mp4", self.root / "定点.mp4"
        args = [str(source), "--fire-intro", str(self.png), "--intro-seconds", "1", "-o", str(out)]
        for invalid in ("-1", "nan", "2", "3"):
            with self.subTest(start=invalid), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                insert_card([*args, "--start", invalid])
            self.assertFalse(out.exists())
        self.assertEqual(insert_card([*args, "--start", "0.5"]), 0)
        audio, baseline = self.decode(source, 90)
        sound, frames = self.decode(out, 90)
        self.assertEqual(audio, sound)
        delta = np.abs(frames - baseline).mean(axis=(1, 2))
        self.assertLess(delta[:16].max(), 3)
        self.assertLess(delta[44:].max(), 3)
        # Measure the plate over a changing background at both ends.
        corner = frames[:, 4, 4]
        for i in (16, 43):
            original = baseline[i, 4, 4]
            self.assertLess(corner[30] + 5, corner[i])
            self.assertLess(corner[i], original - 5)
        # The cutout stays still while the flame animates just outside its edge.
        hold = frames[20:37]
        self.assertLess(hold[:, 45, 80].std(), 2)
        self.assertGreater(hold[:, 25:65, 57:63].std(axis=0).max(), 5)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            insert_card(args)  # Never overwrite an approved export.

    def test_invalid_intro_rejected_before_writing_plan(self):
        self.run_cli(self.cuts, self.root / "picture.json", "--fire-intro", str(self.png))
        self.run_cli(self.cuts, self.root / "numbers.json", "--intro-stats", "99", "5")
        valid = ["--intro-stats", "0", "2"]
        cases = [["--fire-intro", str(self.root / name)] for name in ("blank.png", "solid.png")]
        cases += [["--intro-stats", a, b] for a, b in
                  [("-1", "2"), ("100", "2"), ("1", "0"), ("1", "6"), ("1.2", "2")]]
        cases += [[*valid, "--intro-name", "测试"]]
        cases += [[*valid, "--intro-seconds", s] for s in ("0.49", "nan", "2", "2.1", "3.01")]
        for args in cases:
            with self.subTest(args=args):
                self.run_cli(self.cuts, self.root / "invalid.json", *args, ok=False)


if __name__ == "__main__":
    unittest.main()
