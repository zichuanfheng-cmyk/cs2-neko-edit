"""End-to-end tests. Media is temporary and entirely synthetic."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import av
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "cs2-neko-edit" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from highlights import _audio_signals, select_highlights
from render_montage import find_ffmpeg
from montage import recordings


class MontageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        cls.first = cls.folder / "回合 1.mp4"
        cls.other = cls.folder / "round 2.mp4"
        cls.black = cls.folder / "black.mp4"
        cls.tone = cls.folder / "test.wav"

        def generate(*args):
            subprocess.run([find_ffmpeg(), "-nostdin", "-v", "error", "-n", *args],
                           check=True, cwd=cls.folder)

        generate("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=5",
                 "-f", "lavfi", "-i", "sine=frequency=420:duration=5",
                 "-c:v", "libx264", "-c:a", "aac", str(cls.first))
        generate("-f", "lavfi", "-i", "testsrc2=s=180x320:r=25:d=3",
                 "-c:v", "libx264", str(cls.other))
        generate("-f", "lavfi", "-i", "color=c=black:s=160x90:r=25:d=1",
                 "-c:v", "libx264", str(cls.black))
        generate("-f", "lavfi", "-i", "sine=frequency=750:duration=1", str(cls.tone))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_script(self, *args, script="montage.py", ok=True):
        result = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / script), *args],
                                cwd=self.folder, capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_clean_ignores_trimmed_accent_but_keeps_source_gain(self):
        plan = self.folder / "trim.json"
        plan.write_text(json.dumps({"segments": [
            {"path": self.first.name, "start": 1, "duration": 1, "accent": {"at": 2}}
        ]}), encoding="utf-8")
        args = ["--cuts", plan.name, "--plan-only", "-o", "trimmed.json"]
        self.run_script(*args, ok=False)
        self.run_script(*args, "--clean", "--source-gain", "0.75")
        result = json.loads((self.folder / "trimmed.json").read_text(encoding="utf-8"))
        self.assertNotIn("accent", result["segments"][0])
        self.assertEqual(result["export"]["game_gain"], .75)

    def test_motion_without_audio_and_black(self):
        cuts = select_highlights(self.other, 3, clip_length=1, count=2)
        self.assertGreater(len(cuts), 0)
        for cut in cuts:
            self.assertGreaterEqual(cut["start"], 0)
            self.assertLessEqual(cut["start"] + cut["duration"], 3)
        for a, b in zip(cuts, cuts[1:]):
            self.assertLessEqual(a["start"] + a["duration"], b["start"])
        self.assertEqual(select_highlights(self.black, 1), [])

    def test_steady_bias_and_quiet_audio_do_not_override_motion(self):
        # A steady low tone, tiny noise or missing audio is not an action cue.
        t = np.arange(8000) / 8000
        for pcm in (np.full(8000, 100), 10000 * np.sin(2*np.pi*80*t),
                    np.random.default_rng(2).normal(0, 3, 8000)):
            with patch("highlights._blocks", return_value=[pcm.astype("<i2").tobytes()]):
                onsets, low = _audio_signals([], 4, impact=True)
            self.assertFalse(low.any())
            self.assertTrue(np.isfinite(onsets).all())

    def test_low_frequency_burst_across_read_boundaries(self):
        t = np.arange(8000) / 8000
        samples = (13000 * np.sin(2*np.pi*80*t)).astype("<i2")
        samples[:2000] = samples[6000:] = 0
        parts = [samples[:4000].tobytes(), samples[4000:].tobytes()]
        with patch("highlights._blocks", return_value=parts):
            _, low = _audio_signals([], 4, impact=True)
        np.testing.assert_allclose(low, [0, 1, 1, 0], atol=.01)

    def test_sustained_exchange_can_beat_noisy_lead_in(self):
        visible = np.ones(40, dtype=bool)
        motion = np.full(40, 0.6)
        onsets = np.r_[np.full(20, .62), np.full(20, .4)]
        low = np.r_[np.zeros(20), np.ones(20)]
        with patch("highlights._vision", return_value=(visible, motion)):
            for feature, expected in [(low, 5), (np.zeros(40), 0)]:
                with patch("highlights._audio_signals", return_value=(onsets.copy(), feature.copy())):
                    best = select_highlights(self.first, 10, count=1, clip_length=5, impact=True)
                # The edge penalty may slide a cut by one analysis bin.
                self.assertAlmostEqual(best[0]["start"], expected, delta=0.25)

    def test_impact_is_opt_in_and_silent_recordings_still_work(self):
        for style in ("impact", "balanced"):
            self.run_script(self.other, "--style", style, "--seconds", "2",
                            "--plan-only", "-o", style + ".json")
        def read(style):
            return (self.folder / (style + ".json")).read_bytes()
        self.assertEqual(read("impact"), read("balanced"))

    def test_auto_decode_rerender_compare(self):
        self.run_script(self.first, "--style", "fast", "--seconds", "2", "--size", "720p",
                        "--fps", "30", "-o", "wide.mp4")
        plan = json.loads((self.folder / "wide.cuts.json").read_text(encoding="utf-8"))
        self.assertEqual(plan["segments"][0]["path"], self.first.name)
        self.assertAlmostEqual(plan["seconds"], 2)
        first = plan["segments"][0]
        self.assertAlmostEqual(first["source_end"] - first["start"], 2)
        self.assertEqual(first["timeline_start"], 0)
        self.run_script("--cuts", "wide.cuts.json", "--size", "4:3", "--fps", "30", "-o", "phone.mp4")
        self.run_script("--same-audio", "wide.mp4", "phone.mp4", script="check_variants.py")
        self.run_script("wide.mp4", "phone.mp4", "-o", "review.html", "--at", "30f=mid",
                        script="make_compare.py")
        html = (self.folder / "review.html").read_text(encoding="utf-8")
        self.assertIn("wide.mp4", html)
        self.assertNotIn("/*COMPARE_DATA*/null", html)
        self.assertNotIn(self.folder / "wide.mp4", list(recordings([self.folder])))

    def test_manual_order_mixed_audio_and_duration(self):
        cuts = {"segments": [{"path": self.other.name, "start": 0.2, "duration": 0.5},
                             {"path": self.first.name, "start": 1.3, "duration": 1}]}
        (self.folder / "edit.json").write_text(json.dumps(cuts), encoding="utf-8")
        self.run_script("--cuts", "edit.json", "--music", self.tone, "--size", "720p", "-o", "edit.mp4")
        self.run_script("edit.mp4", script="check_variants.py")
        with av.open(str(self.folder / "edit.mp4")) as c:
            self.assertEqual(c.streams.video[0].frames, 90)
            self.assertEqual(c.streams.audio[0].codec_context.sample_rate, 48000)
            self.assertTrue(any(abs(f.to_ndarray()).max() > 0.001 for f in c.decode(audio=0)))

    def test_plan_only_no_clobber(self):
        self.run_script(self.first, "--plan-only", "-o", "plan.json")
        data = (self.folder / "plan.json").read_bytes()
        self.run_script(self.other, "--plan-only", "-o", "plan.json", ok=False)
        self.assertEqual((self.folder / "plan.json").read_bytes(), data)
        self.run_script(self.other, "-o", self.first, ok=False)
        self.assertFalse((self.folder / "plan.mp4").exists())

    def test_bad_inputs(self):
        bad = {"segments": [{"path": self.first.name, "start": 6, "duration": 1}]}
        (self.folder / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
        for args in [["--cuts", "bad.json"], [self.first, "--seconds", "nan"],
                     ["https://example.org/x.mp4"], [self.black]]:
            self.run_script(*args, "-o", "bad.mp4", ok=False)
        self.assertFalse((self.folder / "bad.mp4").exists())


if __name__ == "__main__":
    unittest.main()
