"""Experimental, 48 kHz ACE Flash reconstruction. No learned weights."""

import torch
import torch.nn.functional as F

FFT, HOP = 960, 240  # 50 Hz bins, 5 ms hops


def smooth(x, bins, frames):
    return F.avg_pool2d(
        x,
        (bins, frames),
        stride=1,
        padding=(bins // 2, frames // 2),
        count_include_pad=False,
    )


def broadband(power):
    # Effective occupied bins in the target range. A pitched partial and
    # its window sidelobes can otherwise look like a broadband repeat.
    count = power.sum(1, keepdim=True).square() / (
        power.square().sum(1, keepdim=True) + 1e-16
    )
    return ((count - 5) / 8).clamp(0, 1)


def periodicity(x, p):
    # Clip prominent bins before measuring broadband coherence. A single
    # stable harmonic should not be enough to classify a band as repeating.
    u = x / (p + smooth(p, 21, 3) + 1e-6).sqrt()
    score = torch.zeros_like(p)
    primary = torch.zeros_like(p)
    for lag in (8, 16, 24):
        a, b = u[..., lag:], u[..., :-lag]
        cross = (a.real * b.real + a.imag * b.imag).mean(0, keepdim=True)
        coherence = smooth(cross, 71, 5) / (
            smooth((a.abs().square() + b.abs().square()).mean(0, keepdim=True), 71, 5)
            * 0.5
            + 0.04
        )
        score[..., lag:] = torch.maximum(score[..., lag:], coherence)
        score[..., :-lag] = torch.maximum(score[..., :-lag], coherence)
        if lag == 8:
            primary.copy_(score)
        yield lag, coherence
    # A rhythm alone (e.g. 120 ms at 125 BPM) must not enable repair.
    yield 0, torch.minimum(score, primary * 1.35)


def process(audio, noise, window, amount, sensitivity):
    def stft(y):
        return torch.stft(
            y, FFT, HOP, window=window, return_complex=True, pad_mode="constant"
        )

    x = stft(audio)
    power = x.abs().square()
    p = power.mean(0, keepdim=True)
    pred = torch.zeros_like(x)
    weight = torch.zeros_like(p)
    for lag, c in periodicity(x, p):
        if not lag:
            score = c
            break
        w = ((c - 0.13) / 0.45).clamp(0, 1)
        for dst, src in (
            (slice(lag, None), slice(None, -lag)),
            (slice(None, -lag), slice(lag, None)),
        ):
            scale = (
                (
                    (smooth(p[..., dst], 15, 3) + 1e-8)
                    / (smooth(p[..., src], 15, 3) + 1e-8)
                )
                .sqrt()
                .clamp(0.25, 4)
            )
            pred[..., dst] += x[..., src] * (w * c * scale)
            weight[..., dst] += w

    freq = torch.arange(x.shape[-2], device=x.device)[:, None] * 50
    band = ((freq - 3500) / 1600).clamp(0, 1) * ((19000 - freq) / 2000).clamp(0, 1)
    # Back off on narrow peaks and at the noise floor.
    env = smooth(p, 17, 3)
    protect = ((env * 5 + 1e-10) / (smooth(p, 3, 5) + 1e-10)).clamp(max=1)
    # Require a broadband event, not just periodicity within a narrow band.
    broad = score[:, 98:282].mean(1, keepdim=True)
    evidence = (broad / 0.15).clamp(0, 1)
    gate = smooth((score / 0.30).clamp(0, 1) * evidence, 11, 5)
    # Scale evidence before protection so sensitivity cannot override safeguards.
    gate = (gate * 16**sensitivity).clamp_max(1)
    # Protect the leading edge of attacks and persistent sinusoidal peaks.
    attack = env / (smooth(env, 1, 9) + 1e-10)
    gate = gate * ((3.0 - attack) / 1.5).clamp(0, 1)
    gate = (
        gate
        * broadband(p[:, 98:282])
        * band
        * protect
        * (env / (env + 0.00008))
        * amount
    )

    def balance(y):
        ratio = (
            env / (smooth(y.abs().square().mean(0, keepdim=True), 17, 3) + 1e-10)
        ).sqrt()
        return y * ratio.clamp(0.3, 3)

    y = torch.where(gate > 0, balance(x - gate * pred / weight.clamp_min(1)), x)
    # Independent excitation with the local stereo cross-spectrum.
    white = stft(noise) / window.norm()
    q = smooth(power, 13, 3)
    if x.shape[0] == 2:
        cross = x[1:2] * x[:1].conj()
        cov = torch.complex(smooth(cross.real, 13, 3), smooth(cross.imag, 13, 3))
        rho = cov / (q[0:1] * q[1:2] + 1e-16).sqrt()
        white[1:] = (
            rho * white[:1] + (1 - rho.abs().square()).clamp_min(0).sqrt() * white[1:]
        )
    # Gate is a power fraction. The corresponding amplitude weights are roots.
    y = y * (1 - gate).sqrt() + white * q.sqrt() * gate.sqrt()
    change = torch.istft(
        (y - x) * band, FFT, HOP, window=window, length=audio.shape[-1]
    )
    mix = gate[:, 102:341].mean(1)
    return audio + change, torch.cat([broad.flatten(1), mix])


@torch.inference_mode()
def substitute(audio, amount, sensitivity, seed, device):
    if not (0 <= amount <= 1 and 0 <= sensitivity <= 1):
        raise ValueError("Noise amount and sensitivity must be between 0 and 1")
    trace = torch.zeros(2, (audio.shape[-1] + HOP - 1) // HOP)
    if amount == 0 or audio.shape[-1] < 6720:
        return audio, trace
    x = audio.cpu().float()
    window = torch.hann_window(FFT, device=device)
    # Use the same seeded CPU excitation on both backends. Only one chunk
    # of the signal and its context need to be on the GPU at a time.
    noise = torch.randn(x.shape, generator=torch.Generator().manual_seed(seed))
    out = torch.empty_like(x)
    step, margin = 48000 * 6, 12000
    for start in range(0, x.shape[-1], step):
        end = min(start + step, x.shape[-1])
        left = max(0, start - margin)
        span = slice(left, end + margin)
        y, levels = process(
            x[:, span].to(device), noise[:, span].to(device), window, amount, sensitivity
        )
        first = (start - left) // HOP
        dest = trace[:, start // HOP : (end + HOP - 1) // HOP]
        dest.copy_(levels[:, first : first + dest.shape[1]])
        out[:, start:end] = y[:, start - left : end - left]
    return out, trace
