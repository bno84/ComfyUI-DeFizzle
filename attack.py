"""Give attacks back after a repair, from the untouched audio.

A rise counts as an attack when it is steeper than what the song shows when
played backwards. Reversal keeps the level statistics and turns decays into
rises. This assumes that chance produces as many steep rises as falls, and
that sounds start faster than they stop. Gated sounds that stop abruptly make
the filter cautious, so more of the repair stays.
"""

import math

import torch

S = 48000
FFT, HOP = 128, 32  # 2.7 ms windows every 0.67 ms
AFTER, BEFORE = 4, 30  # frames compared: about 3 ms against the 20 ms before
GROUPS = ((9, 14), (14, 21), (21, 31), (31, 51))  # 3.4-5, 5-8, 8-12, 12-19 kHz
JND = 0.5  # dB of attack loss that earns the full dry attack back
LEAD, HOLD, RELEASE = 0.0015, 0.008, 0.012  # seconds


def _stft(x):
    w = torch.hann_window(FFT, device=x.device)
    return torch.stft(x, FFT, HOP, window=w, return_complex=True, pad_mode="constant")


def _istft(X, n):
    w = torch.hann_window(FFT, device=X.device)
    return torch.istft(X, FFT, HOP, window=w, length=n)


def levels(X):
    p = X.abs().square().mean(0)
    return torch.stack([p[a:b].sum(0) for a, b in GROUPS])


def strength(e, floor):
    """Level of the next 3 ms in dB."""
    after = torch.nn.functional.pad(e, (0, AFTER - 1), mode="replicate")
    after = torch.nn.functional.avg_pool1d(after[:, None], AFTER, 1)[:, 0]
    return 10 * (after + floor).log10()


def rise(e, floor):
    """Level of the next 3 ms over the last 20 ms, in dB, per group."""
    c = torch.nn.functional.pad(e.double().cumsum(-1), (1, 0))
    n = e.shape[-1]
    t = torch.arange(n, device=e.device)
    hi, lo = (t + AFTER).clamp(max=n), (t - BEFORE).clamp(min=0)
    after = (c[:, hi] - c[:, t]) / (hi - t)
    before = (c[:, t] - c[:, lo]) / (t - lo).clamp(min=1)
    return 10 * ((after + floor) / (before + floor)).log10().float()


def peaks(r):
    """Local maxima within 10 ms."""
    m = torch.nn.functional.max_pool1d(r[:, None], 31, 1, 15)[:, 0]
    return (r == m) & (r > 3)


def evidence(e, floor):
    """Attack peaks and a weight for each: one minus the estimated false attack rate.

    The rate at a given rise is the number of equally steep peaks in the
    reversed audio over the number in the audio. Groups are pooled, because a
    short clip has few attacks.
    """
    f, b = rise(e, floor), rise(e.flip(-1), floor)
    pf, pb = peaks(f), peaks(b)
    for p in (pf, pb):  # the file's own edges are not attacks
        p[:, :BEFORE] = p[:, -BEFORE:] = False
    a, d = f[pf].cpu().sort().values, b[pb].cpu().sort().values
    if not len(a):
        return pf, f * 0
    real = len(a) - torch.arange(len(a))
    false = len(d) - torch.searchsorted(d, a) + 1
    trust = (1 - false / real).clamp(0, 1).cummax(0).values
    weight = torch.zeros_like(f)
    weight[pf] = trust[torch.searchsorted(a, f[pf].cpu())].to(f)
    return pf, weight


BLOCK = 12 * S
# More than the attack mask, level smoothing and STFT overlap combined.
MARGIN = 128 * HOP


@torch.inference_mode()
def restore(dry, wet, device="cpu"):
    """Keep clip-wide attack statistics, but bound the size of the spectra."""
    n = dry.shape[-1]
    if n <= 2 * BEFORE * HOP:
        return wet

    def blocks():
        for start in range(0, n, BLOCK):
            end = min(start + BLOCK, n)
            left, right = max(0, start - MARGIN), min(n, end + MARGIN)
            yield start, end, left, right

    # Only the four band envelopes need to span the whole song.
    e = torch.empty(len(GROUPS), n // HOP + 1, device=device)
    for start, end, left, right in blocks():
        local = levels(_stft(dry[:, left:right].to(device)))
        first = (start - left) // HOP
        dest = e[:, start // HOP : end // HOP + int(end == n)]
        dest.copy_(local[:, first : first + dest.shape[1]])
    floor = e.amax(1, keepdim=True) * 1e-6 + 1e-12
    hit, trust = evidence(e, floor)
    hit &= trust > 0.05
    if not hit.any():
        return wet

    out = torch.empty_like(wet)
    for start, end, left, right in blocks():
        frames = slice(left // HOP, right // HOP + 1)
        change = _change(
            dry[:, left:right].to(device), wet[:, left:right].to(device),
            e[:, frames], floor, hit[:, frames], trust[:, frames],
        )
        out[:, start:end] = wet[:, start:end] + change[:, start-left:end-left].to(wet)
    return out


def _change(dry, wet, e, floor, hit, trust):
    device = dry.device
    D, W = _stft(dry), _stft(wet)
    # Leave attacks alone that the repair did not weaken: the dry audio still
    # has its repeats and ripple.
    ew = levels(W)
    lost = strength(e, floor) - strength(ew, floor)
    trust = trust * (lost / JND).clamp(0, 1)
    # Mask: quick lead-in, hold, then release.
    lead, hold, release = (round(v * S / HOP) for v in (LEAD, HOLD, RELEASE))
    shape = torch.cat([
        torch.linspace(0, 1, lead + 2)[1:-1], torch.ones(hold),
        0.5 + 0.5 * torch.cos(torch.linspace(0, math.pi, release)),
    ]).to(device)
    mask = torch.zeros(e.shape, device=device)
    groups, first = hit.nonzero(as_tuple=True)
    offsets = torch.arange(len(shape), device=device) - lead
    at = first[:, None] + offsets
    ok = (at >= 0) & (at < e.shape[-1])
    dst = groups[:, None] * e.shape[-1] + at.clamp(0, e.shape[-1] - 1)
    values = trust[groups, first, None] * shape
    mask.flatten().scatter_reduce_(0, dst.flatten(), (values * ok).flatten(),
                                   reduce="amax", include_self=True)
    # Before an attack the repair may not be louder than the dry audio.
    s = lambda v: torch.nn.functional.avg_pool1d(v[:, None], 5, 1, 2)[:, 0]
    over = ((s(e) + floor) / (s(ew) + floor)).sqrt().clamp(max=1)
    ahead = torch.zeros_like(e)
    for i in range(1, BEFORE):
        at = hit.roll(-i, -1)
        at[:, -i:] = False
        weight = 1 - max(0, i - 20) / (BEFORE - 20)
        ahead = torch.maximum(ahead, at * weight)
    trim = 1 - ahead * (1 - over)
    full_m = torch.zeros(FFT // 2 + 1, e.shape[-1], device=device)
    full_t = torch.ones_like(full_m)
    for g, (a, b) in enumerate(GROUPS):
        full_m[a:b], full_t[a:b] = mask[g], trim[g]
    W2 = W * full_t
    Y = W2 * (1 - full_m) + D * full_m
    # Unrelated noise loses level half-way through a crossfade. Hold it.
    want = s(levels(W2)) * (1 - mask) + s(e) * mask
    hold = ((want + floor) / (s(levels(Y)) + floor)).sqrt().clamp(1, 1.5)
    for g, (a, b) in enumerate(GROUPS):
        Y[:, a:b] = Y[:, a:b] * torch.where(mask[g] > 0, hold[g], 1.0)
    return _istft(Y - W, dry.shape[-1])
