"""Tables + figure from results/gpu_timing.json.

    python gpu/report.py   # -> results/gpu_timing.md, docs/figures/fig10_gpu_timing.png
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
METHODS = ("opaque", "const", "thick2p", "nts_depth")
LABEL = {"opaque": "Opaque", "const": "Const τ", "thick2p": "Thick 2-pass", "nts_depth": "NTS depth"}
COLOR = {"opaque": "#2a78d6", "const": "#eb6834", "thick2p": "#1baf7a", "nts_depth": "#eda100"}


def med(row, m, k):
    return row["timing"][m][k]["median"]


def pct(a, b):
    return 100.0 * (a / b - 1.0)


def fmt_tris(n):
    return f"{n / 1e6:.2f}M" if n >= 1e6 else f"{n / 1e3:.0f}k"


def table(rows):
    out = ["| 형상 (캐스터 삼각형) | 섀도맵 | 캐스케이드 | 섀도 패스 ms: Opaque | Const τ | Thick 2-pass | NTS depth "
           "| NTS vs Thick | 라이팅 ms: Opaque | Const τ | Thick 2-pass | NTS depth | NTS vs Opaque | NTS vs Const |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        sh = {m: med(r, m, "shadow_span") for m in METHODS}
        li = {m: med(r, m, "lighting") for m in METHODS}
        out.append(
            f"| {r['scene']} sd{r['subdiv']} ({fmt_tris(r['caster_tris'])}) | {r['res']}² | {r['cascades']} | "
            + " | ".join(f"{sh[m]:.3f}" for m in METHODS)
            + f" | **{pct(sh['nts_depth'], sh['thick2p']):+.0f}%** | "
            + " | ".join(f"{li[m]:.3f}" for m in METHODS)
            + f" | **{pct(li['nts_depth'], li['opaque']):+.0f}%** | {pct(li['nts_depth'], li['const']):+.0f}% |")
    return out


def main():
    data = json.loads((ROOT / "results" / "gpu_timing.json").read_text(encoding="utf-8"))
    env, rows, mem = data["env"], data["results"], data["memory"]
    vol = [r for r in rows if r["scene"] == "volumetric"]
    fol = [r for r in rows if r["scene"] == "foliage"]

    # summary statistics
    sh_red = np.array([pct(med(r, "nts_depth", "shadow_span"), med(r, "thick2p", "shadow_span")) for r in rows])
    li_op = np.array([pct(med(r, "nts_depth", "lighting"), med(r, "opaque", "lighting")) for r in rows])
    li_op_abs = np.array([(med(r, "nts_depth", "lighting") - med(r, "opaque", "lighting")) * 1e3 for r in rows])
    li_c = np.array([pct(med(r, "nts_depth", "lighting"), med(r, "const", "lighting")) for r in rows])
    li_th = np.array([pct(med(r, "nts_depth", "lighting"), med(r, "thick2p", "lighting")) for r in rows])
    # control: const and nts_depth run the *identical* shadow pass
    ctrl = np.array([pct(med(r, "nts_depth", "shadow_span"), med(r, "const", "shadow_span")) for r in rows])
    st_vs_op = np.array([pct(med(r, "const", "shadow_span"), med(r, "opaque", "shadow_span")) for r in rows])
    gb = np.array([[med(r, m, "gbuffer") for m in METHODS] for r in rows])

    L = ["# GPU 실측 결과 (자동 생성: `python gpu/bench.py` → `python gpu/report.py`)", "",
         "## 측정 환경", "",
         f"- GPU: {env['gpu']} (드라이버 {env['driver']}), API: {env['backend']} via wgpu-py {env['wgpu']}",
         f"- OS: {env['os']}, Python {env['python']}, 측정 일시 {env['date']}",
         f"- 화면 {env['screen'][0]}×{env['screen'][1]}, 구성마다 4방식 × {env['rounds']}라운드 × {env['frames_per_round']}프레임"
         f" (라운드마다 방식 순서를 섞고 섀도 타깃 재할당, 라운드마다 워밍업 {env['warmup']}프레임). 표의 값은 프레임별 중앙값.",
         "- 시간: 렌더 패스마다 begin/end GPU 타임스탬프 (Vulkan timestampPeriod = 1 ns). "
         "섀도 패스 = 첫 섀도 패스 시작부터 마지막 섀도 패스 끝까지 (2-패스 두께는 캐스케이드당 패스 2개 포함).",
         "- GPU 클럭은 고정하지 않았다 (관리자 권한 필요). 구성별 SM 클럭·온도는 `gpu_timing.json`의 `smi_before/after`에 있다.",
         "- 프레임의 약 20%는 패스 시간이 중앙값의 약 2배다 (모든 방식, G-버퍼 패스에도 나타남, 배치 위치와 무관). "
         "같은 GPU가 Windows 데스크톱 출력도 맡고 있어서 생기는 간섭으로 추정한다 (미확인). 그래서 평균 대신 중앙값으로 비교한다. "
         "p10/p90은 json에 있다.",
         "- 장면: `volumetric` = 볼륨형 타원체 1600개 (80% 반투명, 20% 불투명), `foliage` = 얇은 잎 타원체 1600개 (전부 반투명). "
         "icosphere subdiv 2/3/4 = 인스턴스당 320/1280/5120 삼각형. 컬링 없이 캐스케이드마다 모든 캐스터를 그린다 (정점 부하 최악 조건).",
         "- 라이팅 패스: 풀스크린 디퍼드 패스 하나, PCF 3×3 (탭마다 `textureLoad`), 셰이딩은 램버트 한 줄뿐이다. "
         "실제 엔진의 라이팅 패스보다 훨씬 가볍기 때문에 **상대 증가율(%)은 실제보다 크게 나온다.** 절대 증가량(µs)을 함께 볼 것.",
         "- 정확도: `results/gpu_validation.md` (해석해 대비, 네 경로 모두 구현 검증).", "",
         "## 요약", "",
         f"- **섀도 패스, NTS 깊이 경로 vs 2-패스 두께:** 중앙값 {np.median(sh_red):+.0f}% "
         f"(범위 {sh_red.min():+.0f}% … {sh_red.max():+.0f}%, {len(rows)}개 구성). "
         f"−30% 이상 단축한 구성: {(sh_red <= -30).sum()}/{len(rows)}.",
         f"- **라이팅 패스, NTS 깊이 경로 vs Opaque:** 중앙값 {np.median(li_op):+.0f}% "
         f"(범위 {li_op.min():+.0f}% … {li_op.max():+.0f}%), 절대량 중앙값 {np.median(li_op_abs):+.0f} µs. "
         f"+3% 이하인 구성: {(li_op <= 3).sum()}/{len(rows)}.",
         f"- 라이팅 패스, NTS vs Const τ: 중앙값 {np.median(li_c):+.0f}%; NTS vs 2-패스 두께: 중앙값 {np.median(li_th):+.0f}%.",
         f"- 대조군 (Const τ와 NTS는 섀도 패스가 동일): 섀도 패스 차이 중앙값 {np.median(ctrl):+.1f}%, "
         f"절댓값 최대 {np.abs(ctrl).max():.1f}% → 이 정도가 측정 노이즈다.",
         f"- 스텐실 추가 비용 (D32S8 vs D32, Const τ vs Opaque 섀도 패스): 중앙값 {np.median(st_vs_op):+.1f}% "
         f"(범위 {st_vs_op.min():+.1f}% … {st_vs_op.max():+.1f}%).",
         f"- G-버퍼 패스 (모든 방식 동일): 방식 간 중앙값 최대 차이 {np.median((gb.max(1) - gb.min(1)) / gb.min(1) * 100):.1f}%.",
         "", "## 볼륨형 장면 (NTS 적용 대상)", ""]
    L += table(vol)
    L += ["", "## 판형 장면 (NTS 부적합 사례, 시간만 비교)", "",
          "판형에서는 NTS 화질이 상수 τ보다 나쁘다 (화이트페이퍼 §5.1). 여기서는 비용만 비교한다.", ""]
    L += table(fol)
    if mem:
        L += ["", "## 섀도 타깃 VRAM (nvidia-smi `memory.used` 차이, MiB, 3회 중앙값)", "",
              "이론값은 논리적 최소 크기다 (D32 = 4 B, S8 = 1 B/텍셀). 드라이버가 실제로 잡는 크기는 정렬·압축 메타데이터 때문에 다를 수 있다. "
              "\"변화 없음\"은 할당 전후 `memory.used`가 그대로였다는 뜻이다. 이미 잡혀 있던 메모리 풀에서 할당된 것으로 보이며, "
              "이 방법으로는 크기를 잴 수 없었다는 의미이지 0 MiB라는 뜻이 아니다.", "",
              "| 섀도맵 | 캐스케이드 | Opaque (D32) | Const τ / NTS (D32S8) | Thick 2-pass (D32S8 + D32) | NTS − Opaque | Thick − NTS |",
              "|---:|---:|---:|---:|---:|---:|---:|"]
        for e in mem:
            mm = {m: e["measured"][m]["median_mib"] for m in METHODS}
            th = e["theoretical_mib"]
            if all(v == 0 for v in mm.values()):
                L.append(f"| {e['res']}² | {e['cascades']} | 변화 없음 (이론 {th['opaque']:.0f}) | 변화 없음 "
                         f"(이론 {th['nts_depth']:.0f}) | 변화 없음 (이론 {th['thick2p']:.0f}) | 측정 불가 | 측정 불가 |")
                continue
            L.append(f"| {e['res']}² | {e['cascades']} | {mm['opaque']:.0f} (이론 {th['opaque']:.0f}) | "
                     f"{mm['const']:.0f} / {mm['nts_depth']:.0f} (이론 {th['nts_depth']:.0f}) | "
                     f"{mm['thick2p']:.0f} (이론 {th['thick2p']:.0f}) | {mm['nts_depth'] - mm['opaque']:+.0f} | "
                     f"{mm['thick2p'] - mm['nts_depth']:+.0f} |")
    (ROOT / "results" / "gpu_timing.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote results/gpu_timing.md")

    # ---------------- figure: two panels, each with its own single y-axis
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Malgun Gothic", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    sel = [r for r in vol if r["res"] == 2048 and r["cascades"] == 4]
    sel.sort(key=lambda r: r["caster_tris"])
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    x = np.arange(len(sel))
    w = 0.2
    for ax, key, title in ((axes[0], "shadow_span", "섀도 패스 (ms)"), (axes[1], "lighting", "라이팅 패스 (ms)")):
        for i, m in enumerate(METHODS):
            v = [med(r, m, key) for r in sel]
            lo = [med(r, m, key) - r["timing"][m][key]["p10"] for r in sel]
            hi = [r["timing"][m][key]["p90"] - med(r, m, key) for r in sel]
            ax.bar(x + (i - 1.5) * w, v, w * 0.9, color=COLOR[m], label=LABEL[m],
                   yerr=[lo, hi], error_kw=dict(lw=0.8, capsize=2, ecolor="#52514e"))
        ax.set_xticks(x, [f"{fmt_tris(r['caster_tris'])} 삼각형\n(×4 캐스케이드)" for r in sel])
        ax.set_title(title, loc="left", fontsize=11)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e4e3df", lw=0.8)
        ax.set_axisbelow(True)
    axes[0].legend(frameon=False, ncol=4, loc="upper left", fontsize=9)
    fig.suptitle(f"볼륨형 장면, 섀도맵 2048² × 4, 화면 2560×1440 — {env['gpu']} ({env['backend']}). 막대 = 중앙값, 오차 막대 = p10–p90",
                 fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    out = ROOT / "docs" / "figures" / "fig10_gpu_timing.png"
    fig.savefig(out, dpi=110)
    print("wrote", out)


if __name__ == "__main__":
    main()
