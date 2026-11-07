"""Shadow transmittance estimators.

All functions return T(p) ∈ [0,1] per shadow-map texel *inside* the caster
footprint (T=0: fully opaque, T=1: fully lit).  ``compose`` turns that into a
full shadow-map visibility image (1 outside the footprint).

Notation (see docs/whitepaper.md §3):
    n_L = (n·e_x, n·e_y, n·l)      light-space normal (after normal mapping)
    c   = (n_L + 1)/2              encoded normal image (RGB in [0,1])
    s   = w·c                      "darkness score" (low = dark)
"""
from __future__ import annotations

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722])   # Rec.709 luma
LIGHT_AXIS = np.array([0.0, 0.0, 1.0])     # blue channel of the light-space normal image


def encode(n_l: np.ndarray) -> np.ndarray:
    return 0.5 * (n_l + 1.0)


def darkness_score(n_l: np.ndarray, weights=LUMA) -> np.ndarray:
    """s = w·c.  weights=LUMA is the literal 'RGB brightness' rule;
    weights=LIGHT_AXIS uses only the light-aligned channel, s = (n·l + 1)/2."""
    return encode(n_l) @ np.asarray(weights, dtype=float)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def threshold_selection(score: np.ndarray, theta: float, softness: float = 0.0) -> np.ndarray:
    """Selection weight in [0,1]: 1 where the normal image is darker than θ."""
    if softness <= 0.0:
        return (score < theta).astype(float)
    return 1.0 - smoothstep(theta - softness, theta + softness, score)


def t_threshold(score, theta, tau, softness=0.0):
    """Original idea: texels darker than θ let a fixed fraction τ of light through."""
    return tau * threshold_selection(score, theta, softness)


def t_beer_normal(n_l: np.ndarray, sigma: float, rho: float) -> np.ndarray:
    """Physically-derived variant: chord thickness d ≈ 2ρ (n·l)  ⇒  T = exp(-2σρ n·l)."""
    ndl = np.clip(n_l[..., 2], 0.0, None)
    return np.exp(-2.0 * sigma * rho * ndl)


def chord_thickness_spheroid(ndl, c: float, eps: float):
    """Generalised chord lemma (exact for a spheroid with half-thickness c along the
    light and aspect ratio ε = c/a, viewed along its axis):

        d(u) = 2c · ε u / sqrt(1 − (1 − ε²) u²),    u = n·l

    ε = 1 gives the sphere case d = 2c·u."""
    u = np.clip(ndl, 0.0, 1.0)
    return 2.0 * c * eps * u / np.sqrt(1.0 - (1.0 - eps * eps) * u * u)


def t_beer_spheroid(n_l: np.ndarray, sigma: float, c: float, eps: float) -> np.ndarray:
    return np.exp(-sigma * chord_thickness_spheroid(n_l[..., 2], c, eps))


def t_beer_slab(n_l: np.ndarray, sigma: float, t_shell: float, min_cos: float = 0.05):
    """Thin-shell regime (leaf, ear, cloth): the path through a slab of thickness
    t_shell is d = t_shell / (n·l) — it grows toward grazing angles, i.e. the
    *opposite* trend of the convex-volume chord lemma."""
    u = np.clip(n_l[..., 2], min_cos, 1.0)
    return np.exp(-sigma * t_shell / u)


def t_thickness_two_pass(z_front, z_back, sigma):
    """Baseline: front/back depth of the base mesh (two shadow passes)."""
    ok = np.isfinite(z_back) & np.isfinite(z_front)
    d = np.where(ok, np.where(ok, z_back, 0.0) - np.where(ok, z_front, 0.0), 0.0)
    return np.exp(-sigma * d)


def ndl_from_depth(z: np.ndarray, hit: np.ndarray, texel: float) -> np.ndarray:
    """Recover n·l of the occluder from an ordinary depth-only shadow map.

    Orthographic light, occluder surface z(u,v):  n ∝ (z_u, z_v, 1) in light space
    ⇒  n·l = 1 / sqrt(1 + z_u² + z_v²).
    Central differences, falling back to one-sided ones at the silhouette
    (on the GPU: one textureGather / the 2×2 footprint PCF already fetches)."""
    zz = np.where(hit, z, np.nan)

    def deriv(axis):
        p = np.pad(zz, 1, mode="constant", constant_values=np.nan)
        sl = lambda a, b: p[1 + a:p.shape[0] - 1 + a, 1 + b:p.shape[1] - 1 + b]  # noqa: E731
        fwd = sl(*(0, 1) if axis == 1 else (1, 0)) - zz
        bwd = zz - sl(*(0, -1) if axis == 1 else (-1, 0))
        cen = 0.5 * (fwd + bwd)
        d = np.where(np.isnan(cen), np.where(np.isnan(fwd), bwd, fwd), cen)
        return np.nan_to_num(d) / texel

    gu, gv = deriv(1), deriv(0)
    return np.where(hit, 1.0 / np.sqrt(1.0 + gu * gu + gv * gv), 1.0)


def compose(hit: np.ndarray, t_inside: np.ndarray, region_mask=None) -> np.ndarray:
    """Shadow-map visibility. Outside the region mask M the material is opaque:
    T = M · T_method  (inside the footprint),  1 outside the footprint."""
    t = np.asarray(t_inside, dtype=float)
    if region_mask is not None:
        t = region_mask * t
    return np.where(hit, t, 1.0)
