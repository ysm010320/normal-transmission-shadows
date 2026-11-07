"""Caster geometry: a (possibly anisotropically scaled) sphere whose fine detail
lives in a procedural height field.

The *ground truth* object is the displaced surface

    y(ω) = (1 + h(ω)) ω,          ω ∈ S²            (local space)
    x    = c + R · diag(s) · y                        (world space)

The *real-time* object is only the smooth base ellipsoid (|y| = 1) plus a normal
map derived from h.  This mirrors the usual "low-poly + baked normal map" asset:
the detail is visible in shading, but a conventional shadow map only sees the
base silhouette.
"""
from __future__ import annotations

import numpy as np


def normalize(v: np.ndarray, eps: float = 1e-12) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), eps)


def rotation_xyz(rx_deg: float = 0.0, ry_deg: float = 0.0, rz_deg: float = 0.0) -> np.ndarray:
    """R = Rz · Ry · Rx (angles in degrees)."""
    ax, ay, az = np.radians([rx_deg, ry_deg, rz_deg])
    cx, sx, cy, sy, cz, sz = np.cos(ax), np.sin(ax), np.cos(ay), np.sin(ay), np.cos(az), np.sin(az)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return rz @ ry @ rx


class BumpField:
    """h(ω) = Σ_k a_k · sin(f_k (ω·d_k) + φ_k)  — a band-limited height field on S².

    The amplitudes are scaled so that the RMS height equals ``amplitude``.
    """

    def __init__(self, amplitude: float = 0.03, n_waves: int = 12,
                 fmin: float = 6.0, fmax: float = 18.0, seed: int = 0):
        rng = np.random.default_rng(seed)
        self.dirs = normalize(rng.normal(size=(n_waves, 3)))
        self.freq = rng.uniform(fmin, fmax, n_waves)
        self.phase = rng.uniform(0.0, 2.0 * np.pi, n_waves)
        a = rng.uniform(0.5, 1.0, n_waves)
        a *= amplitude / np.sqrt(np.sum(a ** 2) / 2.0) if amplitude > 0 else 0.0
        self.a = a
        self.amplitude = amplitude

    @property
    def bound(self) -> float:
        """Upper bound on |h|."""
        return float(np.sum(np.abs(self.a)))

    def _arg(self, w: np.ndarray) -> np.ndarray:
        return (w @ self.dirs.T) * self.freq + self.phase

    def height(self, w: np.ndarray) -> np.ndarray:
        return np.sin(self._arg(w)) @ self.a

    def tangent_gradient(self, w: np.ndarray) -> np.ndarray:
        """Surface gradient ∇_S h on the unit sphere (tangent to ω)."""
        g = (np.cos(self._arg(w)) * (self.a * self.freq)) @ self.dirs
        return g - np.sum(g * w, axis=-1, keepdims=True) * w


class Caster:
    """Shadow caster = scaled/rotated displaced sphere."""

    def __init__(self, scale=(1.0, 1.0, 1.0), rotation=None, center=(0.0, 0.0, 0.0),
                 bumps: BumpField | None = None, normal_strength: float = 1.0):
        self.S = np.asarray(scale, dtype=float)
        self.R = np.eye(3) if rotation is None else np.asarray(rotation, dtype=float)
        self.c = np.asarray(center, dtype=float)
        self.bumps = bumps if bumps is not None else BumpField(amplitude=0.0)
        self.normal_strength = normal_strength

    # --- frames --------------------------------------------------------------
    def to_local_points(self, x: np.ndarray) -> np.ndarray:
        return ((x - self.c) @ self.R) / self.S

    def to_local_dirs(self, d: np.ndarray) -> np.ndarray:
        return (d @ self.R) / self.S

    def normal_to_world(self, n_local: np.ndarray) -> np.ndarray:
        # normals transform with the inverse transpose: R · S⁻¹ · n
        return normalize((n_local / self.S) @ self.R.T)

    # --- base (real-time) surface --------------------------------------------
    def intersect(self, o: np.ndarray, d: np.ndarray, radius: float = 1.0):
        """Ray / ellipsoid(|y| = radius) intersection. Returns (t_near, t_far, hit)."""
        ol = self.to_local_points(o)
        dl = self.to_local_dirs(np.broadcast_to(d, o.shape))
        a = np.sum(dl * dl, axis=-1)
        b = 2.0 * np.sum(ol * dl, axis=-1)
        c = np.sum(ol * ol, axis=-1) - radius ** 2
        disc = b * b - 4.0 * a * c
        hit = disc > 0.0
        sq = np.sqrt(np.maximum(disc, 0.0))
        t0 = (-b - sq) / (2.0 * a)
        t1 = (-b + sq) / (2.0 * a)
        return t0, t1, hit

    def base_normal(self, w: np.ndarray) -> np.ndarray:
        """Geometric normal of the smooth base ellipsoid at local direction ω."""
        return self.normal_to_world(w)

    def mapped_normal(self, w: np.ndarray) -> np.ndarray:
        """Normal-mapped normal: base normal perturbed by the height-field gradient.

        For |y| = 1 + h(ω) the implicit gradient is ω − ∇_S h /(1+h); on the base
        surface (h ≈ 0) this is the classic bump-map normal  ω − ∇_S h.
        """
        n = normalize(w - self.normal_strength * self.bumps.tangent_gradient(w))
        return self.normal_to_world(n)

    # --- ground-truth (displaced) surface ------------------------------------
    def implicit(self, y: np.ndarray) -> np.ndarray:
        """F(y) = |y| − 1 − h(y/|y|);  F < 0 inside the detailed object."""
        r = np.linalg.norm(y, axis=-1)
        w = y / np.maximum(r, 1e-12)[..., None]
        return r - 1.0 - self.bumps.height(w)
