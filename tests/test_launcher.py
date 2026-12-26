"""Launcher tests use no gameplay and never start a real montage process."""

from fractions import Fraction
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import start
except ModuleNotFoundError as exc:
    if exc.name not in ("tkinter", "_tkinter"):
        raise
    raise unittest.SkipTest("The optional desktop launcher needs Tk") from exc


class LauncherTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.inputs = [str(root / name) for name in ("录屏 1.mp4", "录屏 2.mkv")]
        self.reference = str(root / "参考 A & B.mp4")
        self.music = str(root / "我的 音乐.wav")
        self.output = root / "集锦.mp4"
        for path in [*self.inputs, self.reference, self.music]:
            Path(path).touch()

    def test_auto_and_legacy_call(self):
        for value in ("", "  ", "自动", "auto"):
            args = start.command(self.inputs, self.output, "auto", value, "")
            self.assertEqual(args[2:], [*self.inputs, "-o", str(self.output), "--style", "auto"])
        args = start.command(self.inputs, self.output, "impact", " 42.5 ", self.music)
        self.assertEqual(args[-6:], ["--style", "impact", "--seconds", "42.5", "--music", self.music])

    def test_reference_is_not_a_source_or_soundtrack(self):
        args = start.command(self.inputs, self.output, "fast", "", self.music, self.reference)
        self.assertEqual(args[2:args.index("-o")], self.inputs)
        self.assertEqual(args[-6:], ["--style", "fast", "--reference", self.reference,
                                    "--music", self.music])
        args = start.command(self.inputs, self.output, "auto", "15", "", self.reference)
        self.assertNotIn("--music", args)
        self.assertEqual(args[-4:], ["--seconds", "15", "--reference", self.reference])

    def test_reject_duplicate_and_missing_footage(self):
        for inputs in ([], [*self.inputs, self.reference]):
            with self.assertRaises(ValueError):
                start.command(inputs, self.output, "auto", "", "", self.reference)
        with self.assertRaises(ValueError):
            start.command(self.inputs, self.output, "auto", "", self.reference, self.reference)
        alias = self.output.with_name("另一个名字.mp4")
        try:
            os.link(self.inputs[-1], alias)
        except OSError:
            self.skipTest("No hard links on this filesystem")
        with self.assertRaises(ValueError):
            start.command(self.inputs, self.output, "auto", "", "", str(alias))

    def test_invalid_duration_and_occupied_output(self):
        for value in ("-1", "0", "nan", "inf", "十二"):
            with self.assertRaises(ValueError):
                start.command(self.inputs, self.output, "auto", value, "")
        self.output.with_suffix(".cuts.json").touch()
        with self.assertRaises(ValueError):
            start.command(self.inputs, self.output, "auto", "", "")

    def test_complete_workflow_without_rendering(self):
        try:
            root = start.tk.Tk()
        except start.tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        self.addCleanup(root.destroy)
        window = start.Launcher(root)
        with patch.object(start.messagebox, "showinfo") as alert, \
                patch.object(start.filedialog, "askopenfilename") as choose, \
                patch.object(start.filedialog, "askopenfilenames") as recordings:
            choose.return_value = self.reference
            window.pick_reference()
            recordings.return_value = [self.reference]
            window.pick_videos()
            self.assertFalse(window.inputs)
            recordings.return_value = self.inputs
            window.pick_videos()
            choose.return_value = self.inputs[1]
            window.pick_reference()
            self.assertEqual(window.reference.get(), self.reference)
            choose.return_value = self.reference
            window.pick_music()
            self.assertEqual(window.music.get(), "")
            self.assertEqual(alert.call_count, 3)
            choose.return_value = self.music
            window.pick_music()
        clear = [b for b in window.controls if b.cget("text") == "清除"]
        clear[0].invoke()
        self.assertEqual(window.reference.get(), "")
        self.assertEqual(window.music.get(), self.music)
        clear[1].invoke()
        with patch.object(start.subprocess, "Popen") as process:
            window.start()
            self.addCleanup(window.log.close)
            args = process.call_args.args[0]
            self.assertEqual(args[2:], [*self.inputs, "-o", window.output.get(), "--style", "auto"])
            process.return_value.poll.return_value = 0
            Path(window.output.get()).touch()
            av = MagicMock()
            video = av.open.return_value.__enter__.return_value.streams.video[0]
            video.duration, video.time_base = 631, Fraction(1, 60)
            with patch.dict(sys.modules, av=av):
                window.poll()
            self.assertIn("10.52", window.status.get())


if __name__ == "__main__":
    unittest.main()
