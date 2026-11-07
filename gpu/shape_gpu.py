"""Shadow-pass variants for general low-poly shapes (src/nts/shapes.py) on the GPU (wgpu).

The sphere-only shader (rock_gpu.py) knows where a light ray grazes the sphere from one
number, the impact parameter b.  For a general base surface this file replaces the sphere
by the osculating sphere of the base surface *in the plane of the light ray*:

  n   base normal at the fragment (interpolated vertex normal), c = n·l, s = √(1 − c²)
  κ   normal curvature of the base surface along t = (l − c n)/s, from a per-vertex shape operator
  δ   = k·s − c² / ((1 + s) κ)     how far the light ray through this fragment of the proxy
                                    (pushed out by k along n) passes above the base surface
                                    (sphere: δ = b − 1, exactly the old test)
  q   = p0 + (1/κ)·((n − c l)/s − n)  the point where that ray grazes the osculating sphere
                                    (sphere: the old rim point), clamped to L_max from p0

and every carve rule is written with δ and q instead of b and the rim point:

  smooth          depth-only low-poly shape
  carve_blue/luma normal image at the fragment < θ → discard (optionally only where δ > −a)
  carve_depth     d = min(G·max(θ − score, 0), a + k); discard where δ > k − d.  score read at
                  the fragment (local) or at q (rim)
  carve_rimthr    proposal 1 alone: score at q < θ → discard the whole band (carve_depth rim, G → ∞)
  carve_height    discard where δ > a·h(q)  (proxy pushed out by a·max h)
  disp_sdN        displaced mesh (N = 3: same triangles as the low-poly shape; 7: ground truth)

Assumption to keep in mind: one fetch at q stands for the whole grazing segment of the ray.
On flat regions (κ → 0) that segment is long and the osculating sphere is a poor model.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import wgpu

from nts.shapes import TORUS_R, make_asset
from rock_gpu import instance_record, light_basis, mat_bytes

TU, BU = wgpu.TextureUsage, wgpu.BufferUsage
ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "experiments" / ".cache" / "shapes"
CARVE = {"smooth": 0, "carve_blue": 1, "carve_luma": 2, "carve_height": 3, "carve_depth": 4,
         "carve_depth_rim": 5, "carve_rimthr": 5}
L_MAX = 0.6

WGSL = r"""
struct Inst { model: mat4x4f, nrm: mat4x4f, };
struct Casc {
  m: mat4x4f,
  l: vec4f, ex: vec4f, ey: vec4f,
  p: vec4f,          // x threshold θ, y amplitude a, z inflation k, w depth gain G
  q: vec4f,          // x torus major radius, y L_max, z band restriction for carve_blue/luma (1 = on)
};
@group(0) @binding(0) var<uniform> casc: Casc;
@group(0) @binding(1) var<storage, read> inst: array<Inst>;
@group(0) @binding(2) var detail: TEXTYPE;
@group(0) @binding(3) var samp: sampler;
override CARVE: u32 = 0u;

fn fetch(q: vec3f) -> vec4f {
LOOKUP
}

struct VO {
  @builtin(position) p: vec4f,
  @location(0) p0: vec3f,
  @location(1) n: vec3f,
  @location(2) s0: vec3f,
  @location(3) s1: vec3f,
  @location(4) @interpolate(flat) ii: u32,
};

@vertex
fn vs_depth(@location(0) pos: vec3f, @builtin(instance_index) ii: u32) -> @builtin(position) vec4f {
  return casc.m * (inst[ii].model * vec4f(pos, 1.0));
}

@vertex
fn vs_carve(@location(0) pos: vec3f, @location(1) nrm: vec3f, @location(2) s0: vec3f, @location(3) s1: vec3f,
            @builtin(instance_index) ii: u32) -> VO {
  var o: VO;
  o.p = casc.m * (inst[ii].model * vec4f(pos + casc.p.z * nrm, 1.0));
  o.p0 = pos; o.n = nrm; o.s0 = s0; o.s1 = s1; o.ii = ii;
  return o;
}

fn blue(nobj: vec3f, ii: u32) -> f32 {
  let N = inst[ii].nrm;
  let n = normalize(mat3x3f(N[0].xyz, N[1].xyz, N[2].xyz) * nobj);
  return 0.5 * (dot(n, casc.l.xyz) + 1.0);
}

fn bumped(x: vec3f, nb: vec3f) -> vec3f {
  let g = fetch(x).xyz;
  return normalize(nb - casc.p.y * (g - dot(g, nb) * nb));
}

@fragment
fn fs_carve(i: VO) {
  let M = inst[i.ii].model;
  let M3 = mat3x3f(M[0].xyz, M[1].xyz, M[2].xyz);
  let lo = normalize(transpose(M3) * casc.l.xyz);
  let a = casc.p.y;
  let k = casc.p.z;
  let n = normalize(i.n);
  let c = dot(n, lo);
  let s = sqrt(max(1.0 - c * c, 0.0));
  var kap = 1e-3;
  if (s > 1e-4) {
    let t = (lo - c * n) / s;
    let St = vec3f(i.s0.x * t.x + i.s1.x * t.y + i.s1.y * t.z,
                   i.s1.x * t.x + i.s0.y * t.y + i.s1.z * t.z,
                   i.s1.y * t.x + i.s1.z * t.y + i.s0.z * t.z);
    kap = max(dot(t, St), 1e-3);
  }
  let delta = k * s - c * c / ((1.0 + s) * kap);       // ray height above the base surface
  if (CARVE >= 3u) {
    if (delta < -a) { return; }                          // the true surface reaches this ray anyway
    let r = (n - c * lo) / max(s, 1e-4);                 // base normal at the grazing point
    var dq = (r - n) / kap;
    let L = length(dq);
    if (L > casc.q.y) { dq = dq * (casc.q.y / L); }
    let q = i.p0 + dq;
    if (CARVE == 3u) {
      if (delta > a * fetch(q).w) { discard; }
      return;
    }
    var x = i.p0;
    var nb = n;
    if (CARVE == 5u) { x = q; nb = normalize(r); }
    let sc = blue(bumped(x, nb), i.ii);
    let d = min(casc.p.w * max(casc.p.x - sc, 0.0), a + k);
    if (delta > k - d) { discard; }
    return;
  }
  if (casc.q.z > 0.5 && delta < -a) { return; }
  let nn = bumped(i.p0, n);
  var score = blue(nn, i.ii);
  if (CARVE == 2u) {
    let N = inst[i.ii].nrm;
    let nw = normalize(mat3x3f(N[0].xyz, N[1].xyz, N[2].xyz) * nn);
    let rgb = 0.5 * (vec3f(dot(nw, casc.ex.xyz), dot(nw, casc.ey.xyz), dot(nw, casc.l.xyz)) + vec3f(1.0));
    score = dot(rgb, vec3f(0.2126, 0.7152, 0.0722));
  }
  if (score < casc.p.x) { discard; }
}
"""

LOOKUP = {
    "star": ("texture_cube<f32>", "  return textureSampleLevel(detail, samp, q, 0.0);"),
    "torus": ("texture_2d<f32>",
              "  let u = atan2(q.y, q.x) * 0.15915494;\n"
              "  let v = atan2(q.z, length(q.xy) - casc.q.x) * 0.15915494;\n"
              "  return textureSampleLevel(detail, samp, vec2f(u, v), 0.0);"),
}


@dataclass
class Method:
    name: str                 # smooth | carve_blue | carve_luma | carve_height | carve_depth | carve_rimthr | disp
    theta: float = 0.0
    inflate: float = 0.0
    subdiv: int = 3
    rim: bool = False         # carve_blue/luma: band restriction; carve_depth: read the normal at q
    gain: float = 0.0

    @property
    def carve_id(self):
        if self.name in ("smooth", "disp", "base_hi"):
            return 0
        return CARVE["carve_depth_rim" if self.name == "carve_depth" and self.rim else self.name]

    @property
    def label(self):
        if self.name == "disp":
            return f"disp_sd{self.subdiv}"
        return self.name + ("_rim" if self.rim and self.name != "carve_rimthr" else "")


class ShapeRenderer:
    def __init__(self):
        self.adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        self.device = self.adapter.request_device_sync(required_features=["timestamp-query"])
        self.info = dict(self.adapter.info)
        self.sampler = {"star": self.device.create_sampler(mag_filter="linear", min_filter="linear"),
                        "torus": self.device.create_sampler(mag_filter="linear", min_filter="linear",
                                                            address_mode_u="repeat", address_mode_v="repeat")}
        self.pipes = {kind: self._pipelines(kind) for kind in LOOKUP}
        self.key = None

    def _pipelines(self, kind):
        d = self.device
        tex, look = LOOKUP[kind]
        mod = d.create_shader_module(code=WGSL.replace("TEXTYPE", tex).replace("LOOKUP", look))
        vis = wgpu.ShaderStage.VERTEX | wgpu.ShaderStage.FRAGMENT
        bgl = d.create_bind_group_layout(entries=[
            {"binding": 0, "visibility": vis, "buffer": {"type": "uniform"}},
            {"binding": 1, "visibility": vis, "buffer": {"type": "read-only-storage"}},
            {"binding": 2, "visibility": wgpu.ShaderStage.FRAGMENT,
             "texture": {"sample_type": "float", "view_dimension": "cube" if kind == "star" else "2d"}},
            {"binding": 3, "visibility": wgpu.ShaderStage.FRAGMENT, "sampler": {"type": "filtering"}}])
        layout = d.create_pipeline_layout(bind_group_layouts=[bgl])
        vb_pos = [{"array_stride": 12, "step_mode": "vertex",
                   "attributes": [{"format": "float32x3", "offset": 0, "shader_location": 0}]}]
        vb_full = [{"array_stride": 48, "step_mode": "vertex",
                    "attributes": [{"format": "float32x3", "offset": 12 * j, "shader_location": j} for j in range(4)]}]
        ds = {"format": "depth32float", "depth_write_enabled": True, "depth_compare": "less"}
        prim = {"topology": "triangle-list", "front_face": "ccw", "cull_mode": "back"}
        pipes = {"bgl": bgl, 0: d.create_render_pipeline(
            layout=layout, primitive=prim, depth_stencil=ds,
            vertex={"module": mod, "entry_point": "vs_depth", "buffers": vb_pos}, fragment=None)}
        for c in (1, 2, 3, 4, 5):
            pipes[c] = d.create_render_pipeline(
                layout=layout, primitive=prim, depth_stencil=ds,
                vertex={"module": mod, "entry_point": "vs_carve", "buffers": vb_full},
                fragment={"module": mod, "entry_point": "fs_carve", "targets": [], "constants": {"CARVE": c}})
        return pipes

    # ---- assets
    def set_asset(self, shape: str, seed: int, amplitude: float, field: str = "solid", tex_res: int = 512,
                  levels=(3, 4, 5, 6, 7)):
        d = self.device
        key = (shape, seed, field, tex_res)
        self.amp = amplitude
        if self.key != key:
            self.key = key
            self.asset = make_asset(shape, seed, field)
            self.kind = self.asset.shape.kind
            CACHE.mkdir(parents=True, exist_ok=True)
            f = CACHE / f"{shape}_{field}_{seed}_{tex_res}.npy"
            if f.exists():
                tex = np.load(f)
            else:
                tex = self.asset.bake(tex_res).astype(np.float16)
                np.save(f, tex)
            if self.kind == "star":
                n = tex.shape[1]
                self.tex = d.create_texture(size=(n, n, 6), format="rgba16float", usage=TU.TEXTURE_BINDING | TU.COPY_DST)
                d.queue.write_texture({"texture": self.tex, "origin": (0, 0, 0), "mip_level": 0}, tex.tobytes(),
                                      {"offset": 0, "bytes_per_row": n * 8, "rows_per_image": n}, (n, n, 6))
                self.tex_view = self.tex.create_view(dimension="cube")
            else:
                H, W = tex.shape[:2]
                self.tex = d.create_texture(size=(W, H, 1), format="rgba16float", usage=TU.TEXTURE_BINDING | TU.COPY_DST)
                d.queue.write_texture({"texture": self.tex, "origin": (0, 0, 0), "mip_level": 0}, tex.tobytes(),
                                      {"offset": 0, "bytes_per_row": W * 8, "rows_per_image": H}, (W, H, 1))
                self.tex_view = self.tex.create_view()
            self.tex_bytes = tex.nbytes
            self.meshes = {}
            A, F = self.asset.base_attrs(3)
            self.meshes[("base", 3)] = self._upload(A, F, full=True)
            self.meshes[("base_pos", 3)] = self._upload(np.ascontiguousarray(A[:, :3]), F)
            P, F = self.asset.shape.base_mesh(7)
            self.meshes[("base_hi", 7)] = self._upload(P.astype(np.float32), F)
            self._amp_meshes = None
        if self._amp_meshes != (amplitude, tuple(levels)):
            self._amp_meshes = (amplitude, tuple(levels))
            for s in levels:
                P, F = self.asset.displaced(s, amplitude)
                self.meshes[("disp", s)] = self._upload(P, F)

    def _upload(self, A, F, full=False):
        d = self.device
        return dict(vb=d.create_buffer_with_data(data=np.ascontiguousarray(A, np.float32).tobytes(), usage=BU.VERTEX),
                    ib=d.create_buffer_with_data(data=F.astype(np.uint32).tobytes(), usage=BU.INDEX),
                    n_idx=F.size, tris=len(F), bytes=A.nbytes + F.nbytes)

    def mesh_for(self, m: Method):
        if m.name == "disp":
            return self.meshes[("disp", m.subdiv)]
        if m.name == "base_hi":
            return self.meshes[("base_hi", 7)]
        return self.meshes[("base", 3)] if m.carve_id else self.meshes[("base_pos", 3)]

    def method_uniform(self, light_mat, l, m: Method):
        ex, ey, l = light_basis(l)
        k = self.amp * self.asset.hmax if m.name == "carve_height" else m.inflate
        g = 1e4 if m.name == "carve_rimthr" else m.gain
        return b"".join([mat_bytes(light_mat), np.array([*l, 0], np.float32).tobytes(),
                         np.array([*ex, 0], np.float32).tobytes(), np.array([*ey, 0], np.float32).tobytes(),
                         np.array([m.theta, self.amp, k, g], np.float32).tobytes(),
                         np.array([TORUS_R, L_MAX, 1.0 if m.rim else 0.0, 0], np.float32).tobytes()])

    def bind_group(self, ubo, inst):
        return self.device.create_bind_group(layout=self.pipes[self.kind]["bgl"], entries=[
            {"binding": 0, "resource": {"buffer": ubo, "offset": 0, "size": 144}},
            {"binding": 1, "resource": {"buffer": inst, "offset": 0, "size": inst.size}},
            {"binding": 2, "resource": self.tex_view},
            {"binding": 3, "resource": self.sampler[self.kind]}])

    def draw(self, rp, m: Method, bg, n_inst):
        mesh = self.mesh_for(m)
        rp.set_pipeline(self.pipes[self.kind][m.carve_id])
        rp.set_bind_group(0, bg)
        rp.set_vertex_buffer(0, mesh["vb"])
        rp.set_index_buffer(mesh["ib"], "uint32")
        rp.draw_indexed(mesh["n_idx"], n_inst, 0, 0, 0)

    def coverage(self, m: Method, R3: np.ndarray, res: int = 1024, half: float = 1.45):
        """Shadow-map coverage (bool res×res) of one object (rotation R3) seen from the light l = +z."""
        d = self.device
        l = np.array([0.0, 0.0, 1.0])
        ex, ey, _ = light_basis(l)
        M = np.zeros((4, 4))
        M[0, :3], M[1, :3] = ex / half, ey / half
        M[2, :3], M[2, 3] = -l / 4.0, 2.0 / 4.0
        M[3, 3] = 1
        inst = d.create_buffer_with_data(data=instance_record(np.zeros(3), R3, 1.0).tobytes(), usage=BU.STORAGE)
        ubo = d.create_buffer_with_data(data=self.method_uniform(M, l, m), usage=BU.UNIFORM)
        tex = d.create_texture(size=(res, res, 1), format="depth32float", usage=TU.RENDER_ATTACHMENT | TU.COPY_SRC)
        enc = d.create_command_encoder()
        rp = enc.begin_render_pass(color_attachments=[], depth_stencil_attachment={
            "view": tex.create_view(), "depth_clear_value": 1.0, "depth_load_op": "clear", "depth_store_op": "store"})
        self.draw(rp, m, self.bind_group(ubo, inst), 1)
        rp.end()
        d.queue.submit([enc.finish()])
        data = d.queue.read_texture({"texture": tex, "origin": (0, 0, 0), "mip_level": 0, "aspect": "depth-only"},
                                    {"offset": 0, "bytes_per_row": res * 4, "rows_per_image": res}, (res, res, 1))
        tex.destroy()
        return np.frombuffer(data, np.float32).reshape(res, res) < 1.0

    # ---- field of objects (cost benchmark): same layout as rock_bench.py
    def set_cluster(self, n_side=30, seed=3):
        from rock_gpu import RockRenderer
        RockRenderer.set_cluster(self, n_side, seed)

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
        from rock_gpu import RockRenderer
        return RockRenderer.time_shadow(self, n_frames, warmup, batch)
