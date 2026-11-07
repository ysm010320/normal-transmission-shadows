// Normal-image Transmission Shadows (NTS) — reference GLSL snippets.
// Not tied to an engine; adapt bindings / cascade selection to your renderer.
// Notation follows docs/whitepaper.md.
//
// Three deployment paths, cheapest first:
//   (1) DEPTH path   : standard depth-only shadow pass, n·l reconstructed from the depth
//                      gradient at lookup time. Per-object translucency flag via stencil.
//   (2) MASK path    : (1) + an R8 target written by a tiny fragment shader that outputs the
//                      painted region mask M(uv).  Needed only for per-texel regions.
//   (3) NORMAL path  : fragment shader writes n·l of the *normal-mapped* normal (R8).
//                      Adds micro detail; see whitepaper §6.3 for the accuracy trade-off.

// ---------------------------------------------------------------------------------------
// Shared: transmittance models (u = n·l of the light-facing occluder surface)
// ---------------------------------------------------------------------------------------
uniform float uSigma;       // extinction coefficient σ of the material   [1/world unit]
uniform float uRho;         // model C : effective radius ρ (≈ part radius)  [world unit]
uniform float uThetaBlue;   // model B : threshold on encoded blue channel (n·l+1)/2
uniform float uTau;         // model B : transmittance inside the selected region

float nts_beer(float u)                 // model C  — T = exp(-2 σ ρ u)
{
    return exp(-2.0 * uSigma * uRho * max(u, 0.0));
}

float nts_threshold(float u, float softness) // model B — the original "dark = transmit" rule
{
    float blue = 0.5 * (u + 1.0);
    // softness > 0 avoids temporal popping at the threshold edge
    return uTau * (1.0 - smoothstep(uThetaBlue - softness, uThetaBlue + softness, blue));
}

// ---------------------------------------------------------------------------------------
// (1) DEPTH path — lighting pass only, shadow pass unchanged
// ---------------------------------------------------------------------------------------
uniform sampler2D  uShadowDepth;     // linear (orthographic) light depth, R32F or D32F
uniform usampler2D uShadowStencil;   // stencil view: bit0 = translucent caster
uniform float      uTexelWorld;      // world size of one shadow texel for this cascade
uniform float      uDepthRange;      // world units per depth unit (ortho far-near)
uniform float      uMaxDz;           // discontinuity guard, in world units (e.g. 4 texels)

// n·l of the occluder from the 2x2 depth footprint the PCF already gathers.
float nts_ndl_from_depth(vec2 uv)
{
    vec4 z = textureGather(uShadowDepth, uv, 0) * uDepthRange;   // (−,+) (+,+) (+,−) (−,−)
    // Two estimates per axis; drop a pair that straddles a depth discontinuity
    // (silhouette against background or against another occluder).
    vec2 du = vec2(z.y - z.x, z.z - z.w);
    vec2 dv = vec2(z.x - z.w, z.y - z.z);
    vec2 wu = step(abs(du), vec2(uMaxDz));
    vec2 wv = step(abs(dv), vec2(uMaxDz));
    // no valid pair → clamp to the steepest slope we trust (behaves like a rim texel)
    float gu = (wu.x + wu.y > 0.0) ? dot(du, wu) / (wu.x + wu.y) : uMaxDz;
    float gv = (wv.x + wv.y > 0.0) ? dot(dv, wv) / (wv.x + wv.y) : uMaxDz;
    vec2 g = vec2(gu, gv) / uTexelWorld;
    return inversesqrt(1.0 + dot(g, g));
}

// Returns light visibility in [0,1] for one PCF tap (receiver depth zr).
float nts_tap_depth_path(vec2 uv, float zr, float bias)
{
    float zo = textureLod(uShadowDepth, uv, 0.0).r * uDepthRange;
    if (zr <= zo + bias) return 1.0;                               // lit
    bool translucent = (texture(uShadowStencil, uv).r & 1u) != 0u;
    if (!translucent) return 0.0;                                   // ordinary opaque shadow
    return nts_beer(nts_ndl_from_depth(uv));
}

// ---------------------------------------------------------------------------------------
// (2)/(3) Shadow-pass fragment shader writing an R8 "transmission" channel
// ---------------------------------------------------------------------------------------
#ifdef NTS_SHADOW_PASS_FS
in  vec2 vUV;
in  vec3 vNormalWS;
in  vec4 vTangentWS;                 // xyz tangent, w bitangent sign
uniform sampler2D uRegionMask;       // painted M(uv): 1 = may transmit
uniform sampler2D uNormalMap;        // tangent-space normal map (BC5)
uniform vec3      uToLightWS;        // l
uniform float     uNormalStrength;   // k in [0,1]; whitepaper §6.3 suggests 0.1–0.4
layout(location = 0) out float oTrans;

void main()
{
    float M = texture(uRegionMask, vUV).r;
#ifdef NTS_NORMAL_PATH
    vec3 tn; tn.xy = texture(uNormalMap, vUV).rg * 2.0 - 1.0;
    tn.z = sqrt(max(1.0 - dot(tn.xy, tn.xy), 0.0));
    vec3 N = normalize(vNormalWS), T = normalize(vTangentWS.xyz);
    vec3 B = cross(N, T) * vTangentWS.w;
    vec3 nMapped = normalize(mat3(T, B, N) * tn);
    vec3 n = normalize(mix(N, nMapped, uNormalStrength));
    float u = dot(n, uToLightWS);                 // = blue channel of the light-space normal image
    oTrans = M * nts_beer(u);                     // or M * nts_threshold(u, 0.02)
#else
    oTrans = M;                                   // MASK path: n·l still comes from depth
#endif
}
#endif

// Lighting-pass tap for paths (2)/(3).
uniform sampler2D uShadowTrans;      // R8 written above
float nts_tap_trans_path(vec2 uv, float zr, float bias)
{
    float zo = textureLod(uShadowDepth, uv, 0.0).r * uDepthRange;
    if (zr <= zo + bias) return 1.0;
    float t = textureLod(uShadowTrans, uv, 0.0).r;
#ifdef NTS_NORMAL_PATH
    return t;                                     // already the transmittance
#else
    return t * nts_beer(nts_ndl_from_depth(uv));  // MASK path
#endif
}
