"""Shadow-outline quality of the carve techniques on general shapes (light-space coverage).

Same protocol as rock_eval.py (calibrate θ / k / G on detail seed 11, evaluate on seeds 23
and 37, 4 random orientations each, amplitude 0.08), on every shape in nts.shapes plus the
original sphere rock ("sphere_dir").

The sphere-only metrics measured the outline along radial rays from the centre.  Here the
rays are the outward normals of the *base* shape's shadow outline (traced from the shadow of
the undisplaced high-res shape), which reduces to the radial rays for a sphere:

  xor     |method XOR truth| / |truth|
  holes   truth pixels uncovered by the method that lie deeper than a inside the base outline
          (square erosion, so slightly conservative) / |truth|
  rough   std of the outline offset along the normals, method / truth (mean offset removed per loop)
  corr    correlation of that offset with the truth's
  breaks  extra covered runs per normal line (speckle count; the truth's own value is disp_sd7)
  band_*  outline-offset energy per spatial band, method / truth; bands are the sphere's
          2–7 / 8–31 / 32–127 bumps per revolution expressed per unit length

Normal lines extend W = 0.3 units each way and are cut halfway to any other part of the
base shadow (torus hole, concave waist), so the far side is never mistaken for the outline.

    python gpu/shape_eval.py            # ~15 min -> results/shape_quality.json, docs/figures/fig14_shapes.png
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from rock_eval import rand_rot
from shape_gpu import Method, ShapeRenderer

ROOT = Path(__file__).resolve().parents[1]
RES, HALF = 1024, 1.45
W_UNITS = 0.3
PX = RES / (2 * HALF)                        # pixels per object unit
BANDS = {"low": (2, 8), "mid": (8, 32), "high": (32, 128)}   # per 2π units of outline length
SHAPES = ["sphere_dir", "sphere", "ellipsoid", "block", "column", "peanut", "torus"]
NAMES = {"sphere_dir": "구 돌 (기존 돌, 방향 기반 무늬)", "sphere": "구", "ellipsoid": "길쭉한 타원체",
         "block": "둥근 상자", "column": "기둥", "peanut": "땅콩형 (오목)", "torus": "토러스 (구멍)"}


def shape_args(name):
    return ("sphere", "dir") if name == "sphere_dir" else (name, "solid")


# ---- outline tracing on the base shadow ---------------------------------------------------
def trace_loops(B):
    """Closed boundary loops of a boolean mask as (K, 2) arrays of pixel-corner coordinates (x, y)."""
    P = np.pad(B, 1)
    ins = P[1:-1, 1:-1]
    H, W = B.shape
    edges = []
    y, x = np.nonzero(ins & ~P[:-2, 1:-1])
    edges.append(np.stack([x, y, x + 1, y], 1))           # top: left → right
    y, x = np.nonzero(ins & ~P[1:-1, 2:])
    edges.append(np.stack([x + 1, y, x + 1, y + 1], 1))   # right: down
    y, x = np.nonzero(ins & ~P[2:, 1:-1])
    edges.append(np.stack([x + 1, y + 1, x, y + 1], 1))   # bottom: right → left
    y, x = np.nonzero(ins & ~P[1:-1, :-2])
    edges.append(np.stack([x, y + 1, x, y], 1))           # left: up
    E = np.concatenate(edges)
    start = E[:, 0] * (H + 2) + E[:, 1]
    end = E[:, 2] * (H + 2) + E[:, 3]
    out = {}
    for i, s in enumerate(start):
        out.setdefault(int(s), []).append(i)
    used = np.zeros(len(E), bool)
    loops = []
    for i0 in range(len(E)):
        if used[i0]:
            continue
        pts, i = [], i0
        while not used[i]:
            used[i] = True
            pts.append(E[i, :2])
            nxt = [j for j in out.get(int(end[i]), []) if not used[j]]
            if not nxt:
                break
            i = nxt[0]
        if len(pts) > 60:
            loops.append(np.array(pts, float))
    return loops


def resample_loop(L, step=1.5, smooth=7):
    k = np.ones(smooth) / smooth
    Ls = np.stack([np.convolve(np.concatenate([L[-smooth:, j], L[:, j], L[:smooth, j]]), k, "same")[smooth:-smooth]
                   for j in range(2)], 1)
    seg = np.linalg.norm(np.diff(np.vstack([Ls, Ls[:1]]), axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    n = max(16, int(s[-1] / step))
    t = np.linspace(0, s[-1], n, endpoint=False)
    closed = np.vstack([Ls, Ls[:1]])
    return np.stack([np.interp(t, s, closed[:, j]) for j in range(2)], 1), s[-1] / n


class Outline:
    """Normal lines of the base shadow outline (computed once per shape × orientation)."""

    def __init__(self, B):
        self.B = B
        offs = np.arange(-W_UNITS * PX, W_UNITS * PX + 0.25, 0.5)
        self.offs = offs / PX
        X, Y, V, self.loop_id, self.ds = [], [], [], [], []
        for li, L in enumerate(trace_loops(B)):
            P, ds = resample_loop(L)
            T = np.roll(P, -1, 0) - np.roll(P, 1, 0)
            T /= np.linalg.norm(T, axis=1, keepdims=True)
            Nrm = np.stack([T[:, 1], -T[:, 0]], 1)
            probe = P + 3 * Nrm
            xi = np.clip(np.round(probe[:, 0] - 0.5).astype(int), 0, RES - 1)
            yi = np.clip(np.round(probe[:, 1] - 0.5).astype(int), 0, RES - 1)
            if B[yi, xi].mean() > 0.5:
                Nrm = -Nrm
            pts = P[:, None, :] + offs[None, :, None] * Nrm[:, None, :]
            xi = np.clip(np.floor(pts[..., 0]).astype(int), 0, RES - 1)
            yi = np.clip(np.floor(pts[..., 1]).astype(int), 0, RES - 1)
            inb = B[yi, xi]
            mid = len(offs) // 2
            valid = np.ones_like(inb)
            # outward: stop halfway to where the base shadow starts again
            outw = inb[:, mid:]
            left = np.argmax(~outw, 1)
            after = np.where(np.arange(outw.shape[1])[None] > left[:, None], outw, False)
            has = after.any(1)
            re = np.where(has, np.argmax(after, 1), outw.shape[1])
            cut = mid + (left + re) // 2
            valid &= np.arange(len(offs))[None] < np.where(has, cut, len(offs))[:, None]
            # inward: stop halfway to where the base shadow ends (thin parts)
            inw = inb[:, :mid + 1][:, ::-1]
            first_in = np.argmax(inw, 1)
            after = np.where(np.arange(inw.shape[1])[None] > first_in[:, None], ~inw, False)
            has = after.any(1)
            ex = np.where(has, np.argmax(after, 1), inw.shape[1])
            cut = mid - (first_in + ex) // 2
            valid &= np.arange(len(offs))[None] > np.where(has, cut, -1)[:, None]
            X.append(xi), Y.append(yi), V.append(valid)
            self.loop_id.append(np.full(len(P), li))
            self.ds.append(ds / PX)
        self.X, self.Y, self.V = np.vstack(X), np.vstack(Y), np.vstack(V)
        self.loop_id = np.concatenate(self.loop_id)
        self.n_loops = len(self.ds)

    def offset(self, mask):
        cov = mask[self.Y, self.X] & self.V
        idx = np.arange(cov.shape[1])[None]
        last = np.where(cov.any(1), np.max(np.where(cov, idx, -1), 1), np.argmax(self.V, 1))
        runs = (cov[:, 1:] & ~cov[:, :-1]).sum(1) + cov[:, 0]
        return self.offs[last], np.maximum(runs - 1, 0)

    def deviations(self, e):
        d = e.copy()
        for li in range(self.n_loops):
            sel = self.loop_id == li
            d[sel] -= d[sel].mean()
        return d

    def band_energy(self, dev):
        out = {k: 0.0 for k in BANDS}
        for li in range(self.n_loops):
            x = dev[self.loop_id == li]
            F = np.abs(np.fft.rfft(x)) ** 2
            f = np.fft.rfftfreq(len(x), self.ds[li]) * 2 * np.pi     # bumps per 2π units
            for k, (a, b) in BANDS.items():
                out[k] += F[(f >= a) & (f < b)].sum()
        return out


def erode(B, r):
    """Square erosion with half-width r pixels (cumulative sums)."""
    P = np.pad(B.astype(np.int32), r + 1)
    C = P.cumsum(0).cumsum(1)
    n = 2 * r + 1
    S = C[n:, n:] - C[:-n, n:] - C[n:, :-n] + C[:-n, :-n]
    return S[:B.shape[0], :B.shape[1]] == n * n


class Truth:
    def __init__(self, gt, B, amp):
        self.gt, self.ol = gt, Outline(B)
        self.deep = erode(B, int(np.ceil(amp * PX)))
        e, br = self.ol.offset(gt)
        self.dev = self.ol.deviations(e)
        self.bands = self.ol.band_energy(self.dev)


def metrics(m, T: Truth):
    e, br = T.ol.offset(m)
    dm = T.ol.deviations(e)
    bands = T.ol.band_energy(dm)
    out = dict(xor=float((m ^ T.gt).sum() / T.gt.sum()),
               holes=float((T.gt & ~m & T.deep).sum() / T.gt.sum()),
               rough=float(dm.std() / T.dev.std()),
               corr=float(np.corrcoef(T.dev, dm)[0, 1]) if dm.std() > 0 else 0.0,
               breaks=float(br.mean()))
    for k in BANDS:
        out["band_" + k] = float(bands[k] / T.bands[k])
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
        for th in np.arange(0.40, 0.701, 0.05):
            for g in (0.5, 1.0, 2.0, 4.0):
                for k in (0.0, 0.5 * amp, amp):
                    yield Method("carve_depth", theta=round(float(th), 3), inflate=round(k, 4), rim=rim, gain=g)
    for th in np.arange(0.40, 0.701, 0.025):
        for k in (0.0, 0.5 * amp, amp):
            yield Method("carve_rimthr", theta=round(float(th), 3), inflate=round(k, 4), rim=True)


def key_of(m):
    return (m.label, m.theta, m.inflate, m.gain)


def run_set(r: ShapeRenderer, shape, seeds, amp, n_rot, rot_seed, methods):
    name, field = shape_args(shape)
    rng = np.random.default_rng(rot_seed)
    res = {}
    for seed in seeds:
        r.set_asset(name, seed, amp, field)
        for _ in range(n_rot):
            R3 = rand_rot(rng)
            T = Truth(r.coverage(Method("disp", subdiv=7), R3, RES, HALF),
                      r.coverage(Method("base_hi"), R3, RES, HALF), amp)
            for m in methods:
                res.setdefault(key_of(m), (m, []))[1].append(metrics(r.coverage(m, R3, RES, HALF), T))
    return {k: (m, average(v)) for k, (m, v) in res.items()}


def calibrate_and_test(r, shape, amp, n_rot):
    calib = run_set(r, shape, [11], amp, n_rot, 100, list(candidates(amp)))
    chosen = {}
    for key, (m, met) in calib.items():
        fam = m.label
        if fam.startswith(("carve_blue", "carve_luma", "carve_depth", "carve_rimthr")):
            for crit, score in (("pos", met["xor"]), ("rough", abs(np.log(max(met["rough"], 1e-6))) + met["xor"])):
                k = f"{fam}|{crit}"
                if k not in chosen or score < chosen[k][1]:
                    chosen[k] = (m, score)
        else:
            chosen[fam] = (m, 0.0)
    chosen["disp_sd7"] = (Method("disp", subdiv=7), 0.0)
    final = {key_of(m): m for m, _ in chosen.values()}
    test = run_set(r, shape, [23, 37], amp, n_rot, 200, list(final.values()))
    rows = []
    for name, (m, _) in sorted(chosen.items()):
        met = test[key_of(m)][1]
        rows.append(dict(key=name, label=m.label, name=m.name, theta=m.theta, inflate=m.inflate, rim=m.rim,
                         subdiv=m.subdiv, gain=m.gain, **met))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--amp", type=float, default=0.08)
    ap.add_argument("--rot", type=int, default=4)
    ap.add_argument("--shapes", nargs="+", default=SHAPES)
    a = ap.parse_args()
    r = ShapeRenderer()
    path = ROOT / "results" / "shape_quality.json"
    out = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    out.update(gpu=r.info, res=RES, half=HALF, amp=a.amp, rot=a.rot)
    out.setdefault("shapes", {})
    for shape in a.shapes:
        t0 = time.time()
        rows = calibrate_and_test(r, shape, a.amp, a.rot)
        out["shapes"][shape] = rows
        for row in rows:
            print(f"{shape:10s} {row['key']:24s} θ={row['theta']:<6} k={row['inflate']:<6} G={row['gain']:<5} "
                  + " ".join(f"{k}={row[k]:.3f}" for k in ("xor", "holes", "rough", "corr", "breaks", "band_high")))
        print(f"{shape}: {time.time() - t0:.0f} s", flush=True)
        path.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    figure(r)
    print("wrote", path)


def pick(row):
    return Method(row["name"], theta=row["theta"], inflate=row["inflate"], rim=row["rim"], subdiv=row["subdiv"],
                  gain=row["gain"])


SHOW = [("매끈한 저폴리", "smooth"), ("파란 채널 임계치\n(픽셀 노멀, 림 띠)", "carve_blue_rim|rough"),
        ("어두움→깊이\n(픽셀 노멀)", "carve_depth|rough"), ("어두움→깊이\n(테두리 지점 노멀)", "carve_depth_rim|rough"),
        ("1번만: 테두리 지점\n노멀 임계치", "carve_rimthr|rough"), ("높이맵 깎기", "carve_height"),
        ("정점 변위 sd3", "disp_sd3")]


def figure(r: ShapeRenderer, amp=0.08):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    data = json.loads((ROOT / "results" / "shape_quality.json").read_text(encoding="utf-8"))
    shapes = [s for s in SHAPES if s in data["shapes"] and s != "sphere"]
    fig, ax = plt.subplots(len(shapes), len(SHOW) + 1, figsize=(2.3 * (len(SHOW) + 1), 2.45 * len(shapes)))
    ax = np.atleast_2d(ax)
    for i, shape in enumerate(shapes):
        rows = {row["key"]: row for row in data["shapes"][shape]}
        name, field = shape_args(shape)
        r.set_asset(name, 23, amp, field)
        R3 = rand_rot(np.random.default_rng(200))
        gt = r.coverage(Method("disp", subdiv=7), R3, RES, HALF)
        ys, xs = np.nonzero(gt)
        pad = 12
        crop = (slice(max(ys.min() - pad, 0), ys.max() + pad), slice(max(xs.min() - pad, 0), xs.max() + pad))
        ax[i, 0].imshow(gt[crop], cmap="gray_r", vmin=0, vmax=1.6)
        ax[i, 0].set_ylabel(NAMES[shape], fontsize=9)
        if i == 0:
            ax[i, 0].set_title("정답 그림자", fontsize=9)
        for j, (title, key) in enumerate(SHOW):
            mm = r.coverage(pick(rows[key]), R3, RES, HALF)
            img = np.ones(gt.shape + (3,))
            img[gt & mm] = (0.35, 0.35, 0.35)
            img[gt & ~mm] = (0.13, 0.36, 0.78)
            img[~gt & mm] = (0.80, 0.22, 0.16)
            ax[i, j + 1].imshow(img[crop], interpolation="nearest")
            row = rows[key]
            ax[i, j + 1].set_xlabel(f"XOR {row['xor']:.3f} · 상관 {row['corr']:+.2f}\n끊김 {row['breaks']:.2f}", fontsize=8)
            if i == 0:
                ax[i, j + 1].set_title(title, fontsize=9)
    for x in ax.ravel():
        x.set_xticks([])
        x.set_yticks([])
    fig.suptitle(f"모양별 광원 시점 그림자 윤곽 (진폭 a = {amp}, 평가용 무늬 seed 23, 수치는 평가 세트 평균). "
                 "회색 = 일치, 파랑 = 빛이 샘, 빨강 = 그림자가 더 큼", fontsize=10, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(ROOT / "docs" / "figures" / "fig14_shapes.png", dpi=80)


if __name__ == "__main__":
    import sys
    if "--figure-only" in sys.argv:
        figure(ShapeRenderer())
    else:
        main()
