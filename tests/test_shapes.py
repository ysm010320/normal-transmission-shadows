"""General base shapes (src/nts/shapes.py) and their GPU shadow path (gpu/shape_gpu.py)."""
import sys
from pathlib import Path

import numpy as np
import pytest

from nts.rock import fibonacci_sphere
from nts.shapes import SHAPES, Shape, make_asset


@pytest.mark.parametrize("name", [n for n, v in SHAPES.items() if v[0] == "star"])
def test_star_shapes_are_star_shaped_and_meshes_point_outward(name):
    s = Shape(name)
    d = fibonacci_sphere(2000)
    t = np.linspace(0.01, 2.4, 400)
    inside = s.F(d[:, None, :] * t[None, :, None]) < 0
    assert (inside[:, 1:] != inside[:, :-1]).sum(1).max() == 1      # one crossing per ray from the centre
    P, F = s.base_mesh(3)
    assert len(F) == 1280
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    assert (np.einsum("ij,ij->i", fn, s.normal(P[F].mean(1))) > 0).all()


def test_torus_mesh_is_closed_and_outward():
    s = Shape("torus")
    P, F = s.base_mesh(3)
    assert len(F) == 1280
    edges = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
    _, cnt = np.unique(edges, axis=0, return_counts=True)
    assert (cnt == 2).all()                                          # watertight
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    assert (np.einsum("ij,ij->i", fn, s.normal(P[F].mean(1))) > 0).all()


def test_shape_operator_matches_known_curvatures():
    s = Shape("sphere")
    P, _ = s.base_mesh(2)
    S = s.shape_operator(P)
    assert np.allclose(S, np.eye(3)[None] - P[:, :, None] * P[:, None, :], atol=1e-4)
    t = Shape("torus")
    outer = np.array([[0.85 + 0.35, 0, 0]])                          # outer equator: κ = 1/r (tube), 1/(R + r) (ring)
    ev = np.sort(np.linalg.eigvalsh(t.shape_operator(outer))[0])
    assert np.allclose(ev, [0, 1 / 1.2, 1 / 0.35], atol=2e-3)


def test_solid_field_is_normalised_on_the_surface():
    a = make_asset("ellipsoid", 5)
    P, _ = a.shape.base_mesh(5)
    h = a.field.height(P)
    assert np.abs(h).max() <= 1.05 and abs(h.mean()) < 0.1


# ---- GPU ---------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def gpu():
    pytest.importorskip("wgpu")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gpu"))
    from shape_gpu import ShapeRenderer
    try:
        return ShapeRenderer()
    except Exception as e:
        pytest.skip(f"no usable GPU adapter: {e}")


def test_general_shader_reduces_to_the_sphere_shader(gpu):
    """On the sphere the curvature-based δ and grazing point equal the old b and rim point."""
    from nts.rock import RockParams
    from rock_gpu import Method as RM, RockRenderer
    from shape_gpu import Method
    gpu.set_asset("sphere", 23, 0.08, field="dir", tex_res=128, levels=(3,))
    old = RockRenderer()
    old.set_rock(RockParams(seed=23), 0.08, cube_res=128, subdivs=(3,))
    R3 = np.eye(3)
    for a, b in [(Method("carve_height"), RM("carve_height")),
                 (Method("carve_depth", theta=0.6, gain=2, rim=True), RM("carve_depth", theta=0.6, gain=2, rim=True)),
                 (Method("carve_blue", theta=0.5, inflate=0.04, rim=True), RM("carve_blue", theta=0.5, inflate=0.04, rim=True))]:
        A, B = gpu.coverage(a, R3, 512, 1.3), old.coverage(b, R3, 512, 1.3)
        assert (A ^ B).sum() / B.sum() < 0.003, a.label


def test_height_carve_tracks_truth_on_a_torus(gpu):
    """The 2D (u, v) texture path: height carving must follow the displaced torus outline."""
    import shape_eval as E
    from shape_gpu import Method
    gpu.set_asset("torus", 23, 0.08, tex_res=256, levels=(7,))
    c, s = np.cos(0.4), np.sin(0.4)
    R3 = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])                # light nearly along the axis: hole visible
    T = E.Truth(gpu.coverage(Method("disp", subdiv=7), R3), gpu.coverage(Method("base_hi"), R3), 0.08)
    assert T.ol.n_loops == 2                                          # outer outline + hole
    m = E.metrics(gpu.coverage(Method("carve_height"), R3), T)
    assert m["corr"] > 0.5 and m["holes"] < 0.01
