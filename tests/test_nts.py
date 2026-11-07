import numpy as np
import pytest

from nts import BumpField, Caster, DirectionalLight, rotation_xyz, shadow_pass
from nts import groundtruth as gt
from nts import imageops as io
from nts import transmission as tr


def test_chord_lemma_exact_on_sphere():
    """d = 2R (n·l) for every texel of a smooth sphere."""
    R = 0.8
    light = DirectionalLight((0.3, -0.2, 1.0), resolution=96)
    buf = shadow_pass(Caster(scale=(R, R, R)), light)
    d = buf.z_back[buf.hit] - buf.z_front[buf.hit]
    np.testing.assert_allclose(d, 2 * R * buf.n_base[..., 2][buf.hit], atol=1e-9)


def test_spheroid_formula_matches_axis_aligned_spheroid():
    c, a = 0.3, 1.0
    light = DirectionalLight((0, 0, 1.0), resolution=128)
    buf = shadow_pass(Caster(scale=(a, a, c)), light)
    d = buf.z_back[buf.hit] - buf.z_front[buf.hit]
    pred = tr.chord_thickness_spheroid(buf.n_base[..., 2][buf.hit], c, c / a)
    np.testing.assert_allclose(d, pred, atol=1e-6)


def test_groundtruth_thickness_matches_analytic_for_smooth_caster():
    light = DirectionalLight((0.2, 0.1, 1.0), resolution=48)
    caster = Caster(scale=(1.0, 0.7, 0.5), rotation=rotation_xyz(10, 20, 30))
    buf = shadow_pass(caster, light)
    th = gt.thickness_map(caster, light, ss=1, steps=64)
    exact = np.zeros_like(th)
    exact[buf.hit] = buf.z_back[buf.hit] - buf.z_front[buf.hit]
    assert np.abs(th - exact).max() < 2e-3


def test_ndl_from_depth_recovers_geometric_ndl():
    light = DirectionalLight((0.0, 0.0, 1.0), resolution=256)
    buf = shadow_pass(Caster(), light)
    est = tr.ndl_from_depth(buf.z_front, buf.hit, buf.texel)
    interior = io.erode(buf.hit, 3)
    err = np.abs(est - buf.n_base[..., 2])[interior]
    assert np.median(err) < 1e-3 and err.max() < 0.1


def test_luma_score_is_anisotropic_but_blue_score_is_not():
    """Rim normals pointing ±x / ±y have equal n·l but very different luma."""
    rim = np.array([[1, 0, 0.2], [-1, 0, 0.2], [0, 1, 0.2], [0, -1, 0.2]], float)
    rim /= np.linalg.norm(rim, axis=1, keepdims=True)
    luma = tr.darkness_score(rim, tr.LUMA)
    blue = tr.darkness_score(rim, tr.LIGHT_AXIS)
    assert np.ptp(blue) < 1e-12
    assert np.ptp(luma) > 0.5


@pytest.mark.parametrize("fn", [
    lambda n: tr.t_beer_normal(n, 3.0, 0.7),
    lambda n: tr.t_beer_spheroid(n, 3.0, 0.5, 0.4),
    lambda n: tr.t_beer_slab(n, 3.0, 0.2),
    lambda n: tr.t_threshold(tr.darkness_score(n, tr.LIGHT_AXIS), 0.7, 0.4),
])
def test_transmittance_in_unit_range(fn):
    rng = np.random.default_rng(0)
    n = rng.normal(size=(1000, 3))
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    t = fn(n)
    assert np.all((t >= 0) & (t <= 1))


def test_beer_monotone_in_ndl():
    u = np.linspace(0, 1, 50)
    n = np.stack([np.sqrt(1 - u ** 2), 0 * u, u], -1)
    t = tr.t_beer_normal(n, 2.0, 1.0)
    assert np.all(np.diff(t) <= 0)          # thinner (darker blue) ⇒ more light


def test_region_mask_zero_means_opaque():
    hit = np.ones((4, 4), bool)
    t = np.full((4, 4), 0.8)
    out = tr.compose(hit, t, np.zeros((4, 4)))
    assert np.all(out == 0)


def test_bump_gradient_matches_finite_difference():
    b = BumpField(0.05, seed=3)
    rng = np.random.default_rng(1)
    w = rng.normal(size=(20, 3))
    w /= np.linalg.norm(w, axis=1, keepdims=True)
    t = np.cross(w, rng.normal(size=(20, 3)))
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    eps = 1e-5
    fd = (b.height(w + eps * t) - b.height(w - eps * t)) / (2 * eps)
    np.testing.assert_allclose(np.sum(b.tangent_gradient(w) * t, -1), fd, atol=1e-6)
