# NEKO · 视频剪辑

把素材放进一个文件夹，打开 Codex，像跟剪辑师说话一样告诉它你想留下什么。

> 周末去海边拍了一堆视频，帮我剪成一分钟。开头先听见海浪，最后别剪掉我朋友笑场那段。

NEKO 是我和 ChatGPT 一起反复试剪、修改，整理出来的一套开源剪辑方法和工具。**日常、访谈、教程、舞蹈、体育和游戏都用同一个 Skill。** 想不出怎么描述，可以给一条参考片，告诉它你最喜欢哪几秒。

[安装](#怎么装) · [看四秒对比](#同一杆球早切回一点会怎样) · [下载 ZIP](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/archive/refs/heads/main.zip) · [English](docs/english.md)

## 同一杆球，早切回一点会怎样？

两边都在 **2.80 秒**击球。你从哪一刻知道下一杆要打谁？又是从哪一刻开始跟着球杆蓄力？

![两版台球剪辑并排播放，左边击球时切回全景，右边提前切回](skills/cs2-neko-edit/examples/second-shot/compare.gif)

两边在 1.40 秒就都给了红球特写。右边提前 0.8 秒切回全景，多出来的时间让你看见了球杆后拉。剪舞蹈时也可以这样试。跳起来之前，先让人看到膝盖弯下去。

[自己剪第三版](skills/cs2-neko-edit/examples/second-shot/README.md) · [左边的剪辑清单](skills/cs2-neko-edit/examples/second-shot/late.json) · [右边的剪辑清单](skills/cs2-neko-edit/examples/second-shot/early.json)

动图无声。包里的工具会生成原片、两版带击球声的视频和一个可以逐帧看差别的对照页。没准备素材也能试。

## 说「照这个感觉剪」，怎么知道理解对了？

比如你喜欢参考片里进球前那一秒。可能是因为看得清球员怎么骗过门将，也可能是因为全场突然安静了。前者要留住假动作，后者要听进球前后声音怎么变。NEKO 会先从参考里找依据，挑最能说明问题的一段试剪。你可以直接说「假动作留着，别把看台的声音压下去」。

[看具体怎么对照画面、声音和观众反应](skills/cs2-neko-edit/references/review.md#怎么检查理解偏差)

## 怎么装

把下面这段发给 Codex。

```text
帮我从 https://github.com/zichuanfheng-cmyk/cs2-neko-edit 安装 skills/cs2-neko-edit，
配好剪视频用的 Python 环境。如果装过旧版，先备份我自己改过的内容，再更新。
```

装好后开个新对话，打开素材文件夹就能用。NEKO 最早用来剪 CS2，所以保留了 `$cs2-neko-edit` 这个名字。旧版的「重击与悬念」已经装进同一个包，只需安装上面这一个目录。

没素材也可以先发这句。

> 用 $cs2-neko-edit 跑一下包里的台球示例，给我看两版，再试一版只提前半秒的。

## 换成自己的片子，怎么说？

| 手上的素材 | 直接发给 Codex |
| --- | --- |
| 访谈 | 把这段对话剪到 45 秒。保留她改变主意的原因，别把「如果」后面的条件剪掉。 |
| 录屏教程 | 开头先放做好的成品。鼠标点到哪个按钮就停一下，让第一次用的人跟得上。 |
| 舞蹈 | 跟着鼓点剪。最后那个转圈留全身，等脚落地再切近景。 |
| 球赛 | 最后一攻从传球开始留。投进后让我听两秒现场，再给慢放。 |
| 个人游戏集锦 | 就跟着我的第一视角。留住开枪前的脚步和急停的手感，别加旁白。 |
| 赛事回顾 | 让我看懂这局怎么翻回来的。留原解说，配中英字幕，结尾给队友和现场观众。 |
| 有参考片 | 只学「参考.mp4」开头由安静到热闹的感觉。用「我的素材」里的画面和声音。 |

**同一枪，给选手粉丝看，还是给追比赛的人看？** 前一种从听见脚步开始，跟到准星收住，默认不加旁白、解说字幕和战况卡。后一种要让人知道这枪改变了什么，再看队友和观众的反应。[看两种剪法怎么选镜头、听声音、验成片](skills/cs2-neko-edit/references/selection.md)。

看过第一版，可以直接指出哪一刀要改。

> 第 18 秒切早了，等她把话说完再切。别动前面那几段。

[不同素材怎么选镜头](skills/cs2-neko-edit/references/editing.md) · [怎样看参考片](skills/cs2-neko-edit/references/reference-edit.md) · [剪得太满怎么改](skills/cs2-neko-edit/references/drop-hold.md) · [CS2 香港站选段记录](examples/blast-hk-2026/README.md)

## 剪完能拿到什么？

- **用 Codex 剪**，可以要求交付可播放的 MP4。需要字幕、独立音轨或可继续修改的达芬奇工程，开剪时说明。能做哪些取决于本机工具和可读取的素材。只有总混音时，没法保证还原干净的人声。
- **用包里的快速工具**，会得到 MP4 和记录每段来源、开始时间、时长的 `.cuts.json`。可以改清单再导出。快速工具能按画面变化和声音强弱找片段，容易错过安静的关键句。剪采访或教程，先按内容挑好段落，再用清单拼接。
- **没有 Codex**，Windows 用户可以安装 [Python 3.10 或更高版本](https://www.python.org/downloads/windows/)，下载并解压上面的 ZIP，双击 `NEKO.cmd`。首次打开需要联网安装依赖。选视频，点「生成集锦」。也可以在 [macOS、Linux 或 Windows 上用命令行](docs/usage.md)。

快速工具不需要达芬奇。可用 MP4、MOV、MKV 等视频。CS2 的 `.dem` 需要先录成视频。发布前留意素材使用权限和私人对话。

## 哪一刀剪错了？

[来提个问题](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/issues)，写下「第几秒、现在看到什么、想多留什么」就够了。不用上传私人录像。

我是**霜晨白猫**。如果这套工具帮到了你，也欢迎[赞助开发](SUPPORT.md)。赞助会用来买模型 token，继续试剪和改进这个 Skill。合作和赞助都可以写信到 [zichuanfheng@gmail.com](mailto:zichuanfheng@gmail.com)。

[更新记录](CHANGELOG.md) · [参与开发](CONTRIBUTING.md) · [MIT 许可](LICENSE)
