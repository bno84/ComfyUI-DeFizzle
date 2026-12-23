"""Remove 40 ms repetition by decorrelating the audio, without a seed.

Frames 40 ms apart are treated as correlated copies. The symmetric inverse
square root of a correlation matrix is the whitening that stays closest to
its input (Kessy et al. 2018, ZCA-cor). It is solved here for overlapping
groups of seven frames with a floor on the eigenvalues, so the result is an
approximation of the closest one for the whole song.

Where frames do repeat, each output also carries a small inverted part of its
neighbours. It is scaled to the level around the output frame.
"""

import torch
import torch.nn.functional as F

S, P = 48000, 1920
FFT, HOP = 960, 240
GRID = P // HOP
STEP, MARGIN = 6 * S, S // 2


def window(device):
    return torch.hann_window(FFT, device=device)


def stft(x):
    return torch.stft(
        x, FFT, HOP, window=window(x.device), return_complex=True, pad_mode="constant"
    )


def istft(X, length):
    return torch.istft(X, FFT, HOP, window=window(X.device), length=length)


def band(device):
    """Repair range: 3.5-5.1 kHz fade in, 17-19 kHz fade out."""
    f = torch.arange(FFT // 2 + 1, device=device)[:, None] * (S / FFT)
    return ((f - 3500) / 1600).clamp(0, 1) * ((19000 - f) / 2000).clamp(0, 1)


def smooth(x, bins, frames):
    """Mean over bins x frames, renormalised at the edges."""
    y = x[:, None] if x.ndim == 3 else x[None, None]
    y = F.avg_pool2d(
        y, (bins, frames), 1, (bins // 2, frames // 2), count_include_pad=False
    )
    return y[:, 0] if x.ndim == 3 else y[0, 0]


def blocks(samples):
    """(start, end, left, right) of 6 s cores with half a second of context."""
    for start in range(0, samples, STEP):
        end = min(start + STEP, samples)
        yield start, end, max(0, start - MARGIN), min(samples, end + MARGIN)


def chunked(x, fn, device, activity):
    """Run fn(chunk, left sample) -> change over the song and add the change."""
    out = x.clone()
    for start, end, left, right in blocks(x.shape[-1]):
        d, active = fn(x[:, left:right].to(device))
        if activity is not None:
            dest = activity[start // HOP : (end + HOP - 1) // HOP]
            first = (start - left) // HOP
            dest.copy_(active[first : first + len(dest)])
        out[:, start:end] += d[:, start - left : end - left].to(out)
    return out


DECOYS = (-3, -2, 2, 3)
BINS, FRAMES = 71, 5
APART = 5  # frames, the shortest distance without window overlap
# Calibrated separately below 6.5, 6.5-10 and above 10 kHz.
REGIONS = (0, 130, 200, FFT // 2 + 1)
LOW, HIGH = 80, 360  # 4-18 kHz
STEPS = 50


def tonality(X, p):
    """Per bin, how well the phase 25 ms ahead can be predicted, 0 to 1.

    A steady tone stays predictable at any lag. Noise is not, and noise that
    repeats every 40 ms is not at 25 ms either.
    """
    a, b = X[..., :-APART], X[..., APART:]
    c = (a * b.conj()).mean(0)
    power = 0.5 * (p[:, :-APART] + p[:, APART:])
    t = (smooth(c.real, 1, 33).square() + smooth(c.imag, 1, 33).square()) / (
        smooth(power, 1, 33).square() + 1e-24
    )
    early, late = (torch.nn.functional.pad(t, v) for v in ((0, APART), (APART, 0)))
    return torch.maximum(early, late).clamp(max=1)


def normalise(X):
    """Flatten narrow peaks and fade tones, which can fit the grid by pitch."""
    p = X.abs().square().mean(0)
    u = X / (p + smooth(p, 21, 3) + 1e-9).sqrt()
    if X.shape[-1] > 2 * APART:
        u = u * (1 - tonality(X, p))
    return u, p


def isotonic(y, w):
    """Weighted non-decreasing fit (pool adjacent violators)."""
    out = []
    for v, n in zip(y.tolist(), w.tolist()):
        out.append([v, n, 1])
        while len(out) > 1 and out[-2][0] > out[-1][0]:
            v2, n2, c2 = out.pop()
            v1, n1, c1 = out.pop()
            out.append([(v1 * n1 + v2 * n2) / (n1 + n2), n1 + n2, c1 + c2])
    return torch.tensor([v for v, _, c in out for _ in range(c)], dtype=torch.float32)


def posterior(on, off):
    """P(repeat | score) per region from target and decoy histograms.

    off is (decoys, regions, steps). Adding the decoys' spread leans towards
    no repair where they disagree. It is a safety margin, not a confidence
    bound: neighbouring cells are far from independent.
    """
    table = []
    for r in range(on.shape[0]):
        n, d = on[r], off[:, r]
        null = d.mean(0)
        half = int((null.cumsum(0) < null.sum() / 2).sum())
        pi0 = (n[: half + 1].sum() / null[: half + 1].sum().clamp_min(1)).clamp(max=1)
        null = null + d.std(0) + 1
        table.append(isotonic((1 - pi0 * null / (n + 1)).clamp(0, 1), n + 1))
    return torch.stack(table)


def level_floor(x, device):
    """60 dB below the loudest treble."""
    top = 0
    for _, _, left, right in blocks(x.shape[-1]):
        p = stft(x[:, left:right].to(device)).abs().square().mean(0)
        top = max(top, float(smooth(p[LOW:HIGH], 21, 5).max()))
    return top * 1e-6 + 1e-9


REACH = 3  # neighbours on each side, 120 ms
FLOOR = 0.05  # smallest eigenvalue that may be inverted
STRIDE = 8  # solve every 400 Hz and interpolate


def calibrate(x, device):
    """Count all target and decoy scores on device, transfer once per pass."""
    floor = level_floor(x, device)
    totals = torch.zeros(2 * REACH, 5, 3, STEPS, device=device, dtype=torch.int64)
    region = torch.arange(LOW, HIGH, device=device)[:, None]
    offset = ((region >= REGIONS[1]).int() + (region >= REGIONS[2]).int()) * STEPS
    for _, _, left, right in blocks(x.shape[-1]):
        u, p = normalise(stft(x[:, left:right].to(device)))
        ok = (smooth(p, 21, 5)[LOW:HIGH] > floor).int()
        u = u[:, LOW - BINS // 2 : HIGH + BINS // 2].contiguous()
        power = u.abs().square().mean(0)
        for k, group in enumerate(totals, 1):
            for shift, counts in zip((0, *DECOYS), group):
                lag = GRID * k + shift
                # A missing partner counts as a zero, including at the tail.
                if lag >= p.shape[1]:
                    index = torch.zeros_like(ok)
                else:
                    a, b = u[..., :-lag], u[..., lag:]
                    cross = (a.real * b.real + a.imag * b.imag).mean(0)
                    pair = power[:, :-lag] + power[:, lag:]
                    pooled = F.avg_pool2d(
                        torch.stack((cross, pair)),
                        (1, FRAMES),
                        1,
                        (0, FRAMES // 2),
                        count_include_pad=False,
                    )
                    c, q = F.avg_pool2d(pooled, (BINS, 1), 1)
                    score = c / (0.5 * q + 1e-3)
                    index = F.pad((score.clamp(0, 0.999) * STEPS).int(), (0, lag))
                hist = torch.zeros_like(counts, dtype=torch.int32)
                hist.view(-1).scatter_add_(
                    0, (index + offset).flatten().long(), ok.flatten()
                )
                counts.add_(hist)
    return torch.stack([posterior(g[0], g[1:]) for g in totals.cpu().double()]).to(
        device
    ), floor


def correlations(u, tables):
    """Only pool and interpolate the 400 Hz bands used by the solve."""
    frames = u.shape[-1]
    first = STRIDE // 2
    bands = torch.arange(first, u.shape[1], STRIDE, device=u.device)
    power = u.abs().square().mean(0)
    scores = u.real.new_zeros(len(tables), len(bands), frames)
    for k, dest in enumerate(scores, 1):
        lag = GRID * k
        if lag >= frames:
            break
        a, b = u[..., :-lag], u[..., lag:]
        cross = (a.real * b.real + a.imag * b.imag).mean(0)
        pair = power[:, :-lag] + power[:, lag:]
        # Retain the lower edge when striding, and renormalise clipped windows.
        pooled = F.avg_pool2d(
            torch.stack((cross, pair)),
            (BINS, FRAMES),
            (STRIDE, 1),
            (BINS // 2 - first, FRAMES // 2),
            count_include_pad=False,
        )
        dest[:, :-lag] = pooled[0] / (0.5 * pooled[1] + 1e-3)
    region = (bands >= REGIONS[1]).long() + (bands >= REGIONS[2]).long()
    t = scores.clamp(0, 0.999) * STEPS - 0.5
    i = t.floor().long().clamp(0, STEPS - 2)
    rows = tables[:, region]
    prob = torch.lerp(rows.gather(2, i), rows.gather(2, i + 1), (t - i).clamp(0, 1))
    return scores * prob


def weights(r):
    """Central row of the inverse square root, (2*REACH+1, bands, frames)."""
    n = 2 * REACH + 1
    bands, frames = r.shape[1:]
    R = torch.eye(n, device=r.device).expand(bands, frames, n, n).clone()
    for i in range(n):
        for j in range(i + 1, n):
            # Frame of the earlier member, relative to the centre.
            v = torch.zeros(bands, frames, device=r.device)
            at = GRID * (i - REACH)
            if at < 0:
                v[:, -at:] = r[j - i - 1][:, :at]
            elif at:
                v[:, :-at] = r[j - i - 1][:, at:]
            else:
                v = r[j - i - 1]
            R[..., i, j] = R[..., j, i] = v
    w = torch.eye(n, device=r.device)[REACH].expand(bands, frames, n).clone()
    # Most of a clean song has nothing to solve, nor has the range below 3 kHz.
    busy = R[..., REACH, :].abs().sum(-1) > 1.02
    busy[: 3000 // (STRIDE * S // FFT)] = False
    busy[-(-20000 // (STRIDE * S // FFT)) :] = False
    e, V = torch.linalg.eigh(R[busy])
    row = (V[:, REACH, None, :] * V * e.clamp_min(FLOOR).rsqrt()[:, None, :]).sum(-1)
    w[busy] = row.float()
    return w.permute(2, 0, 1)


def covariance(X):
    """Local level of each channel and their complex cross term."""
    power = smooth(X.abs().square(), 15, 3)
    if len(X) == 1:
        return power[0], None, None
    c = X[0] * X[1].conj()
    return (
        power[0],
        power[1],
        torch.complex(smooth(c.real, 15, 3), smooth(c.imag, 15, 3)),
    )


def hold_image(Y, X):
    """Give Y the local levels, balance and stereo correlation of X.

    Mixing frames keeps what is unique to each, and that part can sit
    elsewhere in the stereo image. Of all 2x2 matrices that restore the
    covariance, this one (optimal transport between Gaussians) moves Y least.
    """
    a, d, b = covariance(Y)
    e, h, f = covariance(X)
    if b is None:
        return Y * ((e + 1e-3) / (a + 1e-3)).sqrt().clamp(0.5, 2)
    a, d, e, h = (v + 1e-3 for v in (a, d, e, h))
    # With A = cov(Y) and B = cov(X): M = A^-1 # B, the geometric mean, which
    # for 2x2 matrices of equal determinant is their scaled sum.
    da, db = (
        (a * d - b.abs().square()).clamp_min(1e-9),
        (e * h - f.abs().square()).clamp_min(1e-9),
    )
    ra, rb = da.sqrt(), db.sqrt()
    # A^-1 / det(A^-1)^(1/2) and B / det(B)^(1/2) both have determinant 1.
    p, q, r = d / ra + e / rb, a / ra + h / rb, -b / ra + f / rb
    scale = (rb / ra).sqrt() / (p * q - r.abs().square()).clamp_min(1e-9).sqrt()
    gain = torch.stack([p * scale, q * scale])
    safe = (2 / gain.amax(0).clamp_min(1e-9)).clamp(max=1)
    p, q, r = p * scale * safe, q * scale * safe, r * scale * safe
    return torch.stack([p * Y[0] + r * Y[1], r.conj() * Y[0] + q * Y[1]])


@torch.inference_mode()
def unrepeat(x, device="cpu", amount=1.0, activity=None):
    if not 0 <= amount <= 1:
        raise ValueError("Repeat amount must be between 0 and 1")
    if amount == 0 or x.shape[-1] < 6720:
        return x
    # Recalibrate on the residual repeats for the second pass.
    return once(once(x, device, amount, activity), device, amount, None)


def once(x, device, amount, activity):
    # A repeat can skip 40 ms and show up at 80 or 120 ms only, so every
    # distance gets its own calibration.
    tables, floor = calibrate(x, device)

    def repair(part):
        X = stft(part)
        u, _ = normalise(X)
        r = correlations(u, tables) * amount
        w = weights(r)
        active = None
        if activity is not None:
            # Fraction of 4–18 kHz bands mixed with at least one neighbour.
            active = (
                (w[:REACH, 10:45].abs().sum(0) + w[REACH + 1 :, 10:45].abs().sum(0) > 0)
                .float()
                .mean(0)
            )
        w = F.interpolate(
            w[None], size=X.shape[-2:], mode="bilinear", align_corners=False
        )[0]
        p = X.abs().square().mean(0)
        level = (smooth(p, 15, 3) + floor).sqrt()
        Z = X / level
        Y = w[REACH] * Z
        for k in range(1, REACH + 1):
            lag = GRID * k
            Y[..., lag:] += w[REACH - k][:, lag:] * Z[..., :-lag]
            Y[..., :-lag] += w[REACH + k][:, :-lag] * Z[..., lag:]
        Y = hold_image(Y, Z)
        return istft((Y * level - X) * band(device), part.shape[1]), active

    return chunked(x, repair, device, activity)
