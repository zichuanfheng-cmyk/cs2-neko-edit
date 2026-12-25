# NEKO · CS2 集锦

**给一段录屏，说一句你想看什么，拿到一条能播放、能返修的集锦。**

[English](docs/english.md) · [下载 ZIP](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/archive/refs/heads/main.zip) · [反馈剪点](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/issues) · [支持开发](SUPPORT.md)

> 用 $cs2-neko-edit 把这几段 CS2 录屏剪成 30 秒左右的集锦。开头紧一点，保留枪声和转火，先给我 1080p 横版。

录屏里一声枪响，后面可能还有一次转身。NEKO 会从画面变化和声音起音里找候选，尽量把动作留在镜头中间。每次导出都有一份清单，能找到每一刀来自哪个文件、从哪一秒开始。想把某次预瞄多留半秒，改清单就能重剪。

**v0.1.0** 支持本地录屏自动粗剪，输出 H.264 / AAC MP4。可选本地配乐，无需游戏账号、API 密钥或达芬奇。脚本在本机处理媒体。用 AI 助手看画面时，另以你所用工具的数据设置为准。

## 选一种方式开始

### 用 Codex 说一句话

把下面的请求发给有本地文件和命令执行能力的 Codex。安装后按客户端提示重新加载技能，再附上自己的录屏或给出文件路径。

```text
从 https://github.com/zichuanfheng-cmyk/cs2-neko-edit 安装 skills/cs2-neko-edit 和 skills/cs2-drop-hold。
如果已有同名技能，请保留旧版并告诉我。为剪辑工具准备独立的 Python 环境。
```

- [主技能](skills/cs2-neko-edit/SKILL.md) 可以单独使用，负责选片、导出、清单和验片。
- [重击与悬念](skills/cs2-drop-hold/SKILL.md) 是可选的精剪方法，适合音乐重击后撤鼓、第二次出枪时全鼓回来的段落。

### 在 Windows 上点「生成集锦」

1. 准备带 Tk 和 pip 的 Python 3.10+，推荐 64 位 Python 3.12。下载本仓库 ZIP 并解压。
2. 双击 **`NEKO.cmd`**。首次运行会在解压目录里创建 `.venv-neko`，通过 pip 安装 NumPy、PyAV 和 imageio-ffmpeg。首次安装需要联网。
3. 选择一段或多段录屏，可选自己的配乐、风格和时长，点击 **生成集锦**。成片默认放在第一段录屏旁边，可改到别的目录。

### 用命令行，或在 macOS / Linux 上运行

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
| 做手机版 | `--size 4:3` 或 `--size 9:16` 等比补边，保住准星和 HUD。逐镜重构见[画面手册](skills/cs2-neko-edit/references/picture.md) |
| 有准确时间点 | 直接用剪辑清单指定，绕过自动筛选。适合完整残局、定点返修和按原时序做双版 |

**局限**　快速模式可能选中跑图、闪光弹和解说。它还不能核实击杀归属、自动识别完整残局、直接把 `.dem` 转成视频或逐枪精准对拍。想精剪时可以让助手按[回合选片](skills/cs2-neko-edit/references/selection.md)与[音乐和原声](skills/cs2-neko-edit/references/music.md)核对。导出不包含 Resolve 工程。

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

也可以直接改自动生成的 `highlights.cuts.json` 副本。`--cuts` 只读取 `segments`，需重新传入想保留的配乐、增益、尺寸和帧率。想先看候选时，把自动剪辑命令的 `-o "highlights.mp4"` 换成 `--plan-only -o "draft.json"`。旧文件不会被覆盖。双版检查和同帧播放器见[验片指南](skills/cs2-neko-edit/references/review.md)。

## 一起迭代

最有用的反馈是具体的时间点和动作，例如「第 12 秒切走了，第二个人刚从烟里出来」。欢迎提交 [Issue](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/issues) 或改进脚本。请先去掉私人路径、录屏里的聊天和账号信息。仓库只分发代码与方法，使用自己的录屏和有权使用的音频。

下一步想把已对齐的 Demo 事件、玩家身份和回合上下文带进选片，再用音乐重音和真实起枪位置调整剪点。[版本记录](CHANGELOG.md) · [开发和测试](CONTRIBUTING.md)

**作者** [@zichuanfheng-cmyk](https://github.com/zichuanfheng-cmyk) · **合作与自愿赞助** [zichuanfheng@gmail.com](mailto:zichuanfheng@gmail.com) · [MIT](LICENSE)

如果它帮你省下了翻录屏的时间，欢迎[支持下一版](SUPPORT.md)。赞助会用于购买开发和测试所需的模型 token。
