"""Inspect the video stream and count words in the plain-text Medium article body."""

import argparse
import json
from pathlib import Path
import re
import subprocess


def inspect_video(path):
    if path.suffix.lower() != ".mp4":
        raise ValueError("Export the video in MP4 format.")
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)
    ], text=True))
    video = next((item for item in info["streams"] if item.get("codec_type") == "video"
                  and not item.get("disposition", {}).get("attached_pic")), None)
    if not video or "mp4" not in info["format"]["format_name"].split(","):
        raise ValueError("The MP4 must contain a video stream.")
    width, height = video["width"], video["height"]
    seconds = float(info["format"]["duration"])
    print(f"Video {width} × {height}, duration {seconds:.2f} seconds (course target 360).")
    if min(width, height) < 720 or max(width, height) < 1280:
        raise ValueError("Export at 1280 × 720 or higher.")
    if round(seconds) != 360:
        print("Review the running time against the six-minute requirement.")


def check_article(path):
    words = re.findall(r"\b[^\W_]+(?:[’'\-][^\W_]+)*\b", path.read_text(encoding="utf-8"))
    print(f"Article body {len(words)} words (target 600–800).")
    if not 600 <= len(words) <= 800:
        raise ValueError("Revise the article body to fit the required word range.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mp4", type=Path)
    parser.add_argument("article", type=Path, help="Plain-text body excluding title, credits and URLs.")
    args = parser.parse_args()
    problems = []
    for inspect, target in [(inspect_video, args.mp4), (check_article, args.article)]:
        try:
            inspect(target)
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
            problems.append(str(exc))
    if problems:
        parser.exit(1, "\n".join(problems) + "\n")


if __name__ == "__main__":
    main()
