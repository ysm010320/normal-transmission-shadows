# Normal-image Transmission Shadows (NTS)

저폴리 + 노멀맵 에셋의 캐스트 섀도를 자연스럽게 만드는 방법을 연구하는 저장소입니다. 절차적 돌 생성기,
GPU(wgpu) 품질·비용 측정, 브라우저 인터랙티브 뷰어, 화이트페이퍼가 들어 있습니다.

> **문제:** 매끈한 저폴리 구에 돌 노멀맵을 씌우면 셰이딩은 울퉁불퉁한데 그림자는 매끈한 원이다.
>
> **아이디어:** 모델을 광원 쪽으로 투영해 얻은 노멀 이미지에서 임계치보다 어두운 부분은 빛이 통과하게(그림자에서
> 깎아 내게) 해서, 그림자 윤곽에 노멀맵과 어울리는 요철을 만든다.

**결론과 실무 가이드 (먼저 읽기):** [`docs/conclusion.md`](docs/conclusion.md) · **화이트페이퍼:** [`docs/whitepaper.md`](docs/whitepaper.md) · **돌 그림자 결과:** [`results/rock_results.md`](results/rock_results.md)

![돌 그림자 윤곽 비교](docs/figures/fig11_rock_silhouette.png)

## 한눈에 보는 결론 (불투명 돌, 화이트페이퍼 제1부)

진폭 a = 0.08, 보정에 쓰지 않은 돌로 평가, 섀도 패스 시간은 RTX 3050에서 돌 900개, 2048² × 4 캐스케이드.

| 방식 | 위치 오차 XOR ↓ | 요철 위치 상관 ↑ | 섀도 패스 |
|---|---:|---:|---:|
| 매끈한 저폴리 (현재) | 0.038 | 0.00 | 0.86 ms |
| 노멀 깎기: RGB 밝기 (원안 그대로) | 0.186 (안쪽 구멍 11%) | 0.04 | 1.20 ms |
| 노멀 깎기: 파란 채널 + 테두리 띠 + 부풀림 | 0.097 | 0.27 | 0.91 ms |
| 노멀 깎기: 어두움 → 깎는 깊이 (픽셀 / 테두리 지점의 노멀) | 0.085 / 0.169 | 0.28 / 0.03 | 0.90 / 0.90 ms |
| 높이맵 깎기 | 0.037 | 0.74 | 0.95 ms |
| 저폴리 정점을 높이로 변위 (삼각형 수 그대로) | 0.014 | 0.93 | 0.84 ms |
| 변위 메시 64배 분할 | 0.000 | 1.00 | 53.9 ms |

| 질문 | 답 |
|---|---|
| 원안(RGB 밝기 임계치)이 되나? | 안 된다. 밝기는 초록(광원 공간 y) 쪽으로 치우쳐 한쪽만 깎고, 불투명 돌에 있을 수 없는 안쪽 구멍을 낸다. |
| 파란 채널로 바꾸면? | 테두리 띠로 제한하고 부풀리면 요철의 **양**은 정답과 맞출 수 있다. 하지만 **위치**는 맞지 않고(상관 0.27) 결이 너무 잘다. 노멀은 높이의 기울기라서 어두운 곳이 움푹한 곳이 아니기 때문이다. |
| 어두운 정도를 "깎는 깊이"로 바꾸면 지저분함이 사라지나? | 노멀을 픽셀 위치에서 읽으면 거의 그대로다(부스러기 −9%). 광선이 윤곽을 스치는 지점에서 읽으면 부스러기는 96% 사라지지만 요철 위치가 정답과 무관해진다(상관 0.03). 노멀만으로는 얼마나 깊게 깎을지 알 수 없다 (화이트페이퍼 §A5.1). |
| 비용은 적절한가? | 캐스케이드 1개에서는 차이가 없다. 4096² × 4에서는 섀도 패스가 +41%(파란 채널), ×2.7(RGB 밝기)까지 는다. 섀도 패스에 프래그먼트 셰이더와 discard가 붙기 때문이다. 고분할 변위 메시(×4–×65)보다는 훨씬 싸다. |
| 더 나은 방법은? | 높이맵이 있으면 **저폴리 섀도 메시의 정점을 높이로 밀어내는 것**이 같은 비용에 가장 정확했다. |
| 구가 아닌 모양에서도 같은가? | 타원체, 둥근 상자, 기둥, 오목한 땅콩형, 구멍 있는 토러스에서도 순위는 같았다. 정점 변위 sd3가 모든 모양에서 가장 정확했고(상관 0.78–0.92), 노멀 깎기는 모든 모양에서 매끈한 그림자보다 위치 오차가 컸다(상관 0.21–0.40). 높이맵 깎기의 "한 번 조회" 근사는 둥근 모양에서는 유지됐지만(상관 0.74–0.78), 평평한 면과 모서리가 있는 상자·기둥에서는 무너졌다(0.38, 0.46). [`results/shape_results.md`](results/shape_results.md), 화이트페이퍼 §A10 |
| 그럼 원안은 쓸모없나? | 노멀맵만 있는 에셋에서 "매끈한 그림자보다 그럴듯해 보이게" 하는 스타일 효과로는 쓸 수 있다. 사람 눈에 어느 쪽이 자연스러운지는 아직 평가하지 않았다. |

반투명 재질로 확장한 결과(화이트페이퍼 제2부)는 [`results/results.md`](results/results.md)와 [`results/gpu_timing.md`](results/gpu_timing.md)에 있습니다.
볼록한 반투명 부위에서는 광원 공간 n·l이 두께를 나타내고($d = 2R\,n\cdot l$), 이를 깊이 섀도맵에서 복원하면 2-패스 두께맵보다
섀도 패스가 36–52% 짧았습니다.

## 구조

```
src/nts/            시뮬레이션 패키지
  rock.py           절차적 돌 높이장, 노멀/높이 큐브맵 굽기, 변위 메시 (제1부)
  shapes.py         구가 아닌 기본 모양 5종 (타원체·둥근 상자·기둥·땅콩형·토러스), 3D 공간 돌 무늬 (제1부 §A10)
  geometry.py       변위 구/타원체 캐스터, 범프 필드, 노멀맵 법선 (제2부)
  light.py          직교 방향광, 섀도 패스 (깊이·광원 공간 노멀 이미지)
  groundtruth.py    상세 형상 레이마칭 → Beer–Lambert 기준 투과율
  transmission.py   추정기 A/B/C/C2/D, 깊이 기울기 n·l, 영역 마스크 합성
  imageops.py       PCF, 블러, RMSE/SSIM/디테일 지표
  render.py         검증용 레이캐스트 렌더러
experiments/        제2부 CPU 시뮬레이션 (run_experiments.py, figures.py, cost_model.py)
gpu/                실제 GPU 구현과 측정 (wgpu-py, Vulkan/D3D12)
  rock_gpu.py       돌 섀도 패스: 매끈 / 노멀 깎기 / 높이 깎기 / 변위 메시
  rock_eval.py      돌 그림자 윤곽 품질 (보정/평가 분리) → results/rock_quality.json, 그림 11
  rock_bench.py     돌 900개 섀도 패스 GPU 시간 → results/rock_cost.json
  rock_report.py    품질 + 비용 표·그림 → results/rock_results.md, 그림 12
  shape_gpu.py      일반 모양 섀도 패스 (광선 방향 곡률로 만든 접촉구, 구에서는 rock_gpu.py와 같음)
  shape_eval.py     모양별 품질 → results/shape_quality.json, 그림 14
  shape_bench.py    모양별 비용 → results/shape_cost.json
  shape_report.py   → results/shape_results.md, 그림 15
  nts_gpu.py, shaders.py, validate.py, bench.py, report.py   제2부 반투명 경로
viewer/index.html   브라우저 WebGPU 인터랙티브 뷰어 (돌 모드 + 반투명 모드)
shaders/nts_shadow.glsl  제2부 레퍼런스 GLSL
docs/conclusion.md       결론과 실무 가이드 (제1부를 짧게 정리, 에셋 상황별 권장 방법)
docs/whitepaper.md       화이트페이퍼 (제1부 불투명 돌, 제2부 반투명 확장)
tests/                   돌 생성기, 수식, GPU 경로 검증
```

## 실행

```bash
pip install -e ".[dev,gpu]"
```

```bash
pytest
```

돌 그림자 (제1부). GPU 측정 중에는 게임 등 GPU를 쓰는 다른 프로그램과 뷰어를 끄세요.

```bash
python gpu/rock_eval.py
```

```bash
python gpu/rock_bench.py
```

```bash
python gpu/rock_report.py
```

`rock_eval.py`는 약 3분, `rock_bench.py`는 RTX 3050 기준 약 3분 걸립니다.

구가 아닌 모양 (제1부 §A10). `shape_eval.py`는 약 9분, `shape_bench.py`는 약 15분 걸립니다(첫 실행은 텍스처 굽기에 모양당 20–30초 더).

```bash
python gpu/shape_eval.py
```

```bash
python gpu/shape_bench.py
```

```bash
python gpu/shape_report.py
```

반투명 확장 (제2부):

```bash
python experiments/run_experiments.py
```

```bash
python gpu/validate.py
```

```bash
python gpu/bench.py
```

```bash
python gpu/report.py
```

`run_experiments.py`는 CPU에서 약 2–3분 걸립니다 (`--quick`이면 약 30초, 단 `results/`와 `docs/figures/`를 덮어씁니다).
`bench.py` 전체 스윕은 약 4분, `--quick`은 파일을 쓰지 않고 2개 구성만 출력합니다.

## 인터랙티브 뷰어

파라미터를 직접 조절하면서 보는 WebGPU 페이지입니다 (Chrome/Edge 최신 버전). 저장소 루트에서 서버를 띄웁니다.

```bash
python -m http.server 8123 --bind 127.0.0.1
```

그다음 브라우저에서 `http://localhost:8123/viewer/`를 엽니다.

- **돌 모드 (기본):** 돌 하나 / 돌 군집. 기본 모양(구, 길쭉한 타원체, 둥근 상자, 기둥, 땅콩형)을 고릅니다. 매끈한 저폴리, 노멀 깎기(파란 채널 / RGB 밝기 / 어두움→깊이 두 가지 / 테두리 지점 임계치), 높이맵 깎기, 변위 메시를 좌우로 비교합니다. 토러스는 Python 측정에만 있습니다.
  진폭, 임계치 θ, 테두리 띠 제한, 부풀림 k, 깊이 배율 G, 변위 메시 분할, 돌 무늬(seed·덩어리 수·균열·잔물결)를 조절합니다.
  "정답(고분할 변위) 그림자와 차이" 보기에서 빛이 새는 곳(파랑)과 그림자가 더 큰 곳(빨강)을 봅니다.
- **반투명 모드:** Opaque / Const τ / 2-패스 두께 / NTS 깊이 경로, σ·ρ·τ, 해석해 대비 오차 보기.
- 흰 선을 끌어 분할 위치를 바꾸고, 드래그로 카메라를 돌리고, 휠로 줌합니다.
- 셰이더 논리는 `gpu/rock_gpu.py`, `gpu/shaders.py`와 같습니다. WGSL을 복제했으므로 한쪽을 고치면 다른 쪽도 고쳐야 합니다.
  브라우저의 돌 생성기는 같은 식이지만 난수열이 달라 같은 seed라도 모양이 다릅니다.
- 화면의 GPU 시간은 브라우저가 타임스탬프를 양자화하므로 참고용입니다.

## 상태

- [x] 원래 목적(불투명 노멀맵 물체) 기준 재평가: 절차적 돌, 품질(보정/평가 분리), 비용 실측 (화이트페이퍼 제1부)
- [x] 인터랙티브 뷰어 (돌 모드, 반투명 모드)
- [x] 반투명 확장: 수식, CPU 시뮬레이션, GPU 실측 (제2부)
- [ ] 사용자 평가: 어느 그림자가 더 자연스러워 보이는가 (A/B)
- [ ] 실제 스캔 돌 에셋(높이맵·노멀맵 쌍)으로 재평가
- [ ] 섀도 패스 정점 셰이더에서 높이맵 변위 구현과 비용 측정
- [ ] 제2부 GPU 스윕 재측정 (첫 측정 때 백그라운드 게임이 GPU를 썼을 가능성, 제2부 §6.4 주석)
- [x] 선행 연구 1차 조사: 웹 검색, 주로 초록 ([`docs/related_work.md`](docs/related_work.md))
- [x] 선행 연구 2차: 핵심 논문 본문, Google Patents 표본 4개 질의 (높이 기반 캐스트 섀도 윤곽에는 2005년 선례 있음)
- [ ] 남은 문헌: Google Patents 추가 질의(요청 제한으로 미실행), 일본 특허, Generalized Displacement Maps·Shell Maps 본문
- [x] 노멀 깎기 개선안 "어두움 → 깎는 깊이" 측정 (화이트페이퍼 §A5.1)
- [ ] 노멀 → 높이 적분 전처리 후 높이 기반 방식 적용 (노멀만 있는 에셋용)
- [x] 개선안 1만(테두리 지점 노멀 임계치) 측정, 구가 아닌 모양 5종으로 확장 (화이트페이퍼 §A10)
- [x] 선행 연구 3차: Prism POM, VDM, GPU Gems, Unreal Shadow Pass Switch, Google Patents 438건 전체, KIPRIS 126건
- [ ] 모양별 비용 재측정 (이번 측정 중 안드로이드 에뮬레이터가 GPU 사용, §A10.3), 일반 모양 셰이더가 구 전용보다 비싼 원인 분리
- [ ] 평평한 면이 있는 모양에서 높이맵 깎기 개선 (광선을 따라 2–4번 조회)
