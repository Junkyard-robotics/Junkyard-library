"""Motion signatures: a compact description of what a mechanism's motion looks like.

A signature lets motions be compared without caring where the mechanism sits,
how big it is or which way it faces. For a traced path it holds the leading
Fourier descriptors of the curve: resample the path at equal steps of arc
length, read it as a complex signal, take its discrete Fourier transform, drop
the constant term (position), divide by the largest remaining term (size) and
keep magnitudes only (rotation and starting point). For an output it holds the
harmonics of the output-versus-input curve, normalised the same way.
"""

from __future__ import annotations

import numpy as np

HARMONICS = 8
SAMPLES = 128


def resample_closed(path: np.ndarray, samples: int = SAMPLES) -> np.ndarray:
    """Points at equal arc-length steps round a closed polyline."""
    pts = np.asarray(path, dtype=float)
    if np.linalg.norm(pts[0] - pts[-1]) > 1e-9:
        pts = np.vstack([pts, pts[0]])
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    total = float(seg.sum())
    if total < 1e-12:
        return np.repeat(pts[:1], samples, axis=0)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    target = np.linspace(0.0, total, samples, endpoint=False)
    return np.stack([np.interp(target, s, pts[:, 0]), np.interp(target, s, pts[:, 1])], axis=1)


def path_descriptor(path: np.ndarray) -> list[float]:
    """2 x HARMONICS numbers: magnitudes of harmonics +1..+H then -1..-H, largest = 1."""
    pts = resample_closed(path)
    z = pts[:, 0] + 1j * pts[:, 1]
    spectrum = np.fft.fft(z) / len(z)
    mags = np.abs(np.concatenate([spectrum[1 : HARMONICS + 1], spectrum[-1 : -HARMONICS - 1 : -1]]))
    top = float(mags.max())
    if top < 1e-12:
        return [0.0] * (2 * HARMONICS)
    return [round(float(m / top), 5) for m in mags]


def profile_descriptor(values: np.ndarray) -> list[float]:
    """HARMONICS numbers: magnitudes of the harmonics of a periodic curve, largest = 1."""
    v = np.asarray(values, dtype=float)
    v = v - v.mean()
    spectrum = np.abs(np.fft.rfft(v))[1 : HARMONICS + 1]
    spectrum = np.pad(spectrum, (0, HARMONICS - len(spectrum)))
    top = float(spectrum.max())
    if top < 1e-9 * max(1.0, float(np.abs(values).max())):
        return [0.0] * HARMONICS
    return [round(float(m / top), 5) for m in spectrum]


def path_stats(path: np.ndarray) -> dict:
    """Plain facts about a traced path."""
    pts = np.asarray(path, dtype=float)
    length = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
    centred = pts - pts.mean(axis=0)
    if length < 1e-9:
        return {
            "length_mm": 0.0,
            "width_mm": 0.0,
            "height_mm": 0.0,
            "aspect_ratio": None,
            "straight_fraction": None,
        }
    # Principal axes: the longest and shortest extent of the path.
    _, _sv, vt = np.linalg.svd(centred, full_matrices=False)
    along, across = centred @ vt[0], centred @ vt[1]
    major = float(along.max() - along.min())
    minor = float(across.max() - across.min())
    return {
        "length_mm": round(length, 3),
        "width_mm": round(float(pts[:, 0].max() - pts[:, 0].min()), 3),
        "height_mm": round(float(pts[:, 1].max() - pts[:, 1].min()), 3),
        "aspect_ratio": round(minor / major, 4) if major > 1e-9 else None,
        "straight_fraction": round(_straight_fraction(pts), 4),
    }


def _straight_fraction(pts: np.ndarray, tolerance: float = 0.005) -> float:
    """Longest stretch of the path, as a fraction of its length, that stays within
    ``tolerance`` x (path size) of a straight line."""
    n = len(pts)
    size = float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0)))
    if size < 1e-9 or n < 3:
        return 0.0
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    total = float(seg.sum())
    best = 0.0
    doubled = np.vstack([pts, pts[1:]])
    seg2 = np.concatenate([seg, seg])
    for start in range(n - 1):
        lo, hi = 2, n - 1
        while lo <= hi:  # longest run from `start` that stays straight
            mid = (lo + hi) // 2
            run = doubled[start : start + mid + 1]
            chord = run[-1] - run[0]
            norm = float(np.linalg.norm(chord))
            if norm < 1e-12:
                ok = False
            else:
                rel = run - run[0]
                dev = np.abs(rel[:, 0] * chord[1] - rel[:, 1] * chord[0]) / norm
                ok = float(dev.max()) <= tolerance * size
            if ok:
                best = max(best, float(seg2[start : start + mid].sum()))
                lo = mid + 1
            else:
                hi = mid - 1
    return min(best / total, 1.0) if total > 0 else 0.0


def distance(a: list[float], b: list[float]) -> float:
    """Euclidean distance between two descriptors of the same kind."""
    return float(np.linalg.norm(np.asarray(a) - np.asarray(b)))
