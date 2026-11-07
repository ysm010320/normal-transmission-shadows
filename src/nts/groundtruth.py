"""Reference solution: Beer–Lambert transmittance through the *detailed*
(displaced) object, ray-marched from the light and supersampled per texel.

    T_gt(p) = (1/|A_p|) ∫_{A_p} exp(-σ · d(x)) dx,     d(x) = ∫ 1[F(ray(t)) < 0] dt

The thickness d is independent of σ, so it is computed once and cached.
"""
from __future__ import annotations

import numpy as np

from .geometry import Caster
from .light import DirectionalLight


def thickness_map(caster: Caster, light: DirectionalLight, ss: int = 3,
                  steps: int = 160, chunk: int = 4096) -> np.ndarray:
    """Per-subsample chord length through the detailed object, shape (N·ss, N·ss)."""
    o = light.ray_origins(ss).reshape(-1, 3)
    d = light.ray_dir
    r_bound = 1.0 + caster.bumps.bound + 1e-3
    t0, t1, hit = caster.intersect(o, d, radius=r_bound)
    out = np.zeros(o.shape[0])
    idx = np.nonzero(hit)[0]
    s = np.linspace(0.0, 1.0, steps + 1)
    dl = caster.to_local_dirs(d)
    for k in range(0, idx.size, chunk):
        ii = idx[k:k + chunk]
        ta, tb = t0[ii], t1[ii]
        ts = ta[:, None] + (tb - ta)[:, None] * s[None, :]
        y = caster.to_local_points(o[ii])[:, None, :] + ts[..., None] * dl
        F = caster.implicit(y)
        a, b = F[:, :-1], F[:, 1:]
        frac = np.where((a < 0) & (b < 0), 1.0, 0.0)
        enter = (a < 0) & (b >= 0)
        leave = (a >= 0) & (b < 0)
        frac = np.where(enter, a / (a - b), frac)
        frac = np.where(leave, b / (b - a), frac)
        out[ii] = frac.sum(axis=1) * (tb - ta) / steps
    n = light.N * ss
    return out.reshape(n, n)


def transmittance(thickness_ss: np.ndarray, sigma: float, ss: int) -> np.ndarray:
    """Box-filter exp(-σ d) down to shadow-map resolution."""
    T = np.exp(-sigma * thickness_ss)
    n = T.shape[0] // ss
    return T.reshape(n, ss, n, ss).mean(axis=(1, 3))
