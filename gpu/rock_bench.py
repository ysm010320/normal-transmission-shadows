"""Shadow-pass cost of the opaque-rock techniques on a field of 900 rocks.

Every rock is the same low-poly asset (icosphere subdiv 3, 1280 tris) + normal map; the
displaced LODs are what a "real geometry" shadow proxy would cost.  Methods run in
interleaved rounds (shuffled order) and the median per-frame GPU time of the whole shadow
pass (all cascades) is reported.

    python gpu/rock_bench.py        # ~3 min -> results/rock_cost.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import random
from pathlib import Path

import numpy as np
import wgpu

from bench import smi
from nts.rock import RockParams
from rock_gpu import Method, RockRenderer

ROOT = Path(__file__).resolve().parents[1]


def calibrated(amp=0.08):
    """θ / k chosen by rock_eval.py (falls back to fixed values if it has not been run)."""
    p = ROOT / "results" / "rock_quality.json"
    out = {"carve_blue_rim": Method("carve_blue", theta=0.45, rim=True),
           "carve_luma": Method("carve_luma", theta=0.45),
           "carve_depth": Method("carve_depth", theta=0.6, gain=1.0),
           "carve_depth_rim": Method("carve_depth", theta=0.6, gain=1.0, rim=True)}
    if p.exists():
        rows = {r["key"]: r for r in json.loads(p.read_text(encoding="utf-8"))["amps"][str(amp)]}
        for key, name in (("carve_blue_rim|rough", "carve_blue_rim"), ("carve_luma|pos", "carve_luma"),
                          ("carve_depth|rough", "carve_depth"), ("carve_depth_rim|rough", "carve_depth_rim")):
            if key in rows:
                r = rows[key]
                out[name] = Method(r["label"].replace("_rim", ""), theta=r["theta"], inflate=r["inflate"], rim=r["rim"],
                                   gain=r.get("gain", 0.0))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--frames", type=int, default=40)
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    amp = 0.08
    r = RockRenderer()
    r.set_rock(RockParams(seed=23), amp, subdivs=(3, 4, 5, 6))
    r.set_cluster(30)
    cal = calibrated(amp)
    methods = [Method("smooth"), cal["carve_blue_rim"], cal["carve_luma"], cal["carve_depth"], cal["carve_depth_rim"],
               Method("carve_height")] + \
              [Method("disp", subdiv=s) for s in (3, 4, 5, 6)]
    configs = [(2048, 4)] if a.quick else [(res, c) for res in (1024, 2048, 4096) for c in (1, 4)]
    rng = random.Random(0)
    env = dict(gpu=r.info.get("device"), driver=r.info.get("description"), backend=r.info.get("backend_type"),
               wgpu=wgpu.__version__, os=platform.platform(), date=dt.datetime.now().isoformat(timespec="seconds"),
               rocks=r.n_cluster, amplitude=amp, rounds=a.rounds, frames=a.frames, smi_start=smi())
    rows = []
    for res, nc in configs:
        acc = {m.label: [] for m in methods}
        for _ in range(a.rounds):
            order = methods[:]
            rng.shuffle(order)
            for m in order:
                r.configure_cluster_shadows(m, res, nc)
                acc[m.label].extend(r.time_shadow(a.frames).tolist())
        row = dict(res=res, cascades=nc, smi=smi(), methods={})
        for m in methods:
            t = np.array(acc[m.label])
            mesh = r.mesh_for(m)
            row["methods"][m.label] = dict(median=float(np.median(t)), p10=float(np.percentile(t, 10)),
                                           p90=float(np.percentile(t, 90)), tris_per_rock=mesh["tris"],
                                           mesh_bytes=mesh["bytes"], theta=m.theta, inflate=m.inflate, gain=m.gain)
        rows.append(row)
        print(f"{res}² c{nc}: " + " ".join(f"{k}={v['median']:.3f}" for k, v in row["methods"].items()))
    if a.quick:
        return
    out = dict(env=env, cube_bytes=r.cube_bytes, rows=rows)
    (ROOT / "results" / "rock_cost.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote results/rock_cost.json")


if __name__ == "__main__":
    main()
