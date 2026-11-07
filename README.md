# Normal-image Transmission Shadows (NTS)

노멀맵 모델의 캐스트 섀도를 자연스럽게 만드는 기법을 연구하는 저장소입니다. 수식, CPU 시뮬레이션, 레퍼런스
셰이더, 화이트페이퍼가 들어 있습니다.

> **아이디어:** 모델을 광원 쪽으로 투영해 얻은 노멀 이미지에서 임계치보다 어두운 부분은 빛이 투과하는 것으로
> 처리해 그림자를 자연스럽게 만든다.

**화이트페이퍼:** [`docs/whitepaper.md`](docs/whitepaper.md) · **전체 결과표:** [`results/results.md`](results/results.md)

![렌더 비교](docs/figures/fig4_render.png)

## 한눈에 보는 결론

| 질문 | 답 |
|---|---|
| 물리적으로 맞는가? | 볼록한 **볼륨형** 부위에서는 맞다. 구에서 두께는 정확히 $d = 2R\,(n\cdot l)$이다. 즉 광원 공간 노멀 이미지의 **파란 채널**이 어두울수록 얇다. |
| RGB 밝기로 판단해도 되나? | 안 된다. Rec.709 휘도는 초록(=광원 공간 y) 쪽으로 치우친 반공간을 고른다. 시뮬레이션에서 상수 불투명도와 같은 성능으로 수렴했다. |
| 임계치(계단) vs 연속식? | 같은 비용이면 $T=\exp(-2\sigma\rho\, n\cdot l)$이 낫다. 최적 계단도 불투명 대비 오차를 약 절반까지만 줄인다. |
| 노멀 버퍼가 꼭 필요한가? | 아니다. n·l은 일반 깊이 섀도맵의 기울기 $1/\sqrt{1+\lvert\nabla z\rvert^2}$로 복원된다. 섀도 패스는 그대로 둔다. |
| 노멀맵 디테일은? | 강도 1로 넣으면 오히려 오차가 커진다 (기울기≠두께). 0–0.4 정도의 아트 파라미터로 쓴다. |
| 어디에 쓰면 안 되나? | 잎·천처럼 **판형** 부위. 이 경우 $d=t/(n\cdot l)$로 경향이 반대다. |
| 성능상 이득은? | 그림자를 빠르게 만들지는 않는다. **반투명 그림자를 싸게** 만든다. 2-패스 두께맵 대비 반투명 캐스터의 광원 시점 패스 1회와 두 번째 깊이 타깃이 사라진다. 구형 부위에서는 화질이 같다. |

## 구조

```
src/nts/            시뮬레이션 패키지
  geometry.py       변위 구/타원체 캐스터, 범프 필드, 노멀맵 법선
  light.py          직교 방향광, 섀도 패스 (깊이·광원 공간 노멀 이미지)
  groundtruth.py    상세 형상 레이마칭 → Beer–Lambert 기준 투과율
  transmission.py   추정기 A/B/C/C2/D, 깊이 기울기 n·l, 영역 마스크 합성
  imageops.py       PCF, 블러, RMSE/SSIM/디테일 지표
  render.py         검증용 레이캐스트 렌더러
experiments/
  run_experiments.py  보정(calib) → 평가(test) 전체 파이프라인
  figures.py          화이트페이퍼 그림
  cost_model.py       패스·메모리·페치 수 비용 모델
shaders/nts_shadow.glsl  엔진 적용용 레퍼런스 GLSL (깊이/마스크/노멀 경로)
docs/whitepaper.md       화이트페이퍼
tests/                   수식 검증 테스트 (현 보조정리, 회전타원체 식, 깊이 기울기 등)
```

## 실행

```bash
pip install -e ".[dev]"
```

```bash
pytest
```

```bash
python experiments/run_experiments.py
```

```bash
python experiments/cost_model.py --res 2048 --cascades 4 --translucent-tris 3e5
```

`run_experiments.py`는 CPU에서 약 2–3분 걸립니다 (`--quick`이면 N=128로 약 30초). 기준해 두께는
`experiments/.cache/`에 캐시됩니다.

## 상태

- [x] 수식 정식화와 물리적 근거
- [x] CPU 시뮬레이션 (3개 형상 × 3개 재질, 보정/평가 분리)
- [x] 레퍼런스 GLSL
- [x] 화이트페이퍼 v0.1
- [ ] 실제 GPU 구현과 타이밍 측정 (화이트페이퍼 §9 계획)
- [ ] 선행 연구 정밀 조사
