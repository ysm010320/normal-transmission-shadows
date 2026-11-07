"""Correctness check of the four GPU paths against the analytic sphere chord.

One smooth translucent sphere (R = 1, icosphere subdiv 5) floats over the ground. For every
ground pixel the exact transmittance is exp(-sigma * chord) of the ray toward the light.
The GPU lighting pass runs in debug mode and returns (visibility, world position).

    python gpu/validate.py            # -> results/gpu_validation.md, docs/figures/fig9_gpu_validation.png
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from nts_gpu import (DEFAULT_LIGHT, METHODS, VALIDATE_VIEW, Params, Renderer, make_scene, normalize)

ROOT = Path(__file__).resolve().parents[1]
LABEL = {"opaque": "Opaque SM", "const": "Constant τ", "thick2p": "Thickness (2-pass)",
         "nts_depth": "NTS depth path"}


def analytic_T(wp, center, R, l, sigma):
    v = wp - center
    t_mid = -(v @ l)                      # closest approach along +l
    b2 = (v * v).sum(-1) - t_mid ** 2
    chord = np.where((b2 < R * R) & (t_mid > 0), 2 * np.sqrt(np.clip(R * R - b2, 0, None)), 0.0)
    return np.exp(-sigma * chord), np.sqrt(np.clip(b2, 0, None)), chord > 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--res", type=int, default=2048)
    ap.add_argument("--sigmas", type=float, nargs="+", default=[1.0, 3.0])
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()

    r = Renderer()
    scene = make_scene("validate", subdiv=5)
    center, R = np.array([0.0, 2.5, 6.0]), 1.0
    l = normalize(DEFAULT_LIGHT)
    rows, panels = [], {}
    for sigma in a.sigmas:
        tau = float(np.exp(-sigma * 4 / 3))   # exp(-sigma * mean chord of a unit sphere's shadow)
        r.load_scene(scene, VALIDATE_VIEW, a.width, a.height, DEFAULT_LIGHT,
                     Params(sigma=sigma, rho=R, tau=tau))
        for m in METHODS:
            r.configure_shadows(m, a.res, 1)
            img = r.render_debug()
            vis, wp = img[..., 0].astype(float), img[..., 1:].astype(float)
            ground = np.abs(wp[..., 1]) < 1e-3
            T, b, inside = analytic_T(wp, center, R, l, sigma)
            core = ground & inside & (b < 0.9 * R)       # away from the PCF-blurred rim
            shadow = ground & inside
            rmse_core = float(np.sqrt(np.mean((vis[core] - T[core]) ** 2)))
            rmse_all = float(np.sqrt(np.mean((vis[shadow] - T[shadow]) ** 2)))
            bias = float(np.mean(vis[core] - T[core]))
            rows.append(dict(sigma=sigma, method=m, rmse_core=rmse_core, rmse_shadow=rmse_all,
                             mean_err_core=bias, n_core=int(core.sum()), tau=tau))
            print(f"sigma={sigma} {m:10s} RMSE core={rmse_core:.4f} shadow={rmse_all:.4f} bias={bias:+.4f}")
            if sigma == a.sigmas[0]:
                panels[m] = (vis, T, ground)
    r.release_shadows()

    if a.no_write:
        return
    lines = ["# GPU 구현 정확도 검증 (자동 생성: `python gpu/validate.py`)", "",
             f"- GPU: {r.info['device']} / 드라이버 {r.info['description']} / 백엔드 {r.info['backend_type']}",
             f"- 장면: 반지름 1인 매끈한 구(icosphere subdiv 5) 하나, 지면 위 1.5. 섀도맵 {a.res}², 캐스케이드 1, PCF 3×3,"
             f" 화면 {a.width}×{a.height}",
             "- 기준: 지면 픽셀마다 광원 방향 광선의 해석적 현 길이 d로 T = exp(−σd)",
             "- core: 충격 거리 b < 0.9R (PCF가 흐리는 실루엣 부근 제외), shadow: 그림자 전체",
             "- 상수 τ는 구 그림자의 평균 현 길이(4R/3)로 정한 exp(−σ·4/3)", "",
             "| σ | 방법 | RMSE (core) | RMSE (그림자 전체) | 평균 오차 (core) |",
             "|---:|---|---:|---:|---:|"]
    for row in rows:
        lines.append(f"| {row['sigma']:g} | {LABEL[row['method']]} | {row['rmse_core']:.4f} | "
                     f"{row['rmse_shadow']:.4f} | {row['mean_err_core']:+.4f} |")
    (ROOT / "results" / "gpu_validation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (ROOT / "results" / "gpu_validation.json").write_text(
        json.dumps(dict(gpu=r.info, res=a.res, rows=rows), indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    vis0, T0, ground0 = panels["opaque"]
    ys, xs = np.where(ground0 & (T0 < 1))
    y0, y1, x0, x1 = ys.min() - 20, ys.max() + 20, xs.min() - 20, xs.max() + 20
    fig, ax = plt.subplots(1, 5, figsize=(17, 3.6))
    ref = np.where(ground0, T0, np.nan)
    ax[0].imshow(ref[y0:y1, x0:x1], vmin=0, vmax=1, cmap="gray")
    ax[0].set_title(f"해석해 exp(−σd), σ={a.sigmas[0]:g}")
    for i, m in enumerate(METHODS):
        v = np.where(ground0, panels[m][0], np.nan)
        ax[i + 1].imshow(v[y0:y1, x0:x1], vmin=0, vmax=1, cmap="gray")
        ax[i + 1].set_title(f"GPU: {LABEL[m]}")
    for x in ax:
        x.axis("off")
    fig.tight_layout()
    out = ROOT / "docs" / "figures" / "fig9_gpu_validation.png"
    fig.savefig(out, dpi=110)
    print("wrote", out)


if __name__ == "__main__":
    main()
