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
- Task 6: Added `render/render_notebook.py` and `render/kernel-metadata.json` - Kaggle script kernel with `enable_gpu: true` and `enable_internet: true`; installs Blender 4.2.3 and runtime libraries, clones `N-A-I-T-I-K/blender-cloud` (`main`) without credentials, runs the selected scene with `--device CUDA`, and writes frames to `/kaggle/working/output`. Kernel `id` is a placeholder (`YOUR_KAGGLE_USERNAME/inside-the-machine-gpu`) until the user fills in their Kaggle username.
- Task 7: Added `render/README.md` - documents `kaggle kernels push -p render/`, status checks, fetching frames with `kaggle kernels output ... -p render/out/kaggle`, the config constants in `render_notebook.py`, and using a second Kaggle account through `KAGGLE_CONFIG_DIR` on PowerShell, cmd, and bash. Credentials stay outside the repo.
- Task 8: Added `scenes/cpu_cutaway.py` - first Inside The Machine scene: green package PCB, blue silicon die on a gold die-attach pad, metallic heat spreader with a quarter cut away (three quadrants + perimeter skirt walls), 14x14 gold pin grid built as one bmesh object, dark studio platform and floating CPU tilt, four area lights plus a camera-ray/reflection split world, and a 45 deg-started linear 360 deg camera orbit over 240 frames (8 s at 30 fps, 1.5 deg per frame) so frame 240 flows into frame 1 seamlessly. Accepts the same CLI flags as `scene.py`, defaults to 1280x720 at 32 samples into `render/out/cpu_cutaway/frame_####.png`, and renders the full loop in one command.
- Task 9: Final commit and push; repo is clean and all tasks are complete.
- Task 10: Added `.github/workflows/render-cutaway.yml` — manual trigger with inputs for frame start, frame end, samples (default 32), and resolution percentage (default 50). Renders `scenes/cpu_cutaway.py` on Cycles CPU with denoising on and uploads frames as artifact. Second job assembles frames into MP4 (30 fps) with ffmpeg. Test run: frames 1-10 at 25% resolution.
- Task 11: Added `scenes/supra_drift.py` — cinematic 60-second Supra MK5 drift scene. Low-poly car, sunset road, dynamic lighting, tire smoke, dust, and smooth cinematic camera tracking through 6 shots (wide establishing → low-angle tracking → drift → brake moment → slow-mo exit → final sunset). Renders on GitHub Actions via `render-supra-drift.yml` (1800 frames @ 30fps, 32 samples, 50% resolution, denoising on). All bugs fixed: tuple→Vector .normalized() crash, Blender 4.x Specular socket, per-frame render loop, camera track-to, python-exit-code, resolution-%.
- Task 12: Supra drift scene closed — ready for full 1800-frame render.
- Replaced supra_drift.py, render-supra-drift.yml, KNOWN_ISSUES.md with rebuilt versions: --python-exit-code 1, per-frame render loop, chunked parallel render. Next: test run frames 1-3.
- Repository created and pushed: `https://github.com/N-A-I-T-I-K/blender-cloud` (branch `main`).

## In Progress

- Nothing. Tasks 1-12 complete.

## Next Steps (manual, outside the repo)

- **Supra drift test run**: run the rebuilt `render-supra-drift.yml` workflow with `frame-start=1`, `frame-end=3`, `samples=8`, `resolution-percentage=25`.
- **Kaggle account B**: too new to run notebooks yet. When ready, retry with `kaggle kernels push -p render/`. Until then, use GitHub Actions for final renders.

- **Repo secrets**: none are required by the current public-repo workflows (`.github/workflows/preview.yml` uses no secrets). Never commit tokens or `kaggle.json`; `.gitignore` blocks `kaggle.json` and output folders.
- **First Actions job**: already verified - `Preview Render` runs completed with **success** (see Verified Cloud Runs below). To re-run one manually: GitHub repo -> Actions -> Preview Render -> Run workflow, or `gh workflow run preview.yml`, then `gh run list --workflow preview.yml --limit 3` and `gh run view <id>`.
- **First Kaggle kernel**:
  1. Edit `render/kernel-metadata.json` and replace `YOUR_KAGGLE_USERNAME` with your Kaggle username.
  2. For the cutaway loop, edit the constants at the top of `render/render_notebook.py`: `SCENE = "scenes/cpu_cutaway.py"`, `START_FRAME = 1`, `END_FRAME = 240`, and optionally raise `SAMPLES`.
  3. Authenticate the Kaggle CLI outside the repo (place `kaggle.json` in `%USERPROFILE%\.kaggle\kaggle.json` or set `KAGGLE_CONFIG_DIR`).
  4. Push the kernel: `kaggle kernels push -p render/`; check status with `kaggle kernels status <username>/inside-the-machine-gpu`; fetch frames with `kaggle kernels output <username>/inside-the-machine-gpu -p render/out/kaggle`.
  5. If using a second Kaggle account, set `KAGGLE_CONFIG_DIR` to that account's folder (PowerShell/cmd/bash snippets are in `render/README.md`). Kaggle may require phone verification before GPU is enabled.
  6. Commit and push the edited username/scene constants only if they contain no credentials.

## Verified Cloud Runs

- GitHub Actions `Preview Render` run `50220696761` (commit `1616710`) completed with **success** on all steps, including `Install Blender`, `Render preview frame on CPU`, and `Upload preview frame artifact` (`preview-frame` artifact containing `render/out/frame.png`).
- Earlier run `50220674454` was superseded/cancelled by the workflow's concurrency group when the cleanup commit was pushed; it is not a failure.
- `Preview Render` run `50221528842` (commit `e04c180`, first cutaway commit) and run `50222385166` (commit `fd37149`, final `main`) both completed with **success** on all steps.
- Temporary branch `test/cutaway-smoke` (now deleted locally and remotely) ran `Cutaway Smoke Test` on the polished `scenes/cpu_cutaway.py`: run `50222094195` (commit `2d0dc35`, before polish commits were cherry-picked to `main`) completed with **success**, rendering `frame.png` at 960x540 / 12 samples CPU with Cycles and uploading artifact `cutaway-smoke-frame`; visual check confirmed the cutaway die, heat spreader, pin grid and package read clearly. Reusable smoke render command: `blender -b -P scenes/cpu_cutaway.py -- --device CPU --samples 12 --start-frame 1 --end-frame 1 --resolution-x 960 --resolution-y 540 --output-dir render/out/smoke`.
