# NEKO · Video editing

[中文](../README.md) · [Support development](../SUPPORT.md) · [MIT](../LICENSE)

Give Codex your footage and describe the moment you want to keep.

> Make a one-minute cut of our beach trip. Open on the sound of the waves. Keep my friend laughing at the end.

NEKO covers travel, interviews, tutorials, dance, sports and games in one skill. Ask Codex to install `skills/cs2-neko-edit` from [this repository](https://github.com/zichuanfheng-cmyk/cs2-neko-edit) and set up its Python dependencies. The original CS2 name still works. The editing guides are in Chinese.

## See what one cut changes

![Left cuts back at contact. Right gives the player another 0.8 seconds to aim.](../skills/cs2-neko-edit/examples/second-shot/compare.gif)

Both cues hit the ball at 2.80 seconds. Watch the right side for the backswing. Generate both versions with sound from the repository root, using Python 3.10+ and a new output directory.

```sh
python -m pip install -r skills/cs2-neko-edit/requirements.txt
python skills/cs2-neko-edit/examples/second-shot/make_demo.py demo-out
```

The [four-second exercise](../skills/cs2-neko-edit/examples/second-shot/README.md) includes both cut lists and a third edit you can try. No source footage is required.

## Local tools and CS2 highlights

The standalone tool uses sound and motion to pick candidates. For interviews or tutorials, choose excerpts by meaning and use `--cuts` to render them. The tool exports an MP4 and a JSON cut list. Adjust an in-point or reorder the clips and render again without scanning your footage a second time.

Give Codex a recording and say “Make a highlight reel. You choose the length.” If you have a video you like, identify it as a reference and ask for a similar feel. In the Windows launcher you can select a separate reference video and leave the duration blank.

```sh
python skills/cs2-neko-edit/scripts/montage.py "my-recordings" --reference "example.mp4" -o "first-cut.mp4"
```

The local tool uses broad changes in motion, sound, shot density and color. It adjusts pacing, shot order and subtle visual accents. Use `--clean` to skip the accents. The reference stays out of the edit, including its soundtrack. A nearly static reference falls back to automatic pacing. Review the cut for missing actions and effects that need a human decision.

## Add a title nine seconds into an existing MP4

Start with a clean, constant-rate MP4 with a single video track, even dimensions and a zero start time. After installing the base dependencies, run these commands from the repository root. Replace the ammo and opponent counts with verified numbers.

```sh
python -m pip install -r skills/cs2-neko-edit/requirements-intro.txt
python skills/cs2-neko-edit/scripts/fire_intro.py clean.mp4 --start 9 --intro-seconds 1.7 --intro-stats 0 2 -o smooth.mp4
```

The fades fit inside the 1.7 seconds. The video is re-encoded and the original audio tracks are copied. Separate subtitle tracks are omitted. Check that the card leaves the first shot visible.

## Two cuts of the same match

An early cut opened on magixx and ended with FURIA lifting the trophy. That made a tournament recap look like a player profile. For a full event, introduce the arena, trophy and finalists first. Save the fiery portrait for the play it belongs to. Let a replay show where magixx is standing before he takes the fight. In a shorter cut, trim the pauses while keeping the setup and the outcome.

Try telling Codex “Keep the first kill on the beat. Soften the transition at nine seconds and let the crowd carry us into the trophy lift.” These are editing decisions you can ask for when the footage is available. The sample cut list below covers the earlier version.

GPT edited seven rounds of BLAST Rivals Hong Kong 2026 into a two-minute reel. One early cut ended just as magixx was about to open fire. Reviewing the broadcast let us keep the full ace and hear the crowd react. After many rounds of editing and revising, I turned the workflow into this open-source skill.

[See the original clips and editing notes in Chinese](../examples/blast-hk-2026/README.md) · [Get the cut list](../examples/blast-hk-2026/cuts.json)

The public script starts with local recordings. GPT also helped source and review the tournament footage and add captions for this demo.

## Use a skill

Ask a local Codex agent to install `skills/cs2-neko-edit` from [this repository](https://github.com/zichuanfheng-cmyk/cs2-neko-edit). Keep any existing custom versions. Reload skills if needed, attach a recording or give its path, and try this prompt.

> Use $cs2-neko-edit to make a fast 20-second highlight reel from my CS2 recordings. Keep the game audio, export a 1080p MP4 and give me the cut list.

The skill can run the local script and check the export. The advanced editing notes are in Chinese and cover shot selection, editable Resolve tracks, audio cues and side-by-side revision checks.

## Run without an agent

Use a Python 3.10+ virtual environment. From the repository root run

```sh
python -m pip install -r skills/cs2-neko-edit/requirements.txt
python skills/cs2-neko-edit/scripts/montage.py "round.mp4" --style fast --seconds 20 -o "highlights.mp4"
python skills/cs2-neko-edit/scripts/check_variants.py "highlights.mp4"
```

On Windows, `NEKO.cmd` sets up a local virtual environment, installs dependencies on first run and opens a Chinese Tk interface. Select your files and click 生成集锦. Use a Python build with pip and Tk. The command line works without Tk. FFmpeg with libx264 is required, either on PATH or from imageio-ffmpeg.

- Pass one or more recordings or a folder (one level). MP4, MKV, MOV, AVI, WebM and M4V are accepted. The script operates on local files.
- Use `--style fast`, `balanced` or `cinematic` for approximately 4, 7.5 or 12 seconds per excerpt. Target duration is approximate. `--size 720p`, `1080p`, `4:3` or `9:16` fits the image with padding.
- Add `--music "track.wav"` for your own local soundtrack. The first recording audio track is retained and may include voice chat. Music plays once from the beginning.
- Edit a copy of `highlights.cuts.json` and render with `python skills/cs2-neko-edit/scripts/montage.py --cuts highlights.cuts.json -o revision.mp4`. Use seconds for `start` and `duration`. Input paths are relative to the JSON file. Before using `--reuse-export`, check the saved file paths, music, portrait, player ID, stats, captions and export settings. Retiming the cuts may put captions out of sync.

In Codex, edits default to Chinese and English captions. The CLI needs a timed UTF-8 SRT for the final edit. Pass `--captions calls.srt` with one Chinese line above one English line per cue. Added music drops by 6 dB under speech. Install `skills/cs2-neko-edit/requirements-intro.txt` for an optional fire opener. Use `--fire-intro cutout.png` with a transparent foreground or `--intro-stats 0 2` for an empty magazine with two enemies left. Check the numbers first. The opener replaces the first 1.7 seconds of picture. Leave enough lead-in before the action. Bilingual text requires FFmpeg with libass and a Chinese font.

Selection is based on motion and audio attacks. It may miss kills or include a flashbang. There is no automatic player verification, direct Demo rendering, beat matching or account upload. Review clips before posting. Remove personal information from any logs or cut lists you share.

[Contact the maintainer](mailto:zichuanfheng@gmail.com) · [Report a missed moment](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/issues)
