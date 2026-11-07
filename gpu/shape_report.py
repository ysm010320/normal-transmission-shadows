"""Combine shape quality (shape_eval.py) and cost (shape_bench.py) into one report.

    python gpu/shape_report.py   # -> results/shape_results.md, docs/figures/fig15_shapes_summary.png
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from shape_eval import NAMES as SHAPE_NAMES

ROOT = Path(__file__).resolve().parents[1]
ROWS = [("smooth", "매끈한 저폴리 (현재 방식)"),
        ("carve_luma|pos", "노멀 깎기: RGB 밝기 (원안 그대로)"),
        ("carve_blue_rim|rough", "노멀 깎기: 파란 채널, 림 띠"),
        ("carve_depth|rough", "어두움→깊이 (픽셀 위치의 노멀)"),
        ("carve_depth_rim|rough", "어두움→깊이 (테두리 지점의 노멀)"),
        ("carve_rimthr|rough", "개선안 1만: 테두리 지점 노멀 임계치 (거칠기 맞춤)"),
        ("carve_rimthr|pos", "개선안 1만: 테두리 지점 노멀 임계치 (위치 최적)"),
        ("carve_height", "높이맵 깎기 (접촉구 근사, 한 번 조회)"),
        ("disp_sd3", "정점 변위 sd3 (1,280 삼각형 = 원본과 같음)"),
        ("disp_sd4", "변위 메시 sd4 (5,120)"),
        ("disp_sd7", "정답 자신 (sd7, 끊김 기준값)")]
COST = [("smooth", "매끈"), ("carve_blue_rim", "파란 채널"), ("carve_luma", "RGB 밝기"), ("carve_depth", "깊이(픽셀)"),
        ("carve_depth_rim", "깊이(테두리)"), ("carve_rimthr", "1번만"), ("carve_height", "높이맵 깎기"),
        ("disp_sd3", "정점 변위 sd3"), ("disp_sd4", "sd4"), ("disp_sd5", "sd5"), ("disp_sd6", "sd6")]


def main():
    q = json.loads((ROOT / "results" / "shape_quality.json").read_text(encoding="utf-8"))
    cpath = ROOT / "results" / "shape_cost.json"
    c = json.loads(cpath.read_text(encoding="utf-8")) if cpath.exists() else None
    L = ["# 구가 아닌 모양에서의 그림자 윤곽: 품질과 비용 (자동 생성: `gpu/shape_eval.py`, `gpu/shape_bench.py` → `gpu/shape_report.py`)", "",
         "## 설정", "",
         "- 모양 (`src/nts/shapes.py`): " + ", ".join(SHAPE_NAMES[s] for s in q["shapes"]) + ". 모두 저폴리 1,280 삼각형.",
         "- 무늬: 구 돌(sphere_dir)은 기존 방향 기반 무늬(`src/nts/rock.py`), 나머지는 같은 식을 3D 공간에서 계산한 무늬(덩어리 크기가 모양과 무관).",
         "- 정답: 기본 곡면을 법선 방향으로 a·h만큼 민 327,680 삼각형 메시의 그림자. 진폭 a = 0.08 (물체 단위).",
         "- 셰이더: `gpu/shape_gpu.py`. 구에서 쓰던 '충돌 거리 b'를 광선 방향의 법곡률 κ로 만든 접촉구로 바꿨다. 구에서는 기존 셰이더와 같다 (픽셀 차이 0.1% 이하).",
         f"- 품질: 광원 시점 커버리지 {q['res']}², 시야 ±{q['half']}. 보정 seed 11, 평가 seed 23·37, 방향 {q['rot']}개씩.",
         "- 윤곽 지표는 기본 모양 그림자 윤곽의 바깥 법선을 따라 잰다 (구에서는 기존의 중심 방사 광선과 같다). 정의는 `gpu/shape_eval.py` 머리말.",
         ""]
    L += ["## 품질 (평가 세트)", ""]
    for shape, rows in q["shapes"].items():
        rr = {r["key"]: r for r in rows}
        L += [f"### {SHAPE_NAMES[shape]}", "",
              "| 방식 | θ | k | G | XOR ↓ | 구멍 ↓ | 거칠기비 (→1) | 위치상관 ↑ | 고주파비 (→1) | 끊김 |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for key, name in ROWS:
            if key not in rr:
                continue
            r = rr[key]
            th = f"{r['theta']:.3f}" if r["name"].startswith("carve_") and r["name"] != "carve_height" else "–"
            k = f"{r['inflate']:.2f}" if th != "–" else "–"
            g = f"{r['gain']:.1f}" if r["name"] == "carve_depth" else "–"
            L.append(f"| {name} | {th} | {k} | {g} | {r['xor']:.3f} | {r['holes']:.3f} | {r['rough']:.2f} | {r['corr']:+.2f} | "
                     f"{r['band_high']:.2f} | {r['breaks']:.3f} |")
        L.append("")
    if c:
        env = c["env"]
        L += ["## 비용 (섀도 패스 전체 GPU 시간 중앙값, ms)", "",
              f"- 물체 {env['objects']}개 군집, {env['gpu']} / {env['backend']}, {env['rounds']}라운드 × {env['frames']}프레임, 방식 순서 섞음. "
              f"측정 시작 시 GPU 상태: {env['smi_start']}.",
              "- **주의:** 이 측정 중 다른 프로그램(안드로이드 에뮬레이터)이 GPU를 13–41% 쓰고 있었다. 같은 실행 안에서의 방식 간 비교만 참고하고, 절대값은 쓰지 않는다. "
              "같은 방식을 두 번 잰 값이 ±20%까지 달랐다(기둥 2048² 재측정).", ""]
        ctl = c.get("control_sphere_shader")
        if ctl:
            m = ctl["methods"]
            L += ["- **대조군:** 같은 조건에서 바로 이어 잰 구 전용 셰이더(`gpu/rock_gpu.py`, 2048² × 4): 매끈 "
                  f"{m['smooth']:.2f} ms, 파란 채널 ×{m['carve_blue_rim'] / m['smooth']:.2f}, 높이맵 깎기 ×{m['carve_height'] / m['smooth']:.2f}, "
                  f"깊이(테두리) ×{m['carve_depth_rim'] / m['smooth']:.2f}. 일반 모양 셰이더는 구에서 같은 판정을 하는데도 매끈 대비 ×2 안팎이다. "
                  "정점 출력(보간 값 4개 vs 1개)과 정점 크기(48 vs 12바이트)가 원인으로 보이지만 확인하지 않았다.", ""]
        for res in (2048, 4096):
            L += [f"### {res}² × 4 캐스케이드", "", "| 모양 | " + " | ".join(n for _, n in COST) + " |",
                  "|---|" + "---:|" * len(COST)]
            for shape, d in c["shapes"].items():
                row = next(x for x in d["rows"] if x["res"] == res)
                base = row["methods"]["smooth"]["median"]
                cells = []
                for k, _ in COST:
                    v = row["methods"].get(k)
                    cells.append("–" if v is None else (f"{v['median']:.2f}" if k == "smooth" else f"×{v['median'] / base:.2f}"))
                L.append(f"| {SHAPE_NAMES[shape]} | " + " | ".join(cells) + " |")
            L += ["", "(매끈 열은 ms, 나머지는 같은 행의 매끈 대비 배수)", ""]
    (ROOT / "results" / "shape_results.md").write_text("\n".join(L), encoding="utf-8")
    figure(q)
    print("wrote results/shape_results.md")


def figure(q):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    shapes = [s for s in q["shapes"] if s != "sphere"]
    meths = [("smooth", "매끈한 저폴리", "#8a8a8a"), ("carve_blue_rim|rough", "노멀 깎기 (파란 채널)", "#eb6834"),
             ("carve_depth_rim|rough", "어두움→깊이 (테두리)", "#8a5a00"), ("carve_rimthr|rough", "1번만 (테두리 임계치)", "#c69a12"),
             ("carve_height", "높이맵 깎기", "#1baf7a"), ("disp_sd3", "정점 변위 sd3", "#6250d6")]
    fig, ax = plt.subplots(1, 3, figsize=(16, 4.6))
    x = np.arange(len(shapes))
    w = 0.8 / len(meths)
    for j, (key, name, col) in enumerate(meths):
        for i, (metric, title) in enumerate([("xor", "위치 오차 XOR ↓"), ("corr", "요철 위치 상관 ↑"), ("breaks", "광선당 끊김 ↓ (정답 ≈ 0)")]):
            vals = [next(r for r in q["shapes"][s] if r["key"] == key)[metric] for s in shapes]
            ax[i].bar(x + (j - len(meths) / 2 + 0.5) * w, vals, w * 0.9, color=col, label=name if i == 0 else None)
            ax[i].set_title(title, fontsize=11)
    for a in ax:
        a.set_xticks(x)
        a.set_xticklabels([SHAPE_NAMES[s].split(" (")[0] for s in shapes], fontsize=9)
        a.grid(axis="y", color="#e6e6e6")
        a.set_axisbelow(True)
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
    ax[1].axhline(0, color="#999", lw=0.8)
    fig.legend(loc="lower center", ncol=len(meths), frameon=False, fontsize=9)
    fig.suptitle("모양별 그림자 윤곽 품질 (진폭 a = 0.08, 평가 세트)", fontsize=12, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0.08, 1, 0.95))
    fig.savefig(ROOT / "docs" / "figures" / "fig15_shapes_summary.png", dpi=90)


if __name__ == "__main__":
    main()
