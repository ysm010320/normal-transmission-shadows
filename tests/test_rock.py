import numpy as np

from nts.rock import RockField, RockParams, bake_cube, cube_directions, displaced_mesh, fibonacci_sphere


def test_height_is_normalised_and_deterministic():
    f = RockField(RockParams(seed=5))
    h = f.height(fibonacci_sphere(40000))
    assert abs(np.abs(h).max() - 1.0) < 1e-9
    assert abs(h.mean()) < 1e-9
    np.testing.assert_array_equal(h, RockField(RockParams(seed=5)).height(fibonacci_sphere(40000)))


def test_gradient_is_tangent_and_matches_directional_derivative():
    f = RockField()
    rng = np.random.default_rng(0)
    w = rng.normal(size=(200, 3))
    w /= np.linalg.norm(w, axis=1, keepdims=True)
    g = f.gradient(w)
    assert np.abs(np.sum(g * w, 1)).max() < 1e-9
    t = np.cross(w, rng.normal(size=(200, 3)))
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    eps = 1e-5
    fd = (f.height((w + eps * t) / np.linalg.norm(w + eps * t, axis=1, keepdims=True))
          - f.height((w - eps * t) / np.linalg.norm(w - eps * t, axis=1, keepdims=True))) / (2 * eps)
    ok = np.abs(fd - np.sum(g * t, 1)) < 1e-2 * (1 + np.abs(fd))
    assert ok.mean() > 0.97      # the field has kinks on Voronoi borders; allow a few


def test_cube_face_centres_are_the_axes():
    d = cube_directions(4)
    centres = d[:, 1:3, 1:3].mean((1, 2))
    centres /= np.linalg.norm(centres, axis=1, keepdims=True)
    axes = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]])
    np.testing.assert_allclose(centres, axes, atol=1e-12)


def test_bake_and_displaced_mesh_agree_with_the_field():
    f = RockField()
    cube = bake_cube(f, 8)
    np.testing.assert_allclose(cube[..., 3].ravel(), f.height(cube_directions(8).reshape(-1, 3)), atol=1e-6)
    P, N, F = displaced_mesh(f, 0.1, 2)
    r = np.linalg.norm(P, axis=1)
    np.testing.assert_allclose(r, 1 + 0.1 * f.height(P / r[:, None]), atol=1e-5)
    assert np.allclose(np.linalg.norm(N, axis=1), 1, atol=1e-5)
