"""Orthographic directional light and the shadow ("light-space") pass.

The shadow pass rasterises the *base* mesh from the light and writes, per texel:
    z_front           – usual shadow-map depth
    n_L (base / mapped) – the light-space normal image  n_L = (n·e_x, n·e_y, n·l)
    z_back            – only used by the two-pass thickness baseline
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .geometry import Caster, normalize


class DirectionalLight:
    def __init__(self, to_light, center=(0.0, 0.0, 0.0), extent: float = 1.3,
                 resolution: int = 256, distance: float = 20.0):
        self.l = normalize(np.asarray(to_light, dtype=float))
        up = np.array([0.0, 0.0, 1.0]) if abs(self.l[2]) < 0.95 else np.array([0.0, 1.0, 0.0])
        self.ex = normalize(np.cross(up, self.l))
        self.ey = np.cross(self.l, self.ex)
        self.center = np.asarray(center, dtype=float)
        self.extent = float(extent)
        self.N = int(resolution)
        self.distance = float(distance)

    @property
    def texel_size(self) -> float:
        return 2.0 * self.extent / self.N

    def uv_grid(self, ss: int = 1):
        n = self.N * ss
        k = (np.arange(n) + 0.5) / n
        u = self.extent * (2.0 * k - 1.0)
        v = self.extent * (1.0 - 2.0 * k)          # row 0 = top
        return np.meshgrid(u, v)                   # (U, V), shape (n, n)

    def ray_origins(self, ss: int = 1) -> np.ndarray:
        U, V = self.uv_grid(ss)
        return (self.center + U[..., None] * self.ex + V[..., None] * self.ey
                + self.distance * self.l)

    @property
    def ray_dir(self) -> np.ndarray:
        return -self.l

    def to_light_space(self, n: np.ndarray) -> np.ndarray:
        return np.stack([n @ self.ex, n @ self.ey, n @ self.l], axis=-1)

    def world_to_pixel(self, x: np.ndarray):
        """World point → continuous shadow-map pixel coords (row, col)."""
        d = x - self.center
        u, v = d @ self.ex, d @ self.ey
        col = (u / self.extent + 1.0) * 0.5 * self.N - 0.5
        row = (1.0 - v / self.extent) * 0.5 * self.N - 0.5
        return row, col


@dataclass
class LightBuffers:
    hit: np.ndarray        # (N,N) bool  – base mesh coverage
    z_front: np.ndarray    # (N,N)       – depth (distance from light plane)
    z_back: np.ndarray     # (N,N)       – back-face depth (thickness baseline only)
    n_base: np.ndarray     # (N,N,3)     – light-space geometric normal
    n_map: np.ndarray      # (N,N,3)     – light-space normal-mapped normal
    w_local: np.ndarray    # (N,N,3)     – local surface direction (for region masks)
    texel: float = 1.0     # world size of one shadow-map texel


def shadow_pass(caster: Caster, light: DirectionalLight) -> LightBuffers:
    o = light.ray_origins()
    d = light.ray_dir
    t0, t1, hit = caster.intersect(o, d)
    x = o + t0[..., None] * d
    w = normalize(caster.to_local_points(x))
    nb = light.to_light_space(caster.base_normal(w))
    nm = light.to_light_space(caster.mapped_normal(w))
    background = np.array([0.0, 0.0, 1.0])
    nb[~hit] = background
    nm[~hit] = background
    return LightBuffers(hit=hit, z_front=np.where(hit, t0, np.inf),
                        z_back=np.where(hit, t1, np.inf), n_base=nb, n_map=nm, w_local=w,
                        texel=light.texel_size)
