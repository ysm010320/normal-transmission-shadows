"""Combine rock quality (rock_eval.py) and cost (rock_bench.py) into one report.

    python gpu/rock_report.py   # -> results/rock_results.md, docs/figures/fig12_rock_cost_quality.png
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
NAMES = {
    "smooth": "매끈한 저폴리 (현재 방식)",
    "carve_blue_rim": "노멀 깎기: 파란 채널, 림 띠 제한",
    "carve_blue": "노멀 깎기: 파란 채널",
    "carve_luma": "노멀 깎기: RGB 밝기 (원안 그대로)",
    "carve_luma_rim": "노멀 깎기: RGB 밝기, 림 띠 제한",
    "carve_depth": "노멀 어두움→깊이 깎기 (픽셀 위치의 노멀)",
    "carve_depth_rim": "노멀 어두움→깊이 깎기 (테두리 지점의 노멀)",
    "carve_height": "높이맵 깎기 (부풀린 프록시)",
    "disp_sd3": "변위 메시 sd3 (1,280 삼각형 = 원본과 같음)",
    "disp_sd4": "변위 메시 sd4 (5,120)",
    "disp_sd5": "변위 메시 sd5 (20,480)",
    "disp_sd6": "변위 메시 sd6 (81,920)",
    "disp_sd7": "정답 자신 (변위 메시 sd7, 끊김 기준값)",
}
COLOR = {"smooth": "#2a78d6", "carve_blue_rim": "#eb6834", "carve_luma": "#e87ba4", "carve_height": "#1baf7a",
         "carve_depth": "#c69a12", "carve_depth_rim": "#8a5a00",
         "disp": "#6250d6"}


def main():
    q = json.loads((ROOT / "results" / "rock_quality.json").read_text(encoding="utf-8"))
    c = json.loads((ROOT / "results" / "rock_cost.json").read_text(encoding="utf-8"))
    env = c["env"]
    L = ["# 불투명 노멀맵 돌의 그림자: 품질과 비용 (자동 생성: `gpu/rock_eval.py`, `gpu/rock_bench.py` → `gpu/rock_report.py`)", "",
         "## 설정", "",
         "- 원래 문제: 매끈한 저폴리 구(icosphere subdiv 3, 1,280 삼각형)에 돌 노멀맵을 씌우면 셰이딩은 울퉁불퉁하지만 그림자는 매끈하다.",
         "- 돌 높이장 h: `src/nts/rock.py` (도메인 왜곡 구면 보로노이 덩어리 + 균열 + 잔물결, max|h| = 1). "
         "노멀맵·높이맵은 같은 h에서 큐브맵(면당 512²)으로 굽고, **정답은 h로 실제 변위한 고분할 메시(subdiv 7, 327,680 삼각형)의 그림자**다.",
         f"- 정답 수렴: subdiv 7 vs 8 XOR {q['gt_convergence']['xor']:.5f}.",
         "- 품질: 광원 시점 섀도맵 커버리지(1024², 돌 반지름 = 394 텍셀). 파라미터(θ, k)는 seed 11 돌로 보정하고 seed 23·37 돌 × 무작위 방향 4개씩으로 평가.",
         "- 품질 지표: XOR = 정답과 다른 면적 / 정답 면적 (위치 정확도), 구멍 = 테두리 띠보다 안쪽에서 빛이 새는 면적 (불투명 돌에서는 항상 0이어야 함), "
         "거칠기비 = 윤곽 반지름 요동의 표준편차 / 정답 (1 = 같은 양의 울퉁불퉁함), 위치상관 = 윤곽 요동과 정답의 상관 (1 = 같은 자리에 같은 모양), "
         "고주파비 = 한 바퀴에 32–127개 주기 요동의 에너지 / 정답 (1보다 크면 자글자글함), "
         "광선당 끊김 = 중심에서 바깥으로 가는 광선이 그림자를 만났다가 벗어났다 다시 만나는 횟수의 평균 (부스러기·섬·구멍의 수, 정답 자신의 값이 기준).",
         "- 노멀 깎기 보정은 두 가지: **위치 최적**(XOR 최소)과 **거칠기 맞춤**(|log 거칠기비| + XOR 최소).",
         f"- 비용: 돌 {env['rocks']}개 군집 (모두 같은 에셋, 무작위 회전·크기), 섀도 패스 전체 GPU 시간 중앙값, "
         f"{env['gpu']} / {env['backend']} / 드라이버 {env['driver']}, {env['rounds']}라운드 × {env['frames']}프레임, 방식 순서 섞음.",
         "", "## 품질 (평가 세트, 진폭별)", ""]
    for amp, rows in q["amps"].items():
        L += [f"### 진폭 a = {amp} (최대 변위 / 반지름)", "",
              "| 방식 | 보정 | θ | k | G | XOR ↓ | 구멍 ↓ | 거칠기비 (→1) | 위치상관 ↑ | 고주파비 (→1) | 광선당 끊김 |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        order = ["smooth", "carve_luma|pos", "carve_luma_rim|pos", "carve_blue|pos", "carve_blue|rough",
                 "carve_blue_rim|pos", "carve_blue_rim|rough", "carve_depth|pos", "carve_depth|rough",
                 "carve_depth_rim|pos", "carve_depth_rim|rough", "carve_height", "disp_sd3", "disp_sd4", "disp_sd5", "disp_sd6", "disp_sd7"]
        rr = {r["key"]: r for r in rows}
        for k in order:
            if k not in rr:
                continue
            r = rr[k]
            fam, crit = (k.split("|") + [""])[:2]
            crit = {"pos": "위치 최적", "rough": "거칠기 맞춤", "": "—"}[crit]
            L.append(f"| {NAMES.get(fam, fam)} | {crit} | {r['theta']:g} | {r['inflate']:g} | {r.get('gain', 0):g} | "
                     f"{r['xor']:.3f} | {r['holes']:.3f} | {r['rough']:.2f} | {r['corr']:+.2f} | {r['band_high']:.2f} | "
                     f"{r.get('breaks', float('nan')):.3f} |")
        L.append("")
    # cost
    labels = list(c["rows"][0]["methods"].keys())
    L += ["## 비용: 섀도 패스 GPU 시간 (ms, 중앙값)", "",
          "| 섀도맵 | 캐스케이드 | " + " | ".join(NAMES.get(k, k) for k in labels) + " |",
          "|---:|---:|" + "---:|" * len(labels)]
    for row in c["rows"]:
        L.append(f"| {row['res']}² | {row['cascades']} | " +
                 " | ".join(f"{row['methods'][k]['median']:.3f}" for k in labels) + " |")
    L += ["", "매끈한 저폴리 대비 배율:", "",
          "| 섀도맵 | 캐스케이드 | " + " | ".join(NAMES.get(k, k) for k in labels) + " |",
          "|---:|---:|" + "---:|" * len(labels)]
    for row in c["rows"]:
        base = row["methods"]["smooth"]["median"]
        L.append(f"| {row['res']}² | {row['cascades']} | " +
                 " | ".join(f"×{row['methods'][k]['median'] / base:.2f}" for k in labels) + " |")
    m0 = c["rows"][0]["methods"]
    L += ["", "## 메모리 (에셋 하나당)", "",
          f"- 노멀+높이 큐브맵 (rgba16f, 면당 512²): {c['cube_bytes'] / 2**20:.1f} MiB. 노멀맵은 셰이딩에 이미 있으므로 높이맵 깎기의 추가분은 "
          f"높이 채널 하나(r16: {c['cube_bytes'] / 4 / 2**20:.1f} MiB)다.",
          "- 섀도 프록시 메시 (위치 float32 + 인덱스 uint32): " +
          ", ".join(f"{NAMES.get(k, k).split(' (')[0]} {m0[k]['mesh_bytes'] / 1024:.0f} KiB" for k in labels if k.startswith("disp")) +
          f"; 원본 저폴리 {m0['smooth']['mesh_bytes'] / 1024:.0f} KiB."]
    (ROOT / "results" / "rock_results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote results/rock_results.md")

    # figure: two panels, quality vs cost (2048² × 4), each with one y-axis
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    rr = {r["key"]: r for r in q["amps"]["0.08"]}
    cost = next(r for r in c["rows"] if r["res"] == 2048 and r["cascades"] == 4)["methods"]
    pts = [("smooth", "smooth", "매끈한 저폴리"), ("carve_blue_rim|rough", "carve_blue_rim", "노멀 깎기 (파란, 림)"),
           ("carve_luma|pos", "carve_luma", "노멀 깎기 (RGB 밝기)"), ("carve_depth|rough", "carve_depth", "어두움→깊이 (픽셀)"),
           ("carve_depth_rim|rough", "carve_depth_rim", "어두움→깊이 (테두리)"), ("carve_height", "carve_height", "높이맵 깎기")]
    pts += [(f"disp_sd{s}", f"disp_sd{s}", f"변위 sd{s}") for s in (3, 4, 5, 6)]
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.4))
    for qa, ca, lab in pts:
        if qa not in rr or ca not in cost:
            continue
        col = COLOR["disp"] if ca.startswith("disp") else COLOR[ca]
        x = cost[ca]["median"]
        for a_, key in ((ax[0], "xor"), (ax[1], "corr")):
            a_.scatter([x], [rr[qa][key]], s=50, color=col, edgecolor="white", linewidth=1.5, zorder=3)
            off = {("carve_height", "xor"): (8, -12), ("carve_height", "corr"): (8, -12),
                   ("carve_luma", "corr"): (8, -12), ("carve_blue_rim", "corr"): (8, -14),
                   ("carve_depth", "corr"): (8, 6), ("carve_depth_rim", "corr"): (8, 8),
                   ("smooth", "corr"): (-6, -12), ("carve_depth", "xor"): (6, -12)}.get((ca, key), (6, 4))
            a_.annotate(lab, (x, rr[qa][key]), textcoords="offset points", xytext=off, fontsize=8.5, color="#52514e",
                        ha="right" if off[0] < 0 else "left")
    for a_, title in ((ax[0], "위치 오차 XOR (낮을수록 좋음)"), (ax[1], "윤곽 요동의 위치 상관 (높을수록 좋음)")):
        a_.set_xscale("log")
        a_.set_xlabel("섀도 패스 GPU 시간 (ms, 돌 900개, 2048² × 4 캐스케이드, 로그 축)")
        a_.set_title(title, loc="left", fontsize=11)
        a_.spines[["top", "right"]].set_visible(False)
        a_.grid(color="#e4e3df", lw=0.8)
        a_.set_axisbelow(True)
    fig.suptitle(f"진폭 a = 0.08 — {env['gpu']} ({env['backend']})", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(ROOT / "docs" / "figures" / "fig12_rock_cost_quality.png", dpi=110)
    print("wrote fig12")


if __name__ == "__main__":
    main()
