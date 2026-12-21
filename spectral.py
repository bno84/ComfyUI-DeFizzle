"""Measure changes in treble balance during decays, in dB RMS."""

import numpy as np
from scipy import ndimage, signal

from .gain import P, S

WINDOW, HOP = 1152, 240  # 24 ms windows, 5 ms spacing
EDGES = np.geomspace(4000, 16000, 7)
FILTER = signal.butter(4, [6, 13], fs=S / HOP, btype="bandpass", output="sos")


def band_levels(x):
    # Bound the STFT allocation on long tracks. Filter the joined envelopes
    # so chunk boundaries don't create artificial modulation.
    frames = 1 + (x.shape[-1] - WINDOW) // HOP
    bands = np.empty((6, frames))
    for start in range(0, frames, 2048):
        end = min(start + 2048, frames)
        block = x[:, start * HOP : (end - 1) * HOP + WINDOW]
        freq, _, z = signal.stft(
            block, S, nperseg=WINDOW, noverlap=WINDOW - HOP, boundary=None, padded=False
        )
        power = (abs(z) ** 2).mean(0)
        for i, (low, high) in enumerate(zip(EDGES, EDGES[1:])):
            bands[i, start:end] = power[(freq >= low) & (freq < high)].sum(0)
    return bands


def db(power):
    return 10 * np.log10(power + max(power.max() * 1e-8, 1e-30))


def decay_mask(level):
    peaks, _ = signal.find_peaks(
        ndimage.gaussian_filter1d(level, 2), prominence=6, distance=44
    )
    mask = np.zeros(level.size, dtype=bool)
    median = np.median(level)
    for peak in peaks:
        if peak < 30 or peak + 60 >= level.size or level[peak] < median:
            continue
        # Look 50–300 ms after the peak and stop at a renewed attack.
        for j in range(peak + 10, peak + 60):
            drop = level[peak] - level[j]
            if j > peak + 15 and drop < 2:
                break
            if 2 < drop < 24:
                mask[j] = True
    mask[:50] = mask[-50:] = False  # exclude filter edges
    return mask


def spectral_flutter(original, repaired=None):
    """Two 40 ms traces and the number of valid 5 ms observations per bin."""
    samples = original.shape[-1]
    result = np.zeros((3, (samples + P - 1) // P))
    if samples < WINDOW + 100 * HOP:
        return result
    bands = band_levels(original)
    frames = np.flatnonzero(decay_mask(db(bands.sum(0))))
    if not frames.size:
        return result
    bins = (frames * HOP + WINDOW // 2) // P
    counts = result[2]
    np.add.at(counts, bins, 1)
    for i in range(1 if repaired is None else 2):
        shape = db(bands if i == 0 else band_levels(repaired))
        shape -= shape.mean(0)
        flutter = signal.sosfiltfilt(FILTER, shape, axis=-1)
        np.add.at(result[i], bins, (flutter[:, frames] ** 2).mean(0))
    result[:2] = np.sqrt(result[:2] / np.maximum(counts, 1))
    return result
