"""Check the exported picture and sound, not just the generated filter graph."""
from contextlib import redirect_stderr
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
from captions import read_srt
from montage import main
from render_montage import find_ffmpeg


class DialogueTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "测试 01"
        self.folder.mkdir()
        self.sub = self.folder / "字幕.srt"
        self.sub.write_text("1\n00:00:01,000 --> 00:00:02,000\n弹匣空了！\nEmpty mag!\n", encoding="utf-8")

    def test_reject_incomplete_reversed_or_unsafe_pairs(self):
        self.assertEqual(read_srt(self.sub)[0][:2], (1, 2))
        for lines in ("Empty mag!", "Empty mag!\n没了", "没了\n{bad}Empty mag!", ""):
            self.sub.write_text("00:00:00,300 --> 00:00:01,000\n" + lines, encoding="utf-8")
            with self.assertRaises(ValueError):
                read_srt(self.sub)

    def test_cross_cut_subtitles_and_music_recovery(self):
        # Two silent shots and a constant test tone isolate the ducking gain.
        exe = find_ffmpeg()
        for kind, filename in (("color=c=0x202020:s=320x180:r=24:d=2", "video.mp4"),
                               ("sine=frequency=550:duration=4", "tone.wav")):
            subprocess.run([exe, "-nostdin", "-loglevel", "error", "-n", "-f", "lavfi",
                            "-i", kind, filename], check=True, cwd=self.folder)
        cuts = self.folder / "cuts.json"
        cuts.write_text(json.dumps({"segments": [{"path": "video.mp4", "start": 0, "duration": 1.5}] * 2}))
        plan = self.folder / "计划" / "plan.json"
        dest = self.folder / "结果.mp4"
        args = ["--cuts", str(cuts), "--captions", str(self.sub), "--size", "720p", "--fps", "24",
                "--music", str(self.folder / "tone.wav"), "--plan-only", "-o", str(plan)]
        self.assertEqual(main(args), 0)
        self.assertIn("../字幕.srt", plan.read_text(encoding="utf-8"))
        self.assertEqual(main(["--cuts", str(plan), "--reuse-export", "-o", str(dest)]), 0)
        with av.open(str(dest)) as movie:
            audio = np.concatenate([x.to_ndarray()[0] for x in movie.decode(audio=0)])
        def rms(t):
            window = audio[round(48000*t):round(48000*(t+.09))]
            return np.sqrt(np.mean(window**2))
        self.assertAlmostEqual(rms(1.25) / rms(.4), .5, delta=.04)
        self.assertAlmostEqual(rms(2.38) / rms(.4), 1, delta=.04)
        with av.open(str(dest)) as movie:
            peaks = [frame.to_ndarray(format="gray")[470:630].max() for frame in movie.decode(video=0)]
        self.assertEqual(len(peaks), 72)
        self.assertLess(max(peaks[:24] + peaks[48:]), 80)
        self.assertGreater(min(peaks[24:48]), 175)
        self.sub.write_text("00:00:02,000 --> 00:00:04,000\n没了\nEmpty!\n", encoding="utf-8")
        failed = self.folder / "bad.json"
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main([*args[:-1], str(failed)]), 1)
        self.assertFalse(failed.exists())


if __name__ == "__main__":
    unittest.main()
