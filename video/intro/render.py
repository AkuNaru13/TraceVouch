"""Render the homepage film from local inputs after npm ci."""

import os
import shutil
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[2]
src = root / "video/intro"
public = root / "frontend/public"
work = root / "build/intro"
work.mkdir(parents=True, exist_ok=True)
for asset in (
    src / "index.html",
    public / "fonts/Inter-latin.woff2",
    root / "frontend/src/assets/logo/tracevouch.svg",
    src / "node_modules/gsap/dist/gsap.min.js",
):
    shutil.copy(asset, work)
cli = src / (
    "node_modules/.bin/hyperframes.cmd"
    if os.name == "nt"
    else "node_modules/.bin/hyperframes"
)


def run(*args):
    subprocess.run(args, cwd=work, check=True)


run(cli, "check")
run(cli, "render", "--workers", "2", "--fps", "30", "--output", "visual.mp4")
run(
    "ffmpeg",
    "-v",
    "error",
    "-y",
    "-i",
    "visual.mp4",
    "-i",
    src / "soundtrack.m4a",
    "-map",
    "0:v",
    "-map",
    "1:a",
    "-vf",
    "scale=1280:720",
    "-c:v",
    "libx264",
    "-crf",
    "20",
    "-preset",
    "veryfast",
    "-pix_fmt",
    "yuv420p",
    "-c:a",
    "copy",
    "-movflags",
    "+faststart",
    public / "walkthrough.mp4",
)
run(
    "ffmpeg",
    "-v",
    "error",
    "-y",
    "-i",
    public / "walkthrough.mp4",
    "-frames:v",
    "1",
    "-q:v",
    "2",
    public / "walkthrough.jpg",
)
