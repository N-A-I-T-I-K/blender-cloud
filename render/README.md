# Kaggle GPU Rendering

This folder contains a Kaggle **script kernel** that renders Inside The Machine
scenes with Blender + Cycles on a Kaggle GPU (CUDA). Nothing heavy runs on the
local PC.

| File | Purpose |
|------|---------|
| `kernel-metadata.json` | Kaggle kernel settings: script type, GPU enabled, internet enabled, private. |
| `render_notebook.py` | Kernel code: installs Blender 4.2.3, clones `N-A-I-T-I-K/blender-cloud`, runs the scene with `--device CUDA`, saves frames to `/kaggle/working/output`. |
| `README.md` | This guide. |

Never place `kaggle.json`, API tokens, or other credentials in this folder or
anywhere else in the repository.

## 1. One-time setup (on your PC, outside the repo)

1. Install the Kaggle CLI if you do not already have it (ask before installing):

   ```powershell
   pip install kaggle
   ```

2. In Kaggle, open **Account -> Settings -> API -> Create New API Token**. This
   downloads `kaggle.json` for your primary account.
3. Move `kaggle.json` to the default config folder:
   - Windows: `%USERPROFILE%\.kaggle\kaggle.json`
   - macOS/Linux: `~/.kaggle/kaggle.json` (`chmod 600 ~/.kaggle/kaggle.json`)

   The file contains your username and API key. Keep it out of the repository.

4. Open `render/kernel-metadata.json` and replace `YOUR_KAGGLE_USERNAME` with
   your Kaggle username, keeping the slug:

   ```json
   "id": "YOUR_KAGGLE_USERNAME/inside-the-machine-gpu"
   ```

5. Choose what to render at the top of `render/render_notebook.py`:
   - `SCENE = "scenes/scene.py"` for the cube preview, or
     `SCENE = "scenes/cpu_cutaway.py"` for the 8-second CPU cutaway.
   - `START_FRAME` / `END_FRAME` (use `1` and `240` for the full cutaway loop).
   - `SAMPLES`, `RESOLUTION_X`, `RESOLUTION_Y`.
   - The `ITM_*` environment variables override these values if you set them.

   Kaggle may require account verification (for example a verified phone
   number) before GPU or internet-enabled kernels are allowed to run.

## 2. Push the kernel

From the repository root:

```powershell
kaggle kernels push -p render/
```

This uploads `render/kernel-metadata.json` and `render/render_notebook.py`. The
metadata enables both the GPU (`"enable_gpu": true`) and internet access
(`"enable_internet": true`); internet is required to install Blender and clone
the repository.

Check the run status from the terminal:

```powershell
kaggle kernels status YOUR_KAGGLE_USERNAME/inside-the-machine-gpu
```

You can also watch the log in the Kaggle web UI. When it finishes, the kernel
output contains an `output/` folder with `frame.png` (single frame) or
`frame_0001.png` ... `frame_0240.png` (animation range).

## 3. Fetch the frames

From the repository root (the download path is ignored by Git):

```powershell
kaggle kernels output YOUR_KAGGLE_USERNAME/inside-the-machine-gpu -p render/out/kaggle
```

The frames land under `render/out/kaggle/output/`, for example:

```text
render/out/kaggle/output/frame.png
```

Re-push after changing `SCENE`, the frame range, or the sample count. Fetch
again with the same `kaggle kernels output` command.

## 4. Use a second Kaggle account with `KAGGLE_CONFIG_DIR`

The Kaggle CLI reads its credentials from the directory named by the
`KAGGLE_CONFIG_DIR` environment variable, falling back to `~/.kaggle` when it
is unset. Point `KAGGLE_CONFIG_DIR` at a separate folder that holds the second
account's `kaggle.json` to keep the two accounts isolated.

1. While logged into the second Kaggle account, create an API token and save
   its `kaggle.json` in a separate folder outside the repo, for example:
   - Windows: `%USERPROFILE%\.kaggle-second\kaggle.json`
   - macOS/Linux: `~/.kaggle-second/kaggle.json`
2. Update `render/kernel-metadata.json` so `"id"` uses the **second** account's
   username: `"<second-username>/inside-the-machine-gpu"`.
3. Set `KAGGLE_CONFIG_DIR` for the current terminal, then push, check, and
   fetch as usual.

**PowerShell:**

```powershell
$env:KAGGLE_CONFIG_DIR = "$env:USERPROFILE\.kaggle-second"
kaggle kernels push -p render/
kaggle kernels status <second-username>/inside-the-machine-gpu
kaggle kernels output <second-username>/inside-the-machine-gpu -p render/out/kaggle
# Clear it later for this terminal:
Remove-Item Env:KAGGLE_CONFIG_DIR
```

**Command Prompt (cmd):**

```bat
set KAGGLE_CONFIG_DIR=%USERPROFILE%\.kaggle-second
kaggle kernels push -p render/
kaggle kernels status <second-username>/inside-the-machine-gpu
kaggle kernels output <second-username>/inside-the-machine-gpu -p render/out/kaggle
set KAGGLE_CONFIG_DIR=
```

**bash / zsh:**

```bash
export KAGGLE_CONFIG_DIR="$HOME/.kaggle-second"
kaggle kernels push -p render/
kaggle kernels status <second-username>/inside-the-machine-gpu
kaggle kernels output <second-username>/inside-the-machine-gpu -p render/out/kaggle
unset KAGGLE_CONFIG_DIR
```

The kernel must be pushed under the same Kaggle account whose username appears
in the metadata `"id"`. Switch the `"id"` back to the primary username before
pushing with the primary credentials again.

## Notes

- Rendering uses `--device CUDA`; if the kernel starts without a CUDA device,
  `scenes/scene.py`/`scenes/cpu_cutaway.py` fail loudly instead of silently
  falling back to CPU.
- Everything under `render/out/` is ignored by Git and is never committed.
- The kernel works from a public clone of
  `https://github.com/N-A-I-T-I-K/blender-cloud.git` (`main` branch), so push
  scene changes to GitHub before pushing the kernel.
