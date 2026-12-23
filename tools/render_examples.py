#!/usr/bin/env python3
"""Render the A/B examples in docs/examples/ with DeFizzle's defaults.

Each clip is repaired as part of its whole song, then cut to the listed
window, so periodic correction sees the same context as in a workflow.
Run inside a ComfyUI environment (needed for the GPU backend):

    python tools/render_examples.py --source song_00144.flac=/path/to/it.flac ...

Sources not given are skipped. Use --pack to render with another checkout.
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "docs" / "examples"
FADE = 480  # 10 ms, so the cut edges do not click


def load_pack(path):
    spec = importlib.util.spec_from_file_location(
        "defizzle_examples", path / "__init__.py", submodule_search_locations=[str(path)]
    )
    pack = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = pack
    spec.loader.exec_module(pack)
    return sys.modules[spec.name + ".nodes"]


def defaults(node, **overrides):
    values = {
        name: spec[1]["default"]
        for group in node.INPUT_TYPES().values()
        for name, spec in group.items()
        if name != "audio"
    }
    return {**values, **overrides}


def cut(x, start, seconds, rate):
    y = x[:, round(start * rate) : round((start + seconds) * rate)].copy()
    ramp = np.linspace(0, 1, FADE, dtype=y.dtype)
    y[:, :FADE] *= ramp
    y[:, -FADE:] *= ramp[::-1]
    return y


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", action="append", default=[], metavar="NAME=PATH")
    parser.add_argument("--pack", type=Path, default=ROOT)
    parser.add_argument("--backend", default="gpu")
    parser.add_argument("--out", type=Path, default=EXAMPLES)
    args = parser.parse_args()
    sources = dict(item.split("=", 1) for item in args.source)
    nodes = load_pack(args.pack.resolve())
    node = nodes.DeFizzle()
    settings = defaults(node, backend=args.backend)
    clips = json.loads((EXAMPLES / "clips.json").read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    print("settings:", settings)
    for clip in clips:
        if clip["source"] not in sources:
            print(f"skip {clip['id']}: no --source for {clip['source']}")
            continue
        x, rate = sf.read(sources[clip["source"]], dtype="float32", always_2d=True)
        audio = {"waveform": torch.from_numpy(x.T.copy())[None], "sample_rate": rate}
        _, repaired, _ = node.process(audio, **settings)
        y = repaired["waveform"][0].cpu().numpy()
        for tag, v in [("original", x.T), ("repaired", y)]:
            sf.write(args.out / f"{clip['id']}-{tag}.flac",
                     cut(v, clip["start"], clip["seconds"], rate).T, rate, subtype="PCM_24")
        print("rendered", clip["id"], flush=True)


if __name__ == "__main__":
    main()
