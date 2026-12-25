# NEKO 帮你剪 CS2 集锦

打了一晚上 CS2，想把那几波打得漂亮的发给朋友，又懒得翻两个小时的录像？

我做了个 Codex Skill，帮你先剪一版。把录屏给 Codex，跟它说一句就行。

> 把这几把剪成 30 秒，节奏快点，留着枪声，别加音乐。

剪完会有一个 **MP4 视频**，还有一份清单，记着每段画面在原录像里的位置。看完觉得哪儿没剪好，可以接着说。

> 第二段切早了，我后面还补了一个。多留两秒，其他地方别动。

[下载 ZIP](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/archive/refs/heads/main.zip) · [English](docs/english.md) · [反馈问题](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/issues)

## 第一次怎么用？

**电脑上有 Codex**，把下面这段复制给它。只要装一次。

```text
帮我从 https://github.com/zichuanfheng-cmyk/cs2-neko-edit 安装 skills/cs2-neko-edit，
把剪视频需要的 Python 环境也配好。如果已经装过同名 Skill，先别覆盖。
```

装好后，用 Codex 打开存放录屏的文件夹，就可以开剪了。

> 用 `$cs2-neko-edit` 把这个文件夹里的三段录屏剪成 15 秒横版，最后一段从第 5 秒开始留。

**没有 Codex，也能在 Windows 上用。**

1. 装好 [Python](https://www.python.org/downloads/windows/)（3.10 或更高版本），[下载 ZIP](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/archive/refs/heads/main.zip) 并解压。
2. 双击 `NEKO.cmd`。第一次打开要联网装几个剪视频用的工具。
3. 选录屏，填想剪多少秒，点 **生成集锦**。视频默认保存在第一段录屏旁边。

这两种用法都不用装达芬奇。想配乐，选一首自己有权使用的本地音乐就行。

## 它知道哪几枪是我打的吗？

**还不知道。** 现在它会找枪声密集、画面变化大的地方。一颗闪光弹也可能被选进去，架了半天才打出的那一枪反而可能漏掉。

所以有哪一波一定要留，顺手告诉它大概在几分几秒。比如「12 分 40 秒那波 AK 三杀别剪掉，等我换完弹再切」。发给朋友前也记得听一下，录屏里的队友语音可能还在。

目前能直接剪的是 MP4、MKV 这类视频。只有 CS2 的 `.dem` 文件，需要先把回放录成视频。

## 想帮我把它做得更好？

最想听的是「哪一刀剪错了」。比如「视频第 8 秒刚听到脚步就切走了，后面才是我想留的残局」。[来这里告诉我](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/issues)，不用公开整段录像。

我会继续改这个 Skill，下一步想让它认出谁开的枪，少漏掉那些打得漂亮的回合。如果你愿意[赞助开发](SUPPORT.md)，可以写信给我。赞助会用来买更多模型 token，试不同的剪法。

**联系我**　[zichuanfheng@gmail.com](mailto:zichuanfheng@gmail.com)

[命令行和手动改剪点](docs/usage.md) · [更新记录](CHANGELOG.md) · [参与开发](CONTRIBUTING.md) · [MIT 许可](LICENSE)
