# 命令行和手动改剪点

## 用命令行，或在 macOS / Linux 上运行

在仓库根目录使用 Python 3.10+ 的独立环境，首次安装后再执行剪辑。图形界面需要 Tk，命令行不需要。下面的 `python` 指当前环境的解释器。

```sh
python -m pip install -r skills/cs2-neko-edit/requirements.txt
python skills/cs2-neko-edit/scripts/montage.py "round.mp4" --seconds 30 --style balanced -o "highlights.mp4"
```

也可执行 `python start.py` 打开中文界面。程序优先使用 PATH 中的 FFmpeg，否则尝试 imageio-ffmpeg 附带的版本。建议使用支持 libx264 和 AAC 的 FFmpeg 6+。导出时请为中间文件留出磁盘空间。

## 这版能剪到什么程度

| 输入和意图 | 这版怎么处理 |
| --- | --- |
| MP4、MKV、MOV、WebM、AVI、M4V | 传一个文件、多个文件或一层录屏文件夹。按活动强度挑选，按输入顺序和源时间拼接 |
| 想紧凑一点，或多留几秒 | `fast`、`balanced`、`cinematic` 分别以约 4、7.5、12 秒为一段。目标时长随素材调整 |
| 保留枪声或加配乐 | 默认保留第一条音轨，可能包括语音。缺失音轨时补静音。`--music "my-track.wav"` 从头叠入一次，短于成片时后段只留原声 |
| 做手机版 | `--size 4:3` 或 `--size 9:16` 等比补边，保住准星和 HUD。逐镜重构见[画面手册](../skills/cs2-neko-edit/references/picture.md) |
| 有准确时间点 | 直接用剪辑清单指定，绕过自动筛选。适合完整残局、定点返修和按原时序做双版 |

**局限**　快速模式可能选中跑图、闪光弹和解说。它还不能核实击杀归属、自动识别完整残局、直接把 `.dem` 转成视频或逐枪精准对拍。想精剪时可以让助手按[回合选片](../skills/cs2-neko-edit/references/selection.md)与[音乐和原声](../skills/cs2-neko-edit/references/music.md)核对。导出不包含 Resolve 工程。

## 只改一刀

假设原录屏叫 `round.mp4`。只留 12–18.5 秒和 47–55 秒，把下面内容存成旁边的 `edit.json`。路径相对清单所在目录，单位为秒。改动时只要填源文件、起点和时长。`source_end`（源片终点）和 `timeline_start`（成片入点）会在导出时重新计算。

```json
{
  "segments": [
    {"path": "round.mp4", "start": 12, "duration": 6.5},
    {"path": "round.mp4", "start": 47, "duration": 8}
  ]
}
```

```sh
python skills/cs2-neko-edit/scripts/montage.py --cuts edit.json -o "take-2.mp4"
python skills/cs2-neko-edit/scripts/check_variants.py "take-2.mp4"
```

也可以直接改自动生成的 `highlights.cuts.json` 副本。`--cuts` 只读取 `segments`，需重新传入想保留的配乐、增益、尺寸和帧率。想先看候选时，把自动剪辑命令的 `-o "highlights.mp4"` 换成 `--plan-only -o "draft.json"`。旧文件不会被覆盖。双版检查和同帧播放器见[验片指南](../skills/cs2-neko-edit/references/review.md)。
