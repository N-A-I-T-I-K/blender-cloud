# HANDOFF

## Goal

Render 3D machine cutaways in the cloud for the Inside The Machine YouTube series.

## Done

- Task 1: Created the project structure (`scenes/`, `render/`, `.github/workflows/`, `assets/`) and `.gitignore` covering `kaggle.json`, `*.blend1`, rendered output, and `node_modules`.
- Task 2: Added `AGENTS.md` with the working rules (read `HANDOFF.md` first, update it and push after every finished task, scenes are headless `bpy` scripts, no heavy local work, never commit secrets, ask before installing).

## In Progress

- Nothing.

## Next Steps

- Task 3: Finalize this handoff document with goal, done, in progress, and next steps.
- Task 4: Add `scenes/scene.py` (cube, sun, camera, low-sample Cycles, CLI frame range and sample count).
- Task 5: Add `.github/workflows/preview.yml` (CPU low-sample preview artifact).
- Task 6: Add Kaggle GPU render script and metadata under `render/`.
- Task 7: Document pushing and fetching Kaggle kernels in `render/README.md`.
- Task 8: Add `scenes/cpu_cutaway.py` seamless 8-second CPU cutaway loop.
- Task 9: Final push and manual checklist.
