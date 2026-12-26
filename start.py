"""Optional desktop launcher for the same local montage CLI used by the skill."""

from datetime import datetime
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, font, messagebox, ttk


SCRIPT = Path(__file__).resolve().parent / "skills" / "cs2-neko-edit" / "scripts" / "montage.py"
VIDEO = [("本地视频", "*.mp4 *.mkv *.mov *.webm *.avi *.m4v"), ("所有文件", "*")]
MUSIC = [("本地音频", "*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus"), ("所有文件", "*")]
STYLES = [("自动", "auto"), ("紧凑", "fast"), ("均衡", "balanced"),
          ("强节奏", "impact"), ("长镜头", "cinematic")]


def occupied(path):
    return os.path.lexists(path) or os.path.lexists(path.with_suffix(".cuts.json"))


def default_output(first):
    folder = Path(first).parent
    base = datetime.now().strftime("NEKO-%Y%m%d-%H%M%S")
    path = folder / f"{base}.mp4"
    index = 1
    while occupied(path):
        index += 1
        path = folder / f"{base}-{index}.mp4"
    return path


def check_reference(inputs, reference, music):
    if not reference:
        return
    ref = Path(reference)

    def same(item):
        source = Path(item)
        try:
            return ref.samefile(source)
        except FileNotFoundError:
            return ref.resolve() == source.resolve()
        except OSError as exc:
            raise ValueError("无法读取文件，请重新选择本地文件。") from exc

    if any(same(item) for item in inputs):
        raise ValueError("参考视频和游戏录屏选了同一个文件。请换一条参考视频或清除参考。")
    if music and same(music):
        raise ValueError("参考视频只用来分析风格。请另选配乐或清除配乐。")


def command(inputs, output, style, seconds, music, reference=""):
    if not inputs:
        raise ValueError("请先选择一段或多段游戏录屏。")
    check_reference(inputs, reference, music)
    if output.suffix.lower() != ".mp4" or occupied(output):
        raise ValueError("请选择新的 MP4 文件名，避免覆盖已有视频或剪辑清单。")
    args = [sys.executable, str(SCRIPT), *inputs, "-o", str(output), "--style", style]
    seconds = seconds.strip()
    if seconds.lower() not in ("", "自动", "auto"):
        try:
            length = float(seconds)
        except ValueError:
            length = 0
        if not math.isfinite(length) or length <= 0:
            raise ValueError("请填写大于 0 的秒数，或留空让程序决定时长。")
        args.extend(["--seconds", seconds])
    if reference:
        args.extend(["--reference", reference])
    if music:
        args.extend(["--music", music])
    return args


def success_message(target):
    # Read the finished video track, including any rounding to whole frames.
    try:
        import av
        with av.open(str(target), options={"protocol_whitelist": "file"}) as movie:
            video = movie.streams.video[0]
            if video.duration and video.time_base:
                return f"已生成 {float(video.duration * video.time_base):.2f} 秒的集锦。"
    except (ImportError, OSError, ValueError, IndexError):
        pass
    return "已生成集锦，成片路径见上方输出位置。"


def error_hint(detail):
    if "No module named" in detail or "pip install" in detail:
        return "请先按照 README 在当前 Python 环境里安装运行依赖。"
    if "No usable pictures" in detail or "No recordings" in detail:
        return "没有找到可用画面，请选择非全黑的 MP4、MKV、MOV、WebM、AVI 或 M4V 录屏。"
    if "Already exists" in detail:
        return "输出位置已有同名文件，请选择新的文件名。"
    return "请检查录屏能否播放、输出位置是否可写，以及磁盘空间是否充足。"


def open_folder(folder):
    try:
        if sys.platform == "win32":
            os.startfile(str(folder))
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])
    except OSError:
        messagebox.showinfo("成片目录", str(folder))


class Launcher:
    def __init__(self, root):
        self.root = root
        self.inputs = ()
        self.auto_name = True
        self.process = None
        self.controls = []
        self.style = tk.StringVar(value="auto")
        self.seconds = tk.StringVar()
        self.videos = tk.StringVar(value="可同时选择多段录屏")
        self.reference = tk.StringVar()
        self.music = tk.StringVar()
        self.output = tk.StringVar()
        self.status = tk.StringVar(value="未选配乐时只保留录屏原声。")

        root.title("NEKO · CS2 高光集锦")
        root.resizable(True, False)
        root.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(".", background="#f4f7f6", foreground="#183436")
        family = font.nametofont("TkDefaultFont").actual("family")
        style.configure("Title.TLabel", font=(family, 18, "bold"))
        style.configure("Hint.TLabel", foreground="#4e6565")
        style.configure("TButton", padding=(10, 6))
        style.configure("Go.TButton", background="#006c5c", foreground="white", padding=(18, 9))
        style.map("Go.TButton", background=[("disabled", "#76958f"), ("active", "#005549")])
        style.configure("TProgressbar", background="#008472")

        page = ttk.Frame(root, padding=24)
        page.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        page.columnconfigure(1, weight=1)
        ttk.Label(page, text="NEKO  ·  CS2 高光集锦", style="Title.TLabel").grid(
            row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(page, text="选好录屏就能生成。想借鉴喜欢的视频，可以加一条参考。全程在本机处理。",
                  style="Hint.TLabel").grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 16))

        def button(row, col, text, action):
            widget = ttk.Button(page, text=text, command=action, width=8)
            widget.grid(row=row, column=col, padx=(6, 0))
            self.controls.append(widget)

        for row, (name, var, caption, action) in enumerate([
            ("游戏录屏", self.videos, "选择录屏", self.pick_videos),
            ("参考可选", self.reference, "选择参考", self.pick_reference),
            ("配乐可选", self.music, "选择音乐", self.pick_music),
            ("输出位置", self.output, "另存为", self.pick_output),
        ], start=2):
            ttk.Label(page, text=name).grid(row=row, column=0, sticky="w", padx=(0, 14))
            entry = ttk.Entry(page, textvariable=var, state="readonly", width=44)
            entry.grid(row=row, column=1, sticky="ew", ipady=4, pady=6)
            if var is self.output:
                self.output_entry = entry
            button(row, 2, caption, action)
            if var in (self.reference, self.music):
                button(row, 3, "清除", lambda v=var: v.set(""))
                var.trace_add("write", lambda *_, e=entry: e.after_idle(e.xview_moveto, 1))

        options = ttk.Frame(page)
        options.grid(row=6, column=0, columnspan=4, sticky="ew", pady=(16, 6))
        ttk.Label(options, text="剪辑风格").pack(side="left", padx=(0, 14))
        for label, key in STYLES:
            choice = ttk.Radiobutton(options, text=label, variable=self.style, value=key)
            choice.pack(side="left", padx=(0, 12))
            self.controls.append(choice)
        ttk.Label(options, text="秒").pack(side="right")
        length = ttk.Entry(options, textvariable=self.seconds, width=7, justify="center")
        length.pack(side="right", padx=7, ipady=3)
        self.controls.append(length)
        ttk.Label(options, text="时长（留空自动）").pack(side="right")
        ttk.Label(page, style="Hint.TLabel",
                  text="参考视频只借节奏、强弱和画面风格。手选风格优先，配乐需另选。\n"
                       "自动选段可能漏掉击杀，生成后可在剪辑清单中微调。").grid(
            row=7, column=0, columnspan=4, sticky="w")
        self.progress = ttk.Progressbar(page, mode="indeterminate")
        self.progress.grid(row=8, column=0, columnspan=4, sticky="ew", pady=(16, 12))
        actions = ttk.Frame(page)
        actions.grid(row=9, column=0, columnspan=4, sticky="ew")
        self.go = ttk.Button(actions, text="生成集锦", style="Go.TButton", command=self.start)
        self.go.pack(side="right")
        self.controls.append(self.go)
        self.folder = ttk.Button(actions, text="打开文件夹", state="disabled")
        self.folder.pack(side="right", padx=10)
        ttk.Label(actions, textvariable=self.status).pack(side="left")
        root.update_idletasks()
        root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())

    def separate_files(self, inputs, reference, music):
        try:
            check_reference(inputs, reference, music)
        except ValueError as exc:
            messagebox.showinfo("检查设置", str(exc))
            return False
        return True

    def pick_videos(self):
        paths = filedialog.askopenfilenames(title="选择一段或多段游戏录屏", filetypes=VIDEO)
        if paths and self.separate_files(paths, self.reference.get(), self.music.get()):
            self.inputs = paths
            self.videos.set(f"共 {len(paths)} 段  ·  " + "、".join(Path(p).name for p in paths))
            if self.auto_name:
                self.output.set(str(default_output(paths[0])))
                self.output_entry.xview_moveto(1)
            self.status.set("准备就绪。")
            self.folder.state(["disabled"])

    def pick_reference(self):
        path = filedialog.askopenfilename(title="选择一条喜欢的参考视频", filetypes=VIDEO)
        if path and self.separate_files(self.inputs, path, self.music.get()):
            self.reference.set(path)

    def pick_music(self):
        path = filedialog.askopenfilename(title="选择本地配乐", filetypes=MUSIC)
        if path and self.separate_files(self.inputs, self.reference.get(), path):
            self.music.set(path)

    def pick_output(self):
        current = Path(self.output.get()) if self.output.get() else default_output(Path.cwd() / "clip")
        path = filedialog.asksaveasfilename(
            title="选择新的 MP4 文件名", initialdir=str(current.parent), initialfile=current.name,
            filetypes=[("MP4 视频", "*.mp4")], defaultextension=".mp4", confirmoverwrite=False)
        if path:
            self.auto_name = False
            self.output.set(path)
            self.output_entry.xview_moveto(1)
            self.folder.state(["disabled"])
            self.status.set("已选择输出位置。")

    def start(self):
        if self.process is not None:
            return
        if self.inputs and self.auto_name and occupied(Path(self.output.get())):
            self.output.set(str(default_output(self.inputs[0])))
            self.output_entry.xview_moveto(1)
        target = Path(self.output.get())
        try:
            args = command(self.inputs, target, self.style.get(), self.seconds.get(),
                           self.music.get(), self.reference.get())
        except ValueError as exc:
            messagebox.showinfo("检查设置", str(exc))
            return
        try:
            self.log = tempfile.TemporaryFile()
            self.process = subprocess.Popen(
                args, stdin=subprocess.DEVNULL, stdout=self.log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as exc:
            if hasattr(self, "log"):
                self.log.close()
            messagebox.showerror("无法启动剪辑", str(exc))
            return
        for widget in self.controls + [self.folder]:
            widget.state(["disabled"])
        self.status.set("正在分析参考视频和录屏并导出…" if self.reference.get() else "正在分析录屏并导出…")
        self.progress.start(12)
        self.root.after(250, self.poll)

    def poll(self):
        code = self.process.poll()
        if code is None:
            self.root.after(250, self.poll)
            return
        self.process = None
        self.progress.stop()
        for widget in self.controls:
            widget.state(["!disabled"])
        target = Path(self.output.get())
        with self.log as log:
            if code == 0 and target.is_file():
                self.status.set(success_message(target))
                self.folder.configure(command=lambda: open_folder(target.parent))
                self.folder.state(["!disabled"])
                return
            log.seek(max(0, log.tell() - 1600))
            detail = log.read().decode("utf-8", "replace").strip()
        self.status.set("生成失败，可调整后重试。")
        messagebox.showerror("未能生成集锦", error_hint(detail) + "\n\n" + detail[-600:])

    def close(self):
        if self.process is None or messagebox.askyesno(
                "正在生成集锦", "关闭后任务将继续在后台运行，无法在此查看结果。仍要关闭吗？"):
            self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Launcher(window)
    window.mainloop()
