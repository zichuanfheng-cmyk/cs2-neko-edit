"""Behavior tests for the automatic and reference-driven editing paths."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import av
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "cs2-neko-edit" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from adaptive import Activity, arrange, default_seconds, _lengths
from render_montage import find_ffmpeg
from montage import main, recordings


def signal(name, seconds, strength=.5):
    data = np.full(int(seconds * 4), strength)
    data[len(data)//2:len(data)//2+2] += .25
    return Activity(name, seconds, np.ones_like(data, bool), data, data, .2)


def guide(energy, **kwargs):
    return dict(dict(energy=energy, confidence="high", contrast=.6,
                     shot_seconds=5., duration=15., flash=.5), **kwargs)


class AdaptiveTests(unittest.TestCase):
    def test_short_recordings_and_no_repeats(self):
        tracks = [signal(str(i), 2) for i in range(3)]
        for profile in [None, guide([.5] * 8, shot_seconds=14)]:
            seconds = default_seconds([2, 2, 2], profile)
            parts = arrange(tracks, seconds, profile=profile)
            self.assertAlmostEqual(sum(p["duration"] for p in parts), 6)
            self.assertEqual({p["path"] for p in parts}, {"0", "1", "2"})
        parts = arrange([signal("long", 35)], 50, pace=5)
        last = 0
        for part in parts:
            self.assertGreaterEqual(part["start"] + 1e-7, last)
            last = part["start"] + part["duration"]
            self.assertLessEqual(last, 35.000001)

    def test_short_opening_ignores_peaks_outside_the_cut(self):
        track = signal("clip", 30, .1)
        track.energy[0] = 1
        track.energy[50:52] = .95
        cut, = arrange([track], .2)
        self.assertEqual((cut["start"], cut["duration"]), (0., .2))
        self.assertNotIn("accent", cut)

    def test_energy_changes_story_and_accents(self):
        tracks = [signal("a", 12, .25), signal("b", 12, .65), signal("c", 12, .42)]
        rising = [.3, .2, .2, .4, .3, .5, .8, .95]
        a = arrange(tracks, 15, profile=guide(rising, colorfulness=0.))
        b = arrange(tracks, 15, profile=guide(rising[::-1]))
        self.assertEqual((a[-1]["path"], b[0]["path"]), ("b", "b"))
        self.assertGreater(a[-1]["accent"]["punch"], 0)
        self.assertGreater(a[-1]["accent"]["lift"], 0)
        self.assertEqual(a[0]["accent"]["saturation"], 0)
        self.assertNotIn("punch", a[0]["accent"])
        self.assertAlmostEqual(sum(s["duration"] for s in a), 15)
        blank = guide([0] * 8, confidence="low")
        self.assertEqual(arrange(tracks, 15, profile=blank), arrange(tracks, 15))
        clean = arrange(tracks, 15, profile=guide(rising), clean=True)
        self.assertTrue(all("accent" not in s for s in clean))
        self.assertEqual([s["start"] for s in a], [s["start"] for s in clean])

    def test_loud_hold_can_still_be_a_long_shot(self):
        energy, lengths = _lengths([.6]*8, 30, 8, {"cut_density": [0, 2] * 4})
        self.assertAlmostEqual(sum(lengths), 30)
        self.assertGreater(lengths[0], lengths[1])
        self.assertTrue(np.allclose(energy, .6))

    def test_reference_never_becomes_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            ref = folder / "参考.mp4"
            ref.write_bytes(b"demo")
            shutil.copyfile(ref, folder / "copied.mp4")
            src = folder / "recording.mp4"
            src.write_bytes(b"game")
            self.assertEqual(list(recordings([folder, ref], ref)), [src])

    def test_reference_to_mp4_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def generate(*args):
                subprocess.run([find_ffmpeg(), "-nostdin", "-v", "error", "-n", *args],
                               check=True, cwd=root)
            video = root / "player.mp4"
            ref = root / "example.mp4"
            generate("-f", "lavfi", "-i", "testsrc2=s=320x180:d=6:r=30", str(video))
            generate("-f", "lavfi", "-i", "testsrc2=s=240x144:d=4:r=30",
                     "-f", "lavfi", "-i", "sine=frequency=1200:duration=4", str(ref))
            original = root / "output.mp4"
            self.assertEqual(main([str(root), "--reference", str(ref), "--size", "720p",
                                   "--fps", "30", "-o", str(original)]), 0)
            listing = original.with_suffix(".cuts.json")
            data = json.loads(listing.read_text(encoding="utf-8"))
            self.assertNotIn(ref.name, str(data))
            self.assertEqual(data["reference"]["has_audio"], True)
            self.assertEqual(data["target_seconds"], 4)
            self.assertTrue(all(c["path"] == video.name for c in data["segments"]))
            # The reference has sound. The recording does not.
            with av.open(str(original)) as f:
                self.assertFalse(any(np.abs(a.to_ndarray()).max() > 1e-4 for a in f.decode(audio=0)))
            ref.unlink()
            generate("-f", "lavfi", "-i", "sine=frequency=250:duration=4", "mix.wav")
            data["export"].update(music="mix.wav", music_gain=.5)
            listing.write_text(json.dumps(data), encoding="utf-8")
            replay = root / "second.mp4"
            self.assertEqual(main(["--cuts", str(listing), "--reuse-export",
                                   "--game-gain", ".75", "-o", str(replay)]), 0)
            with av.open(str(replay)) as f:
                self.assertEqual(f.streams.video[0].average_rate, 30)
                self.assertEqual(f.streams.video[0].codec_context.height, 720)
                self.assertTrue(any(np.abs(a.to_ndarray()).max() > .001 for a in f.decode(audio=0)))
            result = json.loads(replay.with_suffix(".cuts.json").read_text(encoding="utf-8"))
            self.assertEqual(result["export"]["game_gain"], .75)
            self.assertEqual(result["segments"][0]["accent"], data["segments"][0]["accent"])


if __name__ == "__main__":
    unittest.main()
