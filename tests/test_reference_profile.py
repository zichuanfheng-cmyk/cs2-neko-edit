"""Synthetic local media checks for broad reference-video cues."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "cs2-neko-edit" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from reference_profile import _transitions, analyze_reference
from render_montage import find_ffmpeg


class ReferenceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.video = Path(folder.name) / "参考 1.mp4"
        self.ffmpeg = find_ffmpeg()

    def measure(self, frames, sound=None):
        inputs = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "128x72",
                  "-r", "16", "-i", "pipe:0"]
        if sound:
            inputs += ["-f", "lavfi", "-i", sound, "-c:a", "aac"]
        subprocess.run([self.ffmpeg, "-v", "error", "-y", *inputs, "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", str(self.video)],
                       input=np.asarray(frames, np.uint8).tobytes(), check=True)
        profile = analyze_reference(self.video, self.ffmpeg)
        self.assertNotIn(self.video.stem, json.dumps(profile, ensure_ascii=False, allow_nan=False))
        self.assertEqual(len(profile["energy"]), 8)
        self.assertTrue(all(0 <= n <= 1 for n in profile["energy"]))
        self.assertEqual(len(profile["cut_density"]), 8)
        self.assertTrue(all(n >= 0 for n in profile["cut_density"]))
        self.assertAlmostEqual(sum(profile["cut_density"]) * profile["duration"] / 8,
                               profile["cut_count"], delta=.0001)
        self.assertTrue(0 <= profile["colorfulness"] <= 1)
        self.assertTrue(2.5 <= profile["shot_seconds"] <= 14)
        return profile

    @staticmethod
    def scene(n=128):
        x = np.arange(128, dtype=np.uint8)
        image = np.tile(np.stack([x + 20, 230 - x, x], axis=1), (72, 1, 1))
        return [np.roll(image, i * 3, axis=1) for i in range(n)]

    def test_cuts_and_pan(self):
        # Fast horizontal movement and a sudden pan move the same palette.
        images = self.scene(192)
        images[80:] = [np.roll(f, 60, axis=1) for f in images[80:]]
        pan = self.measure(images)
        self.assertEqual(pan["cut_count"], 0)
        self.assertFalse(pan["has_audio"])
        edited = self.measure([f if i // 48 % 2 == 0 else 255 - f for i, f in enumerate(images)])
        self.assertEqual(edited["cut_count"], 3)
        self.assertAlmostEqual(edited["shot_seconds"], 3, delta=.1)
        self.assertEqual(edited["confidence"], "high")
        self.assertGreater(pan["shot_seconds"], edited["shot_seconds"])

    def test_same_palette_hard_cuts_and_density(self):
        images = self.scene(240)
        flipped = self.measure([f if i // 48 % 2 == 0 else f[:, ::-1] for i, f in enumerate(images)])
        self.assertEqual(flipped["cut_count"], 4)
        self.assertAlmostEqual(flipped["shot_seconds"], 3, delta=.05)
        np.testing.assert_allclose(flipped["cut_density"],
                                   np.array([0, 1, 0, 1, 1, 0, 1, 0]) * 8 / 15, atol=1e-6)

    def test_colorfulness(self):
        images = self.scene()
        grey = self.measure([np.repeat(f[:, :, :1], 3, axis=2) for f in images])
        self.assertLess(grey["colorfulness"], .02)
        self.assertGreater(self.measure(images)["colorfulness"], .25)

    def test_temporary_flash_and_contrast(self):
        images = self.scene()
        bright = self.measure(images)
        images[15:17] = [np.full_like(images[0], 255)] * 2
        flash = self.measure(images)
        self.assertGreater(flash["flash"], bright["flash"])
        self.assertEqual(flash["cut_count"], 0)
        flat = self.measure([f // 4 + 90 for f in self.scene()])
        self.assertLess(flat["contrast"], bright["contrast"])

    def test_turn_across_different_colours(self):
        # A broad whip-pan peak and an isolated cut can be equally strong.
        motion = np.zeros(80)
        motion[20:24] = [34, 65, 30, 21]
        motion[62] = 65
        colours = np.minimum(1, motion / 75)
        cuts, flashes = _transitions(np.full(80, 120.), motion, colours)
        self.assertEqual(list(cuts), [62])
        self.assertEqual(flashes, 0)

    def test_late_motion_and_loudness(self):
        images = self.scene()
        late = self.measure([images[0]] * 64 + images[64:])
        self.assertGreater(np.mean(late["energy"][4:]), np.mean(late["energy"][:4]) + .25)
        louder = self.measure(images, "sine=frequency=360:duration=8,volume=0.02:enable='lt(t,4)'")
        self.assertTrue(louder["audio_used"] and louder["has_audio"])
        self.assertGreater(np.mean(louder["energy"][4:]), np.mean(louder["energy"][:4]) + .15)
        silent = self.measure(images, "anullsrc=r=48000:cl=mono:d=8")
        self.assertTrue(silent["has_audio"])
        self.assertFalse(silent["audio_used"])

    def test_weak_references(self):
        images = self.scene()
        for sample in (images[:9], [images[0]] * 72, [f // 25 for f in images]):
            profile = self.measure(sample)
            self.assertEqual(profile["confidence"], "low")
            self.assertEqual(profile["shot_seconds"], 7.5)

    def test_only_local_video(self):
        for bad in ["https://example.org/ref.mp4", "//server/media.mp4", self.video.parent]:
            with self.assertRaises(ValueError):
                analyze_reference(bad, self.ffmpeg)


if __name__ == "__main__":
    unittest.main()
