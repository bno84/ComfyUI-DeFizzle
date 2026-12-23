"""Passage measurements for the monitor. Inputs are unscaled 48 kHz audio."""

import numpy as np
from scipy import fft, ndimage, signal
import torch

from .unrepeat import (
    BINS, DECOYS, FRAMES, GRID, HIGH, HOP, LOW, P, REGIONS, S, STEPS,
    blocks, level_floor, normalise, posterior, smooth, stft,
)


# Mean score for 10 s of stereo white noise (torch seed 1), 4–18 kHz, excluding 200 ms at each end.
CHANCE = 0.062844716
REPEAT_BANDS = np.geomspace(4000, 16000, 7)
# Offset the measurement bands from the correction bands.
RIPPLE_BANDS = np.geomspace(3300, 17500, 9)


def split(x, edges):
    """Brick-wall bands, (bands, channels, samples)."""
    f = fft.rfftfreq(x.shape[-1], 1 / S)
    X = fft.rfft(x)
    return np.stack([
        fft.irfft(X * ((f >= a) & (f < b)), x.shape[-1]) for a, b in zip(edges, edges[1:])
    ])


def repeat_parts(x):
    """RMS correlation in percent at 40/80/120 ms, and 5-15 ms off them."""
    b = split(x, REPEAT_BANDS)
    n = b.shape[-1]

    def r2(lag):
        a, c = b[..., lag:], b[..., : n - lag]
        m = (n - lag) // P
        a, c = (v[..., : m * P].reshape(*v.shape[:2], m, P) for v in (a, c))
        ea, ec = (a * a).sum((1, 3)), (c * c).sum((1, 3))
        floor = 1e-5 * max(ea.max(), 1e-20)
        ok = (ea > floor) & (ec > floor)
        rho = (a * c).sum((1, 3)) / np.sqrt(ea * ec + 1e-30)
        return (rho**2 * ok).sum() / max(ok.sum(), 1)

    on = np.mean([r2(P * k) for k in (1, 2, 3)])
    off = np.mean([r2(P * k + d) for k in (1, 2, 3) for d in (-720, -480, -240, 240, 480, 720)])
    return 100 * np.sqrt(on), 100 * np.sqrt(off)


def repeat_excess(x):
    """Grid-locked waveform repetition in percent (signed RMS correlation).

    Zero is the target. Negative means less related than the nearby lags,
    which is overcorrection and not a better score.
    """
    on, off = repeat_parts(x)
    v = on**2 - off**2
    return np.sign(v) * np.sqrt(abs(v))


def steady_ripple(x, seconds=8):
    """The part of the ripple that keeps its pattern for seconds, percent RMS.

    Repeating noise also has a repeating envelope, but forgets it within a few
    hundred ms. Products of frames 1 s or more apart keep only the pattern
    that a slow gain correction can remove, and average to zero without one.
    """
    w = 6 * P
    b = split(x, RIPPLE_BANDS)
    n = b.shape[-1] // w
    p = (b[..., : n * w].reshape(*b.shape[:2], n, w) ** 2).mean(1)
    e = p.mean(-1)
    a = fft.rfft(p)[..., 6 * np.arange(3, 49)] / (w * e[..., None] + 1e-20)
    a *= np.sqrt(e > 1e-5 * e.max())[..., None]
    size, total, count = min(n, round(seconds / 0.24)), 0, 0
    for i in range(0, n - size + 1, size):
        c = a[:, i : i + size]
        far = abs(np.subtract.outer(np.arange(size), np.arange(size))) >= 4
        total += np.einsum("bik,bjk,ij->", c, c.conj(), far).real
        count += far.sum() * len(a)
    v = 2 * total / max(count, 1)
    return 100 * np.sign(v) * np.sqrt(abs(v))


def treble(x, low=4000, high=16000):
    return signal.sosfiltfilt(
        signal.butter(4, [low, high], fs=S, btype="bandpass", output="sos"), x
    )


def onsets(ref, rise=8.0):
    """Sample positions of treble attacks in the reference."""
    e = (treble(ref) ** 2).mean(0)
    n = len(e) // 48
    ms = e[: n * 48].reshape(n, 48).mean(1)
    fast = ndimage.uniform_filter1d(ms, 3)
    before = ndimage.uniform_filter1d(ms, 20, origin=9)
    before = np.r_[np.full(4, before[0]), before[:-4]]
    score = 10 * np.log10((fast + 1e-12) / (before + 1e-7 * ms.max() + 1e-12))
    loud = fast > 1e-3 * np.percentile(fast, 99.5)
    peaks, _ = signal.find_peaks(np.where(loud, score, 0), height=rise, distance=40)
    return peaks[(peaks > 40) & (peaks < n - 40)] * 48


def attack(ref, y):
    """Median attack change and mean positive pre-attack excess, in dB."""
    at = onsets(ref)
    if len(at) < 3:
        return None, None
    a, b = ((treble(v) ** 2).mean(0) for v in (ref, y))

    def level(v, lo, hi):
        c = np.r_[0, np.cumsum(v)]
        return 10 * np.log10((c[at + hi] - c[at + lo]) / (hi - lo) + 1e-14)

    peak = level(b, -96, 192) - level(a, -96, 192)
    # Smear below -40 dB of the attack is ignored, also before digital silence.
    top = level(a, -96, 192)
    pre = np.maximum(level(b, -720, -192), top - 40) - np.maximum(level(a, -720, -192), top - 40)
    return float(np.median(peak)), float(np.mean(np.maximum(pre, 0)))


def image_wobble(x):
    """How much the left/right balance moves within 300 ms, in dB RMS.

    Six treble bands, 20 ms windows, weighted by level. Compare with the
    input: wide recordings move by themselves. Undefined for mono.
    """
    if len(x) == 1:
        return None
    f, _, Z = signal.stft(x, S, nperseg=960, noverlap=720)
    edges, out = np.geomspace(4000, 16000, 7), []
    for a, b in zip(edges, edges[1:]):
        p = (abs(Z[:, (f >= a) & (f < b)]) ** 2).sum(1)
        left, right = ndimage.uniform_filter1d(p, 4, axis=1)
        d = 10 * np.log10((left + 1e-10) / (right + 1e-10))
        d -= ndimage.uniform_filter1d(d, 60)
        w = left + right
        out.append(np.sqrt((w * d**2).sum() / (w.sum() + 1e-20)))
    return float(np.mean(out))


def score(u, power, shift=0):
    """Strongest coherence with a neighbour at 40, 80 or 120 ms, plus shift."""
    best = u.real.new_zeros(HIGH - LOW, u.shape[-1])
    for k in (1, 2, 3):
        lag = GRID * k + shift
        a, b = u[..., :-lag], u[..., lag:]
        cross = (a.real * b.real + a.imag * b.imag).mean(0)
        pair = power[:, :-lag] + power[:, lag:]
        # Average over five frames, then use running sums for the 71-bin
        # window. The supplied margins cover every output frequency.
        pooled = smooth(torch.stack((cross, pair)), 1, FRAMES)
        sums = torch.nn.functional.pad(pooled.cumsum(1, dtype=torch.float64), (0, 0, 1, 0))
        c, q = ((sums[:, BINS:] - sums[:, :-BINS]) / BINS).float()
        coherence = c / (0.5 * q + 1e-3)
        best[:, :-lag] = torch.maximum(best[:, :-lag], coherence)
        best[:, lag:] = torch.maximum(best[:, lag:], coherence)
    return best


def histogram(s, ok):
    i = (s.clamp(0, 0.999) * STEPS).long()
    return torch.stack([
        torch.bincount(i[a:b][ok[a:b]], minlength=STEPS)
        for a, b in REGIONAL_BANDS
    ]).double()


REGIONAL_BANDS = [(max(a, LOW) - LOW, min(b, HIGH) - LOW)
                  for a, b in zip(REGIONS, REGIONS[1:])]


@torch.inference_mode()
def repeating_share(x):
    """Estimate the fraction of audible treble explained by repeated noise."""
    floor = level_floor(x, "cpu")
    hist = torch.zeros(1 + len(DECOYS), len(REGIONS) - 1, STEPS, dtype=torch.float64)
    # Retain only per-score counts for the non-overlapping cores. The
    # posterior is piecewise linear, so interpolation weights suffice.
    weights = torch.zeros_like(hist[0])
    count = 0
    for start, end, left, right in blocks(x.shape[-1]):
        u, p = normalise(stft(x[:, left:right]))
        ok = smooth(p, 21, 5)[LOW:HIGH] > floor
        u = u[:, LOW - BINS // 2 : HIGH + BINS // 2].contiguous()
        power = u.abs().square().mean(0)
        target = score(u, power)
        hist[0] += histogram(target, ok)
        for i, shift in enumerate(DECOYS, 1):
            hist[i] += histogram(score(u, power, shift), ok)
        ok[:, :(start - left) // HOP] = False
        ok[:, (end - left) // HOP:] = False
        for row, (a, b) in zip(weights, REGIONAL_BANDS):
            s = target[a:b][ok[a:b]]
            count += s.numel()
            need = (1 - CHANCE / s.clamp_min(1e-3)).clamp(0, 1)
            t = (s * STEPS - 0.5).clamp(0, STEPS - 1)
            i = t.long().clamp(max=STEPS - 2)
            row.scatter_add_(0, i, (need * (1 - (t - i))).double())
            row.scatter_add_(0, i + 1, (need * (t - i)).double())
    if not count:
        return None
    return 100 * float((weights * posterior(hist[0], hist[1:])).sum()) / count


def measure(pair):
    """One or two (channels, samples) CPU tensors, original first."""
    length = pair.shape[-1]
    result = {}
    for key, fn, minimum in (
        ("share", repeating_share, 6720),
        ("repetition", repeat_excess, 4 * P + 720),
        ("ripple", steady_ripple, 30 * P),
        ("wobble", image_wobble, 14400),
    ):
        result[key] = []
        for x in pair:
            value = None
            if length >= minimum:
                if key == "share":
                    value = fn(x)
                elif key != "wobble" or len(x) == 2:
                    value = np.mean([fn(part) for part in windows(x.numpy())])
            result[key].append(number(value))
    peak, pre = None, None
    if len(pair) == 2 and length >= 4 * P:
        peak, pre = attack(pair[0].numpy(), pair[1].numpy())
    result.update(attack=number(peak), pre=number(pre))
    return result


def windows(x):
    """Limit FFT memory on songs. Keep passage starts on the 40 ms grid."""
    n = x.shape[-1]
    count = (n + 24 * S - 1) // (24 * S)
    step = (n // count // P) * P
    for i in range(count):
        yield x[:, i * step : (i + 1) * step if i + 1 < count else n]


def number(value):
    return round(float(value), 5) if value is not None and np.isfinite(value) else None
