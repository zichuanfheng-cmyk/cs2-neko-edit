# 命令行和手动改剪点

只想看看怎么改一刀，可以先跑[四秒台球练习](../skills/cs2-neko-edit/examples/second-shot/README.md)。原片、声音和两版 MP4 都会在本机生成。

剪口播、教程、旅行等素材，先看片和听原声，按内容选段。把下面的内容保存为 `cuts.json`，放在视频旁边，换成自己的文件名和实际秒数。`start` 从每条原片的开头算，`duration` 是取用时长。

```json
{"segments":[
  {"path":"完成效果.mp4","start":1,"duration":2},
  {"path":"操作录屏.mp4","start":4.5,"duration":8}
]}
```

按下节安装依赖后，从仓库根目录执行，清单路径换成自己的。

```sh
python skills/cs2-neko-edit/scripts/montage.py --cuts "cuts.json" --fps 30 --source-gain 1 -o "教程.mp4"
```

这条命令先放两秒成品，再放八秒操作。`--source-gain` 控制原声增益，1 表示保持原有增益，旧参数 `--game-gain` 仍可使用。剪短旧片段后，用 `--clean` 可以忽略原先的强调效果和片头。清单按段拼接，跨镜保留对白需另外剪音轨。

## 用命令行，或在 macOS / Linux 上运行

在仓库根目录使用 Python 3.10+ 的独立环境，首次安装后再执行剪辑。图形界面需要 Tk，命令行不需要。下面的 `python` 指当前环境的解释器。

```sh
python -m pip install -r skills/cs2-neko-edit/requirements.txt
python skills/cs2-neko-edit/scripts/montage.py "round.mp4" -o "highlights.mp4"
```

也可执行 `python start.py` 打开中文界面。程序优先使用 PATH 中的 FFmpeg，否则尝试 imageio-ffmpeg 附带的版本。建议使用支持 libx264 和 AAC 的 FFmpeg 6+。导出时请为中间文件留出磁盘空间。

## 加双语字幕和火焰片头

用 Codex 时直接说你想改哪儿，比如「片头把人换成我，解说听清楚点」。给一张正脸照和录屏，告诉它哪张是你。喜欢的效果也可以截图发过来。

命令行和桌面初剪不会自行听译。用命令行时，在剪点定好后加 `--captions 双语.srt`，解说时另加的音乐会降低约 6 dB。要做火焰片头，再装 `skills/cs2-neko-edit/requirements-intro.txt` 里的可选依赖。详见[字幕格式和片头示例](../skills/cs2-neko-edit/references/opening-and-voice.md)。

## 只改第 9 秒的衔接

已有恒定帧率的 MP4，想先留现场，再用 1.7 秒显示「空弹匣，2 个敌人」，可以单独跑下面两行。数字请按自己的回合改。

```sh
python -m pip install -r skills/cs2-neko-edit/requirements-intro.txt
python skills/cs2-neko-edit/scripts/fire_intro.py clean.mp4 --start 9 --intro-seconds 1.7 --intro-stats 0 2 -o smooth.mp4
```

输入需要从零开始，只有一个视频轨，宽高为偶数。画面重新编码，音轨原样复制，单独的字幕轨不会带到新片里。开始时间按帧取整。第 0 秒开始时直接显示，其余位置先淡入，结束时平滑回到原画面。题卡占用原来的时间，先确认这段没有关键操作。

## 有喜欢的视频

```sh
python skills/cs2-neko-edit/scripts/montage.py "我的录屏" --reference "参考.mp4" -o "试剪.mp4"
```

参考视频单独传。工具把它分成八段，估算强弱、换镜密度、短暂提亮和颜色，再从录屏选片。原片、硬链接和完全相同的副本会从输入目录中排除。请把其他版本的参考片也放到录屏文件夹外。只参考节奏和选段时加 `--clean`。参考太短或几乎没变化时会提示并回到自动剪法。配乐另选，参考片的音轨只参与分析。

省略 `--seconds` 时按素材估算，自动时长最多 150 秒，参考模式最多 180 秒。这只是默认值。需要更长或更短可以指定，例如 `--seconds 210`。手选风格会覆盖参考片建议的镜头长度。为了留住连杀和枪尾，实际镜头可能更长。想看参考片里哪一段影响了什么，打开 JSON 的 `reference` 与 `segments`。更多例子见[照着感觉剪](../skills/cs2-neko-edit/references/reference-edit.md)。

## 这版能剪到什么程度

| 输入和意图 | 这版怎么处理 |
| --- | --- |
| MP4、MKV、MOV、WebM、AVI、M4V | 传一个文件、多个文件或一层录屏文件夹。自动模式会重排不同录屏，同一文件按源时间排列。用清单可指定顺序 |
| 想紧凑一点，或多留几秒 | `fast`、`balanced`、`cinematic` 分别以约 4、7.5、12 秒为一段。目标时长随素材调整 |
| 连续开火被漏掉 | 试试「强节奏」或 `--style impact`。每段也约 7.5 秒，另外考虑低频变化。爆炸和欢呼也会得高分，录屏已有配乐时先试均衡。这个选项只改选段，开场特写需另做 |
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

也可以改自动生成的 `highlights.cuts.json` 副本。`--cuts` 保留每段的剪点与 `accent`。加 `--reuse-export` 会沿用配乐、增益、尺寸、帧率、人物图、选手 ID、局势数字和字幕。先核对路径和选手身份，改完剪点要重新对时。显式指定的参数优先。想先看候选时，把自动剪辑命令的 `-o "highlights.mp4"` 换成 `--plan-only -o "draft.json"`。旧文件不会被覆盖。双版检查和同帧播放器见[验片指南](../skills/cs2-neko-edit/references/review.md)。
