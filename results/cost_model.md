Scenario: 4×2048² cascades (16.78 M texels), 2.00 M caster tris (300.0 k translucent), 2560×1440 receivers, translucent coverage 15%, overdraw 1.5

| Technique | light-view passes (translucent casters) | extra tris / frame | extra shadow-pass FS invocations | extra RT memory | extra fetches / receiver tap | notes |
|---|:-:|---:|---:|---:|:-:|---|
| Opaque SM (baseline) | 1 | 0 | 0 | 0 MiB | 0 | depth-only, early-Z |
| Thickness map (2-pass) | 2 | 1.20 M | 0 | 64 MiB | 1 | 2nd depth target (D32) with front-face culling for translucent casters |
| Thickness, 1 pass (RG32F min/max blend) | 1 | 0 | 3.77 M | 128 MiB | 1 | FS on every covered fragment, depth test off (full overdraw), blend MIN/MAX |
| NTS depth path (C, n·l from depth) | 1 | 0 | 0 | 0 MiB | 0–1 | stencil ref per draw (no FS); gradient reuses the PCF gather; +1 stencil fetch per lookup |
| NTS mask path (C + painted M) | 1 | 0 | 3.77 M | 16 MiB | 1 | FS: 1 mask fetch, R8 write |
| NTS normal path (B/C with normal map) | 1 | 0 | 3.77 M | 16 MiB | 1 | FS: normal-map + mask fetch, ~15 ALU, R8 write |
| Opacity/deep SM (4 layers) | 1 | 0 | 3.77 M | 64 MiB | 4 | per-layer accumulation (blend) in the shadow pass |
