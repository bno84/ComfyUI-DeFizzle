"""Full-clip scores and 40 ms traces from the same unscaled audio."""

import numpy as np
from scipy import ndimage, signal
import torch
import torch.nn.functional as F

from .unrepeat import (
    BINS,
    DECOYS,
    FFT,
    FRAMES,
    GRID,
    HIGH,
    HOP,
    LOW,
    P,
    REGIONS,
    S,
    STEPS,
    blocks,
    level_floor,
    normalise,
    posterior,
    smooth,
    stft,
)

# Mean score of 10 s stereo white noise (torch seed 1), excluding 200 ms at each end.
CHANCE = 0.062844716
REPEAT_BANDS = np.geomspace(4000, 16000, 7)
RIPPLE_BANDS = np.geomspace(3300, 17500, 9)


def signed_root(x):
    return 100 * np.sign(x) * np.sqrt(abs(x))


def split(spectrum, n, edges):
    """Reuse the forward transform for the two different band layouts."""
    bins = torch.arange(spectrum.shape[-1], device=spectrum.device)
    limits = torch.as_tensor(np.ceil(edges * n / S).astype(int), device=bins.device)
    masks = (bins >= limits[:-1, None]) & (bins < limits[1:, None])
    return torch.fft.irfft(spectrum * masks[:, None], n)


def repetition(b):
    """RMS correlation excess at 40/80/120 ms versus adjacent control lags."""
    n = b.shape[-1] // HOP
    # All lags are multiples of 5 ms. Reuse 40 ms energies across all 21 lags.
    energy = b[..., : n * HOP].unflatten(-1, (n, HOP)).square().sum((1, 3))
    energy = energy.unfold(1, GRID, 1).sum(-1)
    frames = n // GRID
    lags = [k * GRID + d for d in (0, -3, -2, -1, 1, 2, 3) for k in (1, 2, 3)]
    correlations = []
    for lag in lags:
        m = (n - lag) // GRID
        lo, hi = lag * HOP, m * P
        cross = (b[..., lo : lo + hi] * b[..., :hi]).unflatten(-1, (m, P)).sum((1, 3))
        correlations.append(F.pad(cross, (0, frames - m)))
    cross = torch.stack(correlations)
    offsets = (
        torch.as_tensor(lags, device=b.device)[:, None]
        + torch.arange(frames, device=b.device) * GRID
    )
    a = F.pad(energy, (0, max(lags)))[:, offsets].transpose(0, 1)
    c = energy[:, ::GRID]
    floor = 1e-5 * a.amax((1, 2), keepdim=True).clamp_min(1e-20)
    ok = (a > floor) & (c > floor)
    r2 = (cross.square() / (a * c + 1e-30) * ok).sum(1).cpu().numpy()
    count = ok.sum(1).cpu().numpy()
    means = r2.sum(1) / count.sum(1).clip(1)
    # Centre each observation between its two frames.
    local = []
    for group in (slice(3), slice(3, None)):
        sums = np.zeros(frames)
        counts = np.zeros(frames)
        for lag, values, weights in zip(lags[group], r2[group], count[group]):
            shift = round(lag / (2 * GRID))
            sums[shift:] += values[: frames - shift]
            counts[shift:] += weights[: frames - shift]
        local.append(sums / np.where(counts, counts, np.nan))
    return signed_root(means[:3].mean() - means[3:].mean()), signed_root(
        local[0] - local[1]
    )


def ripple(b):
    """Compare envelope spectra at least four 240 ms frames apart."""
    n = b.shape[-1] // (6 * P)
    power = (
        b[..., : n * 6 * P].reshape(len(b), len(b[0]), n, 6, P).square().mean((1, 3))
    )
    energy = power.mean(-1)
    # Folding the six periods first leaves precisely the needed 25 Hz harmonics.
    a = torch.fft.rfft(power)[..., 3:49] / (P * energy[..., None] + 1e-20)
    a = (a * (energy > 1e-5 * energy.max())[..., None]).cpu().numpy()

    # Prefix sums of lag products let overlapping windows share spectra.
    def contrast(size, stride):
        starts = np.arange(0, n - size + 1, stride)
        products = np.zeros(len(starts))
        for lag in range(4, size):
            v = np.einsum("bik,bik->i", a[:, lag:], a[:, :-lag].conj()).real
            total = np.r_[0.0, v.cumsum(dtype=float)]
            products += total[starts + size - lag] - total[starts]
        return 4 * products / ((size - 4) * (size - 3) * len(a))

    size = min(n, 33)
    score = signed_root(contrast(size, size).mean())
    width = min(n, 11)
    local = signed_root(contrast(width, 1))
    centres = (np.arange(len(local)) + width / 2) * 6
    return score, np.interp(np.arange(n * 6) + 0.5, centres, local)


def attacks(pair, frames):
    """Measure both windows at each original onset, filtering each track once."""
    sos = signal.butter(4, [4000, 16000], fs=S, btype="bandpass", output="sos")

    def energy(x):
        return (signal.sosfiltfilt(sos, x.numpy()) ** 2).mean(0)

    a = energy(pair[0])
    ms = a[: len(a) // 48 * 48].reshape(-1, 48).mean(1)
    fast = ndimage.uniform_filter1d(ms, 3)
    before = ndimage.uniform_filter1d(ms, 20, origin=9)
    before = np.r_[np.full(4, before[0]), before[:-4]]
    score = 10 * np.log10((fast + 1e-12) / (before + 1e-7 * ms.max() + 1e-12))
    loud = fast > 1e-3 * np.percentile(fast, 99.5)
    peaks, _ = signal.find_peaks(np.where(loud, score, 0), height=8, distance=40)
    at = peaks[(peaks > 40) & (peaks < len(ms) - 40)] * 48
    b = energy(pair[1])

    def level(v, lo, hi):
        power = np.lib.stride_tricks.sliding_window_view(v, hi - lo)[at + lo].mean(1)
        return 10 * np.log10(power + 1e-14)

    top = level(a, -96, 192)
    delta = level(b, -96, 192) - top
    pre = np.maximum(level(b, -720, -192), top - 40) - np.maximum(
        level(a, -720, -192), top - 40
    )
    for name, values, reduce in (
        ("attack", delta, np.median),
        ("pre", pre.clip(0), np.mean),
    ):
        trace = np.full(frames, np.nan)
        trace[at // P] = values
        yield name, reduce(values) if len(at) >= 3 else None, trace


def wobble(power):
    """Level-weighted stereo movement within 300 ms, from the share STFT."""
    left, right = ndimage.uniform_filter1d(power, 4, axis=-1)
    d = 10 * np.log10((left + 1e-10) / (right + 1e-10))
    d -= ndimage.uniform_filter1d(d, 60, axis=-1)
    w = left + right
    weighted = w * d**2
    total = np.sqrt(weighted.sum(1) / (w.sum(1) + 1e-20)).mean()

    def bins(x):
        return np.add.reduceat(x, np.arange(0, x.shape[-1], GRID), axis=1)

    return total, np.sqrt(bins(weighted) / (bins(w) + 1e-20)).mean(0)


def score(u, power, shift):
    """Strongest coherence with a neighbour at 40, 80 or 120 ms, plus shift."""
    best = u.real.new_zeros(HIGH - LOW, u.shape[-1])
    for k in (1, 2, 3):
        lag = GRID * k + shift
        a, b = u[..., :-lag], u[..., lag:]
        cross = (a.real * b.real + a.imag * b.imag).mean(0)
        pair = power[:, :-lag] + power[:, lag:]
        pooled = smooth(torch.stack((cross, pair)), 1, FRAMES)
        if pooled.is_cuda:
            c, q = F.avg_pool2d(pooled, (BINS, 1), 1)
        else:
            sums = F.pad(pooled.cumsum(1, dtype=torch.float64), (0, 0, 1, 0))
            c, q = ((sums[:, BINS:] - sums[:, :-BINS]) / BINS).float()
        coherence = c / (0.5 * q + 1e-3)
        best[:, :-lag] = torch.maximum(best[:, :-lag], coherence)
        best[:, lag:] = torch.maximum(best[:, lag:], coherence)
    return best


def spectral(x, device):
    """Calibrate once per clip. Keep only the interpolation weights for each 40 ms bin."""
    floor = level_floor(x, device)
    hist = torch.zeros(
        1 + len(DECOYS), len(REGIONS) - 1, STEPS, dtype=torch.int64, device=device
    )
    region = torch.arange(LOW, HIGH, device=device)[:, None]
    offsets = ((region >= REGIONS[1]).int() + (region >= REGIONS[2]).int()) * STEPS
    weights, counts, stereo = [], [], []
    for start, end, left, right in blocks(x.shape[-1]):
        part = x[:, left:right].to(device)
        # Match the padded final stereo frame without adding a neighbour
        # to the repeat detector at the end of an uneven clip.
        pad = -part.shape[-1] % HOP if len(x) == 2 and end == x.shape[-1] else 0
        X = stft(F.pad(part, (0, pad)) if pad else part)
        first = (start - left) // HOP
        core = slice(first, (end - left) // HOP)
        if len(x) == 2:
            edges = np.ceil(REPEAT_BANDS * FFT / S).astype(int)
            last = X.shape[-1] if end == x.shape[-1] else core.stop
            z = X[..., first:last].abs().square()
            stereo.append(
                torch.stack([z[:, a:b].sum(1) for a, b in zip(edges, edges[1:])], 1)
                / (FFT / 2) ** 2
            )
        u, p = normalise(X[..., :-1] if pad else X)
        ok = (smooth(p, 21, 5)[LOW:HIGH] > floor).int()
        u = u[:, LOW - BINS // 2 : HIGH + BINS // 2].contiguous()
        power = u.abs().square().mean(0)
        for shift, row in zip((0, *DECOYS), hist):
            values = score(u, power, shift)
            if shift == 0:
                target = values[:, core]
            idx = (values.clamp(0, 0.999) * STEPS).int() + offsets
            bins = torch.zeros_like(row, dtype=torch.int32)
            bins.view(-1).scatter_add_(0, idx.flatten().long(), ok.flatten())
            row.add_(bins)
        valid = ok[:, core]
        need = (1 - CHANCE / target.clamp_min(1e-3)).clamp(0, 1) * valid
        t = (target * STEPS - 0.5).clamp(0, STEPS - 1)
        i = t.int().clamp(max=STEPS - 2)
        frame = torch.arange(t.shape[1], device=device) // GRID
        base = (frame * hist[0].numel() + offsets + i).long()
        out = need.new_zeros((t.shape[1] + GRID - 1) // GRID, *hist.shape[1:])
        out.view(-1).scatter_add_(0, base.flatten(), (need * (1 - (t - i))).flatten())
        out.view(-1).scatter_add_(0, base.flatten() + 1, (need * (t - i)).flatten())
        weights.append(out)
        counts.append(
            F.pad(valid.sum(0), (0, -t.shape[1] % GRID)).view(-1, GRID).sum(1)
        )
    h = hist.cpu().double()
    table = posterior(h[0], h[1:])
    total = (torch.cat(weights).cpu() * table).sum((1, 2)).numpy()
    count = torch.cat(counts).cpu().numpy()
    yield (
        "share",
        100 * total.sum() / count.sum() if count.sum() else None,
        (100 * total / np.where(count, count, np.nan)),
    )
    if stereo and x.shape[-1] >= 14400:
        # Score the same sections as the other band measurements. Keep the
        # shared STFT continuous at the boundaries for the graph.
        power = torch.cat(stereo, -1).cpu().numpy()
        value, local = wobble(power)
        if x.shape[-1] > 24 * S:
            scores = []
            start = 0
            for part in windows(x):
                end = start + (part.shape[-1] + HOP - 1) // HOP
                scores.append(wobble(power[..., start : end + 1])[0])
                start = end
            value = np.mean(scores)
        yield "wobble", value, local


def windows(x):
    """Limit FFT memory on songs. Keep passage starts on the 40 ms grid."""
    n = x.shape[-1]
    count = (n + 24 * S - 1) // (24 * S)
    step = (n // count // P) * P
    for i in range(count):
        yield x[:, i * step : (i + 1) * step if i + 1 < count else n]


def number(value):
    return round(float(value), 5) if value is not None and np.isfinite(value) else None


@torch.inference_mode()
def measure(pair, device="cpu"):
    """Return scores and aligned traces. Missing observations stay null."""
    length = pair.shape[-1]
    frames = (length + P - 1) // P
    keys = ("share", "repetition", "ripple", "wobble")
    summary = {k: [None] * len(pair) for k in keys}
    summary.update(attack=None, pre=None)
    traces = {k: [[None] * frames for _ in pair] for k in keys}
    for track, x in enumerate(pair):
        if length < 6720:
            continue
        for key, value, local in spectral(x, device):
            summary[key][track] = number(value)
            traces[key][track][: min(len(local), frames)] = list(
                map(number, local[:frames])
            )
        if length < 4 * P + 720:
            continue
        scores = {"repetition": [], "ripple": []}
        start = 0
        for chunk in windows(x):
            n = chunk.shape[-1]
            spectrum = torch.fft.rfft(chunk.to(device))
            for key, fn, edges, minimum in (
                ("repetition", repetition, REPEAT_BANDS, 4 * P + 720),
                ("ripple", ripple, RIPPLE_BANDS, 30 * P),
            ):
                if n >= minimum:
                    value, local = fn(split(spectrum, n, edges))
                    scores[key].append(value)
                    traces[key][track][start : start + len(local)] = list(
                        map(number, local)
                    )
            start += n // P
        for key, values in scores.items():
            if values:
                summary[key][track] = number(np.mean(values))
    if len(pair) == 2 and length >= 4 * P:
        for key, value, local in attacks(pair, frames):
            summary[key] = number(value)
            traces[key] = list(map(number, local))
    summary["curves"] = traces
    return summary
