"""Inside The Machine #1 - 3D CPU cutaway (seamless 8 s camera orbit).

Headless Blender scene:

- green package substrate
- dark silicon die in the centre
- metallic heat spreader with a front-right quarter cut away
- gold pin grid underneath the package
- dark studio platform and three-point lighting
- slow 360 degree camera orbit, 8 seconds at 30 fps (240 frames)

The orbit angle is ``base_angle + 2*pi*(frame - 1)/240``. Frame 1 starts at the
open cutaway side and frame 240 lands one 1.5 degree step before frame 1, so
looping the rendered sequence is seamless.

Usage:
    blender -b -P scenes/cpu_cutaway.py -- --samples 32

    # single-frame preview
    blender -b -P scenes/cpu_cutaway.py -- --start-frame 1 --end-frame 1

    # GPU render of the full loop
    blender -b -P scenes/cpu_cutaway.py -- --device CUDA --samples 64

Arguments after ``--``:
    --start-frame / --end-frame  Range inside 1..240 (default: 1..240)
    --samples                    Cycles samples (default: 32)
    --device                     CPU or CUDA (default: CPU)
    --resolution-x / -y          Output resolution (default: 1280x720)
    --output-dir                 Output directory (default: render/out/cpu_cutaway)

A single-frame range renders ``<output-dir>/frame.png``. A multi-frame range
renders ``<output-dir>/frame_0001.png`` ... ``<output-dir>/frame_0240.png``.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "render" / "out" / "cpu_cutaway"

FPS = 30
LOOP_SECONDS = 8
TOTAL_FRAMES = FPS * LOOP_SECONDS  # 240

BASE_CAMERA_ANGLE = math.radians(45.0)  # start looking into the cutaway
CAMERA_RADIUS = 11.5
CAMERA_HEIGHT = 6.0
TARGET_HEIGHT = 1.25
CAMERA_LENS_MM = 58.0

# Heat spreader dimensions (local CPU model space)
SPREADER_HALF = 1.95
PLATE_BOTTOM = 0.55
PLATE_TOP = 0.68
PLATE_THICKNESS = PLATE_TOP - PLATE_BOTTOM
PLATE_CENTER_Z = (PLATE_BOTTOM + PLATE_TOP) / 2.0
WALL_THICKNESS = 0.10
WALL_BOTTOM = 0.18
WALL_HEIGHT = PLATE_BOTTOM - WALL_BOTTOM
WALL_CENTER_Z = (WALL_BOTTOM + PLATE_BOTTOM) / 2.0


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse arguments passed to Blender after the ``--`` separator."""
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-frame", type=int, default=1)
    parser.add_argument("--end-frame", type=int, default=TOTAL_FRAMES)
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--device", choices=("CPU", "CUDA"), default="CPU")
    parser.add_argument("--resolution-x", type=int, default=1280)
    parser.add_argument("--resolution-y", type=int, default=720)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args(argv)

    if args.start_frame < 1 or args.start_frame > TOTAL_FRAMES:
        parser.error(f"--start-frame must be between 1 and {TOTAL_FRAMES}")
    if args.end_frame < args.start_frame or args.end_frame > TOTAL_FRAMES:
        parser.error(
            f"--end-frame must be between --start-frame and {TOTAL_FRAMES}"
        )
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


def make_material(
    name: str,
    base_color: tuple[float, float, float],
    metallic: float,
    roughness: float,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    """Create a simple Principled BSDF material."""
    material = bpy.data.materials.new(name=name)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if emission is not None:
            emission_input = bsdf.inputs.get("Emission Color")
            if emission_input is None:
                emission_input = bsdf.inputs.get("Emission")
            if emission_input is not None:
                emission_input.default_value = (*emission, 1.0)
            strength_input = bsdf.inputs.get("Emission Strength")
            if strength_input is not None:
                strength_input.default_value = emission_strength
    return material


def add_box(
    name: str,
    size: tuple[float, float, float],
    location: tuple[float, float, float],
    material: bpy.types.Material,
    *,
    parent: bpy.types.Object | None = None,
    bevel: float = 0.0,
) -> bpy.types.Object:
    """Add an axis-aligned box with real-world dimensions and optional bevel."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    obj.data.materials.append(material)
    if bevel > 0.0:
        modifier = obj.modifiers.new(name="Bevel", type="BEVEL")
        modifier.width = bevel
        modifier.segments = 2
        modifier.limit_method = "ANGLE"
        modifier.angle_limit = math.radians(30.0)

    if parent is not None:
        obj.parent = parent
    return obj


def add_pin_grid(
    name: str,
    material: bpy.types.Material,
    parent: bpy.types.Object,
    *,
    count: int = 14,
    pitch: float = 0.28,
    radius: float = 0.055,
    z_bottom: float = -0.17,
    z_top: float = 0.02,
) -> bpy.types.Object:
    """Build the full gold pin grid as one efficient bmesh object."""
    bm = bmesh.new()
    span = (count - 1) * pitch
    depth = z_top - z_bottom
    center_z = (z_top + z_bottom) / 2.0

    for ix in range(count):
        for iy in range(count):
            x = -span / 2.0 + ix * pitch
            y = -span / 2.0 + iy * pitch
            matrix = Matrix.Translation((x, y, center_z))
            bmesh.ops.create_cone(
                bm,
                cap_ends=True,
                cap_tris=False,
                segments=10,
                radius1=radius,
                radius2=radius,
                depth=depth,
                matrix=matrix,
            )

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name=name, object_data=mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(material)
    obj.parent = parent
    return obj


def point_at(obj: bpy.types.Object, target: tuple[float, float, float]) -> None:
    """Rotate an object so its local -Z axis looks at ``target``."""
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def add_area_light(
    name: str,
    location: tuple[float, float, float],
    target: tuple[float, float, float],
    energy: float,
    size: float,
    color: tuple[float, float, float],
) -> bpy.types.Object:
    """Create an area studio light aimed at ``target``."""
    light_data = bpy.data.lights.new(name=name, type="AREA")
    light_data.energy = energy
    light_data.shape = "SQUARE"
    light_data.size = size
    light_data.color = color
    light = bpy.data.objects.new(name=name, object_data=light_data)
    bpy.context.scene.collection.objects.link(light)
    light.location = location
    point_at(light, target)
    return light


def build_cutaway() -> tuple[bpy.types.Object, list[bpy.types.Object]]:
    """Create the CPU model and studio, returning the camera rig and extras."""
    scene = bpy.context.scene

    materials = {
        "package": make_material(
            "PackagePCB", (0.02, 0.13, 0.065), metallic=0.05, roughness=0.38
        ),
        "die_attach": make_material(
            "DieAttach", (0.55, 0.32, 0.12), metallic=0.9, roughness=0.3
        ),
        "die": make_material(
            "SiliconDie",
            (0.03, 0.075, 0.24),
            metallic=0.4,
            roughness=0.2,
            emission=(0.01, 0.035, 0.14),
            emission_strength=0.35,
        ),
        "spreader": make_material(
            "HeatSpreaderMetal",
            (0.72, 0.75, 0.80),
            metallic=1.0,
            roughness=0.27,
        ),
        "pins": make_material(
            "GoldPins", (0.90, 0.62, 0.18), metallic=1.0, roughness=0.24
        ),
        "platform": make_material(
            "StudioPlatform",
            (0.004, 0.005, 0.008),
            metallic=0.0,
            roughness=0.5,
        ),
    }

    # Root for the whole CPU: raised and tilted so the underside pins show
    # from the opening camera angle.
    cpu_root = bpy.data.objects.new(name="CPU_Model", object_data=None)
    scene.collection.objects.link(cpu_root)
    cpu_root.empty_display_size = 1.0
    cpu_root.location = (0.0, 0.0, TARGET_HEIGHT)
    cpu_root.rotation_euler = (
        math.radians(-14.0),
        math.radians(-10.0),
        0.0,
    )

    # Package substrate (green PCB)
    add_box(
        "Package",
        (4.2, 4.2, 0.18),
        (0.0, 0.0, 0.09),
        materials["package"],
        parent=cpu_root,
        bevel=0.035,
    )

    # Die attach pad + silicon die on top of the package (sized to read
    # clearly through the cutaway opening)
    add_box(
        "DieAttach",
        (2.35, 2.35, 0.03),
        (0.0, 0.0, 0.195),
        materials["die_attach"],
        parent=cpu_root,
        bevel=0.012,
    )
    add_box(
        "Die",
        (2.05, 2.05, 0.10),
        (0.0, 0.0, 0.26),
        materials["die"],
        parent=cpu_root,
        bevel=0.02,
    )

    # Heat spreader: three of four quadrants remain, leaving the
    # front-right (x > 0, y < 0) quarter open so the die is visible.
    h = SPREADER_HALF
    add_box(
        "Spreader_Back",
        (2.0 * h, h, PLATE_THICKNESS),
        (0.0, h / 2.0, PLATE_CENTER_Z),
        materials["spreader"],
        parent=cpu_root,
        bevel=0.035,
    )
    add_box(
        "Spreader_FrontLeft",
        (h, h, PLATE_THICKNESS),
        (-h / 2.0, -h / 2.0, PLATE_CENTER_Z),
        materials["spreader"],
        parent=cpu_root,
        bevel=0.035,
    )

    # Perimeter skirt walls joining the lid to the package (only where the
    # plate exists, so the cutaway stays open).
    t = WALL_THICKNESS
    walls = (
        ("Spreader_Wall_Back", (2.0 * h, t, WALL_HEIGHT), (0.0, h - t / 2.0, WALL_CENTER_Z)),
        ("Spreader_Wall_Left", (t, 2.0 * h, WALL_HEIGHT), (-h + t / 2.0, 0.0, WALL_CENTER_Z)),
        ("Spreader_Wall_FrontLeft", (h, t, WALL_HEIGHT), (-h / 2.0, -h + t / 2.0, WALL_CENTER_Z)),
        ("Spreader_Wall_RightBack", (t, h, WALL_HEIGHT), (h - t / 2.0, h / 2.0, WALL_CENTER_Z)),
    )
    for wall_name, wall_size, wall_location in walls:
        add_box(
            wall_name,
            wall_size,
            wall_location,
            materials["spreader"],
            parent=cpu_root,
            bevel=0.02,
        )

    # Gold pin grid under the package
    add_pin_grid("Pins", materials["pins"], parent=cpu_root)

    # Dark studio platform under the floating CPU
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=96,
        radius=2.9,
        depth=0.10,
        location=(0.0, 0.0, -0.05),
    )
    platform = bpy.context.active_object
    platform.name = "StudioPlatform"
    platform.data.materials.append(materials["platform"])
    platform_bevel = platform.modifiers.new(name="Bevel", type="BEVEL")
    platform_bevel.width = 0.035
    platform_bevel.segments = 2
    platform_bevel.limit_method = "ANGLE"
    platform_bevel.angle_limit = math.radians(30.0)

    # Studio lights (world-fixed, so highlights glide as the camera orbits)
    target = (0.0, 0.0, TARGET_HEIGHT)
    lights = [
        add_area_light(
            "KeyLight",
            (7.0, -7.0, 6.0),
            target,
            energy=1500.0,
            size=5.5,
            color=(1.0, 0.95, 0.88),
        ),
        add_area_light(
            "TopLight",
            (0.0, 0.0, 9.0),
            target,
            energy=800.0,
            size=8.0,
            color=(0.9, 0.95, 1.0),
        ),
        add_area_light(
            "FillLight",
            (-8.0, -2.0, 4.5),
            target,
            energy=600.0,
            size=5.0,
            color=(0.70, 0.82, 1.0),
        ),
        add_area_light(
            "RimLight",
            (1.0, 8.0, 7.0),
            target,
            energy=1200.0,
            size=4.0,
            color=(0.72, 0.84, 1.0),
        ),
    ]

    # Camera rig: rotating the rig about world Z orbits the camera around the
    # CPU while its local aim stays on the axis point at TARGET_HEIGHT.
    camera_rig = bpy.data.objects.new(name="CameraRig", object_data=None)
    scene.collection.objects.link(camera_rig)
    camera_rig.empty_display_size = 1.0
    camera_rig.rotation_mode = "XYZ"

    camera_data = bpy.data.cameras.new(name="Camera")
    camera_data.lens = CAMERA_LENS_MM
    camera = bpy.data.objects.new(name="Camera", object_data=camera_data)
    scene.collection.objects.link(camera)
    camera.location = (0.0, -CAMERA_RADIUS, CAMERA_HEIGHT)
    point_at(camera, (0.0, 0.0, TARGET_HEIGHT))
    camera.parent = camera_rig
    scene.camera = camera

    return camera_rig, lights


def animate_camera_rig(camera_rig: bpy.types.Object) -> None:
    """Keyframe one linear 360 degree orbit over TOTAL_FRAMES frames."""
    camera_rig.rotation_euler = (0.0, 0.0, BASE_CAMERA_ANGLE)
    camera_rig.keyframe_insert(data_path="rotation_euler", index=2, frame=1)

    camera_rig.rotation_euler = (0.0, 0.0, BASE_CAMERA_ANGLE + 2.0 * math.pi)
    camera_rig.keyframe_insert(
        data_path="rotation_euler", index=2, frame=TOTAL_FRAMES + 1
    )

    animation = camera_rig.animation_data
    action = animation.action if animation is not None else None
    if action is not None:
        for fcurve in action.fcurves:
            for keyframe in fcurve.keyframe_points:
                keyframe.interpolation = "LINEAR"


def configure_scene(scene: bpy.types.Scene, args: argparse.Namespace) -> None:
    """Apply Cycles, color management, and output settings."""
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
    scene.render.fps = FPS
    scene.render.fps_base = 1.0
    scene.frame_start = args.start_frame
    scene.frame_end = args.end_frame

    try:
        scene.view_settings.view_transform = "AgX"
    except TypeError:
        pass
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    scene.view_settings.exposure = 0.15


def build_scene(args: argparse.Namespace) -> bpy.types.Scene:
    """Build the complete cutaway scene."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # World: dark backdrop for camera rays, brighter blue-grey studio
    # environment for reflections and fill light so metals never go black.
    world = bpy.data.worlds.new(name="CutawayWorld")
    world.use_nodes = True
    scene.world = world
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputWorld")
    backdrop = nodes.new("ShaderNodeBackground")
    backdrop.inputs["Color"].default_value = (0.008, 0.012, 0.022, 1.0)
    backdrop.inputs["Strength"].default_value = 1.0

    environment = nodes.new("ShaderNodeBackground")
    environment.inputs["Color"].default_value = (0.09, 0.12, 0.18, 1.0)
    environment.inputs["Strength"].default_value = 0.8

    light_path = nodes.new("ShaderNodeLightPath")
    mix_shader = nodes.new("ShaderNodeMixShader")
    links.new(light_path.outputs["Is Camera Ray"], mix_shader.inputs["Fac"])
    links.new(environment.outputs["Background"], mix_shader.inputs[1])
    links.new(backdrop.outputs["Background"], mix_shader.inputs[2])
    links.new(mix_shader.outputs["Shader"], output.inputs["Surface"])

    camera_rig, _lights = build_cutaway()
    animate_camera_rig(camera_rig)
    configure_scene(scene, args)
    return scene


def render_scene(scene: bpy.types.Scene, args: argparse.Namespace) -> list[Path]:
    """Render a still to frame.png or the loop range to frame_####.png."""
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
    print(
        f"Rendered {len(rendered)} frame(s) of the CPU cutaway loop with "
        f"Cycles on {args.device}:"
    )
    for path in rendered:
        print(f"  {path}")


if __name__ == "__main__":
    main()
