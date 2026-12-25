"""Generate an offline comparison page for 2–3 aligned, constant-rate MP4s.

python make_compare.py a.mp4 b.mp4 -o review.html --labels A B --at 832f=长句 --at 01:23.2=五杀

Requires PyAV. Checks timing, not whether the shots themselves are identical.
The first bookmark is the opening frame. All frame numbers start at zero.
"""
import argparse
import json
import os
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote


def probe(path):
    import av

    with av.open(str(path), options={"protocol_whitelist": "file"}) as container:
        videos = container.streams.video
        if len(videos) != 1 or path.suffix.lower() != ".mp4":
            raise ValueError(f"{path.name} 必须是单视频轨 MP4")
        stream = videos[0]
        rate = stream.average_rate
        if not rate or rate <= 0 or not stream.time_base:
            raise ValueError(f"{path.name} 帧率未知")
        if stream.sample_aspect_ratio not in (None, 1):
            raise ValueError(f"{path.name} 不是方形像素，请先按原显示比例导出 SAR 1:1")
        # Sort presentation timestamps, since B-frames may arrive out of order.
        pts = sorted(p.pts for p in container.demux(stream) if p.pts is not None)
        step = float(stream.time_base * rate)
        if not pts or any(abs(timestamp * step - i) > 0.1 for i, timestamp in enumerate(pts)):
            raise ValueError(f"{path.name} 不是从零开始的恒定帧率视频，请检查变帧率、缺帧或偏移")
        if stream.frames and stream.frames != len(pts):
            raise ValueError(f"{path.name} 的帧数与时间戳数量不一致")
        return rate, len(pts), stream.codec_context.width, stream.codec_context.height


def bookmark(value, rate, count):
    stamp, _, text = value.partition("=")
    try:
        if stamp.endswith("f"):
            frame = int(stamp[:-1])
        else:
            fields = stamp.split(":")
            if not 1 <= len(fields) <= 3:
                raise ValueError
            t = Fraction(0)
            for i, field in enumerate(fields):
                n = Fraction(field)
                if n < 0 or (i and n >= 60) or (i < len(fields) - 1 and n.denominator != 1):
                    raise ValueError
                t = t * 60 + n
            frame = round(t * rate)
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"时间点 {value!r} 格式错误，请使用 832f=长句 或 01:23.2=五杀") from None
    if not 0 <= frame < count:
        raise ValueError(f"时间点 {stamp} 超出第 0–{count - 1} 帧")
    return frame, text.strip()


def main():
    parser = argparse.ArgumentParser(description="离线对照同一时间轴的 2–3 个 MP4。只引用视频，不复制文件。")
    parser.add_argument("clips", nargs="+", type=Path)
    parser.add_argument("-o", "--output", required=True, type=Path, help="新的 HTML 路径，不能覆盖")
    parser.add_argument("--title", default="同帧对照")
    parser.add_argument("--labels", nargs="+", help="按输入顺序为每个版本命名，放在视频路径之后")
    parser.add_argument("--at", action="append", default=[], help="可重复，首个是打开位置。支持秒、分:秒、时:分:秒或零基帧号加 f，可附 =说明")
    args = parser.parse_args()
    if len(args.clips) not in (2, 3) or (args.labels and len(args.labels) != len(args.clips)):
        parser.error("请提供 2–3 个视频，指定 --labels 时数量须与视频一致")
    dest = args.output.absolute()
    if dest.suffix.lower() != ".html" or dest.exists() or dest.is_symlink():
        parser.error("请使用尚不存在的 .html 文件名")
    try:
        videos = []
        for path, name in zip(args.clips, args.labels or [p.stem for p in args.clips]):
            path = path.resolve(strict=True)
            rel = os.path.relpath(path, dest.parent.resolve())
            rate, count, w, h = probe(path)
            if videos and (rate, count) != timeline:
                raise ValueError("只允许同时间轴的视频，帧率和帧数必须一致。请先对齐额外片头、片尾和剪点。")
            timeline = rate, count
            videos.append(dict(src=quote(Path(rel).as_posix()), name=name, w=w, h=h))
        marks = [bookmark(v, rate, count) for v in args.at]
        data = dict(title=args.title, fps=float(rate), count=count, videos=videos, marks=marks)
        # Untrusted labels must never terminate the script block.
        payload = json.dumps(data, ensure_ascii=True).replace("<", r"\u003c")
        template = Path(__file__).resolve().parents[1] / "assets" / "compare.html"
        html = template.read_text(encoding="utf-8").replace("/*COMPARE_DATA*/null", payload, 1)
        with dest.open("x", encoding="utf-8") as out:
            out.write(html)
    except ImportError:
        parser.error("请使用已安装 PyAV 的 Python 运行此工具")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{dest}  ·  {len(videos)} 个版本  ·  {count} 帧  ·  {rate} fps")


if __name__ == "__main__":
    main()
