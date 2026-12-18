# HANDOFF

> Read this file first. After every finished task, update it and push to `origin`.

## Goal

Render 3D machine cutaways in the cloud for the Inside The Machine YouTube series. The local PC (AMD E2-7110, 8 GB RAM, Windows 10) must never run Blender or other heavy rendering; previews run on GitHub Actions CPU and final frames on Kaggle GPU.

## Done

- Task 1: Created the project structure (`scenes/`, `render/`, `.github/workflows/`, `assets/`) and `.gitignore` covering `kaggle.json`, `*.blend1`, rendered output, and `node_modules`.
- Task 2: Added `AGENTS.md` with the working rules (read `HANDOFF.md` first, update it and push after every finished task, scenes are headless `bpy` scripts, no heavy local work, never commit secrets, ask before installing).
- Task 3: Finalized this handoff document with Goal, Done, In Progress, and Next Steps.
- Task 4: Added `scenes/scene.py` - headless `bpy` script that builds one cube, a sun light, and a camera, renders with Cycles to `render/out/frame.png` (single frame) or `frame_####.png` (multi-frame), and accepts `--start-frame`, `--end-frame`, `--samples`, `--device` (`CPU`/`CUDA`), `--resolution-x`, `--resolution-y`, and `--output-dir` after Blender's `--` separator.
- Task 5: Added `.github/workflows/preview.yml` - triggered on pushes touching `scenes/**` or the workflow (and `workflow_dispatch`); installs Blender 4.2.3 on `ubuntu-latest`, runs `blender -b -P scenes/scene.py` on Cycles CPU with 8 samples at 960x540, and uploads `render/out/frame.png` as the `preview-frame` artifact.
- Repository created and pushed: `https://github.com/N-A-I-T-I-K/blender-cloud` (branch `main`).

## In Progress

- Nothing. Tasks 1-5 are complete and pushed.

## Next Steps

- Task 6: Add `render/render_notebook.py` and `render/kernel-metadata.json` - Kaggle kernel with GPU + internet, installs Blender, clones this repo, renders `scenes/scene.py` with Cycles CUDA, saves frames as output.
- Task 7: Add `render/README.md` - `kaggle kernels push -p render/`, `kaggle kernels output`, and second Kaggle account via `KAGGLE_CONFIG_DIR`.
- Task 8: Add `scenes/cpu_cutaway.py` - CPU package/die/heat-spreader/pins cutaway, slow camera orbit, 8 seconds at 30 fps, seamless loop.
- Task 9: Final commit and push, then hand over the manual checklist (repo secrets, first Actions job, first Kaggle kernel).
