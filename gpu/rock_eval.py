"""Shadow-silhouette quality of the opaque-rock shadow techniques (light-space coverage).

Ground truth = shadow-map coverage of the displaced rock (icosphere subdiv 7, exact height
at the vertices).  Parameters (threshold θ, inflation k) are calibrated on one rock and
evaluated on two other rocks; every rock is seen under several random orientations.

Metrics (per orientation, averaged):
  xor         |method XOR truth| / |truth|                      position accuracy of the shadow
  holes       uncovered truth pixels deeper than the amplitude inside the outline / |truth|
              (an opaque rock can never have holes there)
  rough       std of the outline's radial deviation, method / truth  (1 = same amount of bumpiness)
  corr        correlation of the radial deviation with the truth's (are the bumps in the right place?)
  breaks      extra covered runs per radial ray from the centre (0 for a star-shaped outline with no
              islands or pits; the "speckle" count).  The truth's own value is reported as disp_sd7
  band_*      energy of the radial deviation per angular band, method / truth
              (low 2–7, mid 8–31, high 32–127 bumps per revolution)

    python gpu/rock_eval.py          # ~3 min -> results/rock_quality.{json,md}, docs/figures/fig11_rock_silhouette.png
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from nts.rock import RockParams
from rock_gpu import Method, RockRenderer

ROOT = Path(__file__).resolve().parents[1]
RES, HALF = 1024, 1.3
N_ANG = 720
BANDS = {"low": (2, 8), "mid": (8, 32), "high": (32, 128)}


def rand_rot(rng):
    q = rng.normal(size=4)
    q /= np.linalg.norm(q)
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


_c = (RES - 1) / 2
_phi = np.linspace(0, 2 * np.pi, N_ANG, endpoint=False)
_r = np.arange(0, RES / 2, 0.25)
_X = np.clip(np.round(_c + np.cos(_phi)[:, None] * _r[None]).astype(int), 0, RES - 1)
_Y = np.clip(np.round(_c - np.sin(_phi)[:, None] * _r[None]).astype(int), 0, RES - 1)
_yy, _xx = np.mgrid[0:RES, 0:RES]
_rad = np.hypot(_xx - _c, _yy - _c) / (RES / (2 * HALF))     # radius in rock units


def profile(mask):
    """Outline radius (rock units) per angle = farthest covered sample along the ray."""
    cov = mask[_Y, _X]
    last = np.where(cov.any(1), cov.shape[1] - 1 - np.argmax(cov[:, ::-1], 1), 0)
    return _r[last] / (RES / (2 * HALF))


def metrics(m, gt, amp, prof_gt=None):
    prof_gt = profile(gt) if prof_gt is None else prof_gt
    pm = profile(m)
    dg, dm = prof_gt - prof_gt.mean(), pm - pm.mean()
    Fg, Fm = np.abs(np.fft.rfft(dg)) ** 2, np.abs(np.fft.rfft(dm)) ** 2
    cov = m[_Y, _X]
    runs = (cov[:, 1:] & ~cov[:, :-1]).sum(1) + cov[:, 0]
    out = dict(xor=float((m ^ gt).sum() / gt.sum()),
               holes=float((gt & ~m & (_rad < 1 - amp)).sum() / gt.sum()),
               rough=float(dm.std() / dg.std()),
               corr=float(np.corrcoef(dg, dm)[0, 1]) if dm.std() > 0 else 0.0,
               breaks=float(np.maximum(runs - 1, 0).mean()))
    for k, (a, b) in BANDS.items():
        out["band_" + k] = float(Fm[a:b].sum() / Fg[a:b].sum())
    return out


def average(rows):
    return {k: float(np.mean([r[k] for r in rows])) for k in rows[0]}


def candidates(amp):
    yield Method("smooth")
    yield Method("carve_height")
    for s in (3, 4, 5, 6):
        yield Method("disp", subdiv=s)
    for rim in (False, True):
        for th in np.arange(0.40, 0.651, 0.025):
            for k in (0.0, 0.5 * amp, amp):
                yield Method("carve_blue", theta=round(float(th), 3), inflate=round(k, 4), rim=rim)
        for th in np.arange(0.30, 0.651, 0.025):
            yield Method("carve_luma", theta=round(float(th), 3), rim=rim)
        # darkness -> depth; rim=False reads the normal at the fragment, rim=True at the outline point
        for th in np.arange(0.40, 0.701, 0.05):
            for g in (0.5, 1.0, 2.0, 4.0):
                for k in (0.0, 0.5 * amp, amp):
                    yield Method("carve_depth", theta=round(float(th), 3), inflate=round(k, 4), rim=rim, gain=g)


def family(m: Method):
    return m.label


def run_set(r: RockRenderer, seeds, amp, n_rot, rot_seed, methods):
    """Returns {method_key: [metrics per (seed, rotation)]} and the per-config truth masks."""
    rng = np.random.default_rng(rot_seed)
    res = {}
    for seed in seeds:
        r.set_rock(RockParams(seed=seed), amp)
        for _ in range(n_rot):
            R3 = rand_rot(rng)
            gt = r.coverage(Method("disp", subdiv=7), R3, RES, HALF)
            pg = profile(gt)
            for m in methods:
                key = (m.label, m.theta, m.inflate, m.gain)
                res.setdefault(key, (m, []))[1].append(metrics(r.coverage(m, R3, RES, HALF), gt, amp, pg))
    return {k: (m, average(v)) for k, (m, v) in res.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--amps", type=float, nargs="+", default=[0.04, 0.08, 0.15])
    ap.add_argument("--rot", type=int, default=4)
    a = ap.parse_args()
    r = RockRenderer()

    # ground-truth convergence: subdiv 7 vs 8
    r.set_rock(RockParams(seed=23), 0.08, subdivs=(7, 8))
    rng = np.random.default_rng(5)
    conv = []
    for _ in range(3):
        R3 = rand_rot(rng)
        g7, g8 = (r.coverage(Method("disp", subdiv=s), R3, RES, HALF) for s in (7, 8))
        conv.append(metrics(g7, g8, 0.08))
    conv = average(conv)
    print("GT sd7 vs sd8:", conv)

    out = dict(gpu=r.info, res=RES, half=HALF, gt_convergence=conv, amps={})
    for amp in a.amps:
        cands = list(candidates(amp))
        calib = run_set(r, [11], amp, a.rot, 100, cands)
        chosen = {}
        for key, (m, met) in calib.items():
            fam = m.label
            if fam.startswith(("carve_blue", "carve_luma", "carve_depth")):
                # two calibrations per family: best position, and amount of bumpiness closest to truth
                for crit, score in (("pos", met["xor"]), ("rough", abs(np.log(max(met["rough"], 1e-6))) + met["xor"])):
                    k = f"{fam}|{crit}"
                    if k not in chosen or score < chosen[k][1]:
                        chosen[k] = (m, score)
            else:
                chosen[fam] = (m, 0.0)
        final = [m for m, _ in chosen.values()] + [Method("disp", subdiv=7)]
        chosen["disp_sd7"] = (Method("disp", subdiv=7), 0.0)
        test = run_set(r, [23, 37], amp, a.rot, 200, final)
        rows = []
        for name, (m, _) in sorted(chosen.items()):
            met = test[(m.label, m.theta, m.inflate, m.gain)][1]
            rows.append(dict(key=name, label=m.label, theta=m.theta, inflate=m.inflate, rim=m.rim,
                             subdiv=m.subdiv, gain=m.gain, **met))
            print(f"amp {amp}: {name:22s} θ={m.theta:<6} k={m.inflate:<6} " +
                  " ".join(f"{k}={v:.3f}" for k, v in met.items()))
        out["amps"][str(amp)] = rows
    (ROOT / "results" / "rock_quality.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str),
                                                        encoding="utf-8")
    figure(r)
    figure_depth(r)
    print("wrote results/rock_quality.json")


def figure(r: RockRenderer, amp=0.08):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    data = json.loads((ROOT / "results" / "rock_quality.json").read_text(encoding="utf-8"))
    rows = {row["key"]: row for row in data["amps"][str(amp)]}
    pick = lambda k: Method(rows[k]["label"].replace("_rim", ""), theta=rows[k]["theta"],
                            inflate=rows[k]["inflate"], rim=rows[k]["rim"], subdiv=rows[k]["subdiv"])
    show = [("매끈한 저폴리 (현재)", Method("smooth")),
            ("노멀 깎기: 파란 채널, 림 띠", pick("carve_blue_rim|rough")),
            ("노멀 깎기: RGB 밝기 (원안 그대로)", pick("carve_luma|pos")),
            ("높이맵 깎기", Method("carve_height")),
            ("저폴리 정점만 변위 sd3 (1280 삼각형, 원본과 같음)", Method("disp", subdiv=3))]
    r.set_rock(RockParams(seed=23), amp)
    R3 = rand_rot(np.random.default_rng(200))
    gt = r.coverage(Method("disp", subdiv=7), R3, RES, HALF)
    fig, ax = plt.subplots(2, 3, figsize=(14, 9))
    ax = ax.ravel()
    ax[0].imshow(gt, cmap="gray_r", vmin=0, vmax=1.6)
    ax[0].set_title("정답: 변위된 돌의 그림자 (광원 시점)")
    for i, (title, m) in enumerate(show):
        mm = r.coverage(m, R3, RES, HALF)
        img = np.ones((RES, RES, 3))
        img[gt & mm] = (0.35, 0.35, 0.35)
        img[gt & ~mm] = (0.13, 0.36, 0.78)      # missing shadow (light leaks)
        img[~gt & mm] = (0.80, 0.22, 0.16)      # extra shadow
        x = metrics(mm, gt, amp)
        ax[i + 1].imshow(img)
        ax[i + 1].set_title(f"{title}\nXOR {x['xor']:.3f} · 거칠기비 {x['rough']:.2f} · 위치상관 {x['corr']:+.2f}", fontsize=10)
    for x in ax:
        x.set_xticks([])
        x.set_yticks([])
    fig.suptitle(f"광원 시점 그림자 윤곽 (진폭 a = {amp}). 회색 = 일치, 파랑 = 정답보다 빛이 샘, 빨강 = 정답보다 그림자가 더 큼",
                 fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(ROOT / "docs" / "figures" / "fig11_rock_silhouette.png", dpi=90)


def pick_row(row):
    name = row["label"].replace("_rim", "")
    return Method(name, theta=row["theta"], inflate=row["inflate"], rim=row["rim"], subdiv=row["subdiv"],
                  gain=row.get("gain", 0.0))


def figure_depth(r: RockRenderer, amp=0.08):
    """Normal carving variants side by side: threshold vs darkness->depth (local / outline sample)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    data = json.loads((ROOT / "results" / "rock_quality.json").read_text(encoding="utf-8"))
    rows = {row["key"]: row for row in data["amps"][str(amp)]}
    show = [("임계치 깎기 (파란 채널, 림 띠, 거칠기 맞춤)", pick_row(rows["carve_blue_rim|rough"])),
            ("어두움→깊이, 픽셀 위치의 노멀 (거칠기 맞춤)", pick_row(rows["carve_depth|rough"])),
            ("어두움→깊이, 테두리 지점의 노멀 (거칠기 맞춤)", pick_row(rows["carve_depth_rim|rough"])),
            ("높이맵 깎기 (참고)", Method("carve_height"))]
    r.set_rock(RockParams(seed=23), amp)
    R3 = rand_rot(np.random.default_rng(200))
    gt = r.coverage(Method("disp", subdiv=7), R3, RES, HALF)
    c0 = RES // 2
    crop = (slice(c0 - 470, c0 + 470), slice(c0 - 470, c0 + 470))
    fig, ax = plt.subplots(2, 4, figsize=(17, 9))
    for i, (title, m) in enumerate(show):
        mm = r.coverage(m, R3, RES, HALF)
        img = np.ones((RES, RES, 3))
        img[gt & mm] = (0.35, 0.35, 0.35)
        img[gt & ~mm] = (0.13, 0.36, 0.78)
        img[~gt & mm] = (0.80, 0.22, 0.16)
        x = metrics(mm, gt, amp)
        ax[0, i].imshow(img[crop])
        ax[0, i].set_title(f"{title}\nXOR {x['xor']:.3f} · 거칠기비 {x['rough']:.2f} · 위치상관 {x['corr']:+.2f}\n"
                           f"고주파비 {x['band_high']:.1f} · 광선당 끊김 {x['breaks']:.3f}", fontsize=9.5)
        z = (slice(c0 - 400, c0 - 160), slice(c0 - 400, c0 - 160))
        ax[1, i].imshow(img[z], interpolation="nearest")
        ax[1, i].set_title("왼쪽 위 테두리 확대", fontsize=9)
    for x in ax.ravel():
        x.set_xticks([])
        x.set_yticks([])
    fig.suptitle(f"노멀 깎기 개선안 2 (어두움 → 테두리에서의 깎는 깊이), 진폭 a = {amp}, 평가용 돌 seed 23. "
                 "회색 = 일치, 파랑 = 정답보다 빛이 샘, 빨강 = 정답보다 그림자가 큼", fontsize=11, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(ROOT / "docs" / "figures" / "fig13_depth_carve.png", dpi=80)


if __name__ == "__main__":
    import sys
    if "--figure-only" in sys.argv:
        rr = RockRenderer()
        figure(rr)
        figure_depth(rr)
    else:
        main()
