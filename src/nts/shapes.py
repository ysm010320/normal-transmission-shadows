"""General low-poly base shapes + a solid rock-detail field, for the "beyond spheres" study.

Each shape is a smooth implicit surface F(p) = 0 (F < 0 inside).  A detail height h(p) is
defined in 3D object space (solid field) and evaluated on the base surface; the true
geometry is the base surface pushed along its normal by a·h:

    true surface   p0 + a·h(p0)·n(p0)
    normal map     n' ∝ n − a·∇_S h          (∇_S = surface gradient, bump-mapping convention)
    height map     h(p0)

Shapes and parameterisations:

  sphere, ellipsoid, block (rounded box), column (rounded cylinder), peanut (two lobes, concave
  waist): star-shaped from the origin → meshes are icosphere directions pushed to the surface,
  maps are cube maps indexed by direction
  torus: not star-shaped (hole) → (u, v) grid mesh, maps are a 2D texture in (u, v)

Every shape's low-poly mesh has 1,280 triangles (level 3), like the sphere rock; level 7 is the
ground-truth tessellation (327,680 triangles).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from .rock import RockField, RockParams, cube_directions, fibonacci_sphere, icosphere


def _unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


# ---- implicit base shapes ----------------------------------------------------------------
def _smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


SHAPES = {
    # name: (kind, implicit function, description)
    "sphere": ("star", lambda p: np.linalg.norm(p, axis=-1) - 1.0, "구 (반지름 1)"),
    "ellipsoid": ("star", lambda p: (np.linalg.norm(p / np.array([1.25, 0.8, 0.6]), axis=-1) - 1.0) * 0.6,
                  "길쭉한 타원체 (1.25 × 0.8 × 0.6)"),
    "block": ("star", lambda p: (np.sum((np.abs(p) / np.array([1.0, 0.75, 0.55])) ** 6, -1) ** (1 / 6) - 1.0) * 0.55,
              "둥근 상자 (2.0 × 1.5 × 1.1, 초타원체 지수 6)"),
    "column": ("star", lambda p: ((np.hypot(p[..., 0], p[..., 1]) / 0.5) ** 8 + (p[..., 2] / 1.15) ** 8) ** 0.125 * 0.5 - 0.5,
               "기둥 (반지름 0.5, 길이 2.3, 끝이 둥근 원기둥)"),
    "peanut": ("star", lambda p: _smin(np.linalg.norm(p - [0.55, 0, 0], axis=-1) - 0.62,
                                       np.linalg.norm(p + [0.55, 0, 0], axis=-1) - 0.62, 0.35),
               "땅콩형 (두 덩어리, 오목한 허리)"),
    "torus": ("torus", None, "토러스 (큰 반지름 0.85, 관 반지름 0.35, 구멍 있음)"),
}
TORUS_R, TORUS_r = 0.85, 0.35


def torus_F(p):
    q = np.hypot(p[..., 0], p[..., 1]) - TORUS_R
    return np.hypot(q, p[..., 2]) - TORUS_r


class Shape:
    def __init__(self, name: str):
        self.name = name
        self.kind, F, self.desc = SHAPES[name]
        self.F = torus_F if self.kind == "torus" else F

    # -- differential geometry of the implicit surface (central differences)
    def grad(self, p, eps=1e-4):
        g = np.zeros_like(p)
        for i in range(3):
            e = np.zeros(3)
            e[i] = eps
            g[:, i] = (self.F(p + e) - self.F(p - e)) / (2 * eps)
        return g

    def normal(self, p):
        return _unit(self.grad(p))

    def shape_operator(self, p, eps=1e-3):
        """Symmetric 3×3 S = P H P / |∇F| (positive for convex, outward normal); returns (N, 3, 3)."""
        g = self.grad(p)
        gn = np.linalg.norm(g, axis=-1)
        n = g / gn[:, None]
        H = np.zeros((len(p), 3, 3))
        for i in range(3):
            e = np.zeros(3)
            e[i] = eps
            H[:, :, i] = (self.grad(p + e) - self.grad(p - e)) / (2 * eps)
        H = 0.5 * (H + np.transpose(H, (0, 2, 1)))
        P = np.eye(3)[None] - n[:, :, None] * n[:, None, :]
        return P @ H @ P / gn[:, None, None]

    # -- star-shaped surfaces: radius along a direction (bisection)
    def radius(self, d):
        lo = np.zeros(len(d))
        hi = np.full(len(d), 2.5)
        for _ in range(48):
            mid = 0.5 * (lo + hi)
            inside = self.F(d * mid[:, None]) < 0
            lo = np.where(inside, mid, lo)
            hi = np.where(inside, hi, mid)
        return 0.5 * (lo + hi)

    # -- torus parameterisation
    @staticmethod
    def torus_point(u, v):
        rr = TORUS_R + TORUS_r * np.cos(v)
        return np.stack([rr * np.cos(u), rr * np.sin(u), TORUS_r * np.sin(v)], -1)

    def surface_points(self, P_dirs_or_uv):
        if self.kind == "star":
            d = P_dirs_or_uv
            return d * self.radius(d)[:, None]
        u, v = P_dirs_or_uv
        return self.torus_point(u, v)

    # -- meshes
    def base_mesh(self, level: int):
        """(positions, faces) of the undisplaced base surface; level 3 = 1,280 triangles."""
        return _base_mesh(self.name, level)

    def dense_points(self):
        """Surface samples with area weights (for normalising the field and placing cells)."""
        P, F = self.base_mesh(6)
        A = 0.5 * np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=-1)
        w = np.zeros(len(P))
        for j in range(3):
            np.add.at(w, F[:, j], A / 3)
        return P, w

    def bake_points(self, res):
        """Texel-centre base points of the detail texture: cube (6,n,n) for star shapes, (H=res/2, W=res) for the torus."""
        if self.kind == "star":
            d = cube_directions(res).reshape(-1, 3)
            return self.surface_points(d), (6, res, res)
        W, H = res * 2, res
        u = (np.arange(W) + 0.5) / W * 2 * np.pi
        v = (np.arange(H) + 0.5) / H * 2 * np.pi
        uu, vv = np.meshgrid(u, v)
        return self.torus_point(uu.ravel(), vv.ravel()), (H, W)


@lru_cache(maxsize=None)
def _base_mesh(name, level):
    s = Shape(name)
    if s.kind == "star":
        W, F = icosphere(level)
        return s.surface_points(W), F
    nu, nv = 40 * 2 ** (level - 3), 16 * 2 ** (level - 3)
    u = np.arange(nu) / nu * 2 * np.pi
    v = np.arange(nv) / nv * 2 * np.pi
    uu, vv = np.meshgrid(u, v, indexing="ij")
    P = s.torus_point(uu.ravel(), vv.ravel())
    idx = lambda i, j: (i % nu) * nv + (j % nv)
    i, j = np.meshgrid(np.arange(nu), np.arange(nv), indexing="ij")
    i, j = i.ravel(), j.ravel()
    a, b, c, d = idx(i, j), idx(i + 1, j), idx(i + 1, j + 1), idx(i, j + 1)
    F = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)]).astype(np.uint32)
    # orient outward
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    out = s.normal(P[F].mean(1))
    flip = np.einsum("ij,ij->i", n, out) < 0
    F[flip] = F[flip][:, [0, 2, 1]]
    return P, F


# ---- solid rock detail -------------------------------------------------------------------
class SolidField:
    """RockField's recipe (Voronoi lumps + cracks + plane waves, domain-warped) in 3D object space.

    Cells are placed on the shape's surface with the same density as RockParams.cells on the
    unit sphere, so lump size in object units is the same on every shape."""

    def __init__(self, shape: Shape, p: RockParams = RockParams()):
        self.p = p
        rng = np.random.default_rng(p.seed)
        P, w = shape.dense_points()
        area = w.sum()
        n_cells = max(8, int(round(p.cells * area / (4 * np.pi))))
        self.sites = P[rng.choice(len(P), n_cells, replace=False, p=w / area)]
        self.s = 2.0 / np.sqrt(p.cells)                          # cell radius, same as on the unit sphere
        self.wdir = _unit(rng.normal(size=(p.n_waves, 3)))
        self.wf = rng.uniform(p.fmin, p.fmax, p.n_waves)
        self.wph = rng.uniform(0, 2 * np.pi, p.n_waves)
        self.wa = 1.0 / self.wf
        self.wa /= np.sqrt(np.sum(self.wa ** 2) / 2)
        self.cell_h = rng.uniform(0.0, 1.0, n_cells)
        self.warp_dir = _unit(rng.normal(size=(3, 4, 3)))
        self.warp_f = rng.uniform(2.0, 5.0, (3, 4))
        self.warp_ph = rng.uniform(0, 2 * np.pi, (3, 4))
        self.mean, self.scale = 0.0, 1.0
        h = self.height(P)
        self.mean = float(np.sum(h * w) / area)
        self.scale = float(np.abs(h - self.mean).max())

    def _raw(self, x):
        out = np.empty(len(x))
        s2 = np.sum(self.sites ** 2, 1)
        for i in range(0, len(x), 65536):
            c = x[i:i + 65536]
            wv = np.stack([np.sin((c @ self.warp_dir[k].T) * self.warp_f[k] + self.warp_ph[k]).sum(1)
                           for k in range(3)], 1) / 4
            cw = c + self.p.warp * wv
            d2 = np.maximum(np.sum(cw ** 2, 1)[:, None] - 2 * cw @ self.sites.T + s2[None], 0)
            idx = np.argpartition(d2, 1, axis=1)[:, :2]
            dd = np.sqrt(np.take_along_axis(d2, idx, 1))
            order = np.argsort(dd, axis=1)
            idx = np.take_along_axis(idx, order, 1)
            dd = np.take_along_axis(dd, order, 1)
            d1, dB = dd[:, 0], dd[:, 1]
            t = 2 * d1 / (d1 + dB + 1e-9)
            lump = (0.6 + 0.4 * self.cell_h[idx[:, 0]]) * (1 - t * t)
            crack = np.exp(-((dB - d1) / (self.p.crack_width * self.s)) ** 2)
            wav = np.sin((c @ self.wdir.T) * self.wf + self.wph) @ self.wa
            out[i:i + 65536] = self.p.lump * lump - self.p.crack * crack + self.p.waves * wav
        return out

    def height(self, x):
        return (self._raw(np.atleast_2d(x)) - self.mean) / self.scale

    def surface_gradient(self, x, n, eps=1e-3):
        g = np.zeros_like(x)
        for i in range(3):
            e = np.zeros(3)
            e[i] = eps
            g[:, i] = (self.height(x + e) - self.height(x - e)) / (2 * eps)
        return g - np.sum(g * n, 1, keepdims=True) * n


class DirField:
    """The original sphere rock (RockField indexed by direction), for regression against rock_eval.py."""

    def __init__(self, shape: Shape, p: RockParams = RockParams()):
        assert shape.name == "sphere"
        self.f = RockField(p)

    def height(self, x):
        return self.f.height(_unit(np.atleast_2d(x)))

    def surface_gradient(self, x, n):
        return self.f.gradient(_unit(np.atleast_2d(x)))


@dataclass
class Asset:
    """Everything a renderer needs for one (shape, field seed)."""
    shape: Shape
    field: object
    hmax: float

    def displaced(self, level, amplitude):
        P, F = self.shape.base_mesh(level)
        n = self.shape.normal(P)
        h = self.field.height(P)
        return (P + amplitude * h[:, None] * n).astype(np.float32), F

    def base_attrs(self, level=3):
        """(N, 12) float32: position, normal, shape-operator diagonal, shape-operator off-diagonal (xy, xz, yz)."""
        P, F = self.shape.base_mesh(level)
        n = self.shape.normal(P)
        S = self.shape.shape_operator(P)
        diag = np.stack([S[:, 0, 0], S[:, 1, 1], S[:, 2, 2]], 1)
        off = np.stack([S[:, 0, 1], S[:, 0, 2], S[:, 1, 2]], 1)
        return np.concatenate([P, n, diag, off], 1).astype(np.float32), F

    def bake(self, res):
        X, dims = self.shape.bake_points(res)
        n = self.shape.normal(X)
        out = np.concatenate([self.field.surface_gradient(X, n), self.field.height(X)[:, None]], 1)
        return out.reshape(*dims, 4).astype(np.float32)


def make_asset(shape_name: str, seed: int, field: str = "solid") -> Asset:
    s = Shape(shape_name)
    f = DirField(s, RockParams(seed=seed)) if field == "dir" else SolidField(s, RockParams(seed=seed))
    P, _ = s.base_mesh(6)
    return Asset(s, f, float(np.max(f.height(P))))


__all__ = ["SHAPES", "Shape", "SolidField", "DirField", "Asset", "make_asset", "fibonacci_sphere"]
