"""GPU timing sweep for Opaque / Constant tau / Thickness 2-pass / NTS depth path.

Per config the four methods run in interleaved rounds (order shuffled per round, shadow
targets re-allocated each round) so that clock/thermal drift does not favour one method.
Times come from per-pass GPU timestamps (begin/end of every render pass).

    python gpu/bench.py                 # full sweep (~4 min on an RTX 3050) -> results/gpu_timing.{json,md}
    python gpu/bench.py --quick         # small sweep, prints only (no files written)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import random
import subprocess
from pathlib import Path

import numpy as np
import wgpu

from nts_gpu import METHODS, Renderer, make_scene, split_times

ROOT = Path(__file__).resolve().parents[1]
LABEL = {"opaque": "Opaque", "const": "Const τ", "thick2p": "Thick 2-pass", "nts_depth": "NTS depth"}


def smi(fields="clocks.sm,clocks.mem,temperature.gpu,power.draw,pstate,memory.used"):
    try:
        out = subprocess.run(["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout.strip().splitlines()[0]
        return dict(zip(fields.split(","), [x.strip() for x in out.split(",")]))
    except Exception as e:  # pragma: no cover
        return {"error": str(e)}


def stats(x):
    x = np.asarray(x, float)
    return dict(median=float(np.median(x)), p10=float(np.percentile(x, 10)),
                p90=float(np.percentile(x, 90)), mean=float(x.mean()), n=int(x.size))


def run_config(r: Renderer, res, n_casc, rounds, frames, warmup, rng):
    acc = {m: {k: [] for k in ("shadow_span", "shadow_sum", "gbuffer", "lighting", "frame")} for m in METHODS}
    for _ in range(rounds):
        order = list(METHODS)
        rng.shuffle(order)
        for m in order:
            r.configure_shadows(m, res, n_casc)
            ts = r.time_frames(frames, warmup=warmup)
            for k, v in split_times(ts, m, n_casc).items():
                acc[m][k].extend(v.tolist())
    r.release_shadows()
    return {m: {k: stats(v) for k, v in d.items()} for m, d in acc.items()}


def measure_memory(r: Renderer, res, n_casc, repeats=3):
    """VRAM delta (nvidia-smi, MiB) of allocating + clearing the shadow targets of each method."""
    outm = {}
    for m in METHODS:
        deltas = []
        for _ in range(repeats):
            r.release_shadows()
            r.finish()
            before = float(smi("memory.used")["memory.used"])
            r.configure_shadows(m, res, n_casc)
            r.time_frames(1, warmup=1)      # touch every target
            r.finish()
            after = float(smi("memory.used")["memory.used"])
            deltas.append(after - before)
        r.release_shadows()
        r.finish()
        outm[m] = dict(median_mib=float(np.median(deltas)), all=deltas)
    return outm


def theoretical_mib(method, res, n_casc):
    b = {"opaque": 4, "const": 5, "nts_depth": 5, "thick2p": 9}[method]   # D32 = 4 B, +S8 = 1 B, +2nd D32
    return b * res * res * n_casc / 2 ** 20


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--frames", type=int, default=60)
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--width", type=int, default=2560)
    ap.add_argument("--height", type=int, default=1440)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rng = random.Random(a.seed)

    if a.quick:
        configs = [("volumetric", 3, 2048, 4), ("foliage", 3, 2048, 4)]
        a.rounds, a.frames = 2, 30
    else:
        configs = [("volumetric", s, res, c) for s in (2, 3, 4) for res in (1024, 2048, 4096) for c in (1, 2, 4)]
        configs += [("foliage", 3, res, c) for res in (1024, 2048, 4096) for c in (1, 4)]

    r = Renderer()
    env = dict(gpu=r.info.get("device"), driver=r.info.get("description"), backend=r.info.get("backend_type"),
               wgpu=wgpu.__version__, os=platform.platform(), python=platform.python_version(),
               date=dt.datetime.now().isoformat(timespec="seconds"), screen=[a.width, a.height],
               rounds=a.rounds, frames_per_round=a.frames, warmup=a.warmup, smi_start=smi())
    print(env)
    results = []
    loaded = None
    for scene_name, subdiv, res, n_casc in configs:
        if loaded != (scene_name, subdiv):
            scene = make_scene(scene_name, subdiv=subdiv)
            r.load_scene(scene, width=a.width, height=a.height)
            loaded = (scene_name, subdiv)
        s0 = smi()
        t = run_config(r, res, n_casc, a.rounds, a.frames, a.warmup, rng)
        s1 = smi()
        n_inst = scene.n_translucent + scene.n_opaque
        row = dict(scene=scene_name, subdiv=subdiv, res=res, cascades=n_casc,
                   tris_per_instance=r.tris_per_instance, n_translucent=scene.n_translucent,
                   n_opaque=scene.n_opaque, caster_tris=n_inst * r.tris_per_instance,
                   translucent_tris=scene.n_translucent * r.tris_per_instance,
                   timing=t, smi_before=s0, smi_after=s1)
        results.append(row)
        sh = {m: t[m]["shadow_span"]["median"] for m in METHODS}
        li = {m: t[m]["lighting"]["median"] for m in METHODS}
        print(f"{scene_name:10s} sd{subdiv} {res:5d}² c{n_casc}  shadow " +
              " ".join(f"{m}={sh[m]:.3f}" for m in METHODS) + "  | light " +
              " ".join(f"{m}={li[m]:.3f}" for m in METHODS) + f"  | SM clk {s0.get('clocks.sm')}→{s1.get('clocks.sm')}"
              f" T {s0.get('temperature.gpu')}→{s1.get('temperature.gpu')}")

    mem = []
    if not a.quick:
        r.load_scene(make_scene("volumetric", subdiv=2), width=a.width, height=a.height)
        for res in (1024, 2048, 4096):
            for c in (1, 4):
                mm = measure_memory(r, res, c)
                mem.append(dict(res=res, cascades=c, measured=mm,
                                theoretical_mib={m: theoretical_mib(m, res, c) for m in METHODS}))
                print("mem", res, c, {m: mm[m]["median_mib"] for m in METHODS})
    env["smi_end"] = smi()
    if a.quick:
        return
    (ROOT / "results" / "gpu_timing.json").write_text(
        json.dumps(dict(env=env, results=results, memory=mem), indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote results/gpu_timing.json  (run gpu/report.py for tables and figure)")


if __name__ == "__main__":
    main()
