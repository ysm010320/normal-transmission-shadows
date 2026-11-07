"""Run the full NTS evaluation: calibrate on one configuration per shape, evaluate on
a held-out configuration (different bump seed + different light direction), write
results/results.{json,md} and figures into docs/figures/.

    python experiments/run_experiments.py            # full (N=256)
    python experiments/run_experiments.py --quick    # N=128, for smoke testing
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nts import BumpField, Caster, DirectionalLight, rotation_xyz, shadow_pass  # noqa: E402
from nts import groundtruth as gt  # noqa: E402
from nts import imageops as io  # noqa: E402
from nts import transmission as tr  # noqa: E402

CENTER = (0.0, 0.0, 1.3)
SHAPES = {
    "sphere": dict(scale=(1.0, 1.0, 1.0), rot=(0, 0, 0)),
    "pebble": dict(scale=(1.0, 0.75, 0.55), rot=(20, -15, 30)),
    "leaf":   dict(scale=(1.05, 0.65, 0.16), rot=(35, 10, 25)),
}
CONFIGS = {   # (bump seed, direction *to* light)
    "calib": (11, (0.25, 0.15, 1.0)),
    "test":  (23, (-0.6, -0.45, 1.0)),
}
SIGMAS = [1.0, 3.0, 8.0]
BUMP_RMS = 0.03
SS = 3
PCF_TAPS = 3

METHODS = ["opaque", "const", "thick2p", "A_luma", "B_ndl",
           "C_base", "C_depth", "C_map", "C2_base", "C2_map", "D_base", "D_map"]
LABELS = {
    "opaque": "Opaque SM",
    "const": "Constant opacity τ",
    "thick2p": "Thickness map (2-pass)",
    "A_luma": "A: RGB-luma threshold",
    "B_ndl": "B: n·l (blue) threshold",
    "C_base": "C: Beer, geometric n",
    "C_depth": "C: Beer, n·l from depth gradient",
    "C_map": "C: Beer, normal-mapped n",
    "C2_base": "C2: spheroid, geometric n",
    "C2_map": "C2: spheroid, normal-mapped n",
    "D_base": "D: thin slab, geometric n",
    "D_map": "D: thin slab, normal-mapped n",
}
SINGLE_PASS = {"opaque", "const", "C_depth", "A_luma", "B_ndl", "C_base", "C_map", "C2_base", "C2_map",
               "D_base", "D_map"}


def make_scene(shape: str, cfg: str, N: int):
    seed, l = CONFIGS[cfg]
    sp = SHAPES[shape]
    caster = Caster(scale=sp["scale"], rotation=rotation_xyz(*sp["rot"]), center=CENTER,
                    bumps=BumpField(BUMP_RMS, seed=seed))
    light = DirectionalLight(l, center=CENTER, extent=1.3, resolution=N)
    return caster, light


def thickness_cached(shape, cfg, caster, light, cache: Path):
    f = cache / f"thick_{shape}_{cfg}_{light.N}_{SS}.npy"
    if f.exists():
        return np.load(f)
    t = time.time()
    th = gt.thickness_map(caster, light, ss=SS)
    np.save(f, th)
    print(f"  GT thickness {shape}/{cfg}: {time.time() - t:.1f}s")
    return th


# ------------------------------------------------------------- estimators ---
def estimate(method: str, buf, sigma: float, p: dict) -> np.ndarray:
    if method == "opaque":
        t = np.zeros_like(buf.z_front)
    elif method == "const":
        t = np.full_like(buf.z_front, p["tau"])
    elif method == "thick2p":
        t = tr.t_thickness_two_pass(buf.z_front, buf.z_back, sigma)
    elif method == "A_luma":
        t = tr.t_threshold(tr.darkness_score(buf.n_map, tr.LUMA), p["theta"], p["tau"])
    elif method == "B_ndl":
        t = tr.t_threshold(tr.darkness_score(buf.n_map, tr.LIGHT_AXIS), p["theta"], p["tau"])
    elif method in ("C_base", "C_map"):
        n = buf.n_base if method == "C_base" else buf.n_map
        t = tr.t_beer_normal(n, sigma, p["rho"])
    elif method == "C_depth":
        ndl = tr.ndl_from_depth(buf.z_front, buf.hit, buf.texel)
        t = np.exp(-2.0 * sigma * p["rho"] * ndl)
    elif method in ("C2_base", "C2_map"):
        n = buf.n_base if method == "C2_base" else buf.n_map
        t = tr.t_beer_spheroid(n, sigma, p["c"], p["eps"])
    elif method in ("D_base", "D_map"):
        n = buf.n_base if method == "D_base" else buf.n_map
        t = tr.t_beer_slab(n, sigma, p["t"])
    else:
        raise ValueError(method)
    return tr.compose(buf.hit, t)


def eval_mask(buf, T_gt):
    return buf.hit | (T_gt < 0.999)


def score(vis, T_gt, mask):
    return io.rmse(vis, T_gt, mask)


def param_grid(method):
    if method in ("opaque", "thick2p"):
        return [{}]
    if method == "const":
        return [dict(tau=float(t)) for t in np.linspace(0, 1, 41)]
    if method in ("A_luma", "B_ndl"):
        lo = 0.05 if method == "A_luma" else 0.5
        return [dict(theta=float(a), tau=float(b))
                for a in np.linspace(lo, 1.0, 39) for b in np.linspace(0.0, 1.0, 21)]
    if method in ("C_base", "C_map", "C_depth"):
        return [dict(rho=float(r)) for r in np.geomspace(0.01, 3.0, 80)]
    if method in ("D_base", "D_map"):
        return [dict(t=float(r)) for r in np.geomspace(0.005, 3.0, 80)]
    return [dict(c=float(c), eps=float(e))
            for c in np.geomspace(0.02, 2.0, 36) for e in np.geomspace(0.05, 2.0, 28)]


def calibrate(method, buf, sigma, T_gt):
    """Pick the parameters minimising RMSE on the *calibration* configuration."""
    mask = eval_mask(buf, T_gt)
    best = (np.inf, {})
    for p in param_grid(method):
        e = score(io.pcf(estimate(method, buf, sigma, p), PCF_TAPS), T_gt, mask)
        if e < best[0]:
            best = (e, p)
    return best[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    N = 128 if args.quick else 256
    cache = ROOT / "experiments" / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    out_dir = ROOT / "results"
    out_dir.mkdir(exist_ok=True)

    scenes = {}
    for shape in SHAPES:
        for cfg in CONFIGS:
            caster, light = make_scene(shape, cfg, N)
            buf = shadow_pass(caster, light)
            th = thickness_cached(shape, cfg, caster, light, cache)
            scenes[(shape, cfg)] = (caster, light, buf, th)

    results = {"N": N, "ss": SS, "pcf_taps": PCF_TAPS, "bump_rms": BUMP_RMS, "rows": []}
    params_all = {}
    for shape in SHAPES:
        for sigma in SIGMAS:
            _, _, bc, thc = scenes[(shape, "calib")]
            Tc = gt.transmittance(thc, sigma, SS)
            _, _, bt, tht = scenes[(shape, "test")]
            Tt = gt.transmittance(tht, sigma, SS)
            mask = eval_mask(bt, Tt)
            inner = io.erode(bt.hit, 4)
            for m in METHODS:
                p = calibrate(m, bc, sigma, Tc)
                params_all[f"{shape}/{sigma}/{m}"] = p
                vis = io.pcf(estimate(m, bt, sigma, p), PCF_TAPS)
                row = dict(shape=shape, sigma=sigma, method=m, params=p,
                           rmse=io.rmse(vis, Tt, mask),
                           rmse_in=io.rmse(vis, Tt, bt.hit),
                           ssim=io.ssim(vis, Tt, mask),
                           detail_corr=io.detail_correlation(vis, Tt, inner),
                           detail_energy=io.detail_energy_ratio(vis, Tt, inner))
                results["rows"].append(row)
                print(f"{shape:7s} σ={sigma:<4} {m:8s} rmse={row['rmse']:.4f} in={row['rmse_in']:.4f} "
                      f"ssim={row['ssim']:.3f} dcorr={row['detail_corr']:+.3f} "
                      f"dE={row['detail_energy']:.2f} {p}")

    (out_dir / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
    write_markdown(results, out_dir / "results.md")

    sys.path.insert(0, str(ROOT / "experiments"))
    from figures import make_all   # local module
    make_all(scenes, results, params_all, ROOT / "docs" / "figures", SS)


def write_markdown(results, path: Path):
    lines = ["# 시뮬레이션 결과 (자동 생성)", "",
             f"- 섀도맵 해상도 N={results['N']}, GT 슈퍼샘플 {results['ss']}×{results['ss']}, "
             f"PCF {results['pcf_taps']}×{results['pcf_taps']}, 범프 RMS={results['bump_rms']}",
             "- 파라미터는 `calib` 구성(다른 범프 시드·다른 광원 방향)에서 보정하고 `test` 구성에서 평가.",
             "- RMSE: 그림자 영향 영역 전체 / RMSE-in: 베이스 메시 풋프린트 내부만 (실루엣 오차 제외)",
             "- Detail-corr ↑: 고주파 대역 상관계수 (디테일이 *제자리에* 나타나는가)",
             "- Detail-energy: 고주파 에너지 비 (1 = GT와 같은 양의 미세 질감, 0 = 매끈함)",
             "- Pass: 광원 시점 지오메트리 패스 수", ""]
    for shape in SHAPES:
        lines += [f"## {shape}", "",
                  "| σ | 방법 | Pass | RMSE | RMSE-in | SSIM | Detail-corr | Detail-energy | 보정 파라미터 |",
                  "|---|---|:-:|---:|---:|---:|---:|---:|---|"]
        for r in results["rows"]:
            if r["shape"] != shape:
                continue
            ps = ", ".join(f"{k}={v:.3g}" for k, v in r["params"].items()) or "–"
            npass = 1 if r["method"] in SINGLE_PASS else 2
            lines.append(f"| {r['sigma']:g} | {LABELS[r['method']]} | {npass} | {r['rmse']:.4f} | "
                         f"{r['rmse_in']:.4f} | {r['ssim']:.3f} | {r['detail_corr']:+.3f} | "
                         f"{r['detail_energy']:.2f} | {ps} |")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
