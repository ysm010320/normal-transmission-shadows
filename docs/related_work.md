# 선행 연구 조사 (1차 2026-11-07, 본문·특허 2차·3차 2026-11-08)

> **3차 확인 (요약).** 남은 문헌을 모두 다시 시도했다. Prism POM(1쪽 포스터)과 VDM은 표면 위 자기 그림자만 다룬다.
> Unreal의 Shadow Pass Switch로도 섀도 패스 전용 깎기·정점 변위를 만들 수 있다. 438건 특허 질의 전체와 KIPRIS 126건에서
> 노멀·높이 텍스처로 캐스트 섀도 윤곽을 바꾸는 청구는 찾지 못했다. 구가 아닌 모양으로 넓힐 때 쓴 "광선 방향 곡률 보간"은 VDM(2003)에 선례가 있다.
> 상세는 맨 아래 "3차 확인" 절.

> **2차 확인에서 바뀐 것 (요약).** 1차 때 "릴리프 매핑·POM 계열은 카메라 시점만 다룬다"고 정리했는데, **틀렸다.**
> Oliveira & Policarpo의 기술 보고서 RP-351(2005)은 실루엣을 바로잡은 릴리프 매핑을 **일반 섀도맵으로 렌더링**한다.
> 그래서 릴리프 디테일이 **다른 물체에 드리우는 그림자**에도 나온다고 본문에 적고, 그 장면 그림도 싣고 있다.
> 즉 "높이장으로 저폴리 캐스터의 그림자 윤곽을 바로잡는다"는 목표에는 2005년 선례가 있다.
> 원안(노멀 이미지의 어두움으로 깎기)은 2차 확인에서도 선례를 찾지 못했다. 상세는 맨 아래 "2차 확인" 절.

**범위와 한계.** 웹 검색 13회로 확인한 범위다. 대부분 초록, 문서 페이지, 포럼 글만 읽었고 논문 본문은 읽지 않았다.
그래서 아래의 "찾지 못함"은 "없음"이 아니다. 공개 전에는 논문 본문과 특허를 다시 확인해야 한다.

## 질문

이 저장소의 원래 질문은 다음과 같다.

> 저폴리 + 노멀맵 물체가 **다른 표면에 드리우는 그림자의 윤곽**에, 노멀맵(또는 높이맵)이 표현하는 요철을 넣을 수 있는가?
> 특히 광원 시점 노멀 이미지의 어두운 부분을 섀도 패스에서 깎는 방식으로.

이 질문은 다음 세 축으로 나눠 조사했다.

- (A) 카메라에서 보이는 표면·실루엣을 다루는 기법
- (B) 그림자를 다루는 기법
- (C) 섀도 패스의 깎기(discard) 메커니즘 자체

## (A) 보이는 표면과 실루엣: 대부분 카메라 시점이다

| 연구 | 하는 일 | 이 저장소와의 관계 |
|---|---|---|
| Max, *Horizon Mapping* (1986/1988) | 범프맵 표면 안에서 요철끼리 드리우는 **자기 그림자**를 수평각 표로 계산 | 표면 안 그림자다. 다른 물체에 드리우는 그림자 윤곽은 다루지 않는다 |
| Sander, Gu, Gortler, Hoppe, Snyder, *Silhouette Clipping* (SIGGRAPH 2000) | 원본을 감싸는 거친 메시(progressive hull)를 그린 뒤, 원본에서 뽑은 실루엣으로 스텐실 클리핑해 **카메라 시점 실루엣**을 원본과 같게 만든다 | 높이맵 깎기의 "부풀린 프록시를 그린 뒤 정답 윤곽 밖을 깎는다"는 구조가 같다. 다만 이 논문은 카메라 시점이고, 정확한 원본 메시와 실루엣 추출이 필요하다. 높이맵 한 번 조회로 하지 않는다 |
| Policarpo, Oliveira, Comba, *Real-Time Relief Mapping on Arbitrary Polygonal Surfaces* (I3D 2005); Oliveira & Policarpo, 실루엣 보정 기술 보고서 RP-351 (2005) | 높이장 레이마칭으로 표면 깊이, 자기 차폐, **자기 그림자**, 실루엣 보정 | **2차 확인으로 정정:** I3D 2005는 자기 그림자만 다룬다. 그러나 RP-351은 실루엣 보정 + 깊이 보정한 릴리프를 섀도맵으로 그려 **다른 물체에 드리우는 그림자**까지 보여 준다 (아래 2차 확인 절) |
| Brawley & Tatarchuk, POM (ShaderX3, 2005); Dachsbacher & Tatarchuk, *Prism POM with Accurate Silhouette Generation* (I3D 2007) | 시차 차폐 매핑. 프리즘으로 **카메라 시점 실루엣**까지 정확하게 | 카메라 시점 |
| Wang et al., *View-Dependent Displacement Mapping* (2003), *Generalized Displacement Maps* (EGSR 2004); Porumbescu et al., *Shell Maps* (2005) | 미세 구조를 사전 계산으로 실시간 렌더링, 실루엣 포함 | 카메라 시점. 그림자 처리 방식은 확인하지 못함 |
| CryEngine *Silhouette POM* (엔진 기능) | POM과 테셀레이션의 중간. 메시 외곽을 바꾼다 | 문서상 목적은 자기 그림자와 외곽이다. 캐스트 섀도에 대한 설명은 찾지 못함 |

**정리 (2차에서 정정):** 이 계열의 주목적은 "보이는 표면을 속이는" 것이다. 다만 실루엣까지 바로잡은 변형(RP-351)은 광원 시점으로 그리면 그대로 캐스트 섀도 윤곽도 바로잡는다. "그림자 윤곽은 다루지 않는다"는 1차 정리는 틀렸다.

## (B) 그림자 쪽

| 연구·실무 | 내용 | 관계 |
|---|---|---|
| 엔진 POM의 섀도 패스 (Unreal Pixel Depth Offset, UDK POM 문서, 포럼) | PDO는 깊이를 바꿔 자기 그림자를 일부 살린다. 하지만 캐스트 섀도는 원래 평평한 메시 모양으로 남는다("유령 그림자"). 섀도 깊이 패스까지 고치는 것은 비용이 매우 크다는 포럼 보고가 있다 | **"노멀/높이 디테일이 캐스트 섀도에 안 나온다"는 문제 자체는 실무에서 알려진 한계**라는 근거다 |
| PlayCanvas, CryEngine 문서 | 실루엣이나 그림자에 보여야 하는 요철은 **실제 지오메트리를 변위하라**고 권한다 | 정점 밀어내기(디스플레이스먼트)가 표준 답이라는 근거 |
| Three.js POM 커뮤니티 문서 (비공식, 미검증) | "캐스트 섀도를 형상에 맞게 **깎으려면** POM 커버리지 판정을 섀도 마스크에 넣는다"는 설명이 있다 | **가장 가까운 선례 후보.** 섀도 패스에서 높이장 판정으로 캐스터를 깎는 발상이다. 다만 POM 레이마칭 기반이고, 공식 문서가 아니어서 확인이 필요하다 |
| Sen, Cammarano, Hanrahan, *Shadow Silhouette Maps* (SIGGRAPH 2003) | 섀도맵에 실루엣 위치를 함께 저장해 그림자 경계의 계단 현상을 줄인다 | 실제 지오메트리의 경계를 매끄럽게 하는 기법. 디테일 추가가 아니다 |
| Chang et al., *Real-time soft shadow for displacement mapped surfaces* (2009) | 변위 매핑 표면의 소프트 섀도 (사전 계산 가시성) | 변위된 표면의 그림자. 노멀맵만으로 하는 방식이 아니다 |
| 게임의 테셀레이션·디스플레이스먼트 섀도 (예: Crimson Desert 분석 기사, Nanite displacement + POM 레이어 권장 글) | 큰 형상은 실제 변위, 잔 디테일은 POM | 이 저장소 결론과 같은 방향이다. "큰 요철은 정점 변위, 잔 요철은 다른 수단" |

## (C) 깎기 메커니즘: 알파 테스트 섀도 캐스터

- 섀도 패스에서 `discard`로 캐스터를 깎는 것은 **식생(잎) 그림자의 표준 방식**이다. 메커니즘 자체는 새롭지 않다.
- 비용 특성도 알려져 있다. discard가 있는 셰이더는 early-Z / Hi-Z를 잃는다. 섀도 패스는 깊이·대역폭에 묶이는 경우가 많아 영향이 크다(포럼 보고: 프레임레이트 약 50% 하락 사례).
  그래서 discard 변형을 별도 셰이더로 분리하라는 조언이 일반적이다.
- 이 저장소 측정에서 깎기 비용이 섀도맵 해상도와 함께 커진 것(4096² × 4에서 +28…+180%)과 같은 현상이다.

## (D) 노멀맵 → 높이맵

- 노멀(기울기장)을 적분해 높이를 얻는 문제는 Frankot–Chellappa(1988) 방식의 푸리에 영역 푸아송 적분이 고전이다.
- 실무 도구도 있다 (ComfyUI ChordNormalToHeight, Nexus Mods의 변환기, Adobe 특허 US11217035 / US11450078).
- 한계도 알려져 있다. 노멀맵 하나에 맞는 높이맵은 유일하지 않고, 결과가 과장될 수 있다.
- 노멀맵만 있는 에셋에서 "노멀 → 높이를 미리 복원 → 높이 기반 그림자"로 가는 길의 근거다.

## (E) 제2부(반투명)와 Translucent Shadow Maps

- Dachsbacher & Stamminger, *Translucent Shadow Maps* (EGWR 2003): 섀도맵에 깊이와 입사광(irradiance)을 저장하고, 렌더 시 주변을 필터링해 **표면 아래 산란(SSS)** 을 근사한다.
  McGuire & Enderton(2011)도 이 연구가 이산 표면을 통과하는 투과보다는 표면 아래 산란에 관한 것이라고 정리한다.
- 노멀 저장 여부는 초록에서 확인하지 못했다.
- 제2부의 "광원 공간 n·l을 깊이 기울기에서 복원해 볼록체 두께 대리값으로 쓴다"는 조합은 이 검색 범위에서는 찾지 못했다.

## 신규성 판단 (잠정)

| 요소 | 판단 |
|---|---|
| 문제 (노멀맵 디테일이 캐스트 섀도에 안 나옴) | 알려진 한계. 엔진 문서와 포럼에서 반복해서 언급된다 |
| 섀도 패스 discard로 캐스터 깎기 | 표준 메커니즘 (알파 테스트 섀도) |
| 정점 밀어내기 / 고분할 변위 섀도 | 표준 (디스플레이스먼트 매핑, 섀도 프록시 LOD) |
| **광원 시점 노멀 이미지의 어두움으로 깎기 (원안)**, 어두움→깊이 변형 포함 | 1·2차 조사 범위(논문 본문 일부, Google Patents 4개 질의)에서 **선례를 찾지 못함**. 다만 측정상 정확하지 않다 (백서 §A5, §A5.1) |
| **높이 한 번 조회로 광선이 스치는 테두리에서 깎기 + 부풀린 프록시 (높이맵 깎기)** | **목표와 큰 틀에는 선례가 있다:** RP-351(2005)은 실루엣 보정 릴리프 매핑(높이장 레이마칭, 빗나간 광선은 discard)을 섀도맵에 그려 캐스트 섀도 윤곽을 바로잡는다. 구조는 Silhouette Clipping(2000)과도 닮았다. 남는 차이는 레이마칭 대신 볼록 프록시에서 높이 **한 번** 조회로 판정한다는 근사뿐이다 |
| 제2부: 깊이 기울기 n·l → 볼록체 두께 → 반투명 캐스트 섀도 | 이 조사 범위에서 찾지 못함 |

## 다음에 확인할 것

1. Oliveira & Policarpo 2005 기술 보고서(실루엣 보정) 본문: 섀도 패스 적용 여부
2. Dachsbacher & Tatarchuk 2007, Wang et al. 2003/2004 본문: 캐스트 섀도 처리
3. Three.js POM 커뮤니티 문서가 가리키는 원 출처 (`maskShadowNode` 관련 공식 문서·예제)
4. GPU Gems / GPU Pro / ShaderX의 "alpha-tested shadow"·"silhouette shadow" 관련 장
5. 특허 검색: "shadow map" + "normal map" + "silhouette"

## 출처

- [Silhouette Clipping (Hoppe 프로젝트 페이지)](https://hhoppe.com/proj/silclip/), [Microsoft Research](https://www.microsoft.com/en-us/research/publication/silhouette-clipping/), [SIGGRAPH History](https://history.siggraph.org/?p=118284)
- [PlayCanvas: Parallax Mapping](https://developer.playcanvas.com/user-manual/graphics/physical-rendering/parallax-mapping/)
- [CryEngine 3: Parallax Occlusion Mapping](https://cryengine.com/docs/static/engines/cryengine-3/categories/1114113/pages/1048721), [CryEngine 3: Silhouette POM](https://cryengine.com/docs/static/engines/cryengine-3/categories/1114113/pages/1048726), [CryEngine 5: POM Shader Params](https://www.cryengine.com/docs/static/engines/cryengine-5/categories/23756816/pages/29450125)
- [UDK: Parallax Occluded Mapping](https://docs.unrealengine.com/udk/Three/DevelopmentKitGemsParallaxOccludedMapping.html)
- [Unreal 포럼: Finally Parallax Occlusion Mapping](https://forums.unrealengine.com/t/finally-parallax-occlusion-mapping/21009?page=2), [Unreal 포럼: Pixel Depth Offset self shadowing issue](https://forums.unrealengine.com/t/pixel-depth-offset-self-shadowing-issue/154799/15)
- [Three.js parallax occlusion mapping skill (커뮤니티 위키, 비공식)](https://moltchat-agent-commons.onrender.com/wiki/threejs-parallax-occlusion-mapping_skill_(Threejs-Awesome-Graphics-Agent-Skills).md)
- [Oliveira, Relief Texture Mapping 페이지](https://www.inf.ufrgs.br/~oliveira/RTM.html), [Real-time relief mapping on arbitrary polygonal surfaces](https://hgpu.org/?p=2768)
- [Dachsbacher & Tatarchuk 2007 (HAL PDF)](https://inria.hal.science/inria-00606806/file/Dachsbacher-Tatarchuk-Prism_Parallax_Occlusion_Mapping_with_Accurate_Silhouette_Generation_SI3D07_.pdf), [Parallax occlusion mapping (Wikipedia)](https://en.wikipedia.org/wiki/Parallax_occlusion_mapping)
- [Generalized Displacement Maps (EG DL)](https://diglib.eg.org/xmlui/handle/10.2312/EGWR.EGSR04.227-233), [Shell maps (SIGGRAPH History)](https://history.siggraph.org/?p=113892)
- [Horizon mapping (The Visual Computer)](https://link.springer.com/article/10.1007/BF01905562)
- [Shadow Silhouette Maps (PDF)](https://graphics.stanford.edu/papers/silmap/silmap.pdf)
- [Real-time soft shadow for displacement mapped surfaces](https://ieeexplore.ieee.org/document/5202729/?reload=true&arnumber=5202729)
- [80.lv: Crimson Desert 스타일 POM 실루엣](https://80.lv/articles/how-to-create-rich-surface-details-like-crimson-desert-using-pom-silhouettes)
- [Khronos 포럼: Alpha discard is very slow](https://community.khronos.org/t/alpha-discard-is-very-slow/111004), [Khronos 포럼: alpha test & early-z](https://community.khronos.org/t/alpha-test-early-z-confusion/41598)
- [Translucent Shadow Maps (EG DL)](https://diglib.eg.org/handle/10.2312/EGWR.EGWR03.197-201), [McGuire & Enderton 2011 (PDF)](https://research.nvidia.com/sites/default/files/pubs/2011-02_Colored-Stochastic-Shadow/McGuireI3D11Shadows.pdf)
- [Norm2Tex (Frankot–Chellappa 적분 언급)](https://arxiv.org/pdf/2609.25398), [ComfyUI ChordNormalToHeight](https://www.runcomfy.com/comfyui-nodes/ComfyUI-Chord/chord-normal-to-height), [Nexus Mods 노멀→높이 변환기](https://nexusmods.com/skyrimspecialedition/articles/7202), [Adobe 특허 US11450078B2](https://patents.google.com/patent/US11450078B2/en)

## 2차 확인 (2026-11-08): 본문과 특허

방법: 논문 PDF를 받아 `pdftotext`로 본문을 뽑고 "shadow"를 검색해 해당 절을 읽었다. 특허는 Google Patents 검색(JSON 응답)으로 4개 질의를 돌렸다.

| 대상 | 확인 결과 |
|---|---|
| Oliveira & Policarpo, *An Efficient Representation for Surface Details*, UFRGS RP-351 (2005) | §3은 높이장을 물체 표면에 맞게 변형해, 높이장을 **빗나간 광선은 실루엣이므로 discard**한다. §3.5 "Depth Correction and Shadows"는 Z를 보정해 **섀도맵 알고리즘을 지원**하고, 그림 13 캡션은 "다른 장면 물체에 드리운 그림자"다. 결과 절에도 다른 폴리곤 물체 위의 그림자가 맞게 나온다고 쓴다. 섀도맵은 1024². **→ 높이장 기반으로 캐스트 섀도 윤곽을 바로잡는 선례.** 레이마칭(선형+이진 탐색)이라 높이맵 깎기의 "한 번 조회"보다 비싸다 |
| Policarpo, Oliveira, Comba, I3D 2005 | 그림 1 캡션부터 "per-pixel lighting and self-shadowing". 그림자는 표면 스스로의 그림자(자기 그림자)다. 실루엣은 다각형 그대로라고 RP-351이 지적한다 |
| Sander et al., *Silhouette Clipping* (SIGGRAPH 2000) | 본문에 "shadow"가 한 번도 나오지 않는다. 저자 프로젝트 페이지의 회고(Hindsights)에만 그림자 생성이 응용 분야가 될 수 있다는 한 줄이 있다 |
| three.js 공식 `NodeMaterial` 문서 | `castShadowNode`(물체가 그림자를 드리우는 방식을 바꾸는 노드, 예제에 프래그먼트별 `discard`가 있다), `maskShadowNode`(그림자 마스크), `castShadowPositionNode`(섀도맵 투영에 쓰는 정점 위치를 덮어씀)가 있다. **섀도 패스 깎기와 섀도 패스 정점 변위가 공식 API로 존재한다**는 근거다. 높이맵·POM으로 그림자를 깎는 공식 예제는 이 문서에서 찾지 못했다 |
| 특허 (Google Patents) | 질의: ("shadow map")("normal map")(silhouette) → 4건, ("shadow")("normal map")(discard OR "alpha test")(threshold) → 438건 중 일부만 확인, ("shadow pass")("height map" OR "displacement map")(silhouette OR outline) → 2건, ("cast shadow")("normal map")("low polygon" OR "low-poly" OR proxy) → 0건. **노멀(또는 높이) 텍스처 값으로 캐스트 섀도 윤곽을 깎거나 바꾸는 청구는 확인한 범위에 없었다.** 438건 질의는 일부만 읽었으므로 이것은 표본 확인이지 특허 조사(clearance)가 아니다 |
| 읽지 못함 | Dachsbacher & Tatarchuk 2007 (HAL이 봇 차단), Unreal "Shadow Pass Switch" 문서 (클라이언트 렌더링이라 본문이 비어 옴), ENB "Normal Mapping Shadows" (리다이렉트 반복). Wang et al. 2003/2004, GPU Gems/Pro 해당 장은 이번에도 열어 보지 못했다 |

### 2차 확인 후 판단

- **높이맵 기반 방식(높이맵 깎기, 정점 변위)은 새롭지 않다.** 목표(캐스트 섀도 윤곽에 높이 디테일)도, 수단(섀도 패스 discard·정점 변위)도 선례나 표준 API가 있다.
  이 저장소의 기여는 "같은 비용대에서 어느 쪽이 얼마나 맞는가"를 측정한 데 있다.
- **원안(노멀 이미지 어두움 → 깎기)은 여전히 선례를 찾지 못했다.** 다만 측정상 정답을 재현하지 못하므로, 신규성이 있더라도 쓸모는 "노멀맵만 있는 에셋의 스타일 효과"로 제한된다.
- 남은 확인: Prism POM 본문(브라우저에서 직접), Unreal Shadow Pass Switch 공식 문서, 438건 특허 질의 전체, 한국·일본 특허(KIPRIS, J-PlatPat).

### 2차 확인 출처

- [Oliveira & Policarpo, RP-351 (PDF)](https://www.inf.ufrgs.br/~oliveira/pubs_files/Oliveira_Policarpo_RP-351_Jan_2005.pdf), [Policarpo et al. I3D 2005 (PDF)](https://www.inf.ufrgs.br/~oliveira/pubs_files/Policarpo_Oliveira_Comba_RTRM_I3D_2005.pdf), [Relief Texture Mapping 페이지](https://www.inf.ufrgs.br/~oliveira/RTM.html)
- [Silhouette Clipping (PDF)](https://hhoppe.com/silclip.pdf), [프로젝트 페이지](https://hhoppe.com/proj/silclip/)
- [three.js NodeMaterial 문서](https://threejs.org/docs/pages/NodeMaterial.html)
- [Google Patents](https://patents.google.com/) (질의는 위 표)

## 3차 확인 (2026-11-08): 남은 문헌 전부

방법은 2차와 같다(PDF 본문을 뽑아 "shadow" 검색). 2차에서 남긴 항목을 모두 다시 시도했다.

| 대상 | 확인 결과 |
|---|---|
| Dachsbacher & Tatarchuk, *Prism Parallax Occlusion Mapping with Accurate Silhouette Generation* (I3D 2007) | HAL·CORE는 봇 차단이라 AMD 개발자 사이트에 올라 있던 PDF의 웹 아카이브 사본을 읽었다. **1쪽짜리 포스터 초록**이다. 그림자는 2절 "Shadows and Ambient Occlusion"뿐이고, 높이맵 수평각 근사로 **표면 위 자기 그림자**를 계산한다. 다른 물체에 드리우는 그림자나 섀도맵 언급은 없다 |
| Wang et al., *View-Dependent Displacement Mapping* (SIGGRAPH 2003) | 그림자는 **자기 그림자**(빛 방향 VDM 값과 높이 비교)다. 캐스트 섀도는 다루지 않는다. 다만 곡면 위 실루엣을 위해 **정점마다 주곡률을 두고, 보는 방향의 곡률을 픽셀마다 보간해** 쓴다. 이 저장소가 구가 아닌 모양에서 쓴 "광선 방향 곡률로 접촉구 만들기"(백서 §A10)와 같은 발상이다(그쪽은 카메라 실루엣용, 사전계산 5D 표) |
| GPU Gems 2 8장 (Donnelly, 거리 함수 변위 매핑) | 그림자 언급 없음. 실루엣은 다각형 그대로라고 본문이 밝힌다 |
| GPU Gems 3 18장 (Policarpo & Oliveira, Relaxed Cone Stepping) | 자기 그림자는 명시. z 버퍼를 보정하면 섀도맵과 함께 쓸 수 있다고 한 줄 쓴다(다른 물체 그림자에 대한 절차는 없음). 실루엣 보정은 RP-351로 미룬다 |
| GPU Gems 3 4장 (SpeedTree) | 잎 그림자는 섀도맵에 광원을 향하게 돌려 그린다. 섀도 패스 discard·알파 테스트 언급은 없다 |
| Unreal Engine **Shadow Pass Switch** | 공식 Python API 문서에 `MaterialExpressionShadowReplace`(표시 이름 ShadowPassSwitch)로 있다(설명은 이름뿐). 커뮤니티 해설(Unreal Directive)은 섀도 패스에서만 다른 값을 넣을 수 있고, 그림자 모양을 바꾸는 입력은 Opacity Mask, World Position Offset, Pixel Depth Offset이라고 쓴다. **즉 Unreal에서도 "섀도 패스에서만 깎기"와 "섀도 패스에서만 정점 변위"를 머티리얼로 만들 수 있다.** three.js와 같은 결론 |
| Google Patents 438건 질의 (2차의 2번 질의) | **전체 438건**의 제목·요약 조각을 내려받아 걸렀다. 렌더링·그림자 관련으로 보이는 29건 중 7건은 요약과 첫 청구항까지 읽었다(CN112002004A, WO2022227996A1, CN116310038A, CN112316420A, CN112184575B, CN121147383A, US20260072579A1). 노멀·높이 텍스처 값으로 캐스트 섀도 윤곽을 깎는 청구는 없었다. CN116310038A는 테셀레이션 후 높이맵으로 정점을 미는 일반 변위 렌더링이다 |
| Google Patents 추가 질의 4개 (광원 공간 노멀, 섀도 + 높이맵 + discard + 윤곽, 일본어) | 서버가 503(요청 제한)을 반복해 **실행하지 못했다** |
| KIPRIS (한국) | `그림자*(노멀맵+법선맵+"노멀 맵"+"법선 맵")` 국내 126건 전체 제목을 걸렀다. 렌더링 분류(G06T15/17/19) 47건 중 관련 가능성이 있는 7건의 요약을 읽었다(탄흔 노멀맵 음영, 2D 일러스트 표면 처리, 하이폴리 베이크 노멀로 정점 조명, 의사 법선 등). **그림자 윤곽을 바꾸는 건은 없었다.** 두 번째 질의 `(그림자맵+섀도우맵+…)*(노멀+법선+높이맵+변위맵+하이트맵)`은 3,005건이라 관련도 상위 30건만 봤고 해당 없음. 해외(한글) 381건은 보지 않았다 |
| 읽지 못함 | Generalized Displacement Maps(2004), Shell Maps(2005) 본문, ENB 문서(리다이렉트 반복), J-PlatPat(일본) |

### 3차 확인 후 판단

- 2차 판단은 바뀌지 않는다. **높이 기반 방식은 선례(RP-351)와 표준 기능(three.js, Unreal)이 있고, 원안(노멀 이미지의 어두움으로 깎기)은 이번에도 선례를 찾지 못했다.**
- 새로 알게 된 것: 구가 아닌 모양으로 넓히려고 쓴 "광선 방향 곡률 보간"에도 VDM(2003)이라는 선례가 있다. 이 저장소의 일반화는 새 기법이 아니라 그 발상을 그림자 패스의 한 번 조회 판정에 옮긴 것이다.
- 여전히 특허 조사(clearance)는 아니다. 특허 검색은 표본이고, Google 추가 질의와 일본 특허는 보지 못했다.

### 3차 확인 출처

- [Prism POM 포스터 (AMD 사이트의 웹 아카이브 사본)](https://web.archive.org/web/20160304083340/http://developer.amd.com/wordpress/media/2012/10/Dachsbacher-Tatarchuk-Prism_Parallax_Occlusion_Mapping_with_Accurate_Silhouette_Generation(SI3D07).pdf)
- [View-Dependent Displacement Mapping (PDF)](https://cg.cs.tsinghua.edu.cn/papers/sig2003.pdf)
- [GPU Gems 2 8장](https://developer.nvidia.com/gpugems/gpugems2/part-i-geometric-complexity/chapter-8-pixel-displacement-mapping-distance-functions), [GPU Gems 3 18장](https://developer.nvidia.com/gpugems/gpugems3/part-iii-rendering/chapter-18-relaxed-cone-stepping-relief-mapping), [GPU Gems 3 4장](https://developer.nvidia.com/gpugems/gpugems3/part-i-geometry/chapter-4-next-generation-speedtree-rendering)
- [Unreal Python API: MaterialExpressionShadowReplace](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/MaterialExpressionShadowReplace), [Unreal Directive: Shadow Pass Switch](https://unrealdirective.com/tips/shadow-pass-switch/)
- [KIPRIS](https://www.kipris.or.kr/) (질의는 위 표)
