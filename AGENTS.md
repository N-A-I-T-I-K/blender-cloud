# AGENTS.md - Working Rules

These rules apply to every agent or contributor working in this repository.

## Start Here

1. Read `HANDOFF.md` first, before inspecting or changing anything.
2. Keep `HANDOFF.md` current: after every finished task, update its **Goal**, **Done**, **In Progress**, and **Next Steps** sections.
3. After every finished task, commit the change and `git push` to `origin`.

## Rendering Rules

- Scenes are **Python `bpy` scripts** (for example `scenes/scene.py`), run headlessly with `blender -b -P ...`. Never treat a scene as a live, interactive Blender session and never rely on manual clicks in the Blender UI.
- **No heavy local work.** The primary machine is a weak AMD E2-7110 laptop with 8 GB RAM on Windows 10. Do not run Blender, Cycles renders, video encoding, or other heavy jobs locally.
- Heavy renders happen in the cloud:
  - GitHub Actions (`.github/workflows/preview.yml`) for low-sample CPU previews.
  - Kaggle GPU kernels (`render/`) for Cycles CUDA renders.
- **Ask before installing anything** (Blender, Python packages, CLI tools, etc.).

## Secrets and Safety

- Never commit tokens, passwords, API keys, or `kaggle.json` anywhere in the repo.
- Kaggle credentials live outside the repo (or in a directory referenced by `KAGGLE_CONFIG_DIR`), never in the workspace.
- Never put credentials into scripts, logs, commit messages, or workflow files.
- Keep all renders and downloaded outputs out of Git (`render/out/` and similar are ignored).

## Scope Notes

- `scenes/scene.py` is the minimal preview cube scene.
- `scenes/cpu_cutaway.py` is the first Inside The Machine cutaway scene (8 s seamless loop at 30 fps).
- `render/render_notebook.py` runs on Kaggle with a GPU and internet enabled.
