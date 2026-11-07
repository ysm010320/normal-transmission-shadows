"""Procedural rock height field on the unit sphere, and the assets derived from it.

One height function h(ω) yields everything the "opaque normal-mapped rock" study needs:

* the ground-truth geometry   r(ω) = 1 + a·h(ω)          (displaced sphere, a = amplitude)
* the normal map              n'(ω) ∝ (1 + a h) ω − a ∇_S h   (applied to the smooth sphere)
* the height map              h(ω)

so that a shadow technique that only sees the smooth sphere + maps can be compared
against the shadow of the geometry the maps were baked from.

h is normalised so that max |h| ≈ 1 over the sphere; the amplitude a is then the
largest radial displacement as a fraction of the radius.

Shape = rounded lumps on a domain-warped spherical Voronoi diagram (each cell its own
elevation, domes falling to zero at the borders), cracks along cell borders, plus a few
octaves of plane-wave detail.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np


@dataclass(frozen=True)
class RockParams:
    seed: int = 1
    cells: int = 40          # Voronoi sites → lump size ≈ 2/sqrt(cells) rad
    lump: float = 1.0        # weight of the rounded lumps
    crack: float = 0.6       # depth of the cracks along cell borders
    crack_width: float = 0.15  # crack width as a fraction of the cell radius
    waves: float = 0.35      # weight of the plane-wave detail
    n_waves: int = 16
    fmin: float = 10.0
    fmax: float = 30.0
    warp: float = 0.12       # domain warp of the Voronoi lookup (irregular cell borders)


def _unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def fibonacci_sphere(n: int) -> np.ndarray:
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    th = np.pi * (1 + 5 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], -1)


class RockField:
    def __init__(self, p: RockParams = RockParams()):
        self.p = p
        rng = np.random.default_rng(p.seed)
        self.sites = _unit(rng.normal(size=(p.cells, 3)))
        self.s = 2.0 / np.sqrt(p.cells)                       # typical cell radius (rad)
        self.wdir = _unit(rng.normal(size=(p.n_waves, 3)))
        self.wf = rng.uniform(p.fmin, p.fmax, p.n_waves)
        self.wph = rng.uniform(0, 2 * np.pi, p.n_waves)
        self.wa = 1.0 / self.wf
        self.wa /= np.sqrt(np.sum(self.wa ** 2) / 2)          # unit RMS before weighting
        self.cell_h = rng.uniform(0.0, 1.0, p.cells)           # per-cell elevation
        self.warp_dir = _unit(rng.normal(size=(3, 4, 3)))      # 3 components × 4 low-frequency waves
        self.warp_f = rng.uniform(2.0, 5.0, (3, 4))
        self.warp_ph = rng.uniform(0, 2 * np.pi, (3, 4))
        self.mean, self.scale = 0.0, 1.0
        h = self.height(fibonacci_sphere(40000))
        self.mean = float(h.mean())
        self.scale = float(np.abs(h - self.mean).max())

    # ---- raw field (chunked: the Voronoi step is (N × cells))
    def _raw(self, w):
        out = np.empty(len(w))
        for i in range(0, len(w), 65536):
            c = w[i:i + 65536]
            wv = np.stack([np.sin((c @ self.warp_dir[k].T) * self.warp_f[k] + self.warp_ph[k]).sum(1)
                           for k in range(3)], 1) / 4
            cw = _unit(c + self.p.warp * wv)
            d = cw @ self.sites.T
            idx = np.argpartition(-d, 1, axis=1)[:, :2]
            dd = np.take_along_axis(d, idx, 1)
            order = np.argsort(-dd, axis=1)
            idx = np.take_along_axis(idx, order, 1)
            dd = np.take_along_axis(dd, order, 1)
            d1 = np.arccos(np.clip(dd[:, 0], -1, 1))
            d2 = np.arccos(np.clip(dd[:, 1], -1, 1))
            t = 2 * d1 / (d1 + d2 + 1e-9)                          # 0 at the site, 1 on the border
            lump = (0.6 + 0.4 * self.cell_h[idx[:, 0]]) * (1 - t * t)
            crack = np.exp(-((d2 - d1) / (self.p.crack_width * self.s)) ** 2)
            wav = np.sin((c @ self.wdir.T) * self.wf + self.wph) @ self.wa
            out[i:i + 65536] = self.p.lump * lump - self.p.crack * crack + self.p.waves * wav
        return out

    def height(self, w):
        """Normalised height, max |h| ≈ 1."""
        w = np.atleast_2d(w)
        return (self._raw(w) - self.mean) / self.scale

    def gradient(self, w, eps=2e-4):
        """Surface gradient ∇_S h (tangent to ω) by central differences on the sphere."""
        w = np.atleast_2d(w)
        a = np.where(np.abs(w[:, :1]) < 0.9, np.array([[1.0, 0, 0]]), np.array([[0, 1.0, 0]]))
        t1 = _unit(np.cross(w, a))
        t2 = np.cross(w, t1)
        g = np.zeros_like(w)
        for t in (t1, t2):
            hp = self.height(_unit(w + eps * t))
            hm = self.height(_unit(w - eps * t))
            g += t * ((hp - hm) / (2 * eps))[:, None]
        return g

    def normal(self, w, amplitude):
        """Unit normal of the displaced surface r = 1 + a h at direction ω."""
        w = np.atleast_2d(w)
        h = self.height(w)
        g = self.gradient(w)
        return _unit((1 + amplitude * h)[:, None] * w - amplitude * g)


# ---- cube maps -------------------------------------------------------------------------
# Face order and (u, v) convention of D3D / Vulkan / WebGPU cube sampling.
def cube_directions(n: int) -> np.ndarray:
    """(6, n, n, 3) unit directions of the texel centres, faces +X −X +Y −Y +Z −Z."""
    c = (np.arange(n) + 0.5) / n * 2 - 1
    u, v = np.meshgrid(c, c)          # u → columns, v → rows (downwards)
    one = np.ones_like(u)
    faces = [(one, -v, -u), (-one, -v, u), (u, one, v), (u, -one, -v), (u, -v, one), (-u, -v, -one)]
    return _unit(np.stack([np.stack(f, -1) for f in faces]))


def bake_cube(field: RockField, n: int = 512) -> np.ndarray:
    """(6, n, n, 4) float32: xyz = ∇_S h, w = h (both unscaled; the amplitude is applied in the shader)."""
    d = cube_directions(n).reshape(-1, 3)
    out = np.concatenate([field.gradient(d), field.height(d)[:, None]], 1)
    return out.reshape(6, n, n, 4).astype(np.float32)


# ---- meshes ----------------------------------------------------------------------------
@lru_cache(maxsize=None)
def icosphere(subdiv: int):
    """Unit icosphere (cached; do not modify the returned arrays in place)."""
    t = (1.0 + 5 ** 0.5) / 2.0
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    verts = [np.array(p, float) / np.linalg.norm(p) for p in v]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
             (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5),
             (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    for _ in range(subdiv):
        cache = {}

        def mid(a, b):
            key = (a, b) if a < b else (b, a)
            if key not in cache:
                m = verts[a] + verts[b]
                verts.append(m / np.linalg.norm(m))
                cache[key] = len(verts) - 1
            return cache[key]

        nf = []
        for a, b, c in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = nf
    P = np.array(verts)
    F = np.array(faces, np.uint32)
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    flip = np.einsum("ij,ij->i", n, P[F].mean(1)) < 0
    F[flip] = F[flip][:, [0, 2, 1]]
    return P, F


def displaced_mesh(field: RockField, amplitude: float, subdiv: int):
    """Ground-truth / LOD geometry: icosphere vertices pushed to r = 1 + a h(ω).
    Returns positions, per-vertex normals of the displaced surface, faces."""
    W, F = icosphere(subdiv)
    r = 1.0 + amplitude * field.height(W)
    return (W * r[:, None]).astype(np.float32), field.normal(W, amplitude).astype(np.float32), F
