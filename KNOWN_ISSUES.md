# Known Issues & Fixes — blender-cloud

> Documented to prevent recurring mistakes, especially around uploads/downloads and path resolution.

---

## Critical Issues

### 1. "No files were found" on upload (REAL root causes)

**Symptom**: `Error: No files were found with the provided path: render/out/supra_drift/frame_*.png`

**What it was NOT**: `Path.resolve()`. It only turns a relative path into an absolute path to the *same* place, so it does not break the upload glob. Removing it changed nothing.

**Real causes (all fixed)**:
1. **Blender exits 0 when the Python script crashes.** `blender -b -P x.py` prints a traceback but returns success, so `set -e` never fires, the render step looks green and no frames exist. **Always run `blender -b --python-exit-code 1 -P ...`.**
2. The script crashed during scene build (see issues 9-15), so nothing was rendered.
3. Single-frame mode wrote `frame.png` instead of `frame_NNNN.png`, which does not match `frame_*.png`. Every frame is now written as `frame_NNNN.png`.
4. `render(animation=True)` never called `update_frame()`, so the car/camera never moved. Each frame is now posed and rendered in a loop.

**Prevention**: the verify step must FAIL (`test "$COUNT" -eq "$EXPECTED"`), not just print.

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

### 9. Blender API / Python mistakes found in supra_drift.py

| Wrong | Why it fails | Right |
|-------|--------------|-------|
| `(0.5, -0.3, -0.8).normalized()` | tuples have no `.normalized()` | `Vector((0.5, -0.3, -0.8)).normalized()` |
| `bpy.data.surfaces.new(...)` | `bpy.data.surfaces` does not exist | delete it; create a world with `bpy.data.worlds.new()` |
| `bpy.context.scene.world` after `read_factory_settings(use_empty=True)` | there is no world (it is `None`) | `world = bpy.data.worlds.new(..); scene.world = world` |
| `scene.cycles.denoiser = "OPTICAL"` | invalid enum | `"OPENIMAGEDENOISE"` |
| `scene.cycles.use_denoising_hint`, `tile_size = 0` | property missing / invalid | remove |
| `obj.children["Wheels"] = ...` / `children.get()` | `children` is a read-only tuple | create the object, set `child.parent = parent`, iterate `children` |
| `add_cylinder(..., parent=...)` | function had no `parent` parameter | add the parameter |
| `material.transparent`, `bsdf.inputs["Specular"]` | removed / renamed in 4.x | drop it / `"Specular IOR Level"` |
| `emptyobject.particle_systems.new()` | not an API; empties cannot hold particles | particle modifier on a mesh (not used now) |
| `get_camera_state`: `range(1, 9)` on 8-tuple | IndexError | `range(1, len(row))` |
| `get_car_position` last-keyframe branch | returned (y, x) while others returned (x, y) | same order everywhere |
| `scene.view_settings.look = "AgX - ..."` | look names differ between 4.x versions | leave at default |
| `bpy.ops.mesh.primitive_*` + `transform_apply` | needs UI/selection context | build meshes with `from_pydata` |

**Prevention**: avoid `bpy.ops` in headless scripts; check names against the Blender 4.2 Python API docs.

### 10. Scene logic fixes
- Wheels are individual pivot empties spun on their own axis (spinning a shared parent orbits the wheels around the car).
- Camera always aims at the car with `point_at()`.
- Car yaw is set (-90 degrees points +X nose down -Y); the road is long enough (y -60..40) for the whole car path.

### 11. Frame count vs time limit
1800 frames cannot render in one job inside 120 minutes. The workflow now has a `plan` job that splits the range into chunks (`chunk-size`, default 100) and renders them in parallel; `assemble` merges all `supra-frames-*` artifacts (`merge-multiple: true`).
First time a new scene is rendered, test `frame-start=1 frame-end=3 samples=8 resolution-percentage=25` and look at the log timing before launching the full run.

### 12. workflow_dispatch input keys
Only `description`, `required`, `default`, `type`, `options` are valid. `minimum`, `maximum` and `step` are not valid there.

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

### Running Blender in CI

```bash
blender -b --python-exit-code 1 -P scenes/supra_drift.py -- --samples 32 --output-dir render/out/supra_drift
```

Keep output paths relative to the repo root; write frames as `frame_NNNN.png`.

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
| Upload finds nothing | Render step green, no frames | `--python-exit-code 1`; fix the traceback; verify step must fail |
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
- The upload/download issue persists after applying all fixes
- There are unexpected errors in the render or assemble steps
- The frames are written but the glob pattern still doesn't match
- There are timing issues between steps

Don't escalate when:
- The issue is clearly documented above
- The fix is straightforward (path resolution, glob pattern, etc.)
- The verification step shows the frames exist

---

*Last updated: 2026-12-18*
