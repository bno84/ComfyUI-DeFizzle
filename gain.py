"""Estimate and compensate power modulation on the 40 ms decoder grid."""

import math

import torch

S = 48000
P = 1920
N = 12 * S
K = torch.arange(3, 49)
BANKS = [(15, 0), (10, 0.25), (21, -0.25)]
# Bands filtered at once. Larger batches were no faster on CPU or GPU;
# eight keep a 12 s stereo block under 400 MiB.
BATCH = 8

_banks = {}


def bank(device):
    """All bands of the three filter banks, stacked as (46, N // 2 + 1)."""
    if device not in _banks:
        f = torch.fft.rfftfreq(N, 1 / S, dtype=torch.float64)
        bands = []
        for m, offset in BANKS:
            # complementary raised-cosine transitions; shift centres without changing widths
            edges = torch.logspace(
                math.log10(1500), math.log10(20000), m + 1, dtype=torch.float64
            ) * (20000 / 1500) ** (offset / m)
            steps = [
                (
                    0.5
                    - 0.5
                    * torch.cos(
                        math.pi
                        * (torch.log(f.clamp_min(1) / edge) / 0.12 + 0.5).clamp(0, 1)
                    )
                ).float()
                for edge in edges
            ]
            bands += [a - b for a, b in zip(steps, steps[1:])]
        _banks[device] = torch.stack(bands).to(device)
    return _banks[device]


def analyse(y):
    """Per band: 240 ms frame power, and its harmonics of 25 Hz and offsets."""
    p = (y * y).mean(-2).unflatten(-1, (50, 6 * P))
    e = p.mean(-1) + 1e-10
    a = torch.fft.rfft(p) / ((6 * P) * e[..., None])
    k = 6 * K.to(y.device)
    return e.double(), a[..., k].cdouble(), a[..., k + 3].cdouble()


def smooth(e, c, q, sigma):
    t = torch.arange(50, device=e.device, dtype=torch.float64)
    g = torch.exp(-0.5 * ((t[:, None] - t) / sigma) ** 2)
    g.fill_diagonal_(0)
    w = g * e[:, None]
    w = w / (w.sum(-1, keepdim=True) + 1e-20)
    z = torch.complex(w @ c.real, w @ c.imag)
    var = (w**2 @ q.abs().square().mean(-1, keepdim=True)).squeeze(-1)
    power = z.abs().square()
    return z * (power / (power + var[..., None] + 1e-12))


def gains(c):
    spec = torch.zeros(*c.shape[:-1], P // 2 + 1, dtype=torch.complex64, device=c.device)
    spec[..., K.to(c.device)] = (c * P).to(torch.complex64)
    mod = torch.fft.irfft(spec, P)
    # interpolate adjacent 240 ms predictions, aligned to the sample grid
    v = torch.cat([mod[..., :1, :], mod, mod[..., -1:, :]], -2)
    w = torch.arange(6 * P, dtype=torch.float32, device=c.device) / (6 * P)
    z = v[..., :-1, :].repeat(1, 1, 6) * (1 - w) + v[..., 1:, :].repeat(1, 1, 6) * w
    z = z.flatten(-2)[..., 3 * P : -3 * P]
    return torch.exp((-0.5 * torch.log(z.add(1).clamp_min(0.1))).clamp(-0.345, 0.345)) - 1


def correct_block(x):
    """Correct one (channels, N) block on its device."""
    w = bank(x.device)
    X = torch.fft.rfft(x)
    out = x.clone()
    for i in range(0, len(w), BATCH):
        y = torch.fft.irfft(X * w[i : i + BATCH, None], N)
        e, c, q = analyse(y)
        slow = smooth(e, c, q, 16)
        fast = smooth(e, c, q, 3)
        # use short tracking when nearby blocks predict a coherent departure
        d = (fast - slow).abs().square()
        alpha = d / (d + q.abs().square().mean(-1, keepdim=True) * 0.4 + 1e-10)
        g = gains(slow + alpha * (fast - slow))
        out += (y * g[:, None]).sum(0) / 3
    return out


def correct(x, mix):
    """Overlap 12 s estimates by two blocks of six decoder frames.

    `x` is a float32 (channels, samples) tensor on the processing device.
    """
    if not 0 <= mix <= 1:
        raise ValueError("Periodic correction mix must be between 0 and 1")
    if mix == 0 or x.shape[-1] < 12 * P:
        return x
    overlap = 12 * P
    ramp = torch.arange(overlap, dtype=torch.float32, device=x.device) / overlap
    out = torch.empty_like(x)
    for start in range(0, x.shape[-1], N - overlap):
        part = x[:, start : start + N]
        size = part.shape[1]
        block = correct_block(torch.nn.functional.pad(part, (0, N - size)))
        block = block[:, :size]
        if start:
            block[:, :overlap] = (
                out[:, start : start + overlap] * (1 - ramp) + block[:, :overlap] * ramp
            )
        out[:, start : start + size] = block
        if start + size == x.shape[1]:
            break
    return out if mix == 1 else x + mix * (out - x)
