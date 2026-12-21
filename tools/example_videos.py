#!/usr/bin/env python3
"""Make README videos from docs/examples/: a labelled spectrogram with a
playhead and the FLAC audio stream copied unchanged into MP4.

    python tools/example_videos.py OUT_DIR

Needs ffmpeg with libx264, showspectrumpic and drawtext. Upload the results
as GitHub attachments; GitHub only plays videos hosted there inline.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "examples"
FONT = "/usr/share/fonts/google-noto/NotoSans-Regular.ttf"
BOLD = "/usr/share/fonts/google-noto/NotoSans-SemiBold.ttf"
W, H, SW, SH, TOP = 1280, 720, 1200, 560, 130
COLORS = {"original": "0xE891AE", "repaired": "0x86C9BB"}


def run(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    clips = json.loads((EXAMPLES / "clips.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for clip in clips:
            for tag in ("original", "repaired"):
                audio = EXAMPLES / f"{clip['id']}-{tag}.flac"
                title = tmp / "title.txt"
                title.write_text(f"{clip['title']} · {tag}")
                sub = tmp / "sub.txt"
                sub.write_text(f"{clip['model']} · Listen for: {clip['listen']}")
                spec = tmp / "spec.png"
                run("-i", str(audio), "-lavfi",
                    f"showspectrumpic=s={SW}x{SH}:legend=0:scale=log:fscale=lin:color=intensity:gain=2",
                    str(spec))
                x0 = (W - SW) // 2
                graph = (
                    f"color=c=0x242424:s={W}x{H}:r=25[bg];"
                    f"[bg][1:v]overlay={x0}:{TOP}[a];"
                    f"[a]drawtext=fontfile={BOLD}:textfile={title}:x={x0}:y=30:fontsize=40:fontcolor={COLORS[tag]},"
                    f"drawtext=fontfile={FONT}:textfile={sub}:x={x0}:y=84:fontsize=24:fontcolor=0xBDCBD5[b];"
                    f"color=c=white@0.85:s=3x{SH}:r=25[ph];"
                    f"[b][ph]overlay=x='{x0}+t/{clip['seconds']}*{SW}':y={TOP}:shortest=1,format=yuv420p[v]"
                )
                run("-i", str(audio), "-loop", "1", "-i", str(spec),
                    "-filter_complex", graph, "-map", "[v]", "-map", "0:a",
                    "-t", str(clip["seconds"]), "-c:v", "libx264", "-tune", "stillimage",
                    "-crf", "26", "-preset", "slow", "-c:a", "copy",
                    "-movflags", "+faststart", str(out / f"defizzle-{clip['id']}-{tag}.mp4"))
                print("made", clip["id"], tag, flush=True)


if __name__ == "__main__":
    main()
