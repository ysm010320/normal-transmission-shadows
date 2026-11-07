"""Filters (PCF, Gaussian), sampling, and error metrics."""
from __future__ import annotations

import numpy as np


def _conv1d(img: np.ndarray, k: np.ndarray, axis: int) -> np.ndarray:
    r = len(k) // 2
    pad = [(0, 0)] * img.ndim
    pad[axis] = (r, r)
    p = np.pad(img, pad, mode="edge")
    out = np.zeros_like(img, dtype=float)
    n = img.shape[axis]
    for i, w in enumerate(k):
        out += w * np.take(p, np.arange(i, i + n), axis=axis)
    return out


def separable(img: np.ndarray, k: np.ndarray) -> np.ndarray:
    return _conv1d(_conv1d(img, k, 0), k, 1)


def gaussian_kernel(sigma: float) -> np.ndarray:
    r = max(1, int(np.ceil(3 * sigma)))
    x = np.arange(-r, r + 1)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    return k / k.sum()


def gaussian_blur(img: np.ndarray, sigma: float) -> np.ndarray:
    return separable(img, gaussian_kernel(sigma))


def pcf(vis: np.ndarray, taps: int = 3) -> np.ndarray:
    """Percentage-closer filtering with a taps×taps box kernel.

    The receiver in our setup always lies behind the caster, so every depth
    comparison 'fails' and PCF reduces to filtering the per-texel visibility
    (which is exactly how the transmittance channel is filtered on the GPU)."""
    return separable(vis, np.full(taps, 1.0 / taps))


def bilinear(img: np.ndarray, row: np.ndarray, col: np.ndarray, outside: float = 1.0) -> np.ndarray:
    h, w = img.shape
    r0 = np.floor(row).astype(int)
    c0 = np.floor(col).astype(int)
    fr, fc = row - r0, col - c0
    out = np.zeros(row.shape)
    for dr, wr in ((0, 1 - fr), (1, fr)):
        for dc, wc in ((0, 1 - fc), (1, fc)):
            rr, cc = r0 + dr, c0 + dc
            ok = (rr >= 0) & (rr < h) & (cc >= 0) & (cc < w)
            val = np.where(ok, img[np.clip(rr, 0, h - 1), np.clip(cc, 0, w - 1)], outside)
            out += wr * wc * val
    return out


def erode(mask: np.ndarray, r: int) -> np.ndarray:
    m = mask.copy()
    for _ in range(r):
        p = np.pad(m, 1, constant_values=False)
        m = m & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return m


# ---------------------------------------------------------------- metrics ---
def rmse(a, b, mask=None) -> float:
    d = (a - b) ** 2
    return float(np.sqrt(d[mask].mean() if mask is not None else d.mean()))


def ssim(a, b, mask=None, sigma=1.5, L=1.0) -> float:
    c1, c2 = (0.01 * L) ** 2, (0.03 * L) ** 2
    mu_a, mu_b = gaussian_blur(a, sigma), gaussian_blur(b, sigma)
    saa = gaussian_blur(a * a, sigma) - mu_a ** 2
    sbb = gaussian_blur(b * b, sigma) - mu_b ** 2
    sab = gaussian_blur(a * b, sigma) - mu_a * mu_b
    m = ((2 * mu_a * mu_b + c1) * (2 * sab + c2)) / ((mu_a ** 2 + mu_b ** 2 + c1) * (saa + sbb + c2))
    return float(m[mask].mean() if mask is not None else m.mean())


def detail_correlation(a, b, mask, sigma=3.0) -> float:
    """Pearson correlation of the high-pass bands (a − G_σ*a) inside ``mask``.
    Measures whether fine shadow detail appears *in the right place*."""
    ha = (a - gaussian_blur(a, sigma))[mask]
    hb = (b - gaussian_blur(b, sigma))[mask]
    if ha.std() < 1e-9 or hb.std() < 1e-9:
        return 0.0
    return float(np.corrcoef(ha, hb)[0, 1])


def detail_energy_ratio(a, ref, mask, sigma=3.0) -> float:
    """std of a's high-pass band / std of ref's high-pass band inside ``mask``.
    1.0 = the estimate carries as much fine shadow texture as the reference
    (regardless of where it is); 0 = perfectly smooth."""
    ha = (a - gaussian_blur(a, sigma))[mask]
    hr = (ref - gaussian_blur(ref, sigma))[mask]
    return float(ha.std() / max(hr.std(), 1e-12))
