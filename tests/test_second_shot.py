"""The tutorial must run from an installed skill without a project or source media."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import av
import numpy as np

SKILL = Path(__file__).resolve().parents[1] / "skills" / "cs2-neko-edit"
DEMO = SKILL / "examples" / "second-shot"


class SecondShotTest(unittest.TestCase):
    def test_example_with_real_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "new edit"
            subprocess.run([sys.executable, str(DEMO / "make_demo.py"), str(dest)],
                           cwd=tmp, check=True, stdout=subprocess.PIPE)
            self.assertTrue((dest / "review.html").is_file())
            instructions = (DEMO / "README.md").read_text("utf-8")
            half = re.search(r"```json\n(.*?)\n```", instructions, re.S).group(1)
            (dest / "half.json").write_text(half, encoding="utf-8")
            subprocess.run([sys.executable, str(SKILL / "scripts" / "montage.py"),
                            "--cuts", "half.json", "--size", "720p", "--fps", "30",
                            "-o", "half.mp4"], cwd=dest, check=True, stdout=subprocess.PIPE)
            previews = {}
            for name, frame in (("late", 84), ("early", 60), ("half", 69)):
                with self.subTest(name=name):
                    cuts = json.loads((dest / f"{name}.cuts.json").read_text("utf-8"))["segments"]
                    self.assertAlmostEqual(sum(c["duration"] for c in cuts[:2])*30, frame)
                    self.assertAlmostEqual(cuts[2]["start"]*30, frame)
                    with av.open(str(dest / f"{name}.mp4")) as clip:
                        self.assertEqual(clip.streams.video[0].average_rate, 30)
                        previews[name] = [f.reformat(width=96, height=54, format="gray")
                                          .to_ndarray() for f in clip.decode(video=0)]
                        self.assertEqual(len(previews[name]), 120)
                    with av.open(str(dest / f"{name}.mp4")) as clip:
                        rate = clip.streams.audio[0].codec_context.sample_rate
                        samples = np.concatenate([f.to_ndarray()[0] for f in clip.decode(audio=0)])
                        start = round(2.8*rate)
                        # The second strike must be audible on the intended frame.
                        self.assertGreater(np.abs(samples[start:start+rate//30]).max(), .03)
                        self.assertLess(np.abs(samples[start-rate//15:start-rate//30]).max(), .01)
            # Independent of the JSON, find the actual range of different pictures.
            late = np.asarray(previews["late"], dtype=float)
            for name, start in (("early", 60), ("half", 69)):
                delta = np.abs(late - previews[name]).mean(axis=(1, 2))
                self.assertEqual(np.flatnonzero(delta > 5).tolist(), list(range(start, 84)))
