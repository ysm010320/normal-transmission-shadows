# 선행 연구 조사 (2026-11-07)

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
| Policarpo, Oliveira, Comba, *Real-Time Relief Mapping on Arbitrary Polygonal Surfaces* (I3D 2005); Oliveira & Policarpo, 실루엣 보정 기술 보고서 (2005) | 높이장 레이마칭으로 표면 깊이, 자기 차폐, **자기 그림자**, 실루엣 보정 | 그림자 언급은 표면에 지는 그림자다. 다른 물체에 드리우는 윤곽은 확인하지 못했다(본문 미확인) |
| Brawley & Tatarchuk, POM (ShaderX3, 2005); Dachsbacher & Tatarchuk, *Prism POM with Accurate Silhouette Generation* (I3D 2007) | 시차 차폐 매핑. 프리즘으로 **카메라 시점 실루엣**까지 정확하게 | 카메라 시점 |
| Wang et al., *View-Dependent Displacement Mapping* (2003), *Generalized Displacement Maps* (EGSR 2004); Porumbescu et al., *Shell Maps* (2005) | 미세 구조를 사전 계산으로 실시간 렌더링, 실루엣 포함 | 카메라 시점. 그림자 처리 방식은 확인하지 못함 |
| CryEngine *Silhouette POM* (엔진 기능) | POM과 테셀레이션의 중간. 메시 외곽을 바꾼다 | 문서상 목적은 자기 그림자와 외곽이다. 캐스트 섀도에 대한 설명은 찾지 못함 |

**정리:** 사용자 지적이 맞다. 이 계열은 "보이는 표면을 속이는" 기법이다. 다른 물체 위의 그림자 윤곽을 목표로 하지 않는다.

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
| **광원 시점 노멀 이미지의 어두움으로 깎기 (원안)** | 이 조사 범위에서 **선례를 찾지 못함**. 다만 측정상 정확하지 않다 (백서 §A5) |
| **높이 한 번 조회로 광선이 스치는 테두리에서 깎기 + 부풀린 프록시 (높이맵 깎기)** | 구조는 Silhouette Clipping(2000)과 닮았다. 섀도 패스에서 높이장으로 캐스터를 깎는 발상은 Three.js POM 커뮤니티 문서에 비슷한 언급이 있다(미검증). 이 판정식 자체는 찾지 못했다 |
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
