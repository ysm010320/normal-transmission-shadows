"""Count-based cost model (no invented milliseconds).

Counts, per frame, what each technique adds on top of an ordinary depth-only
cascaded shadow map: light-view geometry passes, shadow-pass fragment shading,
extra render-target memory/bandwidth, and extra texture fetches in the lighting
pass.  Plug in your own scene numbers; convert to time with your GPU's profiler.

    python experiments/cost_model.py --res 2048 --cascades 4 --tris 2e6 \
        --translucent-tris 3e5 --width 2560 --height 1440
"""
from __future__ import annotations

import argparse
from pathlib import Path

MiB = 1024 ** 2


def model(a):
    texels = a.res * a.res * a.cascades
    covered = texels * a.coverage                      # texels touched by translucent casters
    pixels = a.width * a.height * a.receiver_fraction
    tri_base = a.tris * a.cascades
    tri_tr = a.translucent_tris * a.cascades
    rows = []

    def row(name, passes_tr, extra_tris, fs_invocations, extra_bytes, fetch_per_px, notes):
        rows.append(dict(name=name, passes=passes_tr, extra_tris=extra_tris, fs=fs_invocations,
                         mem=extra_bytes, fetch=fetch_per_px, notes=notes))

    row("Opaque SM (baseline)", 1, 0, 0, 0, 0, "depth-only, early-Z")
    row("Thickness map (2-pass)", 2, tri_tr, 0, texels * 4, 1,
        "2nd depth target (D32) with front-face culling for translucent casters")
    row("Thickness, 1 pass (RG32F min/max blend)", 1, 0, covered * a.overdraw, texels * 8, 1,
        "FS on every covered fragment, depth test off (full overdraw), blend MIN/MAX")
    row("NTS depth path (C, n·l from depth)", 1, 0, 0, texels * 1 if a.need_stencil else 0, "0–1",
        "stencil ref per draw (no FS); gradient reuses the PCF gather; +1 stencil fetch per lookup")
    row("NTS mask path (C + painted M)", 1, 0, covered * a.overdraw, texels * 1, 1,
        "FS: 1 mask fetch, R8 write")
    row("NTS normal path (B/C with normal map)", 1, 0, covered * a.overdraw, texels * 1, 1,
        "FS: normal-map + mask fetch, ~15 ALU, R8 write")
    row(f"Opacity/deep SM ({a.layers} layers)", 1, 0, covered * a.overdraw, texels * a.layers, a.layers,
        "per-layer accumulation (blend) in the shadow pass")
    return rows, dict(texels=texels, pixels=pixels, tri_base=tri_base, tri_tr=tri_tr)


def fmt(n):
    if n >= 1e9:
        return f"{n / 1e9:.2f} G"
    if n >= 1e6:
        return f"{n / 1e6:.2f} M"
    if n >= 1e3:
        return f"{n / 1e3:.1f} k"
    return f"{n:.0f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", type=int, default=2048)
    ap.add_argument("--cascades", type=int, default=4)
    ap.add_argument("--tris", type=float, default=2e6, help="all shadow-caster triangles")
    ap.add_argument("--translucent-tris", type=float, default=3e5)
    ap.add_argument("--coverage", type=float, default=0.15, help="shadow texels covered by translucent casters")
    ap.add_argument("--overdraw", type=float, default=1.5)
    ap.add_argument("--width", type=int, default=2560)
    ap.add_argument("--height", type=int, default=1440)
    ap.add_argument("--receiver-fraction", type=float, default=1.0)
    ap.add_argument("--layers", type=int, default=4)
    ap.add_argument("--need-stencil", action="store_true",
                    help="count an 8-bit stencil plane if the shadow map has none yet")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    rows, ctx = model(a)
    lines = [
        f"Scenario: {a.cascades}×{a.res}² cascades ({fmt(ctx['texels'])} texels), "
        f"{fmt(a.tris)} caster tris ({fmt(a.translucent_tris)} translucent), "
        f"{a.width}×{a.height} receivers, translucent coverage {a.coverage:.0%}, overdraw {a.overdraw}",
        "",
        "| Technique | light-view passes (translucent casters) | extra tris / frame | extra shadow-pass FS invocations | extra RT memory | extra fetches / receiver tap | notes |",
        "|---|:-:|---:|---:|---:|:-:|---|",
    ]
    for r in rows:
        lines.append(f"| {r['name']} | {r['passes']} | {fmt(r['extra_tris'])} | {fmt(r['fs'])} | "
                     f"{r['mem'] / MiB:.0f} MiB | {r['fetch']} | {r['notes']} |")
    text = "\n".join(lines)
    print(text)
    if a.out:
        a.out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
