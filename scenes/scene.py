"""Minimal Inside The Machine preview scene for headless Blender.

Builds one cube, a sun light, and a camera, then renders with Cycles.

Usage:
    blender -b -P scenes/scene.py -- --samples 16 --start-frame 1 --end-frame 1

Arguments after ``--``:
    --start-frame / --end-frame  Frame range (default: 1..1)
    --samples                    Cycles samples (default: 16)
    --device                     CPU or CUDA (default: CPU)
    --resolution-x / -y          Output resolution (default: 1280x720)
    --output-dir                 Output directory (default: render/out)

A single-frame range renders ``<output-dir>/frame.png``. A multi-frame range
renders ``<output-dir>/frame_####.png`` for each frame.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "render" / "out"


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse arguments passed to Blender after the ``--`` separator."""
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-frame", type=int, default=1)
    parser.add_argument("--end-frame", type=int, default=1)
    parser.add_argument("--samples", type=int, default=16)
    parser.add_argument("--device", choices=("CPU", "CUDA"), default="CPU")
    parser.add_argument("--resolution-x", type=int, default=1280)
    parser.add_argument("--resolution-y", type=int, default=720)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args(argv)

    if args.start_frame < 1:
        parser.error("--start-frame must be >= 1")
    if args.end_frame < args.start_frame:
        parser.error("--end-frame must be >= --start-frame")
    if args.samples < 1:
        parser.error("--samples must be >= 1")
    if args.resolution_x < 1 or args.resolution_y < 1:
        parser.error("resolution values must be >= 1")
    return args


def configure_device(scene: bpy.types.Scene, device: str) -> None:
    """Select CPU or CUDA for Cycles, failing loudly if CUDA is unavailable."""
    if device == "CPU":
        scene.cycles.device = "CPU"
        return

    cycles_addon = bpy.context.preferences.addons.get("cycles")
    if cycles_addon is None:
        raise RuntimeError("Cycles addon preferences are unavailable")

    prefs = cycles_addon.preferences
    prefs.compute_device_type = "CUDA"
    prefs.get_devices()
    cuda_devices = [d for d in prefs.devices if d.type == "CUDA"]
    if not cuda_devices:
        raise RuntimeError(
            "No CUDA devices found. Run this kernel with a Kaggle GPU enabled."
        )

    for device_entry in prefs.devices:
        device_entry.use = device_entry.type == "CUDA"
    scene.cycles.device = "GPU"


def build_scene(args: argparse.Namespace) -> bpy.types.Scene:
    """Create the preview cube, sun, camera, and render settings."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # Cube
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, 0.0, 1.0))
    cube = bpy.context.active_object
    cube.name = "PreviewCube"

    cube_material = bpy.data.materials.new(name="CubeMaterial")
    cube_material.use_nodes = True
    cube_bsdf = cube_material.node_tree.nodes.get("Principled BSDF")
    if cube_bsdf is not None:
        cube_bsdf.inputs["Base Color"].default_value = (0.05, 0.32, 0.85, 1.0)
        cube_bsdf.inputs["Metallic"].default_value = 0.25
        cube_bsdf.inputs["Roughness"].default_value = 0.3
    cube.data.materials.append(cube_material)

    # Sun light
    sun_data = bpy.data.lights.new(name="Sun", type="SUN")
    sun_data.energy = 3.5
    sun_data.angle = math.radians(4.0)
    sun = bpy.data.objects.new(name="Sun", object_data=sun_data)
    scene.collection.objects.link(sun)
    sun.location = (4.0, -4.0, 6.0)
    sun.rotation_euler = (
        math.radians(45.0),
        0.0,
        math.radians(35.0),
    )

    # Subtle world fill so the shadow side is not pure black
    world = bpy.data.worlds.new(name="PreviewWorld")
    world.use_nodes = True
    scene.world = world
    background = world.node_tree.nodes.get("Background")
    if background is not None:
        background.inputs["Color"].default_value = (0.04, 0.05, 0.08, 1.0)
        background.inputs["Strength"].default_value = 0.5

    # Camera aimed at the cube
    camera_data = bpy.data.cameras.new(name="Camera")
    camera_data.lens = 50.0
    camera = bpy.data.objects.new(name="Camera", object_data=camera_data)
    scene.collection.objects.link(camera)
    camera.location = (4.6, -4.6, 3.8)
    look_target = Vector((0.0, 0.0, 1.0))
    direction = look_target - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera

    # Cycles and output settings
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    configure_device(scene, args.device)

    scene.render.resolution_x = args.resolution_x
    scene.render.resolution_y = args.resolution_y
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.fps = 30
    scene.frame_start = args.start_frame
    scene.frame_end = args.end_frame

    return scene


def render_scene(scene: bpy.types.Scene, args: argparse.Namespace) -> list[Path]:
    """Render a still to frame.png or an image sequence to frame_####.png."""
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.start_frame == args.end_frame:
        scene.frame_set(args.start_frame)
        output_path = output_dir / "frame.png"
        scene.render.filepath = str(output_path)
        bpy.ops.render.render(write_still=True)
        return [output_path]

    scene.render.filepath = str(output_dir / "frame_")
    bpy.ops.render.render(animation=True)
    return [
        output_dir / f"frame_{frame:04d}.png"
        for frame in range(args.start_frame, args.end_frame + 1)
    ]


def main() -> None:
    args = parse_args(sys.argv)
    scene = build_scene(args)
    rendered = render_scene(scene, args)
    print(f"Rendered {len(rendered)} frame(s) with Cycles on {args.device}:")
    for path in rendered:
        print(f"  {path}")


if __name__ == "__main__":
    main()
