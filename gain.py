"""Estimate and compensate power modulation on the 40 ms decoder grid."""

import numpy as np
from scipy import fft

S = 48000
P = 1920
N = 12 * S
F = fft.rfftfreq(N, 1 / S)
K = np.arange(3, 49)


def bank(m, offset):
    # complementary raised-cosine transitions; shift centres without changing widths
    edges = np.geomspace(1500, 20000, m + 1) * (20000 / 1500) ** (offset / m)
    prev = None
    for edge in edges:
        step = (
            0.5
            - 0.5
            * np.cos(
                np.pi * np.clip(np.log(np.maximum(1, F) / edge) / 0.12 + 0.5, 0, 1)
            )
        ).astype("f")
        if prev is not None:
            yield prev - step
        prev = step


def analyse(y):
    p = (y * y).mean(0).reshape(50, 6 * P)
    e = p.mean(1) + 1e-10
    a = fft.rfft(p) / ((6 * P) * e[:, None])
    return e, a[:, 6 * K], a[:, 6 * K + 3]


def smooth(e, c, q, sigma):
    t = np.arange(50)
    w = np.exp(-0.5 * ((t[:, None] - t) / sigma) ** 2) * e[None]
    np.fill_diagonal(w, 0)
    w /= w.sum(1, keepdims=True) + 1e-20
    z = w @ c
    var = w**2 @ (abs(q) ** 2).mean(1)
    return z * abs(z) ** 2 / (abs(z) ** 2 + var[:, None] + 1e-12)


def gains(c):
    spec = np.zeros((50, P // 2 + 1), np.complex64)
    spec[:, K] = c * P
    mod = fft.irfft(spec)
    # interpolate adjacent 240 ms predictions, aligned to the sample grid
    v = np.pad(mod, ((1, 1), (0, 0)), mode="edge")
    w = np.arange(6 * P, dtype="f") / (6 * P)
    z = np.tile(v[:-1], 6) * (1 - w) + np.tile(v[1:], 6) * w
    z = z.ravel()[3 * P : -3 * P]
    return np.exp(np.clip(-0.5 * (np.log(np.maximum(0.1, 1 + z))), -0.345, 0.345)) - 1


def correct_block(x, strength):
    X = fft.rfft(x)
    out = x.copy()
    for m, shift in [(15, 0), (10, 0.25), (21, -0.25)]:
        for i, w in enumerate(bank(m, shift)):
            y = fft.irfft(X * w)
            e, c, q = analyse(y)
            slow = smooth(e, c, q, 16)
            fast = smooth(e, c, q, 3)
            # use short tracking when nearby blocks predict a coherent departure
            d = abs(fast - slow) ** 2
            alpha = d / (d + (abs(q) ** 2).mean(1, keepdims=True) * 0.4 + 1e-10)
            out += y * ((1 + gains(slow + alpha * (fast - slow))) ** strength - 1) / 3
    return out


def correct(x, strength):
    """Overlap 12 s estimates by two blocks of six decoder frames."""
    if not 0 <= strength <= 2:
        raise ValueError("Periodic gain correction must be between 0 and 2")
    if strength == 0 or x.shape[-1] < 12 * P:
        return x
    overlap = 12 * P
    ramp = np.arange(overlap, dtype=np.float32) / overlap
    out = np.empty_like(x)
    for start in range(0, x.shape[-1], N - overlap):
        part = x[:, start : start + N]
        size = part.shape[1]
        block = correct_block(np.pad(part, ((0, 0), (0, N - size))), strength)[:, :size]
        if start:
            block[:, :overlap] = (
                out[:, start : start + overlap] * (1 - ramp) + block[:, :overlap] * ramp
            )
        out[:, start : start + size] = block
        if start + size == x.shape[1]:
            break
    return out
