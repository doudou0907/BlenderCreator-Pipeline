# Contributing

Use Python 3.11+ for the build and Blender 5.3+ for scene tests. Run these commands from the repository root.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python tools/build_extension.py
blender -b --factory-startup -c extension validate workspace/dist/blendercreator_pipeline-0.1.0.zip
blender -b --factory-startup -Y --python-exit-code 1 -P tools/smoke_extension.py
```

Keep only the current ZIP in `workspace/dist` before running the smoke test. It extracts that archive, registers the sidebar in a temporary Blender session, runs the watch operator, and checks the saved camera projects. Output stays under `workspace/bc-smoke-*`.

For a new camera rule, describe the failure and include a small reproducible scene or a script to create one. Compare the same frames before and after your change. Include your Blender version, operating system and render engine. For changes affecting art direction, follow the [review guide](docs/art-review.md).

Keep generated projects, third-party assets, local settings and credentials out of commits. Redact private paths in logs. The extension uses an explicit file list in [the builder](tools/build_extension.py). Keep network services outside the local package.
