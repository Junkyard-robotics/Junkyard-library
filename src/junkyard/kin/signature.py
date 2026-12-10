"""Motion signatures: a compact description of what a mechanism's motion looks like.

A signature lets motions be compared without caring where the mechanism sits,
how big it is, which way it faces or where its cycle starts.

A traced path is resampled at equal steps of arc length and read as a complex
signal z(s). Its descriptor holds the Fourier coefficients c_k for
k = 1..H and -1..-H (the constant term, the position, is dropped), divided by
their root-sum-square (the size). Unlike magnitudes alone, the coefficients
keep the phases, so two different curves no longer share a descriptor.

Two descriptors are compared by :func:`path_distance`, which takes the best
match over every rotation and starting point, and over both directions of
travel and the mirror image. The result is the full-shape (Procrustes) distance
of the two low-pass curves: 0 for the same shape, at most 2.

An output profile (output against input over one cycle, net drift removed)
is described by its harmonics k = 1..H, normalised the same way, and compared
by :func:`profile_distance`: best match over the starting angle, the input run
backwards and the output measured the other way.

Descriptors are stored as flat lists [re_1, im_1, re_2, im_2, ...].
"""

from __future__ import annotations

import numpy as np

#: Harmonics kept for a traced path, each side of zero.
PATH_HARMONICS = 12
#: Harmonics kept for an output profile.
PROFILE_HARMONICS = 8
SAMPLES = 128
#: Starting points tried when matching; 512 steps are finer than the
#: harmonics kept can resolve.
_SHIFTS = 512
#: A drawn path whose ends are further apart than this share of its size, and
#: than this many of its steps, is read as open: a point that sweeps along it
#: and comes back.
OPEN_GAP = 0.2
OPEN_STEPS = 2.0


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


def is_open(path: np.ndarray) -> bool:
    """True when a drawn path's ends are far apart: compared with its size, and
    compared with the typical step between its points (a closed sketch ends
    about one step from where it began)."""
    pts = np.asarray(path, dtype=float)
    size = float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0)))
    gap = float(np.linalg.norm(pts[-1] - pts[0]))
    step = float(np.median(np.linalg.norm(np.diff(pts, axis=0), axis=1)))
    return size > 1e-12 and gap > OPEN_GAP * size and gap >= OPEN_STEPS * step


def there_and_back(path: np.ndarray) -> np.ndarray:
    """An open path followed to its end and back again, as a rocking point traces it."""
    pts = np.asarray(path, dtype=float)
    return np.vstack([pts, pts[-2:0:-1]])


def _flat(c: np.ndarray) -> list[float]:
    return [round(float(v), 5) for z in c for v in (z.real, z.imag)]


def _complex(descriptor: list[float] | np.ndarray) -> np.ndarray:
    d = np.asarray(descriptor, dtype=float)
    return d[0::2] + 1j * d[1::2]


def path_descriptor(path: np.ndarray) -> list[float]:
    """4 x PATH_HARMONICS numbers: c_1..c_H then c_-1..c_-H as (re, im) pairs, root-sum-square 1."""
    pts = resample_closed(path)
    z = pts[:, 0] + 1j * pts[:, 1]
    spectrum = np.fft.fft(z) / len(z)
    h = PATH_HARMONICS
    c = np.concatenate([spectrum[1 : h + 1], spectrum[-1 : -h - 1 : -1]])
    norm = float(np.linalg.norm(c))
    if norm < 1e-12:
        return [0.0] * (4 * h)
    return _flat(c / norm)


def profile_descriptor(values: np.ndarray) -> list[float]:
    """2 x PROFILE_HARMONICS numbers: harmonics 1..H as (re, im) pairs, root-sum-square 1."""
    v = np.asarray(values, dtype=float)
    spectrum = np.fft.rfft(v - v.mean()) / len(v)
    h = PROFILE_HARMONICS
    c = np.pad(spectrum[1 : h + 1], (0, max(0, h - len(spectrum[1 : h + 1]))))
    norm = float(np.linalg.norm(c))
    if norm < 1e-7 * max(1.0, float(np.abs(v).max())):
        return [0.0] * (2 * h)
    return _flat(c / norm)


def has_shape(descriptor: list[float]) -> bool:
    """False for a point that does not move or an output that only drifts."""
    return any(abs(v) > 0 for v in descriptor)


def _phases(ks: np.ndarray) -> np.ndarray:
    return np.exp(1j * np.outer(ks, 2 * np.pi * np.arange(_SHIFTS) / _SHIFTS))


_PATH_KS = np.concatenate([np.arange(1, PATH_HARMONICS + 1), -np.arange(1, PATH_HARMONICS + 1)])
_PATH_E = _phases(_PATH_KS)
_PATH_FLIP = np.concatenate(
    [np.arange(PATH_HARMONICS, 2 * PATH_HARMONICS), np.arange(PATH_HARMONICS)]
)  # c_k <-> c_-k
_PROFILE_E = _phases(np.arange(1, PROFILE_HARMONICS + 1))


def path_distance(a: list[float], b: list[float]) -> tuple[float, dict]:
    """Shape distance between two path descriptors, and how ``b`` was turned to fit ``a``.

    Rotation, scale, position and starting point never count. Travelling the
    path the other way, or its mirror image, counts as the same shape too:
    any planar mechanism can be built mirrored or run backwards. The answer
    says when either was needed.
    """
    ca, cb = _complex(a), _complex(b)
    best, how = -1.0, {}
    # Fewer flips first; a later one must fit clearly better, so a symmetric
    # shape is reported with the flip it needs, or none.
    for reverse, mirror in ((False, False), (True, False), (False, True), (True, True)):
        c = cb[_PATH_FLIP] if reverse != mirror else cb
        c = np.conj(c) if mirror else c
        # |sum_k a_k conj(c_k) e^{iks}|: the modulus takes the best rotation.
        rho = float(np.abs((np.conj(ca) * c) @ _PATH_E).max())
        if rho > best + 1e-6:
            best, how = rho, {"reversed": reverse, "mirrored": mirror}
    return float(np.sqrt(max(0.0, 2.0 - 2.0 * min(best, 1.0)))), how


def profile_distance(a: list[float], b: list[float]) -> tuple[float, dict]:
    """Shape distance between two profile descriptors, and how ``b`` was turned to fit ``a``.

    The starting angle never counts; running the input backwards or measuring
    the output the other way counts as the same shape, and the answer says so.
    """
    ca, cb = _complex(a), _complex(b)
    best, how = -1.0, {}
    for reverse in (False, True):
        c = np.conj(cb) if reverse else cb
        r = np.real((np.conj(ca) * c) @ _PROFILE_E)
        for inverted, rho in ((False, float(r.max())), (True, float(-r.min()))):
            if rho > best + 1e-6:
                best, how = rho, {"reversed": reverse, "inverted": inverted}
    return float(np.sqrt(max(0.0, 2.0 - 2.0 * min(best, 1.0)))), how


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
