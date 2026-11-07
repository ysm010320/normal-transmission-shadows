# 시뮬레이션 결과 (자동 생성)

- 섀도맵 해상도 N=256, GT 슈퍼샘플 3×3, PCF 3×3, 범프 RMS=0.03
- 파라미터는 `calib` 구성(다른 범프 시드·다른 광원 방향)에서 보정하고 `test` 구성에서 평가.
- RMSE: 그림자 영향 영역 전체 / RMSE-in: 베이스 메시 풋프린트 내부만 (실루엣 오차 제외)
- Detail-corr ↑: 고주파 대역 상관계수 (디테일이 *제자리에* 나타나는가)
- Detail-energy: 고주파 에너지 비 (1 = GT와 같은 양의 미세 질감, 0 = 매끈함)
- Pass: 광원 시점 지오메트리 패스 수

## sphere

| σ | 방법 | Pass | RMSE | RMSE-in | SSIM | Detail-corr | Detail-energy | 보정 파라미터 |
|---|---|:-:|---:|---:|---:|---:|---:|---|
| 1 | Opaque SM | 1 | 0.3190 | 0.3268 | 0.038 | +0.247 | 1.42 | – |
| 1 | Constant opacity τ | 1 | 0.1516 | 0.1505 | 0.727 | +0.247 | 0.99 | tau=0.3 |
| 1 | Thickness map (2-pass) | 2 | 0.0618 | 0.0407 | 0.922 | +0.369 | 0.80 | – |
| 1 | A: RGB-luma threshold | 1 | 0.1516 | 0.1505 | 0.727 | +0.247 | 0.99 | theta=0.875, tau=0.3 |
| 1 | B: n·l (blue) threshold | 1 | 0.1507 | 0.1496 | 0.681 | +0.127 | 1.94 | theta=0.987, tau=0.3 |
| 1 | C: Beer, geometric n | 1 | 0.0621 | 0.0412 | 0.921 | +0.369 | 0.81 | rho=1.02 |
| 1 | C: Beer, n·l from depth gradient | 1 | 0.0611 | 0.0405 | 0.923 | +0.372 | 0.78 | rho=1.02 |
| 1 | C: Beer, normal-mapped n | 1 | 0.1265 | 0.1213 | 0.681 | +0.232 | 2.53 | rho=1.02 |
| 1 | C2: spheroid, geometric n | 1 | 0.0633 | 0.0428 | 0.922 | +0.372 | 0.73 | c=1.04, eps=0.881 |
| 1 | C2: spheroid, normal-mapped n | 1 | 0.1218 | 0.1161 | 0.711 | +0.280 | 2.53 | c=0.908, eps=1.33 |
| 1 | D: thin slab, geometric n | 1 | 0.2587 | 0.2637 | 0.529 | +0.240 | 1.51 | t=1.05 |
| 1 | D: thin slab, normal-mapped n | 1 | 0.2514 | 0.2559 | 0.482 | +0.289 | 1.59 | t=0.966 |
| 3 | Opaque SM | 1 | 0.1423 | 0.1021 | 0.421 | +0.544 | 1.07 | – |
| 3 | Constant opacity τ | 1 | 0.1348 | 0.0900 | 0.455 | +0.544 | 1.02 | tau=0.05 |
| 3 | Thickness map (2-pass) | 2 | 0.1232 | 0.0564 | 0.895 | +0.619 | 1.23 | – |
| 3 | A: RGB-luma threshold | 1 | 0.1348 | 0.0900 | 0.455 | +0.544 | 1.02 | theta=0.875, tau=0.05 |
| 3 | B: n·l (blue) threshold | 1 | 0.1328 | 0.0844 | 0.457 | +0.221 | 1.81 | theta=0.671, tau=0.25 |
| 3 | C: Beer, geometric n | 1 | 0.1239 | 0.0573 | 0.884 | +0.622 | 1.21 | rho=0.945 |
| 3 | C: Beer, n·l from depth gradient | 1 | 0.1215 | 0.0553 | 0.886 | +0.624 | 1.16 | rho=0.945 |
| 3 | C: Beer, normal-mapped n | 1 | 0.1527 | 0.1095 | 0.443 | +0.533 | 2.49 | rho=3 |
| 3 | C2: spheroid, geometric n | 1 | 0.1228 | 0.0560 | 0.817 | +0.616 | 1.24 | c=0.796, eps=1.33 |
| 3 | C2: spheroid, normal-mapped n | 1 | 0.1555 | 0.1128 | 0.709 | +0.499 | 2.48 | c=0.908, eps=2 |
| 3 | D: thin slab, geometric n | 1 | 0.1422 | 0.1020 | 0.494 | +0.545 | 1.07 | t=1.45 |
| 3 | D: thin slab, normal-mapped n | 1 | 0.1421 | 0.1019 | 0.497 | +0.546 | 1.07 | t=1.33 |
| 8 | Opaque SM | 1 | 0.1813 | 0.0542 | 0.866 | +0.680 | 1.12 | – |
| 8 | Constant opacity τ | 1 | 0.1813 | 0.0542 | 0.866 | +0.680 | 1.12 | tau=0 |
| 8 | Thickness map (2-pass) | 2 | 0.1868 | 0.0594 | 0.876 | +0.689 | 1.36 | – |
| 8 | A: RGB-luma threshold | 1 | 0.1815 | 0.0545 | 0.864 | +0.675 | 1.13 | theta=0.15, tau=0.1 |
| 8 | B: n·l (blue) threshold | 1 | 0.1832 | 0.0561 | 0.860 | +0.606 | 1.26 | theta=0.526, tau=0.2 |
| 8 | C: Beer, geometric n | 1 | 0.1821 | 0.0544 | 0.866 | +0.682 | 1.16 | rho=3 |
| 8 | C: Beer, n·l from depth gradient | 1 | 0.1813 | 0.0542 | 0.866 | +0.680 | 1.13 | rho=3 |
| 8 | C: Beer, normal-mapped n | 1 | 0.2169 | 0.1227 | 0.830 | +0.310 | 2.54 | rho=3 |
| 8 | C2: spheroid, geometric n | 1 | 0.1817 | 0.0543 | 0.866 | +0.682 | 1.14 | c=2, eps=2 |
| 8 | C2: spheroid, normal-mapped n | 1 | 0.2159 | 0.1210 | 0.833 | +0.312 | 2.53 | c=2, eps=2 |
| 8 | D: thin slab, geometric n | 1 | 0.1813 | 0.0542 | 0.866 | +0.680 | 1.12 | t=1.7 |
| 8 | D: thin slab, normal-mapped n | 1 | 0.1813 | 0.0542 | 0.866 | +0.680 | 1.12 | t=1.45 |

## pebble

| σ | 방법 | Pass | RMSE | RMSE-in | SSIM | Detail-corr | Detail-energy | 보정 파라미터 |
|---|---|:-:|---:|---:|---:|---:|---:|---|
| 1 | Opaque SM | 1 | 0.4744 | 0.4876 | 0.031 | +0.421 | 1.94 | – |
| 1 | Constant opacity τ | 1 | 0.1381 | 0.1398 | 0.769 | +0.421 | 1.07 | tau=0.45 |
| 1 | Thickness map (2-pass) | 2 | 0.0426 | 0.0312 | 0.941 | +0.539 | 0.72 | – |
| 1 | A: RGB-luma threshold | 1 | 0.1381 | 0.1398 | 0.769 | +0.421 | 1.07 | theta=0.875, tau=0.45 |
| 1 | B: n·l (blue) threshold | 1 | 0.1381 | 0.1398 | 0.769 | +0.421 | 1.07 | theta=1, tau=0.45 |
| 1 | C: Beer, geometric n | 1 | 0.0689 | 0.0643 | 0.922 | +0.523 | 0.98 | rho=0.57 |
| 1 | C: Beer, n·l from depth gradient | 1 | 0.0683 | 0.0640 | 0.925 | +0.527 | 0.95 | rho=0.57 |
| 1 | C: Beer, normal-mapped n | 1 | 0.0906 | 0.0891 | 0.752 | +0.201 | 2.29 | rho=0.57 |
| 1 | C2: spheroid, geometric n | 1 | 0.0701 | 0.0657 | 0.924 | +0.525 | 0.94 | c=0.612, eps=0.881 |
| 1 | C2: spheroid, normal-mapped n | 1 | 0.0938 | 0.0927 | 0.774 | +0.242 | 2.26 | c=0.537, eps=1.33 |
| 1 | D: thin slab, geometric n | 1 | 0.2442 | 0.2492 | 0.509 | +0.252 | 1.37 | t=0.548 |
| 1 | D: thin slab, normal-mapped n | 1 | 0.2567 | 0.2624 | 0.521 | +0.181 | 2.72 | t=0.594 |
| 3 | Opaque SM | 1 | 0.1964 | 0.1907 | 0.076 | +0.597 | 1.00 | – |
| 3 | Constant opacity τ | 1 | 0.1484 | 0.1367 | 0.625 | +0.597 | 0.88 | tau=0.125 |
| 3 | Thickness map (2-pass) | 2 | 0.0923 | 0.0553 | 0.921 | +0.690 | 0.91 | – |
| 3 | A: RGB-luma threshold | 1 | 0.1517 | 0.1406 | 0.663 | +0.597 | 0.90 | theta=0.875, tau=0.1 |
| 3 | B: n·l (blue) threshold | 1 | 0.1332 | 0.1185 | 0.285 | +0.287 | 1.38 | theta=0.868, tau=0.2 |
| 3 | C: Beer, geometric n | 1 | 0.1047 | 0.0769 | 0.870 | +0.673 | 1.06 | rho=0.57 |
| 3 | C: Beer, n·l from depth gradient | 1 | 0.1033 | 0.0766 | 0.873 | +0.676 | 1.02 | rho=0.57 |
| 3 | C: Beer, normal-mapped n | 1 | 0.1253 | 0.1078 | 0.685 | +0.390 | 1.77 | rho=0.659 |
| 3 | C2: spheroid, geometric n | 1 | 0.1035 | 0.0749 | 0.865 | +0.675 | 1.04 | c=0.612, eps=0.881 |
| 3 | C2: spheroid, normal-mapped n | 1 | 0.1236 | 0.1062 | 0.746 | +0.430 | 1.68 | c=0.47, eps=2 |
| 3 | D: thin slab, geometric n | 1 | 0.1870 | 0.1804 | 0.564 | +0.598 | 1.03 | t=0.757 |
| 3 | D: thin slab, normal-mapped n | 1 | 0.1867 | 0.1801 | 0.506 | +0.593 | 1.04 | t=0.698 |
| 8 | Opaque SM | 1 | 0.1543 | 0.0861 | 0.747 | +0.711 | 0.80 | – |
| 8 | Constant opacity τ | 1 | 0.1536 | 0.0843 | 0.340 | +0.711 | 0.78 | tau=0.025 |
| 8 | Thickness map (2-pass) | 2 | 0.1548 | 0.0745 | 0.889 | +0.737 | 1.00 | – |
| 8 | A: RGB-luma threshold | 1 | 0.1537 | 0.0851 | 0.748 | +0.716 | 0.80 | theta=0.15, tau=0.05 |
| 8 | B: n·l (blue) threshold | 1 | 0.1502 | 0.0772 | 0.756 | +0.697 | 0.85 | theta=0.632, tau=0.1 |
| 8 | C: Beer, geometric n | 1 | 0.1543 | 0.0858 | 0.748 | +0.711 | 0.81 | rho=3 |
| 8 | C: Beer, n·l from depth gradient | 1 | 0.1525 | 0.0787 | 0.804 | +0.724 | 0.91 | rho=0.659 |
| 8 | C: Beer, normal-mapped n | 1 | 0.1519 | 0.0795 | 0.755 | +0.540 | 1.43 | rho=3 |
| 8 | C2: spheroid, geometric n | 1 | 0.1543 | 0.0859 | 0.747 | +0.711 | 0.81 | c=2, eps=2 |
| 8 | C2: spheroid, normal-mapped n | 1 | 0.1518 | 0.0794 | 0.754 | +0.541 | 1.42 | c=2, eps=2 |
| 8 | D: thin slab, geometric n | 1 | 0.1543 | 0.0861 | 0.749 | +0.711 | 0.80 | t=0.821 |
| 8 | D: thin slab, normal-mapped n | 1 | 0.1543 | 0.0861 | 0.738 | +0.711 | 0.80 | t=0.698 |

## leaf

| σ | 방법 | Pass | RMSE | RMSE-in | SSIM | Detail-corr | Detail-energy | 보정 파라미터 |
|---|---|:-:|---:|---:|---:|---:|---:|---|
| 1 | Opaque SM | 1 | 0.6979 | 0.7186 | 0.022 | +0.429 | 3.87 | – |
| 1 | Constant opacity τ | 1 | 0.0980 | 0.1004 | 0.846 | +0.429 | 0.87 | tau=0.775 |
| 1 | Thickness map (2-pass) | 2 | 0.0204 | 0.0165 | 0.962 | +0.520 | 0.68 | – |
| 1 | A: RGB-luma threshold | 1 | 0.0874 | 0.0895 | 0.844 | +0.429 | 0.97 | theta=0.875, tau=0.75 |
| 1 | B: n·l (blue) threshold | 1 | 0.0874 | 0.0895 | 0.844 | +0.429 | 0.97 | theta=1, tau=0.75 |
| 1 | C: Beer, geometric n | 1 | 0.1161 | 0.1191 | 0.874 | +0.425 | 1.16 | rho=0.167 |
| 1 | C: Beer, n·l from depth gradient | 1 | 0.1161 | 0.1191 | 0.875 | +0.425 | 1.11 | rho=0.167 |
| 1 | C: Beer, normal-mapped n | 1 | 0.1170 | 0.1201 | 0.858 | +0.470 | 1.72 | rho=0.167 |
| 1 | C2: spheroid, geometric n | 1 | 0.1090 | 0.1117 | 0.875 | +0.450 | 1.04 | c=0.144, eps=1.52 |
| 1 | C2: spheroid, normal-mapped n | 1 | 0.0983 | 0.1008 | 0.868 | +0.575 | 1.57 | c=0.144, eps=2 |
| 1 | D: thin slab, geometric n | 1 | 0.1143 | 0.1163 | 0.740 | +0.113 | 0.70 | t=0.191 |
| 1 | D: thin slab, normal-mapped n | 1 | 0.1548 | 0.1583 | 0.718 | -0.385 | 3.84 | t=0.176 |
| 3 | Opaque SM | 1 | 0.4016 | 0.4125 | 0.046 | +0.545 | 1.64 | – |
| 3 | Constant opacity τ | 1 | 0.1661 | 0.1685 | 0.692 | +0.545 | 0.86 | tau=0.475 |
| 3 | Thickness map (2-pass) | 2 | 0.0493 | 0.0356 | 0.938 | +0.645 | 0.83 | – |
| 3 | A: RGB-luma threshold | 1 | 0.1556 | 0.1575 | 0.701 | +0.545 | 0.90 | theta=0.875, tau=0.45 |
| 3 | B: n·l (blue) threshold | 1 | 0.1556 | 0.1575 | 0.701 | +0.545 | 0.90 | theta=1, tau=0.45 |
| 3 | C: Beer, geometric n | 1 | 0.1926 | 0.1956 | 0.717 | +0.557 | 1.10 | rho=0.167 |
| 3 | C: Beer, n·l from depth gradient | 1 | 0.2093 | 0.2133 | 0.708 | +0.555 | 1.01 | rho=0.155 |
| 3 | C: Beer, normal-mapped n | 1 | 0.1953 | 0.1988 | 0.686 | +0.569 | 1.63 | rho=0.167 |
| 3 | C2: spheroid, geometric n | 1 | 0.1787 | 0.1812 | 0.725 | +0.573 | 1.02 | c=0.144, eps=1.52 |
| 3 | C2: spheroid, normal-mapped n | 1 | 0.1685 | 0.1708 | 0.718 | +0.655 | 1.53 | c=0.144, eps=1.74 |
| 3 | D: thin slab, geometric n | 1 | 0.1832 | 0.1858 | 0.619 | +0.396 | 0.80 | t=0.191 |
| 3 | D: thin slab, normal-mapped n | 1 | 0.2009 | 0.2044 | 0.581 | +0.061 | 1.72 | t=0.191 |
| 8 | Opaque SM | 1 | 0.1726 | 0.1637 | 0.122 | +0.704 | 0.97 | – |
| 8 | Constant opacity τ | 1 | 0.1444 | 0.1308 | 0.509 | +0.704 | 0.83 | tau=0.15 |
| 8 | Thickness map (2-pass) | 2 | 0.0952 | 0.0560 | 0.922 | +0.779 | 1.00 | – |
| 8 | A: RGB-luma threshold | 1 | 0.1444 | 0.1308 | 0.509 | +0.704 | 0.83 | theta=0.875, tau=0.15 |
| 8 | B: n·l (blue) threshold | 1 | 0.1444 | 0.1308 | 0.509 | +0.704 | 0.83 | theta=1, tau=0.15 |
| 8 | C: Beer, geometric n | 1 | 0.1816 | 0.1702 | 0.460 | +0.728 | 0.94 | rho=0.145 |
| 8 | C: Beer, n·l from depth gradient | 1 | 0.1811 | 0.1706 | 0.461 | +0.728 | 0.90 | rho=0.145 |
| 8 | C: Beer, normal-mapped n | 1 | 0.1730 | 0.1620 | 0.447 | +0.712 | 1.43 | rho=0.155 |
| 8 | C2: spheroid, geometric n | 1 | 0.1812 | 0.1698 | 0.460 | +0.728 | 0.94 | c=0.144, eps=1.01 |
| 8 | C2: spheroid, normal-mapped n | 1 | 0.1557 | 0.1425 | 0.480 | +0.750 | 1.41 | c=0.144, eps=1.33 |
| 8 | D: thin slab, geometric n | 1 | 0.1507 | 0.1388 | 0.564 | +0.677 | 0.82 | t=0.191 |
| 8 | D: thin slab, normal-mapped n | 1 | 0.1552 | 0.1437 | 0.533 | +0.604 | 0.96 | t=0.191 |
