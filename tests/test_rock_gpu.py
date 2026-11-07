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
