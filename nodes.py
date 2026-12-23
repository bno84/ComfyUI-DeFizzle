"""ComfyUI nodes. Only the monitor writes temporary playback files."""

import os
import tempfile

import numpy as np
from scipy.io import wavfile
from scipy import signal, ndimage
import torch

from .attack import restore
from .unrepeat import unrepeat
from .gain import correct, P, S
from .substitution import substitute
from .spectral import spectral_flutter
from .measurements import measure

DIAG = "DEFIZZLE_DIAGNOSTICS"


def features(x):
    """One value per 40 ms. Flutter includes genuine musical dynamics."""
    a = signal.sosfilt(
        signal.butter(4, [4000, 16000], fs=S, btype="bandpass", output="sos"),
        x,
        axis=-1,
    )
    v = np.pad(a, ((0, 0), (0, -a.shape[-1] % P))).reshape(len(x), -1, P)
    energy = (v * v).sum((0, 2))
    corr = np.abs((v[:, 1:] * v[:, :-1]).sum((0, 2))) / np.sqrt(
        energy[1:] * energy[:-1] + 1e-24
    )
    p = (v * v).mean(0)
    z = np.fft.rfft(p / (1e-12 + p.mean(1, keepdims=True)))[:, 3:49] / P
    pulse = np.linalg.norm(ndimage.uniform_filter1d(z, 25, axis=0), axis=1)
    db = 10 * np.log10(1e-12 + (v.reshape(len(x), -1, 240) ** 2).mean((0, 2)))
    filt = signal.butter(4, [6, 13], fs=200, btype="bandpass", output="sos")
    fl = signal.sosfiltfilt(filt, db, padlen=min(len(db) - 1, 27))
    flutter = np.sqrt(
        ndimage.uniform_filter1d(fl * fl, 80).clip(0).reshape(-1, 8).mean(1)
    )
    return np.stack([np.r_[0, corr], pulse, flutter])


class DeFizzle:
    CATEGORY = "audio/DeFizzle"
    EXPERIMENTAL = True
    RETURN_TYPES = ("AUDIO", "AUDIO", DIAG)
    RETURN_NAMES = ("original", "repaired", "diagnostics")
    FUNCTION = "process"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO",),
                "periodic_gain_correction": (
                    "FLOAT",
                    {
                        "default": 0.0, "min": 0.0, "max": 1.0, "step": 0.05,
                        "tooltip": "Correct repeating 40 ms level fluctuations before repeat repair. Off by default. A linked float sets the mix from 0 to 1.",
                    },
                ),
                "noise_substitution": (
                    "FLOAT",
                    {
                        "default": 1.0, "min": 0.0, "max": 1.0, "step": 0.05,
                        "tooltip": "Maximum noise power fraction or Unrepeat correlation strength. 0 skips repeat repair.",
                    },
                ),
                "noise_substitution_sensitivity": (
                    "FLOAT",
                    {
                        "default": 0.5, "min": 0.0, "max": 1.0, "step": 0.05,
                        "tooltip": "Noise substitution only. 0 favors strong repeats. Higher values include weaker matches. Monitor cymbal tails for flutter.",
                    },
                ),
                "backend": (
                    ["gpu", "cpu"],
                    {
                        "default": "gpu",
                        "tooltip": "Device for all repair stages. GPU needs CUDA or ROCm.",
                    },
                ),
                "seed": (
                    "INT",
                    {
                        "default": 42,
                        "min": 0,
                        "max": 2**32 - 1,
                        "control_after_generate": "fixed",
                        "tooltip": "Noise substitution only.",
                    },
                ),
            },
            "optional": {
                "mode": (
                    ["noise_substitution", "unrepeat"],
                    {
                        "default": "noise_substitution",
                        "tooltip": "Replace repeats with shaped noise or decorrelate them without adding noise.",
                    },
                ),
                "restore_attacks": (
                    "BOOLEAN",
                    {
                        "default": True,
                        "tooltip": "Mainly for Noise substitution. Bring back softened treble attacks and trim excess noise just before them.",
                    },
                ),
            },
        }

    # Old API prompts omit restore_attacks. New nodes send the widget value explicitly.
    @torch.inference_mode()
    def process(
        self, audio, periodic_gain_correction, noise_substitution,
        noise_substitution_sensitivity, backend, seed, restore_attacks=False,
        mode="noise_substitution",
    ):
        if mode not in ("noise_substitution", "unrepeat"):
            raise ValueError("Unknown DeFizzle mode")
        wave = audio["waveform"]
        if (
            audio["sample_rate"] != S
            or wave.ndim != 3
            or wave.shape[1] not in (1, 2)
            or not wave.numel()
        ):
            raise ValueError("DeFizzle expects nonempty 48 kHz mono or stereo audio")
        device = "cpu"
        if backend == "gpu" and (noise_substitution or periodic_gain_correction):
            from comfy.model_management import get_torch_device

            device = get_torch_device()
            if device.type != "cuda":
                raise ValueError("The GPU backend needs CUDA or ROCm. Select CPU instead.")
        repaired = []
        traces = []
        for i, item in enumerate(wave):
            x = item.cpu().float()
            e = correct(x.to(device), periodic_gain_correction).cpu()
            if mode == "unrepeat":
                gate = torch.zeros(2, (e.shape[-1] + 239) // 240)
                y = unrepeat(e, device, noise_substitution, activity=gate[0])
            else:
                y, gate = substitute(
                    e, noise_substitution, noise_substitution_sensitivity, seed + i, device
                )
            if noise_substitution or periodic_gain_correction:
                if restore_attacks:
                    y = restore(x, y, device)
                y = y / y.abs().amax().clamp_min(1)
            repaired.append(y.to(item))
            activation = (
                np.pad(gate.numpy(), ((0, 0), (0, -gate.shape[1] % 8)), mode="edge")
                .reshape(2, -1, 8)
                .mean(2)
            )
            before, after = x.numpy(), y.numpy()
            trace = np.vstack([
                features(before), features(after), activation,
                spectral_flutter(before, after),
            ])
            traces.append(trace.round(5).tolist())
        return (
            audio,
            {**audio, "waveform": torch.stack(repaired)},
            {"hop": P, "samples": wave.shape[-1], "traces": traces, "mode": mode, "device": str(device)},
        )


class DeFizzleMonitor:
    CATEGORY = "audio/DeFizzle"
    EXPERIMENTAL = True
    RETURN_TYPES = ()
    FUNCTION = "monitor"
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"original": ("AUDIO",)},
            "optional": {
                "repaired": ("AUDIO",),
                "diagnostics": (DIAG,),
                "measure_clip": ("BOOLEAN", {
                    "default": False,
                    "tooltip": "Show six analysis graphs and clip scores. Uses the repair device, or CPU for original-only audio.",
                }),
            },
        }

    def monitor(self, original, repaired=None, diagnostics=None, measure_clip=False):
        import folder_paths

        a = original["waveform"]
        if (
            original["sample_rate"] != S or a.ndim != 3
            or a.shape[1] not in (1, 2) or not a.numel()
        ):
            raise ValueError("DeFizzle Monitor expects nonempty 48 kHz mono or stereo audio")
        # A bypassed processor may route the same AUDIO to both sockets.
        # Only a complete set of outputs supports a repair comparison.
        compare = repaired is not None and diagnostics is not None
        if compare and (
            a.shape != repaired["waveform"].shape
            or a.shape[-1] != diagnostics["samples"]
            or len(a) != len(diagnostics["traces"])
            or repaired["sample_rate"] != S
        ):
            raise ValueError("Connect all three outputs from the same DeFizzle node")
        clips = []
        for i, x in enumerate(a):
            if compare:
                pair = torch.stack([x, repaired["waveform"][i]]).detach().cpu().float()
                trace = diagnostics["traces"][i]
            else:
                x = x.detach().cpu().float()
                source = x.numpy()
                spectral, _, counts = spectral_flutter(source)
                # Keep the comparison trace indices stable. Missing data is
                # distinct from measured silence or a zero repair amount.
                trace = features(source).round(5).tolist() + [None] * 5
                trace.extend([spectral.round(5).tolist(), None, counts.tolist()])
                pair = x.unsqueeze(0)
            device = diagnostics.get("device", "cpu") if compare else "cpu"
            summary = measure(pair, device) if measure_clip else None
            pair = pair / pair.abs().amax().clamp_min(1)
            files = []
            for item in pair:
                with tempfile.NamedTemporaryFile(
                    dir=folder_paths.get_temp_directory(),
                    prefix="defizzle_",
                    suffix=".wav",
                    delete=False,
                ) as f:
                    wavfile.write(f, S, (item.numpy().T * 32767).round().astype("<i2"))
                    files.append(os.path.basename(f.name))
            clips.append(
                {
                    "files": files,
                    "summary": summary,
                    "hop": (diagnostics["hop"] if compare else P) / S,
                    "trace": trace,
                    "original_only": not compare,
                    "unrepeat": compare and diagnostics.get("mode") == "unrepeat",
                    "diff": min(
                        4.0, 0.95 / max(1e-6, float((pair[0] - pair[1]).abs().max()))
                    ) if compare else None,
                }
            )
        return {"ui": {"defizzle": clips}}
