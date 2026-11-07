"""GPU path checks (skipped without wgpu or a usable adapter).

The four lighting-pass implementations must reproduce the analytic sphere chord where
they claim to: 2-pass thickness and the NTS depth path ≈ exp(-sigma * chord) in the
shadow core, Opaque = 0, Constant tau = tau.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

wgpu = pytest.importorskip("wgpu")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gpu"))


@pytest.fixture(scope="module")
def renderer():
    from nts_gpu import Renderer
    try:
        return Renderer()
    except Exception as e:  # no adapter / missing features
        pytest.skip(f"no usable GPU adapter: {e}")


@pytest.mark.parametrize("method,tol", [("opaque", None), ("const", None), ("thick2p", 0.02), ("nts_depth", 0.03)])
def test_sphere_against_analytic(renderer, method, tol):
    from nts_gpu import DEFAULT_LIGHT, VALIDATE_VIEW, Params, make_scene, normalize
    from validate import analytic_T

    sigma, tau = 1.0, 0.3
    renderer.load_scene(make_scene("validate", subdiv=5), VALIDATE_VIEW, 640, 360, DEFAULT_LIGHT,
                        Params(sigma=sigma, rho=1.0, tau=tau))
    renderer.configure_shadows(method, 1024, 1)
    img = renderer.render_debug()
    renderer.release_shadows()
    vis, wp = img[..., 0].astype(float), img[..., 1:].astype(float)
    T, b, inside = analytic_T(wp, np.array([0.0, 2.5, 6.0]), 1.0, normalize(DEFAULT_LIGHT), sigma)
    core = (np.abs(wp[..., 1]) < 1e-3) & inside & (b < 0.85)
    assert core.sum() > 500
    v = vis[core]
    if method == "opaque":
        assert np.allclose(v, 0.0, atol=1e-6)
    elif method == "const":
        assert np.allclose(v, tau, atol=1e-6)
    else:
        assert np.sqrt(np.mean((v - T[core]) ** 2)) < tol
