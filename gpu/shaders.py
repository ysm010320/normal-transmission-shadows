"""WGSL sources for the GPU benchmark.

The lighting shader is generated per method so that each pipeline only declares the
bindings it actually reads (Opaque: depth only; Const/NTS: depth + stencil; 2-pass:
depth + stencil + back-face depth).  The per-tap logic mirrors shaders/nts_shadow.glsl.
"""
from __future__ import annotations

METHODS = ("opaque", "const", "thick2p", "nts_depth")

COMMON = r"""
struct Frame {
  view_proj: mat4x4f,
  inv_view_proj: mat4x4f,
  cam_pos: vec4f,
  cam_fwd: vec4f,
  light_dir: vec4f,
  light_mat: array<mat4x4f, 4>,
  splits: vec4f,        // far view-depth of each cascade
  texel_world: vec4f,   // world size of one shadow texel, per cascade
  misc: vec4f,          // x depth_range (world), y bias (texels), z normal offset (texels), w n_cascades
  params: vec4f,        // x sigma, y rho, z tau, w max_dz (texels)
  res: vec4f,           // x shadow res, y width, z height
};
struct Inst { model: mat4x4f, nrm: mat4x4f, };
"""

SHADOW = COMMON + r"""
struct Casc { m: mat4x4f, };
@group(0) @binding(0) var<uniform> casc: Casc;
@group(0) @binding(1) var<storage, read> inst: array<Inst>;

@vertex
fn vs_shadow(@location(0) pos: vec3f, @builtin(instance_index) ii: u32) -> @builtin(position) vec4f {
  return casc.m * (inst[ii].model * vec4f(pos, 1.0));
}
"""

GBUFFER = COMMON + r"""
@group(0) @binding(0) var<uniform> fr: Frame;
@group(0) @binding(1) var<storage, read> inst: array<Inst>;

struct VO {
  @builtin(position) p: vec4f,
  @location(0) n: vec3f,
  @location(1) @interpolate(flat) mat: f32,
};

@vertex
fn vs_gbuf(@location(0) pos: vec3f, @location(1) nrm: vec3f,
           @builtin(instance_index) ii: u32) -> VO {
  var o: VO;
  let w = inst[ii].model * vec4f(pos, 1.0);
  o.p = fr.view_proj * w;
  o.n = (inst[ii].nrm * vec4f(nrm, 0.0)).xyz;
  o.mat = inst[ii].nrm[3].w;          // material id stored in the unused column
  return o;
}

@fragment
fn fs_gbuf(i: VO) -> @location(0) vec4f {
  return vec4f(normalize(i.n), i.mat);
}
"""

LIGHT_HEAD = COMMON + r"""
@group(0) @binding(0) var<uniform> fr: Frame;
@group(0) @binding(1) var g_depth: texture_depth_2d;
@group(0) @binding(2) var g_nrm: texture_2d<f32>;
@group(0) @binding(3) var sm_depth: texture_depth_2d_array;
"""

LIGHT_BIND = {
    "opaque": "",
    "const": "@group(0) @binding(4) var sm_sten: texture_2d_array<u32>;\n",
    "thick2p": ("@group(0) @binding(4) var sm_sten: texture_2d_array<u32>;\n"
                "@group(0) @binding(5) var sm_back: texture_depth_2d_array;\n"),
    "nts_depth": ("@group(0) @binding(4) var sm_sten: texture_2d_array<u32>;\n"
                  "@group(0) @binding(6) var gsamp: sampler;\n"),
}

# Body executed when the receiver is behind the occluder (zo, zr: normalized light depth).
LIGHT_OCCLUDED = {
    "opaque": "  return 0.0;\n",
    "const": r"""
  if ((textureLoad(sm_sten, tx, c, 0).r & 1u) == 0u) { return 0.0; }
  return fr.params.z;
""",
    "thick2p": r"""
  if ((textureLoad(sm_sten, tx, c, 0).r & 1u) == 0u) { return 0.0; }
  let zb = textureLoad(sm_back, tx, c, 0);
  let d = max(zb - zo, 0.0) * fr.misc.x;
  return exp(-fr.params.x * d);
""",
    "nts_depth": r"""
  if ((textureLoad(sm_sten, tx, c, 0).r & 1u) == 0u) { return 0.0; }
  // n·l of the occluder from the 2x2 depth footprint {tx, tx+1} (whitepaper §3.6)
  let uv = (vec2f(tx) + vec2f(1.0)) / fr.res.x;
  let z = textureGather(sm_depth, gsamp, uv, c) * fr.misc.x;   // (-,+) (+,+) (+,-) (-,-)
  let tw = fr.texel_world[c];
  let maxdz = fr.params.w * tw;
  let du = vec2f(z.y - z.x, z.z - z.w);
  let dv = vec2f(z.x - z.w, z.y - z.z);
  let wu = step(abs(du), vec2f(maxdz));
  let wv = step(abs(dv), vec2f(maxdz));
  var gu = maxdz;
  var gv = maxdz;
  if (wu.x + wu.y > 0.0) { gu = dot(du, wu) / (wu.x + wu.y); }
  if (wv.x + wv.y > 0.0) { gv = dot(dv, wv) / (wv.x + wv.y); }
  let g = vec2f(gu, gv) / tw;
  let ndl = inverseSqrt(1.0 + dot(g, g));
  return exp(-2.0 * fr.params.x * fr.params.y * ndl);
""",
}

LIGHT_TAIL = r"""
fn tap(tx: vec2i, c: i32, zr: f32) -> f32 {
  let zo = textureLoad(sm_depth, tx, c, 0);
  if (zr <= zo) { return 1.0; }
__OCCLUDED__}

@vertex
fn vs_full(@builtin(vertex_index) vi: u32) -> @builtin(position) vec4f {
  let x = f32((vi << 1u) & 2u) * 2.0 - 1.0;
  let y = f32(vi & 2u) * 2.0 - 1.0;
  return vec4f(x, y, 0.0, 1.0);
}

fn shadow_vis(wp_in: vec3f, n: vec3f) -> f32 {
  let vz = dot(wp_in - fr.cam_pos.xyz, fr.cam_fwd.xyz);
  let nc = i32(fr.misc.w);
  var c = 0;
  loop {
    if (c >= nc) { return 1.0; }
    if (vz < fr.splits[c]) { break; }
    c = c + 1;
  }
  let tw = fr.texel_world[c];
  let wp = wp_in + n * (tw * fr.misc.z);
  let lp = fr.light_mat[c] * vec4f(wp, 1.0);
  let uv = vec2f(lp.x * 0.5 + 0.5, 0.5 - lp.y * 0.5);
  if (any(uv < vec2f(0.0)) || any(uv >= vec2f(1.0))) { return 1.0; }
  let zr = lp.z - fr.misc.y * tw / fr.misc.x;
  let res = i32(fr.res.x);
  let t0 = vec2i(floor(uv * fr.res.x));
  var acc = 0.0;
  for (var j = -1; j <= 1; j = j + 1) {
    for (var i = -1; i <= 1; i = i + 1) {
      let tx = clamp(t0 + vec2i(i, j), vec2i(0), vec2i(res - 2));
      acc = acc + tap(tx, c, zr);
    }
  }
  return acc / 9.0;
}

@fragment
fn fs_light(@builtin(position) fc: vec4f) -> @location(0) vec4f {
  let px = vec2i(fc.xy);
  let d = textureLoad(g_depth, px, 0);
  if (d >= 1.0) { return vec4f(0.55, 0.65, 0.8, 1.0); }
  let ndc = vec2f(fc.x / fr.res.y * 2.0 - 1.0, 1.0 - fc.y / fr.res.z * 2.0);
  let h = fr.inv_view_proj * vec4f(ndc, d, 1.0);
  let wp = h.xyz / h.w;
  let g = textureLoad(g_nrm, px, 0);
  let n = normalize(g.xyz);
  let vis = shadow_vis(wp, n);
  if (__DEBUG__) { return vec4f(vis, wp); }
  var albedo = vec3f(0.8, 0.78, 0.72);
  if (g.w > 1.5) { albedo = vec3f(0.35, 0.35, 0.4); }
  else if (g.w > 0.5) { albedo = vec3f(0.9, 0.55, 0.45); }
  let ndl = max(dot(n, fr.light_dir.xyz), 0.0);
  return vec4f(albedo * (0.15 + vis * ndl), 1.0);
}
"""


def lighting_source(method: str, debug: bool = False) -> str:
    if method not in METHODS:
        raise ValueError(method)
    tail = LIGHT_TAIL.replace("__OCCLUDED__", LIGHT_OCCLUDED[method])
    tail = tail.replace("__DEBUG__", "true" if debug else "false")
    return LIGHT_HEAD + LIGHT_BIND[method] + tail
