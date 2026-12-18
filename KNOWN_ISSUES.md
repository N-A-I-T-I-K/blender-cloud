# Known Issues & Fixes — blender-cloud

> Documented to prevent recurring mistakes, especially around uploads/downloads and path resolution.

---

## Critical Issues

### 1. Path Resolution — Absolute vs Relative

**Problem**: `Path.resolve()` converts relative paths to absolute. When Blender writes frames to an absolute path (e.g., `/home/runner/work/.../render/out/supra_drift/`), the upload step's glob pattern (`render/out/supra_drift/frame_*.png`) may not match if the working directory differs.

**Root cause**: `--python-exit-code 1` was also missing — Blender exits 0 even when the script raises, hiding errors. Additionally, the old `render_scene()` used `bpy.ops.render.render(animation=True)` which writes frames via Blender's internal naming, but the upload step expected `frame_XXXX.png` — single-frame renders wrote `frame.png` instead.

**Fix**: 
- Remove `.resolve()` from `output_dir` so frames are written to the relative path.
- Add `--python-exit-code 1` to the blender command.
- Rewrite `render_scene()` to render each frame through `update_frame()` with explicit `frame_XXXX.png` naming.

**Prevention**: Always check whether `Path.resolve()` is needed. For GitHub Actions, relative paths are preferred because the working directory is the repository root. Also use `--python-exit-code 1` to catch script errors.

**Related files**: `scenes/supra_drift.py:627-646`, `scenes/cpu_cutaway.py`

---

### 2. Upload/Download Artifact Mismatch

**Problem**: The render job uploads frames, but the assemble job can't find the artifact. This happens when:
- The upload step's glob pattern doesn't match the written files
- The directory is empty or frames are in a different location
- The artifact name doesn't match between upload and download

**Fix**: 
- Use explicit env vars for paths (`OUTPUT_DIR`)
- Create output directory before rendering
- Verify frames exist before upload
- Use `if-no-files-found: error` to fail fast

**Prevention**: 
- Always add a verification step before upload
- Use consistent path variables across jobs
- Prefer explicit paths over glob patterns when uncertain

---

### 3. Glob Pattern Matching

**Problem**: `frame_*.png` should match `frame_0001.png`, but sometimes the glob doesn't find files due to:
- Case sensitivity
- Different naming patterns
- Files written to a different location

**Fix**: Use `find` command for robust file counting, and verify with `ls` before upload.

**Prevention**: Test glob patterns locally before relying on them in CI.

---

### 4. Particle Systems Location

**Problem**: `bpy.context.scene.particle_systems` may not exist; particles are on objects, not the scene.

**Fix**: Iterate `object.particle_systems` instead of `scene.particle_systems`.

**Related files**: `scenes/supra_drift.py:618-622`

---

### 5. Camera State Unpacking

**Problem**: `get_camera_state()` returns 7 values but was unpacked as 8.

**Fix**: Unpack explicitly: `cam_state = get_camera_state(frame); cx, cy, cz = cam_state[0:3]; fov = cam_state[6]`.

**Related files**: `scenes/supra_drift.py:608-610`

---

### 6. Sky Node Tree Conflicts

**Problem**: Gradient and background both connecting to output's Surface input, causing one to overwrite the other.

**Fix**: Use a MixRGB node driven by the gradient to set color, while the background provides the surface output.

**Related files**: `scenes/supra_drift.py:338-364`

---

### 7. Collection Clearing

**Problem**: `col.objects[0]` fails if a collection is empty.

**Fix**: Check `if col.objects` before unlinking.

**Related files**: `scenes/supra_drift.py:525-528`

---

### 8. ffmpeg Not Installed

**Problem**: `ffmpeg: command not found` in the assemble job.

**Fix**: Add `sudo apt-get install -y ffmpeg` before using ffmpeg.

**Related files**: `.github/workflows/render-supra-drift.yml`

---

### 9. Missing `--python-exit-code 1`

**Problem**: Blender exits 0 even when the Python script raises an exception, so errors are hidden and the workflow step shows green.

**Fix**: Add `--python-exit-code 1` to the blender command: `blender -b --python-exit-code 1 -P scenes/supra_drift.py -- ...`

**Related files**: `.github/workflows/render-supra-drift.yml`

---

### 10. Single-frame naming bug

**Problem**: Old `render_scene()` wrote single frames as `frame.png` instead of `frame_0001.png`, causing the upload glob `frame_*.png` to miss them.

**Fix**: Rewrite `render_scene()` to render every frame through `update_frame()` with explicit `frame_XXXX.png` naming.

**Related files**: `scenes/supra_drift.py:627-646`

---

### 11. Missing per-frame update

**Problem**: Old `render_scene()` called `bpy.ops.render.render(animation=True)` once, which didn't call `update_frame()` for each frame. Camera position, car position, and wheel rotation were static.

**Fix**: Render each frame individually: call `scene.frame_set(frame)`, `update_frame(scene, car, frame)`, then `bpy.ops.render.render(write_still=True)`.

**Related files**: `scenes/supra_drift.py:627-646`

---

### 12. Camera not aimed at target

**Problem**: `get_camera_state()` returns target_x/y/z at indices 3-5, but `update_frame()` only set the camera position, not its rotation. The camera wasn't tracking the car.

**Fix**: Add track-to logic in `update_frame()`: `direction.to_track_quat('-Z', 'Y')` to aim the camera at its target.

**Related files**: `scenes/supra_drift.py:607-613`

---

### 13. Tuple vs Vector `.normalized()` (CRASH at import)

**Problem**: `SUN_DIR = (0.5, -0.3, -0.8).normalized()` uses a plain tuple's `.normalized()` method, which doesn't exist. Crashes with `AttributeError: 'tuple' object has no attribute 'normalized'` at module import time.

**Fix**: `SUN_DIR = Vector((0.5, -0.3, -0.8)).normalized()`.

**Related files**: `scenes/supra_drift.py:93`

---

### 14. Blender 4.x socket name changes

**Problem**: Blender 4.x renamed "Specular" to "Specular IOR Level" on Principled BSDF. Direct indexing `bsdf.inputs["Specular"]` may raise KeyError.

**Fix**: Use `.get("Specular IOR Level") or .get("Specular")` for forward compatibility.

**Related files**: `scenes/supra_drift.py:412`

---

## Patterns to Follow

### Upload/Download Artifacts

```yaml
# Upload step
- name: Upload frames artifact
  uses: actions/upload-artifact@v4
  with:
    name: my-frames
    path: render/out/my_scene/frame_*.png
    if-no-files-found: error
    retention-days: 14

# Download step
- name: Download frames
  uses: actions/download-artifact@v4
  with:
    name: my-frames
    path: render/out/my_scene
```

**Key points**:
- Use consistent artifact names
- Use explicit paths (not just directory names)
- Add verification step before upload
- Use `if-no-files-found: error` to fail fast

---

### Path Resolution in Blender Scripts

```python
# Good: relative path (preferred for GitHub Actions)
output_dir = Path(args.output_dir).expanduser()

# Avoid: absolute path (can cause upload mismatches)
output_dir = Path(args.output_dir).expanduser().resolve()
```

---

### Workflow Structure

```yaml
jobs:
  render:
    steps:
      - checkout
      - install dependencies
      - create output directory
      - render
      - verify frames  # ← Always add this
      - upload artifact

  assemble:
    needs: render
    steps:
      - checkout
      - download artifact
      - verify download  # ← Always add this
      - install ffmpeg
      - assemble MP4
      - upload MP4 artifact
```

---

## Future Considerations

### 1. Large Frame Counts

Rendering 1800 frames at 32 samples on CPU can take 1-2 hours. Consider:
- Using `timeout-minutes: 120` (or higher)
- Monitoring render progress
- Using `--start-frame` and `--end-frame` for testing

### 2. Memory Usage

Blender with Cycles and denoising can use significant RAM. Consider:
- Using `tile_size: 0` (auto) for memory efficiency
- Monitoring memory usage during renders
- Using denoising hint for faster renders

### 3. Artifact Expiration

Artifacts expire after `retention-days`. Consider:
- Setting appropriate retention periods
- Downloading artifacts before they expire
- Using GitHub's artifact API for programmatic access

### 4. Multi-Scene Support

The workflow is currently specific to `supra_drift.py`. Consider:
- Adding a `scene` input to support multiple scenes
- Using conditional paths based on the scene name
- Creating separate workflows for each scene

---

## Quick Reference

| Issue | Symptom | Fix |
|-------|---------|-----|
| Path resolution | Frames written but upload finds nothing | Remove `.resolve()` from `output_dir` |
| Python exit code | Blender exits 0, errors hidden | Add `--python-exit-code 1` |
| Single-frame naming | `frame.png` not matched by `frame_*.png` | Render via `update_frame()` with `frame_XXXX.png` |
| Per-frame update | Static camera/car between frames | Call `update_frame()` per frame |
| Camera aim | Camera not tracking target | Add `to_track_quat('-Z', 'Y')` |
| Artifact not found | "Unable to download artifact(s)" | Verify frames before upload, use explicit paths |
| Glob mismatch | `frame_*.png` not matching files | Use `find` for verification, test glob locally |
| Particle systems | Errors on `scene.particle_systems` | Use `object.particle_systems` |
| Camera unpacking | Wrong number of values | Unpack explicitly |
| Sky nodes | Conflicting inputs | Use MixRGB node |
| Collection clearing | Empty collection error | Check `if col.objects` |
| ffmpeg missing | "command not found" | Install before use |

---

## When to Escalate

Escalate to Claude when:
- The upload/download issue persists after applying all fixes (python-exit-code, per-frame update, track-to)
- There are unexpected errors in the render or assemble steps
- The frames are written but the glob pattern still doesn't match
- There are timing issues between steps

Don't escalate when:
- The issue is clearly documented above
- The fix is straightforward (path resolution, glob pattern, etc.)
- The verification step shows the frames exist

---

*Last updated: 2025-12-18*
