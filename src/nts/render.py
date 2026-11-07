"""Tiny ray-cast renderer: normal-mapped caster above a ground plane (z = 0),
ground shadow looked up from a light-space visibility map."""
from __future__ import annotations

import numpy as np

from .geometry import Caster, normalize
from .imageops import bilinear
from .light import DirectionalLight


def look_at_rays(eye, target, width, height, fov_deg=40.0):
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    f = normalize(target - eye)
    r = normalize(np.cross(f, [0.0, 0.0, 1.0]))
    u = np.cross(r, f)
    t = np.tan(np.radians(fov_deg) / 2)
    xs = (2 * (np.arange(width) + 0.5) / width - 1) * t * width / height
    ys = (1 - 2 * (np.arange(height) + 0.5) / height) * t
    X, Y = np.meshgrid(xs, ys)
    d = normalize(f + X[..., None] * r + Y[..., None] * u)
    return np.broadcast_to(eye, d.shape), d


def render(caster: Caster, light: DirectionalLight, visibility: np.ndarray,
           eye=(4.6, -4.2, 4.3), target=(0.45, 0.4, 0.45), width=420, height=300,
           fov_deg=30.0, ambient=0.22, caster_albedo=(0.55, 0.62, 0.40)) -> np.ndarray:
    o, d = look_at_rays(eye, target, width, height, fov_deg)
    rgb = np.zeros(d.shape)

    # ground plane z = 0
    tg = np.where(d[..., 2] < -1e-6, -o[..., 2] / np.minimum(d[..., 2], -1e-6), np.inf)
    xg = o + tg[..., None] * d
    row, col = light.world_to_pixel(xg)
    vis = bilinear(visibility, row, col, outside=1.0)
    checker = ((np.floor(xg[..., 0] * 2) + np.floor(xg[..., 1] * 2)) % 2)
    alb = 0.78 - 0.06 * checker
    lz = max(light.l[2], 0.0)
    g = alb * (ambient + (1 - ambient) * vis * lz)
    rgb[:] = g[..., None]
    rgb[~np.isfinite(tg)] = (0.86, 0.88, 0.90)

    # caster (base mesh + normal map)
    t0, _, hit = caster.intersect(o, d)
    hit &= (t0 > 0) & (t0 < tg)
    if hit.any():
        x = o[hit] + t0[hit][:, None] * d[hit]
        w = normalize(caster.to_local_points(x))
        n = caster.mapped_normal(w)
        diff = np.clip(n @ light.l, 0.0, None)
        shade = ambient + (1 - ambient) * diff
        rgb[hit] = shade[:, None] * np.asarray(caster_albedo)
    return np.clip(rgb, 0, 1) ** (1 / 2.2)
