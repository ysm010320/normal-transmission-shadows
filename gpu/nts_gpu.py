"""Minimal wgpu renderer for timing four translucent-shadow methods.

Frame = shadow pass(es) -> G-buffer pass -> full-screen lighting pass.
Every render pass writes begin/end GPU timestamps.

Methods (shadow pass / lighting tap):
  opaque     D32 depth-only                 / depth compare
  const      D32S8, stencil ref per draw    / + stencil fetch, constant tau
  thick2p    D32S8 + 2nd D32 back-face pass / + stencil + back-depth fetch, exp(-sigma*d)
  nts_depth  D32S8 (same as const)          / + stencil fetch + 2x2 gather, exp(-2 sigma rho n·l)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import wgpu

try:  # works both as `python gpu/x.py` and as a package import
    from shaders import GBUFFER, METHODS, SHADOW, lighting_source
except ImportError:  # pragma: no cover
    from .shaders import GBUFFER, METHODS, SHADOW, lighting_source

TU = wgpu.TextureUsage
BU = wgpu.BufferUsage

GBUF_NORMAL_FMT = "rgba16float"
LIGHT_FMT = "rgba16float"


# --------------------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------------------
def icosphere(subdiv: int):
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
            key = (min(a, b), max(a, b))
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
    P = np.array(verts, np.float32)
    F = np.array(faces, np.uint32)
    # enforce CCW seen from outside
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    flip = np.einsum("ij,ij->i", n, P[F].mean(1)) < 0
    F[flip] = F[flip][:, [0, 2, 1]]
    return P, P.copy(), F


def ground_quad(half: float, cz: float):
    P = np.array([[-half, 0, cz - half], [half, 0, cz - half], [half, 0, cz + half], [-half, 0, cz + half]],
                 np.float32)
    N = np.tile(np.array([[0, 1, 0]], np.float32), (4, 1))
    F = np.array([[0, 2, 1], [0, 3, 2]], np.uint32)  # CCW seen from +y
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    assert (n[:, 1] > 0).all()
    return P, N, F


def rot_matrix(rng):
    q = rng.normal(size=4)
    q /= np.linalg.norm(q)
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def instance_record(center, R3, scale, material):
    M = np.eye(4)
    M[:3, :3] = R3 @ np.diag(scale)
    M[:3, 3] = center
    Nm = np.eye(4)
    Nm[:3, :3] = np.linalg.inv(M[:3, :3]).T
    Nm[3, 3] = material
    # WGSL matrices are column-major
    return np.concatenate([M.T.ravel(), Nm.T.ravel()]).astype(np.float32)


@dataclass
class Scene:
    name: str
    subdiv: int
    instances: np.ndarray          # (N, 32) float32, translucent first
    n_translucent: int
    n_opaque: int
    bounds_min: np.ndarray
    bounds_max: np.ndarray
    ground_half: float = 30.0
    ground_cz: float = 18.0
    meta: dict = field(default_factory=dict)


MAT_GROUND, MAT_TRANSLUCENT, MAT_OPAQUE = 0.0, 1.0, 2.0


def make_scene(name: str, subdiv: int = 3, seed: int = 1, n_side: int = 40) -> Scene:
    """(a) 'volumetric': grid of pebble/jelly ellipsoids, 80% translucent.
    (c) 'foliage': randomly oriented thin leaf ellipsoids (1.05, 0.65, 0.16), all translucent.
    (v) 'validate': one smooth translucent sphere (radius 1) over the ground."""
    rng = np.random.default_rng(seed)
    recs_t, recs_o = [], []
    if name == "volumetric":
        xs = np.linspace(-19, 19, n_side)
        zs = np.linspace(1, 39, n_side)
        for x in xs:
            for z in zs:
                r = rng.uniform(0.28, 0.42)
                scale = r * np.array([1.0, rng.uniform(0.7, 1.0), rng.uniform(0.55, 1.0)])
                c = np.array([x + rng.uniform(-0.2, 0.2), r + rng.uniform(0.2, 0.8), z + rng.uniform(-0.2, 0.2)])
                rec = (c, rot_matrix(rng), scale)
                (recs_t if rng.random() < 0.8 else recs_o).append(rec)
    elif name == "foliage":
        n = n_side * n_side
        for _ in range(n):
            s = rng.uniform(0.35, 0.5)
            scale = s * np.array([1.05, 0.65, 0.16])
            c = np.array([rng.uniform(-19, 19), rng.uniform(1.5, 5.0), rng.uniform(1, 39)])
            recs_t.append((c, rot_matrix(rng), scale))
    elif name == "validate":
        recs_t.append((np.array([0.0, 2.5, 6.0]), np.eye(3), np.array([1.0, 1.0, 1.0])))
    else:
        raise ValueError(name)
    rows = [instance_record(c, R, s, MAT_TRANSLUCENT) for c, R, s in recs_t]
    rows += [instance_record(c, R, s, MAT_OPAQUE) for c, R, s in recs_o]
    if name == "validate":
        gh, gcz = 8.0, 6.0
    else:
        gh, gcz = 30.0, 18.0
    rows.append(instance_record(np.zeros(3), np.eye(3), np.ones(3), MAT_GROUND))  # ground, last
    inst = np.stack(rows)
    centers = np.array([c for c, _, _ in recs_t + recs_o])
    lo = np.minimum(centers.min(0) - 1.0, [-gh, 0, gcz - gh])
    hi = np.maximum(centers.max(0) + 1.0, [gh, 0, gcz + gh])
    return Scene(name, subdiv, inst, len(recs_t), len(recs_o), lo, hi, gh, gcz)


# --------------------------------------------------------------------------------------
# cameras
# --------------------------------------------------------------------------------------
def normalize(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def look_at_perspective(eye, target, fovy_deg, aspect, near, far):
    f = normalize(np.subtract(target, eye))
    r = normalize(np.cross(f, [0, 1, 0]))
    u = np.cross(r, f)
    V = np.eye(4)
    V[0, :3], V[1, :3], V[2, :3] = r, u, -f
    V[:3, 3] = -V[:3, :3] @ eye
    t = 1.0 / np.tan(np.radians(fovy_deg) / 2)
    P = np.zeros((4, 4))
    P[0, 0], P[1, 1] = t / aspect, t
    P[2, 2], P[2, 3] = far / (near - far), near * far / (near - far)   # depth in [0, 1]
    P[3, 2] = -1.0
    return P @ V, f


def light_basis(l):
    l = normalize(l)
    a = np.array([0, 0, 1.0]) if abs(l[2]) < 0.9 else np.array([1.0, 0, 0])
    ex = normalize(np.cross(a, l))
    ey = np.cross(l, ex)                       # ex × ey = l  (right-handed, looking along -l)
    return ex, ey, l


def frustum_slice_corners(eye, fwd, fovy_deg, aspect, d0, d1):
    r = normalize(np.cross(fwd, [0, 1, 0]))
    u = np.cross(r, fwd)
    th = np.tan(np.radians(fovy_deg) / 2)
    pts = []
    for d in (d0, d1):
        for sx in (-1, 1):
            for sy in (-1, 1):
                pts.append(eye + fwd * d + r * sx * th * aspect * d + u * sy * th * d)
    return np.array(pts)


@dataclass
class View:
    eye: np.ndarray
    target: np.ndarray
    fovy: float = 60.0
    near: float = 0.1
    far: float = 60.0


DEFAULT_VIEW = View(np.array([0.0, 9.0, -14.0]), np.array([0.0, 0.0, 14.0]))
VALIDATE_VIEW = View(np.array([0.0, 9.0, -2.0]), np.array([0.0, 0.0, 6.5]), 50.0, 0.1, 25.0)
DEFAULT_LIGHT = (0.35, 1.0, -0.25)


def cascade_setup(scene: Scene, view: View, aspect, l, n_casc, res, lam=0.75):
    ex, ey, l = light_basis(l)
    fwd = normalize(view.target - view.eye)
    i = np.arange(1, n_casc + 1) / n_casc
    splits = lam * view.near * (view.far / view.near) ** i + (1 - lam) * (view.near + (view.far - view.near) * i)
    bmin, bmax = scene.bounds_min, scene.bounds_max
    corners = np.array([[x, y, z] for x in (bmin[0], bmax[0]) for y in (bmin[1], bmax[1]) for z in (bmin[2], bmax[2])])
    proj_l = corners @ l
    h0 = proj_l.max() + 1.0
    depth_range = proj_l.max() - proj_l.min() + 2.0
    mats, texel = [], []
    d0 = view.near
    for c in range(n_casc):
        pts = frustum_slice_corners(view.eye, fwd, view.fovy, aspect, d0, splits[c])
        d0 = splits[c]
        ctr = pts.mean(0)
        rad = np.linalg.norm(pts - ctr, axis=1).max()
        tw = 2 * rad / res
        cx, cy = np.floor(ctr @ ex / tw) * tw, np.floor(ctr @ ey / tw) * tw   # texel snapping
        M = np.zeros((4, 4))
        M[0, :3], M[0, 3] = ex / rad, -cx / rad
        M[1, :3], M[1, 3] = ey / rad, -cy / rad
        M[2, :3], M[2, 3] = -l / depth_range, h0 / depth_range
        M[3, 3] = 1.0
        mats.append(M)
        texel.append(tw)
    return mats, np.array(texel), splits, depth_range, l


# --------------------------------------------------------------------------------------
# renderer
# --------------------------------------------------------------------------------------
@dataclass
class Params:
    sigma: float = 1.0
    rho: float = 0.35          # ≈ part radius of the volumetric casters
    tau: float = 0.3
    max_dz_texels: float = 4.0
    bias_texels: float = 1.5
    normal_offset_texels: float = 1.0


def mat_bytes(M):
    return np.asarray(M, np.float32).T.tobytes()


class Renderer:
    def __init__(self, backend: str | None = None):
        kw = {"power_preference": "high-performance"}
        self.adapter = wgpu.gpu.request_adapter_sync(**kw)
        if backend:
            for a in wgpu.gpu.enumerate_adapters_sync():
                if a.info["backend_type"].lower() == backend.lower() and a.info["adapter_type"] == "DiscreteGPU":
                    self.adapter = a
                    break
        self.device = self.adapter.request_device_sync(
            required_features=["timestamp-query", "depth32float-stencil8"])
        self.info = dict(self.adapter.info)
        d = self.device
        self.mod_shadow = d.create_shader_module(code=SHADOW)
        self.mod_gbuf = d.create_shader_module(code=GBUFFER)
        self._light_pipes = {}
        self._make_static_pipelines()

    # ---------------- pipelines
    def _make_static_pipelines(self):
        d = self.device
        vb_pos = [{"array_stride": 24, "step_mode": "vertex",
                   "attributes": [{"format": "float32x3", "offset": 0, "shader_location": 0}]}]
        vb_full = [{"array_stride": 24, "step_mode": "vertex",
                    "attributes": [{"format": "float32x3", "offset": 0, "shader_location": 0},
                                   {"format": "float32x3", "offset": 12, "shader_location": 1}]}]
        st_replace = {"compare": "always", "fail_op": "keep", "depth_fail_op": "keep", "pass_op": "replace"}

        self.bgl_shadow = d.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": wgpu.ShaderStage.VERTEX, "buffer": {"type": "uniform"}},
            {"binding": 1, "visibility": wgpu.ShaderStage.VERTEX, "buffer": {"type": "read-only-storage"}}])
        shadow_layout = d.create_pipeline_layout(bind_group_layouts=[self.bgl_shadow])

        def shadow_pipe(fmt, cull, compare, stencil):
            ds = {"format": fmt, "depth_write_enabled": True, "depth_compare": compare}
            if stencil:
                ds.update(stencil_front=st_replace, stencil_back=st_replace,
                          stencil_read_mask=0xFF, stencil_write_mask=0xFF)
            return d.create_render_pipeline(
                layout=shadow_layout,
                vertex={"module": self.mod_shadow, "entry_point": "vs_shadow", "buffers": vb_pos},
                primitive={"topology": "triangle-list", "front_face": "ccw", "cull_mode": cull},
                depth_stencil=ds, fragment=None)

        self.pipe_shadow_d32 = shadow_pipe("depth32float", "back", "less", False)
        self.pipe_shadow_d32s8 = shadow_pipe("depth32float-stencil8", "back", "less", True)
        self.pipe_shadow_back = shadow_pipe("depth32float", "front", "greater", False)
        self.pipe_gbuf = d.create_render_pipeline(
            layout="auto",
            vertex={"module": self.mod_gbuf, "entry_point": "vs_gbuf", "buffers": vb_full},
            primitive={"topology": "triangle-list", "front_face": "ccw", "cull_mode": "back"},
            depth_stencil={"format": "depth32float", "depth_write_enabled": True, "depth_compare": "less"},
            fragment={"module": self.mod_gbuf, "entry_point": "fs_gbuf",
                      "targets": [{"format": GBUF_NORMAL_FMT}]})

    def light_pipe(self, method, debug=False):
        key = (method, debug)
        if key not in self._light_pipes:
            mod = self.device.create_shader_module(code=lighting_source(method, debug))
            self._light_pipes[key] = self.device.create_render_pipeline(
                layout="auto",
                vertex={"module": mod, "entry_point": "vs_full", "buffers": []},
                primitive={"topology": "triangle-list"},
                fragment={"module": mod, "entry_point": "fs_light",
                          "targets": [{"format": "rgba32float" if debug else LIGHT_FMT}]})
        return self._light_pipes[key]

    # ---------------- scene upload
    def load_scene(self, scene: Scene, view: View = DEFAULT_VIEW, width=2560, height=1440,
                   light=DEFAULT_LIGHT, params: Params | None = None):
        d = self.device
        self.scene, self.view, self.width, self.height = scene, view, width, height
        self.light = light
        self.params = params or Params()
        P, N, F = icosphere(scene.subdiv)
        self.n_idx = F.size
        self.tris_per_instance = len(F)
        self.vb = d.create_buffer_with_data(data=np.hstack([P, N]).astype(np.float32).tobytes(), usage=BU.VERTEX)
        self.ib = d.create_buffer_with_data(data=F.tobytes(), usage=BU.INDEX)
        gP, gN, gF = ground_quad(scene.ground_half, scene.ground_cz)
        self.gvb = d.create_buffer_with_data(data=np.hstack([gP, gN]).astype(np.float32).tobytes(), usage=BU.VERTEX)
        self.gib = d.create_buffer_with_data(data=gF.tobytes(), usage=BU.INDEX)
        self.inst = d.create_buffer_with_data(data=scene.instances.tobytes(), usage=BU.STORAGE)
        aspect = width / height
        self.view_proj, self.cam_fwd = look_at_perspective(view.eye, view.target, view.fovy, aspect,
                                                           view.near, view.far)
        # G-buffer
        self.g_depth = d.create_texture(size=(width, height, 1), format="depth32float",
                                        usage=TU.RENDER_ATTACHMENT | TU.TEXTURE_BINDING)
        self.g_nrm = d.create_texture(size=(width, height, 1), format=GBUF_NORMAL_FMT,
                                      usage=TU.RENDER_ATTACHMENT | TU.TEXTURE_BINDING)
        self.out = d.create_texture(size=(width, height, 1), format=LIGHT_FMT,
                                    usage=TU.RENDER_ATTACHMENT | TU.COPY_SRC)
        self.out_dbg = None
        self.frame_ubo = d.create_buffer(size=1024, usage=BU.UNIFORM | BU.COPY_DST | BU.COPY_SRC)
        self.bg_gbuf = d.create_bind_group(layout=self.pipe_gbuf.get_bind_group_layout(0), entries=[
            {"binding": 0, "resource": {"buffer": self.frame_ubo, "offset": 0, "size": 1024}},
            {"binding": 1, "resource": {"buffer": self.inst, "offset": 0, "size": self.inst.size}}])
        self.shadow = None

    def configure_shadows(self, method: str, res: int, n_casc: int):
        """(Re)allocate shadow targets for one method/resolution/cascade count."""
        assert method in METHODS and 1 <= n_casc <= 4
        d = self.device
        self.release_shadows()
        mats, texel, splits, depth_range, l = cascade_setup(
            self.scene, self.view, self.width / self.height, self.light, n_casc, res)
        fmt = "depth32float" if method == "opaque" else "depth32float-stencil8"
        sm = d.create_texture(size=(res, res, n_casc), format=fmt,
                              usage=TU.RENDER_ATTACHMENT | TU.TEXTURE_BINDING)
        back = None
        if method == "thick2p":
            back = d.create_texture(size=(res, res, n_casc), format="depth32float",
                                    usage=TU.RENDER_ATTACHMENT | TU.TEXTURE_BINDING)
        casc_ubos, casc_bgs = [], []
        for c in range(n_casc):
            ubo = d.create_buffer_with_data(data=mat_bytes(mats[c]), usage=BU.UNIFORM)
            casc_ubos.append(ubo)
            casc_bgs.append(d.create_bind_group(layout=self.bgl_shadow, entries=[
                {"binding": 0, "resource": {"buffer": ubo, "offset": 0, "size": 64}},
                {"binding": 1, "resource": {"buffer": self.inst, "offset": 0, "size": self.inst.size}}]))
        # frame uniform
        p = self.params
        lm = [mats[c] if c < n_casc else np.eye(4) for c in range(4)]
        sp = np.full(4, 1e9)
        sp[:n_casc] = splits
        tw = np.ones(4)
        tw[:n_casc] = texel
        inv_vp = np.linalg.inv(self.view_proj)
        buf = b"".join([
            mat_bytes(self.view_proj), mat_bytes(inv_vp),
            np.array([*self.view.eye, 1], np.float32).tobytes(),
            np.array([*self.cam_fwd, 0], np.float32).tobytes(),
            np.array([*l, 0], np.float32).tobytes(),
            b"".join(mat_bytes(m) for m in lm),
            sp.astype(np.float32).tobytes(), tw.astype(np.float32).tobytes(),
            np.array([depth_range, p.bias_texels, p.normal_offset_texels, n_casc], np.float32).tobytes(),
            np.array([p.sigma, p.rho, p.tau, p.max_dz_texels], np.float32).tobytes(),
            np.array([res, self.width, self.height, 0], np.float32).tobytes(),
        ])
        assert len(buf) <= 1024
        d.queue.write_buffer(self.frame_ubo, 0, buf)
        self.shadow = dict(method=method, res=res, n_casc=n_casc, sm=sm, back=back, fmt=fmt,
                           casc_ubos=casc_ubos, casc_bgs=casc_bgs, mats=mats, texel=texel,
                           splits=splits, depth_range=depth_range, l=l,
                           sm_layers=[sm.create_view(dimension="2d", base_array_layer=c, array_layer_count=1)
                                      for c in range(n_casc)],
                           back_layers=[back.create_view(dimension="2d", base_array_layer=c, array_layer_count=1)
                                        for c in range(n_casc)] if back else None)
        self._light_bg = {}
        return self.shadow

    def release_shadows(self):
        if self.shadow:
            self.shadow["sm"].destroy()
            if self.shadow["back"] is not None:
                self.shadow["back"].destroy()
            self.shadow = None

    def _lighting_bind_group(self, debug):
        if debug in self._light_bg:
            return self._light_bg[debug]
        s = self.shadow
        m = s["method"]
        pipe = self.light_pipe(m, debug)
        sm = s["sm"]
        aspect_depth = "all" if m == "opaque" else "depth-only"
        e = [{"binding": 0, "resource": {"buffer": self.frame_ubo, "offset": 0, "size": 1024}},
             {"binding": 1, "resource": self.g_depth.create_view()},
             {"binding": 2, "resource": self.g_nrm.create_view()},
             {"binding": 3, "resource": sm.create_view(format="depth32float", dimension="2d-array", aspect=aspect_depth)}]
        if m != "opaque":
            e.append({"binding": 4, "resource": sm.create_view(format="stencil8", dimension="2d-array", aspect="stencil-only")})
        if m == "thick2p":
            e.append({"binding": 5, "resource": s["back"].create_view(dimension="2d-array")})
        if m == "nts_depth":
            e.append({"binding": 6, "resource": self.device.create_sampler(
                mag_filter="nearest", min_filter="nearest",
                address_mode_u="clamp-to-edge", address_mode_v="clamp-to-edge")})
        bg = self.device.create_bind_group(layout=pipe.get_bind_group_layout(0), entries=e)
        self._light_bg[debug] = bg
        return bg

    # ---------------- frame
    def passes_per_frame(self):
        s = self.shadow
        n = s["n_casc"] * (2 if s["method"] == "thick2p" else 1)
        return n + 2   # + gbuffer + lighting

    def _draw_casters(self, rp, first, count):
        rp.set_vertex_buffer(0, self.vb)
        rp.set_index_buffer(self.ib, "uint32")
        rp.draw_indexed(self.n_idx, count, 0, 0, first)

    def encode_frame(self, enc, qs=None, q0=0, debug=False):
        s, sc = self.shadow, self.scene
        q = q0

        def ts():
            nonlocal q
            if qs is None:
                return None
            w = {"query_set": qs, "beginning_of_pass_write_index": q, "end_of_pass_write_index": q + 1}
            q += 2
            return w

        for c in range(s["n_casc"]):
            att = {"view": s["sm_layers"][c], "depth_clear_value": 1.0,
                   "depth_load_op": "clear", "depth_store_op": "store"}
            if s["method"] != "opaque":
                att.update(stencil_clear_value=0, stencil_load_op="clear", stencil_store_op="store")
            rp = enc.begin_render_pass(color_attachments=[], depth_stencil_attachment=att, timestamp_writes=ts())
            rp.set_pipeline(self.pipe_shadow_d32 if s["method"] == "opaque" else self.pipe_shadow_d32s8)
            rp.set_bind_group(0, s["casc_bgs"][c])
            if s["method"] != "opaque":
                rp.set_stencil_reference(1)
            self._draw_casters(rp, 0, sc.n_translucent)
            if sc.n_opaque:
                if s["method"] != "opaque":
                    rp.set_stencil_reference(0)
                self._draw_casters(rp, sc.n_translucent, sc.n_opaque)
            rp.end()
            if s["method"] == "thick2p":
                rp = enc.begin_render_pass(color_attachments=[], timestamp_writes=ts(), depth_stencil_attachment={
                    "view": s["back_layers"][c], "depth_clear_value": 0.0,
                    "depth_load_op": "clear", "depth_store_op": "store"})
                rp.set_pipeline(self.pipe_shadow_back)
                rp.set_bind_group(0, s["casc_bgs"][c])
                self._draw_casters(rp, 0, sc.n_translucent)
                rp.end()
        # G-buffer
        rp = enc.begin_render_pass(
            color_attachments=[{"view": self.g_nrm.create_view(), "clear_value": (0, 0, 0, 0),
                                "load_op": "clear", "store_op": "store"}],
            depth_stencil_attachment={"view": self.g_depth.create_view(), "depth_clear_value": 1.0,
                                      "depth_load_op": "clear", "depth_store_op": "store"},
            timestamp_writes=ts())
        rp.set_pipeline(self.pipe_gbuf)
        rp.set_bind_group(0, self.bg_gbuf)
        self._draw_casters(rp, 0, sc.n_translucent + sc.n_opaque)
        rp.set_vertex_buffer(0, self.gvb)
        rp.set_index_buffer(self.gib, "uint32")
        rp.draw_indexed(6, 1, 0, 0, sc.n_translucent + sc.n_opaque)
        rp.end()
        # lighting
        if debug and self.out_dbg is None:
            self.out_dbg = self.device.create_texture(size=(self.width, self.height, 1), format="rgba32float",
                                                      usage=TU.RENDER_ATTACHMENT | TU.COPY_SRC)
        target = self.out_dbg if debug else self.out
        rp = enc.begin_render_pass(
            color_attachments=[{"view": target.create_view(), "clear_value": (0, 0, 0, 1),
                                "load_op": "clear", "store_op": "store"}], timestamp_writes=ts())
        rp.set_pipeline(self.light_pipe(s["method"], debug))
        rp.set_bind_group(0, self._lighting_bind_group(debug))
        rp.draw(3)
        rp.end()
        return q

    # ---------------- timing
    def time_frames(self, n_frames: int, warmup: int = 10, batch: int = 50):
        """Returns array (n_frames, passes, 2) of [begin, end] timestamps in ns (Vulkan
        timestampPeriod = 1 ns on the test GPU; checked by the caller)."""
        d = self.device
        ppf = self.passes_per_frame()
        for _ in range(warmup):
            enc = d.create_command_encoder()
            self.encode_frame(enc)
            d.queue.submit([enc.finish()])
        out = []
        done = 0
        while done < n_frames:
            nb = min(batch, n_frames - done)
            nq = nb * ppf * 2
            qs = d.create_query_set(type="timestamp", count=nq)
            rbuf = d.create_buffer(size=nq * 8, usage=BU.QUERY_RESOLVE | BU.COPY_SRC)
            for f in range(nb):
                enc = d.create_command_encoder()
                self.encode_frame(enc, qs, f * ppf * 2)
                if f == nb - 1:
                    enc.resolve_query_set(qs, 0, nq, rbuf, 0)
                d.queue.submit([enc.finish()])
            ts = np.frombuffer(d.queue.read_buffer(rbuf), np.uint64).astype(np.int64)
            out.append(ts.reshape(nb, ppf, 2))
            qs.destroy()
            rbuf.destroy()
            done += nb
        return np.concatenate(out)

    def render_debug(self):
        """Lighting pass in debug mode: returns (H, W, 4) float32 = (visibility, world xyz)."""
        d = self.device
        enc = d.create_command_encoder()
        self.encode_frame(enc, debug=True)
        d.queue.submit([enc.finish()])
        data = d.queue.read_texture({"texture": self.out_dbg, "origin": (0, 0, 0), "mip_level": 0},
                                    {"offset": 0, "bytes_per_row": self.width * 16, "rows_per_image": self.height},
                                    (self.width, self.height, 1))
        return np.frombuffer(data, np.float32).reshape(self.height, self.width, 4)

    def render_image(self):
        d = self.device
        enc = d.create_command_encoder()
        self.encode_frame(enc)
        d.queue.submit([enc.finish()])
        data = d.queue.read_texture({"texture": self.out, "origin": (0, 0, 0), "mip_level": 0},
                                    {"offset": 0, "bytes_per_row": self.width * 8, "rows_per_image": self.height},
                                    (self.width, self.height, 1))
        return np.frombuffer(data, np.float16).reshape(self.height, self.width, 4).astype(np.float32)

    def finish(self):
        """Block until the GPU is idle."""
        self.device.queue.read_buffer(self.frame_ubo, 0, 16)


def split_times(ts: np.ndarray, method: str, n_casc: int):
    """ts: (frames, passes, 2) ns.  Returns dict of per-frame arrays in ms."""
    n_sh = n_casc * (2 if method == "thick2p" else 1)
    sh = ts[:, :n_sh]
    return {
        "shadow_span": (sh[:, -1, 1] - sh[:, 0, 0]) / 1e6,
        "shadow_sum": (sh[:, :, 1] - sh[:, :, 0]).sum(1) / 1e6,
        "gbuffer": (ts[:, n_sh, 1] - ts[:, n_sh, 0]) / 1e6,
        "lighting": (ts[:, n_sh + 1, 1] - ts[:, n_sh + 1, 0]) / 1e6,
        "frame": (ts[:, -1, 1] - ts[:, 0, 0]) / 1e6,
    }
