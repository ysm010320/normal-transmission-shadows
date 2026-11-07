"""Opaque normal-mapped rock: shadow-pass variants on the GPU (wgpu).

The real-time asset is a low-poly sphere (icosphere subdiv 3) with a normal map baked
from a procedural rock height field (src/nts/rock.py).  The shadow techniques compared:

  smooth        depth-only shadow of the low-poly sphere (what engines do today)
  carve_blue    original idea, light-space normal image, blue channel  (n'·l) < θ  → discard
  carve_luma    original idea taken literally: Rec.709 luma of the RGB normal image < θ → discard
  carve_depth   normal image darkness -> carve depth from the outline: discard where
                b > 1 + k - min(G·(θ - score), a + k), score = blue channel of the normal image read
                at the fragment itself (local) or at the outline point of the same light ray (rim)
  carve_height  height map: discard where the light ray misses the true radius 1 + a·h on the
                rim great circle; proxy inflated by a·max(h) so bumps can stick out
  disp_sdN      real displaced geometry, icosphere subdiv N (depth-only)  — the "costly but
                correct" alternative; subdiv 7 is the ground truth

Carving needs a fragment shader in the shadow pass (one cube-map fetch + discard).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import wgpu

from nts.rock import RockField, RockParams, bake_cube, displaced_mesh, icosphere

TU, BU = wgpu.TextureUsage, wgpu.BufferUsage
CARVE = {"smooth": 0, "carve_blue": 1, "carve_luma": 2, "carve_height": 3, "carve_depth": 4, "carve_depth_rim": 5}

WGSL = r"""
struct Inst { model: mat4x4f, nrm: mat4x4f, };
struct Casc {
  m: mat4x4f,
  l: vec4f, ex: vec4f, ey: vec4f,
  p: vec4f,          // x threshold θ, y amplitude a, z inflation k, w rim-band restriction (1 = on) / depth gain G
};
@group(0) @binding(0) var<uniform> casc: Casc;
@group(0) @binding(1) var<storage, read> inst: array<Inst>;
@group(0) @binding(2) var rock: texture_cube<f32>;
@group(0) @binding(3) var samp: sampler;
override CARVE: u32 = 0u;

struct VO {
  @builtin(position) p: vec4f,
  @location(0) w: vec3f,
  @location(1) @interpolate(flat) ii: u32,
};

@vertex
fn vs_depth(@location(0) pos: vec3f, @builtin(instance_index) ii: u32) -> @builtin(position) vec4f {
  return casc.m * (inst[ii].model * vec4f(pos, 1.0));
}

@vertex
fn vs_carve(@location(0) pos: vec3f, @builtin(instance_index) ii: u32) -> VO {
  var o: VO;
  o.p = casc.m * (inst[ii].model * vec4f(pos * (1.0 + casc.p.z), 1.0));
  o.w = pos;
  o.ii = ii;
  return o;
}

@fragment
fn fs_carve(i: VO) {
  let w = normalize(i.w);
  let M = inst[i.ii].model;
  let M3 = mat3x3f(M[0].xyz, M[1].xyz, M[2].xyz);
  let a = casc.p.y;
  let lo = normalize(transpose(M3) * casc.l.xyz);          // light direction in object space
  let c = dot(w, lo);
  let b = (1.0 + casc.p.z) * sqrt(max(1.0 - c * c, 0.0));  // impact parameter of this light ray
  if (CARVE == 3u) {
    let rim = normalize(w - c * lo);
    let h = textureSampleLevel(rock, samp, rim, 0.0).w;
    if (b > 1.0 + a * h) { discard; }
    return;
  }
  if (CARVE >= 4u) {
    // darkness -> carve depth measured inward from the (inflated) outline, capped at the rim band
    if (b < 1.0 - a) { return; }
    var q = w;
    if (CARVE == 5u) { q = normalize(w - c * lo); }      // outline point of this light ray
    let g = textureSampleLevel(rock, samp, q, 0.0);
    let nq = normalize((1.0 + a * g.w) * q - a * g.xyz);
    let Nq = inst[i.ii].nrm;
    let s = 0.5 * (dot(normalize(mat3x3f(Nq[0].xyz, Nq[1].xyz, Nq[2].xyz) * nq), casc.l.xyz) + 1.0);
    let d = min(casc.p.w * max(casc.p.x - s, 0.0), a + casc.p.z);
    if (b > 1.0 + casc.p.z - d) { discard; }
    return;
  }
  // "specific region": only the rim band where the true surface can dip below the ray
  if (casc.p.w > 0.5 && b < 1.0 - a) { return; }
  let gh = textureSampleLevel(rock, samp, w, 0.0);
  let n_obj = normalize((1.0 + a * gh.w) * w - a * gh.xyz);
  let N = inst[i.ii].nrm;
  let n = normalize(mat3x3f(N[0].xyz, N[1].xyz, N[2].xyz) * n_obj);
  let u = dot(n, casc.l.xyz);
  var score = 0.5 * (u + 1.0);                                         // blue channel
  if (CARVE == 2u) {
    let rgb = 0.5 * (vec3f(dot(n, casc.ex.xyz), dot(n, casc.ey.xyz), u) + vec3f(1.0));
    score = dot(rgb, vec3f(0.2126, 0.7152, 0.0722));                   // Rec.709 luma
  }
  if (score < casc.p.x) { discard; }
}
"""


def mat_bytes(M):
    return np.asarray(M, np.float32).T.tobytes()


def instance_record(center, R3, scale):
    M = np.eye(4)
    M[:3, :3] = R3 * scale
    M[:3, 3] = center
    Nm = np.eye(4)
    Nm[:3, :3] = np.linalg.inv(M[:3, :3]).T
    return np.concatenate([M.T.ravel(), Nm.T.ravel()]).astype(np.float32)


def light_basis(l):
    l = np.asarray(l, float) / np.linalg.norm(l)
    a = np.array([0, 0, 1.0]) if abs(l[2]) < 0.9 else np.array([1.0, 0, 0])
    ex = np.cross(a, l)
    ex /= np.linalg.norm(ex)
    return ex, np.cross(l, ex), l


@dataclass
class Method:
    name: str                 # smooth | carve_blue | carve_luma | carve_height | disp
    theta: float = 0.0
    inflate: float = 0.0      # k, as a fraction of the radius
    subdiv: int = 3           # mesh subdiv (base mesh for carve/smooth, LOD for disp)
    rim: bool = False         # carve only inside the rim band b > 1 - a (carve_depth: read the normal at the outline)
    gain: float = 0.0         # carve_depth: depth per unit of darkness, G (radius units)

    @property
    def carve_id(self):
        if self.name in ("smooth", "disp"):
            return 0
        return CARVE["carve_depth_rim" if self.name == "carve_depth" and self.rim else self.name]

    @property
    def label(self):
        if self.name == "disp":
            return f"disp_sd{self.subdiv}"
        return self.name + ("_rim" if self.rim else "")


class RockRenderer:
    def __init__(self):
        self.adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        self.device = self.adapter.request_device_sync(required_features=["timestamp-query"])
        self.info = dict(self.adapter.info)
        d = self.device
        mod = d.create_shader_module(code=WGSL)
        self.bgl = d.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": wgpu.ShaderStage.VERTEX | wgpu.ShaderStage.FRAGMENT,
             "buffer": {"type": "uniform"}},
            {"binding": 1, "visibility": wgpu.ShaderStage.VERTEX | wgpu.ShaderStage.FRAGMENT,
             "buffer": {"type": "read-only-storage"}},
            {"binding": 2, "visibility": wgpu.ShaderStage.FRAGMENT,
             "texture": {"sample_type": "float", "view_dimension": "cube"}},
            {"binding": 3, "visibility": wgpu.ShaderStage.FRAGMENT, "sampler": {"type": "filtering"}}])
        layout = d.create_pipeline_layout(bind_group_layouts=[self.bgl])
        vb = [{"array_stride": 12, "step_mode": "vertex",
               "attributes": [{"format": "float32x3", "offset": 0, "shader_location": 0}]}]
        ds = {"format": "depth32float", "depth_write_enabled": True, "depth_compare": "less"}
        prim = {"topology": "triangle-list", "front_face": "ccw", "cull_mode": "back"}
        self.pipes = {0: d.create_render_pipeline(layout=layout, primitive=prim, depth_stencil=ds,
                                                  vertex={"module": mod, "entry_point": "vs_depth", "buffers": vb},
                                                  fragment=None)}
        for c in (1, 2, 3, 4, 5):
            self.pipes[c] = d.create_render_pipeline(
                layout=layout, primitive=prim, depth_stencil=ds,
                vertex={"module": mod, "entry_point": "vs_carve", "buffers": vb},
                fragment={"module": mod, "entry_point": "fs_carve", "targets": [], "constants": {"CARVE": c}})
        self.sampler = d.create_sampler(mag_filter="linear", min_filter="linear")
        self.meshes = {}

    # ---- assets
    def set_rock(self, params: RockParams, amplitude: float, cube_res: int = 512, subdivs=(3, 4, 5, 6, 7)):
        d = self.device
        self.amp = amplitude
        if getattr(self, "_params", None) == (params, cube_res):
            self._meshes_for(subdivs)
            return
        self._params = (params, cube_res)
        self.field = RockField(params)
        self.hmax = float(np.max(self.field.height(icosphere(6)[0])))
        cube = bake_cube(self.field, cube_res).astype(np.float16)
        self.cube = d.create_texture(size=(cube_res, cube_res, 6), format="rgba16float",
                                     usage=TU.TEXTURE_BINDING | TU.COPY_DST)
        d.queue.write_texture({"texture": self.cube, "origin": (0, 0, 0), "mip_level": 0}, cube.tobytes(),
                              {"offset": 0, "bytes_per_row": cube_res * 8, "rows_per_image": cube_res},
                              (cube_res, cube_res, 6))
        self.cube_view = self.cube.create_view(dimension="cube")
        self.cube_bytes = cube_res * cube_res * 6 * 8
        self._meshes_for(subdivs)

    def _meshes_for(self, subdivs):
        self.meshes = {}
        P, F = icosphere(3)
        self.meshes[("base", 3)] = self._upload(P.astype(np.float32), F)
        for s in subdivs:
            P, _, F = displaced_mesh(self.field, self.amp, s)
            self.meshes[("disp", s)] = self._upload(P, F)

    def _upload(self, P, F):
        d = self.device
        return dict(vb=d.create_buffer_with_data(data=P.tobytes(), usage=BU.VERTEX),
                    ib=d.create_buffer_with_data(data=F.astype(np.uint32).tobytes(), usage=BU.INDEX),
                    n_idx=F.size, tris=len(F), bytes=P.nbytes + F.nbytes)

    def mesh_for(self, m: Method):
        return self.meshes[("disp", m.subdiv)] if m.name == "disp" else self.meshes[("base", m.subdiv)]

    def method_uniform(self, light_mat, l, m: Method):
        ex, ey, l = light_basis(l)
        k = self.amp * self.hmax if m.name == "carve_height" else m.inflate
        return b"".join([mat_bytes(light_mat), np.array([*l, 0], np.float32).tobytes(),
                         np.array([*ex, 0], np.float32).tobytes(), np.array([*ey, 0], np.float32).tobytes(),
                         np.array([m.theta, self.amp, k, m.gain if m.name == "carve_depth" else (1.0 if m.rim else 0.0)],
                                  np.float32).tobytes()])

    def bind_group(self, ubo, inst):
        return self.device.create_bind_group(layout=self.bgl, entries=[
            {"binding": 0, "resource": {"buffer": ubo, "offset": 0, "size": 128}},
            {"binding": 1, "resource": {"buffer": inst, "offset": 0, "size": inst.size}},
            {"binding": 2, "resource": self.cube_view},
            {"binding": 3, "resource": self.sampler}])

    def draw(self, rp, m: Method, bg, n_inst):
        mesh = self.mesh_for(m)
        rp.set_pipeline(self.pipes[m.carve_id])
        rp.set_bind_group(0, bg)
        rp.set_vertex_buffer(0, mesh["vb"])
        rp.set_index_buffer(mesh["ib"], "uint32")
        rp.draw_indexed(mesh["n_idx"], n_inst, 0, 0, 0)

    # ---- single-rock light-space coverage (quality evaluation)
    def coverage(self, m: Method, R3: np.ndarray, res: int = 1024, half: float = 1.3):
        """Shadow-map coverage (bool res×res) of one rock (unit radius, rotation R3) seen from
        the light l = +z.  Light space is x right, y up; the rock centre projects to the centre."""
        d = self.device
        l = np.array([0.0, 0.0, 1.0])
        ex, ey, _ = light_basis(l)
        M = np.zeros((4, 4))
        M[0, :3], M[1, :3] = ex / half, ey / half
        M[2, :3], M[2, 3] = -l / 4.0, 2.0 / 4.0
        M[3, 3] = 1
        inst = d.create_buffer_with_data(data=instance_record(np.zeros(3), R3, 1.0).tobytes(), usage=BU.STORAGE)
        ubo = d.create_buffer_with_data(data=self.method_uniform(M, l, m), usage=BU.UNIFORM)
        tex = d.create_texture(size=(res, res, 1), format="depth32float",
                               usage=TU.RENDER_ATTACHMENT | TU.COPY_SRC)
        enc = d.create_command_encoder()
        rp = enc.begin_render_pass(color_attachments=[], depth_stencil_attachment={
            "view": tex.create_view(), "depth_clear_value": 1.0, "depth_load_op": "clear", "depth_store_op": "store"})
        self.draw(rp, m, self.bind_group(ubo, inst), 1)
        rp.end()
        d.queue.submit([enc.finish()])
        data = d.queue.read_texture({"texture": tex, "origin": (0, 0, 0), "mip_level": 0, "aspect": "depth-only"},
                                    {"offset": 0, "bytes_per_row": res * 4, "rows_per_image": res}, (res, res, 1))
        z = np.frombuffer(data, np.float32).reshape(res, res)
        tex.destroy()
        return z < 1.0

    # ---- rock field (cost benchmark)
    def set_cluster(self, n_side=30, seed=3):
        rng = np.random.default_rng(seed)
        rows, centers = [], []
        for x in np.linspace(-14, 14, n_side):
            for z in np.linspace(1, 29, n_side):
                s = rng.uniform(0.3, 0.45)
                q = rng.normal(size=4)
                q /= np.linalg.norm(q)
                w, a, b, c = q
                R = np.array([[1 - 2 * (b * b + c * c), 2 * (a * b - c * w), 2 * (a * c + b * w)],
                              [2 * (a * b + c * w), 1 - 2 * (a * a + c * c), 2 * (b * c - a * w)],
                              [2 * (a * c - b * w), 2 * (b * c + a * w), 1 - 2 * (a * a + b * b)]])
                ctr = np.array([x + rng.uniform(-.2, .2), s * 0.7, z + rng.uniform(-.2, .2)])
                rows.append(instance_record(ctr, R, s))
                centers.append(ctr)
        self.cluster = self.device.create_buffer_with_data(data=np.stack(rows).tobytes(), usage=BU.STORAGE)
        self.n_cluster = len(rows)
        c = np.array(centers)

        class B:  # bounds holder for nts_gpu.cascade_setup
            bounds_min = np.minimum(c.min(0) - 1, [-16, 0, -1])
            bounds_max = np.maximum(c.max(0) + 1, [16, 0, 31])
        self.cluster_bounds = B

    def configure_cluster_shadows(self, m: Method, res: int, n_casc: int, light=(0.35, 1.0, -0.25)):
        from nts_gpu import DEFAULT_VIEW, cascade_setup
        d = self.device
        if getattr(self, "sm", None) is not None:
            self.sm.destroy()
        mats, texel, splits, rng_, l = cascade_setup(self.cluster_bounds, DEFAULT_VIEW, 16 / 9, light, n_casc, res)
        self.sm = d.create_texture(size=(res, res, n_casc), format="depth32float",
                                   usage=TU.RENDER_ATTACHMENT | TU.TEXTURE_BINDING)
        self.sm_layers = [self.sm.create_view(dimension="2d", base_array_layer=c, array_layer_count=1)
                          for c in range(n_casc)]
        self.casc_bgs = []
        for c in range(n_casc):
            ubo = d.create_buffer_with_data(data=self.method_uniform(mats[c], l, m), usage=BU.UNIFORM)
            self.casc_bgs.append(self.bind_group(ubo, self.cluster))
        self.cur = (m, n_casc)

    def time_shadow(self, n_frames=60, warmup=20, batch=60):
        """Per-frame shadow time (ms): span from first to last cascade pass, GPU timestamps."""
        d = self.device
        m, nc = self.cur

        def encode(enc, qs=None, q0=0):
            for c in range(nc):
                tw = None if qs is None else {"query_set": qs, "beginning_of_pass_write_index": q0 + 2 * c,
                                              "end_of_pass_write_index": q0 + 2 * c + 1}
                rp = enc.begin_render_pass(color_attachments=[], timestamp_writes=tw, depth_stencil_attachment={
                    "view": self.sm_layers[c], "depth_clear_value": 1.0,
                    "depth_load_op": "clear", "depth_store_op": "store"})
                self.draw(rp, m, self.casc_bgs[c], self.n_cluster)
                rp.end()

        for _ in range(warmup):
            enc = d.create_command_encoder()
            encode(enc)
            d.queue.submit([enc.finish()])
        out, done = [], 0
        while done < n_frames:
            nb = min(batch, n_frames - done)
            nq = nb * nc * 2
            qs = d.create_query_set(type="timestamp", count=nq)
            buf = d.create_buffer(size=nq * 8, usage=BU.QUERY_RESOLVE | BU.COPY_SRC)
            for f in range(nb):
                enc = d.create_command_encoder()
                encode(enc, qs, f * nc * 2)
                if f == nb - 1:
                    enc.resolve_query_set(qs, 0, nq, buf, 0)
                d.queue.submit([enc.finish()])
            ts = np.frombuffer(d.queue.read_buffer(buf), np.uint64).astype(np.int64).reshape(nb, nc, 2)
            out.append((ts[:, -1, 1] - ts[:, 0, 0]) / 1e6)
            qs.destroy()
            buf.destroy()
            done += nb
        return np.concatenate(out)
