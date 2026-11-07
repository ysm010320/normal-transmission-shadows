"""Figure generation for the white paper (called from run_experiments.py)."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from nts import groundtruth as gt  # noqa: E402
from nts import imageops as io  # noqa: E402
from nts import transmission as tr  # noqa: E402
from nts.geometry import normalize  # noqa: E402
from nts.render import render  # noqa: E402

import run_experiments as R  # noqa: E402

# reference categorical palette (fixed order), neutral for the "do nothing" baseline
NEUTRAL = "#8a8985"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6"]
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"

plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "figure.dpi": 150, "savefig.bbox": "tight", "savefig.facecolor": "white",
})

CHART_METHODS = ["opaque", "const", "thick2p", "B_ndl", "C_depth", "C_map"]
CHART_COLORS = dict(zip(CHART_METHODS, [NEUTRAL] + SERIES))


def _imshow(ax, img, title, cmap="gray", vmin=0, vmax=1):
    ax.imshow(img, cmap=cmap, vmin=vmin, vmax=vmax, interpolation="nearest")
    ax.set_title(title, fontsize=8, color=INK)
    ax.set_xticks([]), ax.set_yticks([])
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)


def _vis(scene, method, sigma, params):
    _, _, buf, _ = scene
    return io.pcf(R.estimate(method, buf, sigma, params), R.PCF_TAPS)


def fig_normal_image(scenes, params, out: Path, sigma=3.0):
    caster, light, buf, th = scenes[("sphere", "test")]
    rgb = tr.encode(buf.n_map)
    rgb[~buf.hit] = 0.0
    s_luma = tr.darkness_score(buf.n_map, tr.LUMA)
    s_ndl = tr.darkness_score(buf.n_map, tr.LIGHT_AXIS)
    theta_b = 0.675                                   # n·l < 0.35
    sel_b = (s_ndl < theta_b) & buf.hit
    frac = sel_b.sum() / buf.hit.sum()
    theta_a = np.quantile(s_luma[buf.hit], frac)      # same selected area for A
    sel_a = (s_luma < theta_a) & buf.hit
    T = gt.transmittance(th, sigma, R.SS)
    fig, ax = plt.subplots(1, 5, figsize=(11, 2.6))
    _imshow(ax[0], rgb, "Light-space normal image  c=(n+1)/2")
    _imshow(ax[1], np.where(buf.hit, s_luma, 1), "Score A: Rec.709 luma of c")
    _imshow(ax[2], sel_a, f"A: luma < {theta_a:.2f} ({100 * frac:.0f}% area)")
    _imshow(ax[3], sel_b, f"B: blue < {theta_b:.3f}  (n·l < 0.35)")
    _imshow(ax[4], T, f"Reference transmittance, σ={sigma:g}")
    fig.savefig(out / "fig1_normal_image.png")
    plt.close(fig)


def fig_chord_law(scenes, params, out: Path):
    fig, ax = plt.subplots(1, 3, figsize=(10.5, 3.0), sharey=False)
    u = np.linspace(0, 1, 100)
    for a, shape in zip(ax, R.SHAPES):
        _, _, buf, _ = scenes[(shape, "test")]
        m = buf.hit
        d = buf.z_back[m] - buf.z_front[m]
        ndl = buf.n_base[..., 2][m]
        idx = np.random.default_rng(0).choice(d.size, min(4000, d.size), replace=False)
        a.scatter(ndl[idx], d[idx], s=2, color=SERIES[0], alpha=0.35, linewidths=0,
                  label="base mesh texels (exact chord)")
        rho = params[f"{shape}/3.0/C_base"]["rho"]
        a.plot(u, 2 * rho * u, color=SERIES[1], lw=2, label=f"C: d = 2ρ·n·l  (ρ={rho:.2f})")
        a.set_title(shape, color=INK)
        a.set_xlabel("n·l of the light-facing surface")
        a.set_xlim(0, 1)
        a.set_ylim(0, None)
    ax[0].set_ylabel("chord thickness along light d")
    ax[0].legend(frameon=False, fontsize=7, loc="upper left")
    fig.savefig(out / "fig2_chord_law.png")
    plt.close(fig)


def fig_maps(scenes, params, out: Path, shape="pebble", sigma=3.0):
    _, _, buf, th = scenes[(shape, "test")]
    T = gt.transmittance(th, sigma, R.SS)
    cols = [("Reference", T)] + [(R.LABELS[m], _vis(scenes[(shape, "test")], m, sigma,
                                                      params[f"{shape}/{sigma}/{m}"]))
                                  for m in CHART_METHODS]
    fig, ax = plt.subplots(2, len(cols), figsize=(2.0 * len(cols), 4.3))
    for j, (name, img) in enumerate(cols):
        _imshow(ax[0, j], img, name)
        if j == 0:
            _imshow(ax[1, j], np.zeros_like(img), "|error|", cmap="magma", vmax=0.5)
        else:
            _imshow(ax[1, j], np.abs(img - T), f"|error|, rmse={io.rmse(img, T, R.eval_mask(buf, T)):.3f}",
                    cmap="magma", vmax=0.5)
    fig.suptitle(f"{shape}, σ={sigma:g}, held-out configuration (shadow-map space)", color=INK, y=1.0)
    fig.savefig(out / f"fig3_maps_{shape}.png")
    plt.close(fig)


RENDER_METHODS = ["opaque", "const", "thick2p", "C_depth", "C_map"]


def fig_render(scenes, params, out: Path, sigma=3.0):
    shapes = ["sphere", "pebble", "leaf"]
    fig, ax = plt.subplots(len(shapes), 1 + len(RENDER_METHODS), figsize=(15, 1.95 * len(shapes)))
    for i, shape in enumerate(shapes):
        caster, light, buf, th = scenes[(shape, "test")]
        T = gt.transmittance(th, sigma, R.SS)
        imgs = [("Reference (ray-marched)", T)] + [
            (R.LABELS[m], _vis(scenes[(shape, "test")], m, sigma, params[f"{shape}/{sigma}/{m}"]))
            for m in RENDER_METHODS]
        for j, (name, vis) in enumerate(imgs):
            img = render(caster, light, vis, width=360, height=250)
            ax[i, j].imshow(img)
            _imshow(ax[i, j], img, name if i == 0 else "")
        ax[i, 0].set_ylabel(shape, color=INK)
    fig.savefig(out / "fig4_render.png")
    plt.close(fig)


def fig_rmse(results, out: Path):
    rows = results["rows"]
    fig, ax = plt.subplots(1, 3, figsize=(11, 3.2), sharey=True)
    w = 0.8 / len(CHART_METHODS)
    for a, shape in zip(ax, R.SHAPES):
        for k, m in enumerate(CHART_METHODS):
            ys = [next(r["rmse_in"] for r in rows if r["shape"] == shape and r["sigma"] == s
                       and r["method"] == m) for s in R.SIGMAS]
            xs = np.arange(len(R.SIGMAS)) + (k - (len(CHART_METHODS) - 1) / 2) * w
            a.bar(xs, ys, width=w * 0.9, color=CHART_COLORS[m], label=R.LABELS[m],
                  edgecolor="white", linewidth=0.8)
        a.set_xticks(range(len(R.SIGMAS)), [f"σ={s:g}" for s in R.SIGMAS])
        a.set_title(shape, color=INK)
        a.grid(axis="x", visible=False)
    ax[0].set_ylabel("RMSE inside footprint (lower is better)")
    ax[-1].legend(frameon=False, fontsize=7, loc="upper right")
    fig.savefig(out / "fig5_rmse.png")
    plt.close(fig)


def fig_detail_tradeoff(scenes, params, out: Path, sigma=3.0):
    ks = np.linspace(0, 1, 11)
    fig, ax = plt.subplots(1, 2, figsize=(8.5, 3.0))
    for c, shape in zip(SERIES, ["sphere", "pebble"]):
        _, _, buf, th = scenes[(shape, "test")]
        T = gt.transmittance(th, sigma, R.SS)
        inner = io.erode(buf.hit, 4)
        rho = params[f"{shape}/{sigma}/C_base"]["rho"]
        e, de = [], []
        for k in ks:
            n = normalize(buf.n_base + k * (buf.n_map - buf.n_base))
            vis = io.pcf(tr.compose(buf.hit, tr.t_beer_normal(n, sigma, rho)), R.PCF_TAPS)
            e.append(io.rmse(vis, T, buf.hit))
            de.append(io.detail_energy_ratio(vis, T, inner))
        ax[0].plot(ks, e, color=c, lw=2, marker="o", ms=4, label=shape)
        ax[1].plot(ks, de, color=c, lw=2, marker="o", ms=4, label=shape)
    ax[0].set_ylabel("RMSE inside footprint")
    ax[1].set_ylabel("detail energy ratio (1 = matches reference)")
    ax[1].axhline(1.0, color=INK2, lw=1, ls="--")
    for a in ax:
        a.set_xlabel("normal-map strength k in the shadow estimate")
    ax[0].legend(frameon=False)
    fig.savefig(out / "fig6_detail_tradeoff.png")
    plt.close(fig)


def fig_mask(scenes, params, out: Path, sigma=1.0):
    caster, light, buf, _ = scenes[("sphere", "test")]
    rho = params[f"sphere/{sigma}/C_depth"]["rho"]
    ndl = tr.ndl_from_depth(buf.z_front, buf.hit, buf.texel)
    t = np.exp(-2 * sigma * rho * ndl)
    M = tr.smoothstep(-0.15, 0.15, buf.w_local[..., 0])
    fig, ax = plt.subplots(1, 3, figsize=(10, 2.6))
    _imshow(ax[0], np.where(buf.hit, 0.3 + 0.7 * M, 0), "Region mask M in light space (white = 1)")
    for a, (name, vis) in zip(ax[1:], [("No mask: whole object translucent", tr.compose(buf.hit, t)),
                                        ("T = M · T_C (rest stays opaque)", tr.compose(buf.hit, t, M))]):
        a.imshow(render(caster, light, io.pcf(vis, R.PCF_TAPS), width=360, height=250))
        _imshow(a, a.images[0].get_array(), name)
    fig.savefig(out / "fig7_region_mask.png")
    plt.close(fig)


def fig_threshold_theory(out: Path):
    """Smooth sphere, area density of μ=n·l over the shadow disk is 2μ dμ."""
    mu = np.linspace(0, 1, 4001)
    dens = 2 * mu
    thetas = np.linspace(0.01, 1, 200)
    fig, ax = plt.subplots(1, 2, figsize=(8.5, 3.0))
    for c, k in zip(SERIES, [1, 3, 8]):
        target = np.exp(-k * mu)
        taus, errs = [], []
        for th in thetas:
            sel = mu < th
            tau = np.trapezoid(target * dens * sel, mu) / max(np.trapezoid(dens * sel, mu), 1e-12)
            est = np.where(sel, tau, 0.0)
            errs.append(np.sqrt(np.trapezoid((est - target) ** 2 * dens, mu)))
            taus.append(tau)
        base = np.sqrt(np.trapezoid(target ** 2 * dens, mu))
        ax[0].plot(thetas, np.array(errs) / base, color=c, lw=2, label=f"2σR = {k}")
        ax[1].plot(thetas, taus, color=c, lw=2, label=f"2σR = {k}")
    ax[0].set_xlabel("threshold θ on n·l")
    ax[0].set_ylabel("RMSE of best step / RMSE of opaque")
    ax[1].set_xlabel("threshold θ on n·l")
    ax[1].set_ylabel("optimal transmittance τ*(θ)")
    ax[0].legend(frameon=False)
    fig.savefig(out / "fig8_threshold_theory.png")
    plt.close(fig)


def make_all(scenes, results, params, out: Path, ss: int):
    out.mkdir(parents=True, exist_ok=True)
    fig_normal_image(scenes, params, out)
    fig_chord_law(scenes, params, out)
    fig_maps(scenes, params, out, "pebble")
    fig_maps(scenes, params, out, "leaf")
    fig_render(scenes, params, out)
    fig_rmse(results, out)
    fig_detail_tradeoff(scenes, params, out)
    fig_mask(scenes, params, out)
    fig_threshold_theory(out)
    print(f"figures written to {out}")
