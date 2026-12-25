# NEKO · CS2 highlights

[中文](../README.md) · [Support development](../SUPPORT.md) · [MIT](../LICENSE)

Turn local CS2 recordings into a highlight reel with original game audio. Every MP4 comes with a JSON cut list. Adjust an in-point or reorder the clips and render again without scanning your match a second time.

## Use a skill

Ask a local Codex agent to install `skills/cs2-neko-edit` and optionally `skills/cs2-drop-hold` from [this repository](https://github.com/zichuanfheng-cmyk/cs2-neko-edit). Keep any existing custom versions. Reload skills if needed, attach a recording or give its path, and try this prompt.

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
- Edit a copy of `highlights.cuts.json` and render with `python skills/cs2-neko-edit/scripts/montage.py --cuts highlights.cuts.json -o revision.mp4`. Use seconds for `start` and `duration`. Input paths are relative to the JSON file. Only the segments are reused, so specify music and output options again.

Selection is based on motion and audio attacks. It may miss kills or include a flashbang. There is no automatic player verification, direct Demo rendering, beat matching or account upload. Review clips before posting. Remove personal information from any logs or cut lists you share.

[Contact the maintainer](mailto:zichuanfheng@gmail.com) · [Report a missed moment](https://github.com/zichuanfheng-cmyk/cs2-neko-edit/issues)
