# BlenderCreator Pipeline

[中文首页](README.md) · [Download v0.1.0](https://github.com/doudou0907/BlenderCreator-Pipeline/releases/download/v0.1.0/blendercreator_pipeline-0.1.0.zip) · [96 Multi-Cam Frames](docs/cameras.md) · [Architecture](docs/pipeline.md) · [Report a bug](https://github.com/doudou0907/BlenderCreator-Pipeline/issues/new/choose)

**Demand-driven Multi-Agent Blender 3D production pipeline with automated multi-camera cinematography and closed-loop aesthetic QA.**
Orchestrates multi-agent workflows for batch high-detail 3D scene generation, BVH zero-clipping & grounding checks, ray-cast-validated 4-variant 45s single-take camera planning, headless Cycles GPU batch rendering, and independent aesthetic review (scoring, defect localization, and targeted rework). Core geometry, camera, and Cycles preview workflows are also packaged as an offline-ready **Blender 5.3 native extension** (no API key required).

| 45s Single-Take Camera Reel (Cycles OptiX) | Blender 5.3 N-Panel Extension UI |
| :---: | :---: |
| [![45s Single-Take Camera Reel](docs/images/demo_multicam.gif)](docs/cameras.md) | [![BlenderCreator N-Panel UI in Blender 5.3](docs/images/blender_addon_panel.jpg)](docs/images/blender_addon_panel.jpg) |

## Independent Aesthetic QA: Rejected Drafts vs. Approved Finals

Passing technical checks does not guarantee commercial quality. The pipeline runs an independent visual QA gate across composition breathing room, glass/metal/stone material separation, color anchoring, grounding, and multi-cam consistency — rejecting sub-par frames with actionable rework tickets.

| Rejected Draft | Approved Final | Aesthetic Diagnosis & Rework Action |
| :---: | :---: | :--- |
| [![Serum early draft](docs/images/qa/cosmetics-before-clutter.jpg)](docs/images/qa/cosmetics-before-clutter.jpg) | [![Serum approved final](docs/images/03_showcase_luxury_cosmetics.jpg)](docs/images/03_showcase_luxury_cosmetics.jpg) | **Monotone palette & tight crop → Color anchor & visual rhythm**: Replaced flat beige tones and cropped side vase with Verde-Alpi veined emerald marble plinth, frosted emerald jar, warm terracotta arches, and a low travertine dish + gold spatula foreground anchor. |
| [![Floating perfume exploration](docs/images/qa/cosmetics-before-floating.jpg)](docs/images/qa/cosmetics-before-floating.jpg) | [![Noir Ambre approved final](docs/images/06_noir.jpg)](docs/images/06_noir.jpg) | **Floating void → Grounded architectural lighting**: Replaced black-void floating droplets with a 360°-ready obsidian staircase, backlit honey-alabaster monolithic screen, fluted bronze columns, and diagonal crimson-lipstick rhythm. |
| [![Water-splash exploration](docs/images/qa/cosmetics-before-splash.jpg)](docs/images/qa/cosmetics-before-splash.jpg) | [![Mediterranean material final](docs/images/03_showcase_luxury_cosmetics.jpg)](docs/images/03_showcase_luxury_cosmetics.jpg) | **Blown speculars → Crisp PBR material separation**: Replaced overexposed synthetic splash highlights with 24-facet micro-beveled crystal glass, matte travertine, and directional raking sunlight keeping typography legible across all 4 cameras. |
| [![Tailor workshop glare draft](docs/images/qa/tailor-before-glare.jpg)](docs/images/qa/tailor-before-glare.jpg) | [![Tailor workshop approved final](docs/images/05_tailor.jpg)](docs/images/05_tailor.jpg) | **Washed-out desk glare → Rembrandt spotlight focus**: Deepened scanned dark-oak plank roughness and switched to a tight top Fresnel spot + 1950K oil-lamp firelight to isolate the 515K-face antique gold-filigree sewing machine. |

## Six Verified Flagship Scenes (Zero Clipping · 96 Multi-Cam Cycles Frames)

| Precision Mechanics | Luxury Cosmetics | Automotive & Motorsport |
| :---: | :---: | :---: |
| [![Horology Watch](docs/images/02_showcase_horology_workbench.jpg)](docs/art-examples.md#watch) | [![Mediterranean Serum](docs/images/03_showcase_luxury_cosmetics.jpg)](docs/art-examples.md#serum) | [![Ferrari 296 GTB](docs/images/04_showcase_hypercar_showroom.jpg)](docs/art-examples.md#paint) |
| [![Antique Tailor](docs/images/05_tailor.jpg)](docs/art-examples.md#tailor) | [![Noir Ambre Parfum](docs/images/06_noir.jpg)](docs/art-examples.md#noir) | [![AMG GT3 Evo](docs/images/07_gt3.jpg)](docs/art-examples.md#paint) |

[Browse all 6 scenes · 96 Cycles multi-cam frames →](docs/cameras.md) · [12 Lighting studies →](docs/lighting.md) · [18 Rework criteria →](docs/art-examples.md)

## Quick Start (Blender 5.3+ Extension)

1. In Blender 5.3+, open **Edit → Preferences → Get Extensions → Install from Disk** (top-right menu) and select `blendercreator_pipeline-0.1.0.zip`.
2. In the 3D Viewport press **N → BlenderCreator**, choose an output directory, and click **Try Watch Demo** (optionally check **Render 16 Cycles frames**).
3. Click **Open Output** when complete to inspect `Cam01.blend`–`Cam04.blend` and `verify_report.json`. Tested on Windows / Blender 5.3.1.

## Explore

- [Six scenes & source scripts](docs/gallery.md) · [All 96 multi-cam frames](docs/cameras.md) · [Lighting studies](docs/lighting.md)
- [Art review examples](docs/art-examples.md) · [Acceptance criteria](docs/art-review.md) · [Multi-agent CLI & architecture](docs/pipeline.md)
- [Build and test](CONTRIBUTING.md) · [Release notes](CHANGELOG.md) · [MIT license](LICENSE)
