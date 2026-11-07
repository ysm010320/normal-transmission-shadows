"""Shadow-pass cost of the carve techniques on general shapes (900 objects, like rock_bench.py).

Each shape is one low-poly asset (1,280 triangles) + detail texture, instanced 900 times.
θ / k / G come from results/shape_quality.json (shape_eval.py).  Methods run in shuffled
interleaved rounds; the median per-frame GPU time of the whole shadow pass is reported.

    python gpu/shape_bench.py        # ~15 min -> results/shape_cost.json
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
from shape_eval import pick, shape_args
from shape_gpu import Method, ShapeRenderer

ROOT = Path(__file__).resolve().parents[1]
SHAPES = ["sphere_dir", "ellipsoid", "block", "column", "peanut", "torus"]
KEYS = ["carve_blue_rim|rough", "carve_luma|pos", "carve_depth|rough", "carve_depth_rim|rough", "carve_rimthr|rough"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--frames", type=int, default=40)
    ap.add_argument("--shapes", nargs="+", default=SHAPES)
    ap.add_argument("--merge", action="store_true", help="replace only these shapes in results/shape_cost.json")
    a = ap.parse_args()
    amp = 0.08
    q = json.loads((ROOT / "results" / "shape_quality.json").read_text(encoding="utf-8"))
    r = ShapeRenderer()
    r.set_cluster(30)
    configs = [(2048, 4), (4096, 4)]
    rng = random.Random(0)
    env = dict(gpu=r.info.get("device"), driver=r.info.get("description"), backend=r.info.get("backend_type"),
               wgpu=wgpu.__version__, os=platform.platform(), date=dt.datetime.now().isoformat(timespec="seconds"),
               objects=r.n_cluster, amplitude=amp, rounds=a.rounds, frames=a.frames, smi_start=smi())
    out = dict(env=env, shapes={})
    for shape in a.shapes:
        rows = {row["key"]: row for row in q["shapes"][shape]}
        name, field = shape_args(shape)
        r.set_asset(name, 23, amp, field, levels=(3, 4, 5, 6))
        methods = [Method("smooth")] + [pick(rows[k]) for k in KEYS] + [Method("carve_height")] + \
                  [Method("disp", subdiv=s) for s in (3, 4, 5, 6)]
        res_rows = []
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
                row["methods"][m.label] = dict(median=float(np.median(t)), p10=float(np.percentile(t, 10)),
                                               p90=float(np.percentile(t, 90)), tris_per_obj=r.mesh_for(m)["tris"])
            res_rows.append(row)
            print(f"{shape} {res}² c{nc}: " + " ".join(f"{k}={v['median']:.3f}" for k, v in row["methods"].items()),
                  flush=True)
        out["shapes"][shape] = dict(tex_bytes=r.tex_bytes, rows=res_rows)
    path = ROOT / "results" / "shape_cost.json"
    if a.merge and path.exists():          # re-measure some shapes, keep the others
        old = json.loads(path.read_text(encoding="utf-8"))
        old["shapes"].update(out["shapes"])
        old.setdefault("remeasured", []).append(dict(env=env, shapes=list(out["shapes"])))
        out = old
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote", path)


if __name__ == "__main__":
    main()
