# 香港沸点 · 一场比赛怎么剪两版

我给 GPT 的要求很简单。

> 帮我剪一条 BLAST 香港站集锦，挑那些夸张的镜头。别问我，直接给我看结果。

GPT 从 17 段转播里挑了 7 个回合。我和 GPT 之前反复试过很多剪法，把选片、留原声、改剪点这些经验写进了 [CS2 NEKO Edit](../../README.md)。拿这条片子试了一遍，我发现最难的还是决定什么时候切走。

## 第一版差点把五杀剪没了

**开场的 magixx。** 自动选段挑中了原片第 1.25 到 8.75 秒。人刚要冲进来，片段就结束了。第五杀在第 15 秒才出现。最后从 8.12 秒开始，留到 22.12 秒，能听完沙鹰两枪和观众的欢呼。

**决赛的 YEKINDAR。** 直播导播切过来时，前两枪已经打完了。原片后面有完整回放，改用第 32.20 秒开始的第一视角，四枪就都看得到了。

**烟里的 molodoy。** 自动选段在第 9 秒切走，转播到第 23 秒才显示拆包成功。最后保留了烟里的十秒。画面几乎没动，解说的声音却越来越急。

## 为什么开头不再直接给 magixx？

把开头和结尾连起来看，前面像 Spirit 的选手特辑，最后却是 FURIA 捧杯。火焰可以留，放在 magixx 自己那一局更合适。整站集锦先说清香港站和两支决赛队伍，再用每一局最有意思的选择讲清怎么打到最后。下面两版是修改过程中的记录，表里的时长仅对应这两次试剪。

## 第 9 秒为什么改了？

长版里，上一帧还看得到队员侧脸，下一帧突然换成正脸大特写。直接叠化又会同时看到两张脸。后来先让现场灯光虚下来，等轮廓淡出，再让同色的火光带出人物和局势。原来的解说、枪声和第一枪的时间都留住了。

| 看哪儿 | 短版 · 2 分 01 秒 | 长版 · 2 分 35 秒 |
| --- | --- | --- |
| 开头 | 弹匣空了，还有两个敌人 | 先看全场亮灯和队员备战，约 9 秒后进入同一回合 |
| 最后一枪之后 | 留下队席反应 | 让欢呼接到 FURIA 捧杯，再回到飘满彩带的全场 |
| 片尾 | 简短说明剪辑包已发布 | 先写谁剪的、怎么开口，再写能做什么和项目名。字放在左下，留出奖杯的位置 |

捧杯机位没有同期声，长版接的是同场决赛的观众声。两版用到的本地配乐、比赛画面和选手照片都没有打进下载包。

## 想看初版的哪一波？

下面的时间对应 [119.6 秒的初版剪辑清单](cuts.json)。长短两版后来又换了机位、加了回合，时间会不同。右边的文件名可以点开，回看 BLASTPremier 的原片。

| 成片 | 回合 | 转播原片 |
| --- | --- | --- |
| 00:00 | FAMAS 打掉三个，掏沙鹰再收两个 | [magixx.mp4](https://www.twitch.tv/blastpremier/clip/HappyLongOpossumLeeroyJenkins-eHJ2vWml7DYdnxbc) |
| 00:14 | donk 穿过燃烧弹，在中路拿下三杀 | [donkhs.mp4](https://www.twitch.tv/blastpremier/clip/MagnificentSwissButterflyHeyGuys-w8ch4ZYk90r0eqD1) |
| 00:26 | m0NESY 两枪 AWP，再切沙鹰爆头 | [m0nesy.mp4](https://www.twitch.tv/blastpremier/clip/CarelessBumblingSheepBleedPurple-BvmHnLgBO13c7e84) |
| 00:43 | 11 平，tN1R 拿下五杀，Spirit 抢到赛点 | [tnir.mp4](https://www.twitch.tv/blastpremier/clip/EnchantingWisePanOSfrog-2m4mN9HUIZPBMnrf) |
| 01:07 | YEKINDAR 的回防，第一视角看四个爆头 | [yekindar.mp4](https://www.twitch.tv/blastpremier/clip/ThirstyAgitatedArmadilloLitFam-MjqlaTMJ-SXd_2rF) |
| 01:15 | molodoy 在烟里按住拆包，直到现场欢呼 | [defuse.mp4](https://www.twitch.tv/blastpremier/clip/AmusedHardMonkeyBigBrother-pnumeYm3Bm7fYBi6) |
| 01:40 | FURIA 拿下冠军，镜头给到选手席 | [win.mp4](https://www.twitch.tv/blastpremier/clip/NeighborlyAmusedCaterpillarHumbleLife-a-fRmc59FAqnJRmK) |

## 怎么拿去试？

想剪自己的录像，先看[安装和用法](../../README.md#第一次怎么用)。装好后，可以跟 Codex 说这么一句。

> 帮我把这段录屏剪成 30 秒。枪声留下，打完最后一个人再多留一秒。

想看这条片是怎么拼的，打开 [cuts.json](cuts.json)。七个回合有八段，因为 tN1R 追最后一人的路上省掉了几秒。每段的 `start` 和 `duration` 分别是从原片第几秒开始、要留多久。

如果你有权使用相同起点的七段原片，按上表的文件名放进本目录下的 `footage` 文件夹。在仓库根目录装好[依赖](../../skills/cs2-neko-edit/requirements.txt)后运行下面两行。

```sh
python skills/cs2-neko-edit/scripts/montage.py --cuts examples/blast-hk-2026/cuts.json -o hong-kong.mp4
python skills/cs2-neko-edit/scripts/check_variants.py hong-kong.mp4
```

这两行能还原剪点和原声顺序。成片里还有 GPT 做的选手名牌、中文解说字幕、音量调整和片尾。这次也由 GPT 找到赛事片段、复核回合和修剪镜头。公开脚本从本地录像开始，不能单靠比赛名找到素材，也还认不出谁打了哪一枪。

画面、游戏声和现场解说来自 BLASTPremier 的 [BLAST Rivals 香港站 2026](https://blast.tv/cs/tournaments/rivals-2026-season-2)。这是独立剪辑作品。仓库的 MIT 许可适用于代码，不授予赛事转播的使用权。素材使用请查阅 [BLAST 创作指南](https://blast.tv/blast-premier-content-guidelines)。
