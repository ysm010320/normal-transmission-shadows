"""Opaque-rock shadow paths on the GPU (skipped without wgpu or a usable adapter)."""
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("wgpu")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gpu"))


@pytest.fixture(scope="module")
def setup():
    from nts.rock import RockParams
    from rock_gpu import RockRenderer
    try:
        r = RockRenderer()
    except Exception as e:
        pytest.skip(f"no usable GPU adapter: {e}")
    r.set_rock(RockParams(seed=23), 0.08, cube_res=128, subdivs=(3, 6))
    return r


def test_height_carve_follows_truth_so_cube_convention_matches(setup):
    """If the baked cube faces were oriented differently from GPU sampling, the height lookup
    would be uncorrelated with the displaced geometry's outline."""
    from rock_eval import metrics
    from rock_gpu import Method
    r = setup
    R3 = np.eye(3)
    gt = r.coverage(Method("disp", subdiv=6), R3, 1024)
    m = metrics(r.coverage(Method("carve_height"), R3, 1024), gt, 0.08)
    assert m["corr"] > 0.5


def test_smooth_and_displaced_low_poly(setup):
    from rock_eval import metrics
    from rock_gpu import Method
    r = setup
    R3 = np.eye(3)
    gt = r.coverage(Method("disp", subdiv=6), R3, 1024)
    smooth = metrics(r.coverage(Method("smooth"), R3, 1024), gt, 0.08)
    disp3 = metrics(r.coverage(Method("disp", subdiv=3), R3, 1024), gt, 0.08)
    assert smooth["rough"] < 0.3 and disp3["xor"] < smooth["xor"]


def test_carving_never_adds_coverage_without_inflation(setup):
    from rock_gpu import Method
    r = setup
    R3 = np.eye(3)
    base = r.coverage(Method("smooth"), R3, 512)
    for m in (Method("carve_blue", theta=0.6), Method("carve_luma", theta=0.5)):
        assert not (r.coverage(m, R3, 512) & ~base).any()


def test_depth_carve_stays_in_rim_band_and_rim_sample_is_star_shaped(setup):
    """Darkness->depth carving: never adds coverage at k = 0, never carves deeper than the amplitude,
    and reading the normal at the outline point gives one depth per ray (no islands or pits)."""
    from rock_eval import RES, _Y, _X, _rad
    from rock_gpu import Method
    r = setup
    R3 = np.eye(3)
    base = r.coverage(Method("smooth"), R3, RES)
    for rim in (False, True):
        m = r.coverage(Method("carve_depth", theta=0.65, gain=4.0, rim=rim), R3, RES)
        assert not (m & ~base).any()
        assert not (base & ~m & (_rad < 1 - 0.08 - 0.01)).any()

    def broken_rays(rim):
        cov = r.coverage(Method("carve_depth", theta=0.65, gain=4.0, rim=rim), R3, RES)[_Y, _X]
        return (((cov[:, 1:] & ~cov[:, :-1]).sum(1) + cov[:, 0]) > 1).mean()
    # a few rays still cross pixel-thin notches of neighbouring angles (rasterisation), hence not exactly 0
    local, at_rim = broken_rays(False), broken_rays(True)
    assert at_rim < 0.03 and at_rim < local / 3
