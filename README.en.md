# BlenderCreator Pipeline

[中文首页](README.md) · [Download v0.1.0](https://github.com/doudou0907/BlenderCreator-Pipeline/releases/download/v0.1.0/blendercreator_pipeline-0.1.0.zip) · [Release notes](CHANGELOG.md) · [Report a bug](https://github.com/doudou0907/BlenderCreator-Pipeline/issues/new/choose)

Turn a staged product scene into **four 45-second camera moves**. Check mesh intersections, reopen each camera project for consistency and optionally render a 16-frame Cycles contact sequence. The extension works locally without an API key.

| 45s Single-Take Camera Reel (Cycles OptiX) | Blender 5.3 N-Panel Extension UI |
| :---: | :---: |
| [![45s Single-Take Camera Reel](docs/images/demo_multicam.gif)](docs/cameras.md) | [![BlenderCreator N-Panel UI in Blender 5.3](docs/images/blender_addon_panel.jpg)](docs/images/blender_addon_panel.jpg) |

| Establishing view | Detail | Return |
| --- | --- | --- |
| ![Watch establishing view](docs/images/frames/horology-1-1.jpg) | ![Watch mechanism](docs/images/frames/horology-1-3.jpg) | ![Watch return](docs/images/frames/horology-1-4.jpg) |

[Browse all 6 scenes · 96 Cycles multi-cam frames →](docs/cameras.md)

## Try the watch demo

1. In Blender 5.3+, open **Edit → Preferences → Get Extensions → Install from Disk** using the upper-right menu. Select the release ZIP, not the source archive.
2. In the 3D Viewport press **N → BlenderCreator**. Pick an output directory and choose **Try Watch Demo**. No external assets are required.
3. When the job completes, click **Open Output**. Inspect `Cam01.blend` through `Cam04.blend` and `verify_report.json`. Each job has a separate directory and log.
4. Enable **Render 16 Cycles frames** before starting a job to sample frames 12, 314, 616 and 1069 for each camera. Rendering can take longer than building the projects.

## Bring your own product

Save your file with an active camera facing a product collection such as `02_Hero_Product`. Keep props and walls in separate collections. **Check Intersections** writes a separate `clip_report.json`. Review critical overlaps, save changes and run **Build 4 Cameras**. For coverage failures, check set boundaries and the camera direction in `job.log`. Cancelled jobs retain partial results.

The Windows build was tested with Blender 5.3.1. The planner expects staged product shots. It may reject open sets or scenes with insufficient clearance. A passing consistency check does not certify artistic quality.

## Explore

- [Six scenes](docs/gallery.md) · [Four-camera comparisons](docs/cameras.md) · [Lighting studies](docs/lighting.md)
- [Art review examples](docs/art-examples.md) · [Acceptance criteria](docs/art-review.md) · [CLI and architecture](docs/pipeline.md)
- [Build and test](CONTRIBUTING.md) · [MIT license](LICENSE)

The ZIP contains the local camera tools and procedural watch demo. The repository also includes optional visual review and storage modules. The full five-agent orchestration relies on external services. Third-party models are not bundled.
