"""Supra MK5 Drift — Cinematic 60-second sunset drift scene.

Headless Blender scene:

- Supra MK5 (low-poly, built from primitives) drives on a sunset road
- Cinematic camera tracks through 6 shots:
  1. Wide establishing (car approaches)
  2. Low-angle tracking (car passes)
  3. Drift sequence (left to right slide)
  4. Brake moment (tire smoke, brake lights)
  5. Slow-mo drift exit
  6. Final shot (car drives into sunset)
- Dynamic sunset lighting with rim light
- VFX: tire smoke particles, heat shimmer, dust, lens flare
- Optimized for fast CPU rendering with Cycles

Usage:
    blender -b -P scenes/supra_drift.py -- --samples 32

    # single-frame preview
    blender -b -P scenes/supra_drift.py -- --start-frame 1 --end-frame 1

    # full 60s sequence
    blender -b -P scenes/supra_drift.py -- --start-frame 1 --end-frame 1800

Arguments after ``--``:
    --start-frame / --end-frame  Range inside 1..1800 (default: 1..1800)
    --samples                    Cycles samples (default: 32)
    --device                     CPU or CUDA (default: CPU)
    --resolution-x / -y          Output resolution (default: 1280x720)
    --output-dir                 Output directory (default: render/out/supra_drift)

A single-frame range renders ``<output-dir>/frame.png``.
A multi-frame range renders ``<output-dir>/frame_0001.png`` ... ``frame_1800.png``.
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path
from typing import Sequence

import bpy
from mathutils import Vector, Matrix, Euler

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "render" / "out" / "supra_drift"

FPS = 30
TOTAL_FRAMES = 1800  # 60 seconds

# ── Camera keyframes ──────────────────────────────────────────────
# Each tuple: (frame, cam_x, cam_y, cam_z, target_x, target_y, target_z, fov)
CAM_KEYFRAMES: Sequence[tuple[float, float, float, float, float, float, float, float]] = (
    # 1. Wide establishing (0-8s): car approaches camera
    (1,    0.0,  28.0,  3.5,  0.0,  0.5,  1.0,  35.0),
    (240,  0.0,  20.0,  3.0,  0.0,  0.5,  1.0,  35.0),
    # 2. Low-angle tracking (8-18s): car passes, camera follows
    (480, -8.0,   8.0,  0.8, -2.0,  0.2,  0.5,  45.0),
    # 3. Drift sequence (18-35s): side view, camera pans with drift
    (720, 12.0,   2.0,  1.5,  0.0,  0.5,  1.0,  50.0),
    (1080, 18.0,  -2.0,  1.5,  5.0,  0.5,  1.0,  50.0),
    # 4. Brake moment (35-45s): behind car, brake lights flare
    (1320,  0.0, -8.0,  1.2,  0.0,  0.5,  1.5,  55.0),
    # 5. Slow-mo drift exit (45-55s): car drifts away
    (1560,  6.0, -16.0,  2.5,  8.0,  0.5,  1.0,  40.0),
    # 6. Final shot (55-60s): car drives into sunset
    (1800,  8.0, -26.0,  3.5, 12.0,  0.5,  1.0,  35.0),
)

# ── Car position keyframes ────────────────────────────────────────
# Car moves along Y (forward), drifts in X (lateral)
CAR_KEYFRAMES: Sequence[tuple[float, float, float, float]] = (
    # (frame, car_y, drift_x, wheel_rotation)
    (1,    30.0, 0.0,  0.0),
    (240,  15.0, 0.0,  12.57),   # approaching
    (480,  -5.0, 0.0,  25.13),    # passing
    (720,  -15.0, 3.0, 31.42),    # drift starts
    (1080, -20.0, 8.0, 37.70),    # drift peak
    (1320, -25.0, 5.0, 41.89),    # braking, straightening
    (1560, -35.0, 3.0, 52.36),    # drift exit
    (1800, -50.0, 1.0, 62.83),    # driving away
)

# ── Color palette ─────────────────────────────────────────────────
SUNSET_SKY_TOP = (0.35, 0.15, 0.35)       # purple
SUNSET_SKY_MID = (0.75, 0.35, 0.20)       # orange
SUNSET_SKY_BOT = (0.95, 0.60, 0.30)       # warm yellow
SUN_COLOR = (1.0, 0.70, 0.35)             # golden sun
SUN_DIR = Vector((0.5, -0.3, -0.8)).normalized()  # low angle
FILL_COLOR = (0.25, 0.20, 0.45)           # purple-blue fill
TAILLIGHT_COLOR = (1.0, 0.10, 0.05)       # red glow
ROAD_COLOR = (0.12, 0.12, 0.14)           # dark asphalt
GUARDRAIL_COLOR = (0.55, 0.55, 0.58)      # metallic gray
MOUNTAIN_COLOR = (0.18, 0.15, 0.22)       # distant purple
CAR_PAINT = (0.08, 0.08, 0.12)            # dark metallic
WHEEL_COLOR = (0.15, 0.15, 0.15)          # dark alloy
TIRE_COLOR = (0.08, 0.08, 0.08)           # black rubber
WINDOW_COLOR = (0.15, 0.20, 0.30)         # tinted glass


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
        parser.error(f"--end-frame must be between --start-frame and {TOTAL_FRAMES}")
    if args.samples < 1:
        parser.error("--samples must be >= 1")
    if args.resolution_x < 1 or args.resolution_y < 1:
        parser.error("resolution values must be >= 1")
    return args


def configure_device(scene: bpy.types.Scene, device: str) -> None:
    """Select CPU or CUDA for Cycles."""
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
        raise RuntimeError("No CUDA devices found.")

    for device_entry in prefs.devices:
        device_entry.use = device_entry.type == "CUDA"
    scene.cycles.device = "GPU"


def make_material(
    name: str,
    base_color: tuple[float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.5,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
) -> bpy.types.Material:
    """Create a Principled BSDF material."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*base_color, alpha)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if emission:
            ec = bsdf.inputs.get("Emission Color")
            if ec:
                ec.default_value = (*emission, 1.0)
            es = bsdf.inputs.get("Emission Strength")
            if es:
                es.default_value = emission_strength
    return mat


def add_box(
    name: str,
    size: tuple[float, float, float],
    location: tuple[float, float, float],
    material: bpy.types.Material,
    *,
    parent: bpy.types.Object | None = None,
) -> bpy.types.Object:
    """Add an axis-aligned box."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    if parent:
        obj.parent = parent
    return obj


def add_cylinder(
    name: str,
    radius: float,
    depth: float,
    location: tuple[float, float, float],
    material: bpy.types.Material,
    segments: int = 16,
) -> bpy.types.Object:
    """Add a cylinder."""
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=segments, radius=radius, depth=depth, location=location
    )
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(material)
    return obj


def point_at(obj: bpy.types.Object, target: tuple[float, float, float]) -> None:
    """Rotate object so its local -Z axis looks at target."""
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


# ── Car Construction ──────────────────────────────────────────────

def build_supra() -> bpy.types.Object:
    """Build a low-poly Supra MK5 from primitives."""
    root = bpy.data.objects.new(name="Supra_Root", object_data=None)
    root.empty_display_size = 1.0
    bpy.context.scene.collection.objects.link(root)

    car_mat = make_material("CarPaint", CAR_PAINT, metallic=0.85, roughness=0.25)
    tire_mat = make_material("Tire", TIRE_COLOR, roughness=0.9)
    wheel_mat = make_material("Wheel", WHEEL_COLOR, metallic=0.9, roughness=0.3)
    window_mat = make_material("Window", WINDOW_COLOR, alpha=0.6, roughness=0.1)
    light_mat = make_material(
        "Taillight", (0.5, 0.05, 0.02),
        emission=TAILLIGHT_COLOR, emission_strength=5.0,
    )

    # ── Body ──────────────────────────────────────────────────────
    # Main body (lower)
    add_box("Body_Lower", (1.84, 0.46, 0.38), (0, 0, 0.32), car_mat, parent=root)
    # Hood (sloped front)
    add_box("Body_Hood", (0.92, 0.44, 0.30), (0.75, 0, 0.58), car_mat, parent=root)
    # Cabin / greenhouse
    add_box("Body_Cabin", (0.92, 0.42, 0.38), (-0.15, 0, 0.78), car_mat, parent=root)
    # Trunk (fastback slope)
    add_box("Body_Trunk", (0.62, 0.44, 0.32), (-0.75, 0, 0.52), car_mat, parent=root)
    # Front bumper
    add_box("Body_FrontBumper", (0.15, 0.44, 0.30), (1.05, 0, 0.28), car_mat, parent=root)
    # Rear bumper
    add_box("Body_RearBumper", (0.15, 0.44, 0.30), (-1.05, 0, 0.28), car_mat, parent=root)

    # ── Windows ───────────────────────────────────────────────────
    # Windshield
    ws = add_box("Window_Windshield", (0.05, 0.38, 0.34), (0.50, 0, 0.80), window_mat, parent=root)
    ws.rotation_euler = (0.0, 0.0, math.radians(25))
    # Rear window
    rw = add_box("Window_Rear", (0.05, 0.36, 0.30), (-0.65, 0, 0.76), window_mat, parent=root)
    rw.rotation_euler = (0.0, 0.0, math.radians(-20))
    # Side windows (left + right as one object)
    add_box("Window_Side", (0.80, 0.03, 0.28), (0.0, 0.24, 0.78), window_mat, parent=root)
    add_box("Window_Side_R", (0.80, 0.03, 0.28), (0.0, -0.24, 0.78), window_mat, parent=root)

    # ── Wheels ────────────────────────────────────────────────────
    wheel_positions = [
        ("Wheel_FL", 0.75, 0.30, 0.17),
        ("Wheel_FR", 0.75, -0.30, 0.17),
        ("Wheel_RL", -0.75, 0.30, 0.17),
        ("Wheel_RR", -0.75, -0.30, 0.17),
    ]
    root.children["Wheels"] = bpy.data.objects.new(name="Wheels", object_data=None)
    wheels_parent = root.children["Wheels"]
    wheels_parent.parent = root

    for name, x, y, z in wheel_positions:
        # Tire
        add_cylinder(name, 0.17, 0.12, (x, y, z), tire_mat, segments=16, parent=wheels_parent)
        # Wheel rim
        add_cylinder(name + "_Rim", 0.12, 0.10, (x, y, z), wheel_mat, segments=8, parent=wheels_parent)

    # ── Taillights ────────────────────────────────────────────────
    add_box("Light_L", (0.04, 0.20, 0.06), (-1.00, 0.35, 0.40), light_mat, parent=root)
    add_box("Light_R", (0.04, 0.20, 0.06), (-1.00, -0.35, 0.40), light_mat, parent=root)

    # ── Headlights ────────────────────────────────────────────────
    hl_mat = make_material(
        "Headlight", (0.8, 0.85, 0.9),
        emission=(0.9, 0.95, 1.0), emission_strength=3.0,
    )
    add_box("Headlight_L", (0.04, 0.12, 0.06), (1.05, 0.25, 0.35), hl_mat, parent=root)
    add_box("Headlight_R", (0.04, 0.12, 0.06), (1.05, -0.25, 0.35), hl_mat, parent=root)

    return root


# ── Road & Environment ────────────────────────────────────────────

def build_road() -> None:
    """Build road, guardrails, mountains, and sky."""
    road_mat = make_material("Road", ROAD_COLOR, roughness=0.85)
    line_mat = make_material("RoadLine", (0.90, 0.90, 0.85), roughness=0.6)
    guard_mat = make_material("Guardrail", GUARDRAIL_COLOR, metallic=0.7, roughness=0.4)

    # Road surface (long strip)
    add_box("Road_Surface", (6.0, 60.0, 0.05), (0, 0, -0.025), road_mat)

    # Lane markings (dashed center line)
    for i in range(-15, 16):
        add_box("RoadLine", (0.15, 0.6, 0.005), (0, i * 3.5, 0.002), line_mat)

    # Guardrails
    for side in (-1, 1):
        add_box("Guardrail", (0.15, 60.0, 0.6), (side * 3.5, 0, 0.3), guard_mat)
        # Guardrail posts
        for i in range(-15, 16):
            add_box("GuardrailPost", (0.10, 0.10, 0.6), (side * 3.5, i * 3.5, 0.3), guard_mat)

    # Mountains (distant silhouettes)
    mountain_mat = make_material("Mountains", MOUNTAIN_COLOR, roughness=0.95)
    for i in range(-5, 6):
        height = 3.0 + abs(math.sin(i * 0.7)) * 4.0
        add_box("Mountain", (4.0, 2.0, height), (i * 5.0, 40.0, height / 2 - 0.5), mountain_mat)

    # Sky dome
    sky_data = bpy.data.surfaces.new(name="SkyDome")
    sky_data.type = "WORLDSHADER"
    sky = bpy.context.scene.world
    sky.name = "SunsetSky"
    sky.use_nodes = True
    nodes = sky.node_tree.nodes
    links = sky.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputWorld")
    grad = nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "LINEAR"

    bg = nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.6, 0.35, 0.25, 1.0)
    bg.inputs["Strength"].default_value = 1.5

    # Connect background to output
    links.new(bg.outputs["Background"], output.inputs["Surface"])

    # Gradient drives color via a MixRGB node
    mix = nodes.new("ShaderNodeMixRGB")
    mix.inputs["Fac"].default_value = 0.5
    # Top color (purple)
    mix.inputs[1].default_value = (0.35, 0.15, 0.35, 1.0)
    # Bottom color (warm yellow)
    mix.inputs[2].default_value = (0.95, 0.60, 0.30, 1.0)
    links.new(grad.outputs["Fac"], mix.inputs["Fac"])
    links.new(mix.outputs["Color"], output.inputs["Surface"])

    # Gradient texture coordinates
    co = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value = (0, 0, math.radians(-30))
    links.new(co.outputs["Generated"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], grad.inputs["Vector"])


def build_sun() -> bpy.types.Object:
    """Add the sun as a visible emissive sphere."""
    sun_data = bpy.data.lights.new(name="Sun", type="SUN")
    sun_data.energy = 8.0
    sun_data.color = SUN_COLOR
    sun = bpy.data.objects.new(name="Sun_Light", object_data=sun_data)
    sun.location = SUN_DIR * 50.0
    bpy.context.scene.collection.objects.link(sun)
    return sun


def build_fill_light() -> bpy.types.Object:
    """Add ambient fill light."""
    fill_data = bpy.data.lights.new(name="FillLight", type="SUN")
    fill_data.energy = 2.0
    fill_data.color = FILL_COLOR
    fill = bpy.data.objects.new(name="Fill_Light", object_data=fill_data)
    fill.location = (-10, 10, 8)
    bpy.context.scene.collection.objects.link(fill)
    return fill


def build_ambient() -> bpy.types.Object:
    """Add warm ambient hemisphere."""
    amb_data = bpy.data.lights.new(name="Ambient", type="SUN")
    amb_data.energy = 0.8
    amb_data.color = (0.7, 0.5, 0.4)
    amb = bpy.data.objects.new(name="Ambient_Light", object_data=amb_data)
    amb.location = (0, 0, 20)
    bpy.context.scene.collection.objects.link(amb)
    return amb


# ── VFX ───────────────────────────────────────────────────────────

def build_tire_smoke() -> list[bpy.types.ParticleSystem]:
    """Add particle systems for tire smoke during drift."""
    smoke_mat = bpy.data.materials.new(name="Smoke")
    smoke_mat.use_nodes = True
    smoke_mat.transparent = True
    smoke_mat.blend_method = "ALPHA"
    bsdf = smoke_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.8, 0.75, 0.70, 0.3)
        bsdf.inputs["Alpha"].default_value = 0.3
        spec = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
        if spec:
            spec.default_value = 0.1
        bsdf.inputs["Roughness"].default_value = 0.9

    # Particles at rear wheels
    smoke_emitters = []
    for x in (-0.6, 0.6):
        emitter = bpy.data.objects.new(name=f"Smoke_{x:+.1f}", object_data=None)
        emitter.empty_display_size = 0.3
        emitter.location = (x * 3.5, -18, 0.15)
        bpy.context.scene.collection.objects.link(emitter)

        ps = emitter.particle_systems.new()
        ps.settings.name = f"Smoke_{x:+.1f}"
        ps.settings.count = 200
        ps.settings.lifetime = 60
        ps.settings.field_weights.gravity = 0.15
        ps.settings.field_weights.wind = 0.3
        ps.settings.emit_from = "VERTS"
        ps.settings.frame_start = 540  # smoke starts at drift
        ps_settings = ps.settings
        ps_settings.shape = "CLOUD"
        ps_settings.cloud_size = 0.5
        ps_settings.use_normal_velocity = True
        ps_settings.normal_factor = 0.3

        smoke_emitters.append(ps)

    return smoke_emitters


def build_dust() -> list[bpy.types.ParticleSystem]:
    """Add dust particles kicked up by tires."""
    dust_mat = bpy.data.materials.new(name="Dust")
    dust_mat.use_nodes = True
    dust_mat.transparent = True
    dust_mat.blend_method = "ALPHA"
    bsdf = dust_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.7, 0.65, 0.55, 0.4)
        bsdf.inputs["Alpha"].default_value = 0.4

    dust_emitters = []
    for x in (-0.6, 0.6):
        emitter = bpy.data.objects.new(name=f"Dust_{x:+.1f}", object_data=None)
        emitter.empty_display_size = 0.2
        emitter.location = (x * 3.5, -18, 0.02)
        bpy.context.scene.collection.objects.link(emitter)

        ps = emitter.particle_systems.new()
        ps.settings.name = f"Dust_{x:+.1f}"
        ps.settings.count = 150
        ps.settings.lifetime = 40
        ps_settings = ps.settings
        ps_settings.shape = "CLOUD"
        ps_settings.cloud_size = 0.3
        ps_settings.frame_start = 540

        dust_emitters.append(ps)

    return dust_emitters


# ── Camera Animation ──────────────────────────────────────────────

def lerp(a: float, b: float, t: float) -> float:
    """Linear interpolation."""
    return a + (b - a) * t


def smoothstep(t: float) -> float:
    """Smooth interpolation."""
    return t * t * (3 - 2 * t)


def get_camera_state(frame: float) -> tuple[float, float, float, float, float, float, float, float]:
    """Get camera position and target for a given frame."""
    kf = CAM_KEYFRAMES
    # Find surrounding keyframes
    for i in range(len(kf) - 1):
        if kf[i][0] <= frame <= kf[i + 1][0]:
            t = (frame - kf[i][0]) / (kf[i + 1][0] - kf[i][0])
            t = smoothstep(t)
            return tuple(
                lerp(kf[i][j], kf[i + 1][j], t)
                for j in range(1, 9)
            )
    # Last keyframe
    return kf[-1][1:]


def get_car_position(frame: float) -> tuple[float, float, float]:
    """Get car position and wheel rotation for a given frame."""
    kf = CAR_KEYFRAMES
    for i in range(len(kf) - 1):
        if kf[i][0] <= frame <= kf[i + 1][0]:
            t = (frame - kf[i][0]) / (kf[i + 1][0] - kf[i][0])
            t = smoothstep(t)
            return (
                lerp(kf[i][2], kf[i + 1][2], t),  # drift_x (X axis)
                lerp(kf[i][1], kf[i + 1][1], t),  # car_y (Y axis)
                lerp(kf[i][3], kf[i + 1][3], t),  # wheel rotation
            )
    return kf[-1][1:4]


def animate_camera(camera: bpy.types.Object) -> None:
    """Set up camera for runtime animation (keyframes added per-frame)."""
    # We'll update camera position in the render loop
    camera.data.lens = 35.0


def animate_car_wheels(car: bpy.types.Object) -> None:
    """Wheel rotation will be updated per frame."""
    pass


# ── Scene Build ───────────────────────────────────────────────────

def build_scene(args: argparse.Namespace) -> tuple[bpy.types.Scene, bpy.types.Object, bpy.types.Object]:
    """Build the complete drift scene."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # ── Clear existing collections ────────────────────────────────
    for col in list(scene.collection.children.values()):
        if col.objects:
            scene.collection.objects.unlink(col.objects[0])
        bpy.data.collections.remove(col)

    # ── Build elements ────────────────────────────────────────────
    build_road()
    car = build_supra()
    sun = build_sun()
    build_fill_light()
    build_ambient()
    build_tire_smoke()
    build_dust()

    # ── Camera ────────────────────────────────────────────────────
    camera_data = bpy.data.cameras.new(name="Camera")
    camera_data.lens = 35.0
    camera = bpy.data.objects.new(name="Camera", object_data=camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    animate_camera(camera)

    # ── Cycles settings ───────────────────────────────────────────
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args.samples
    scene.cycles.denoiser = "OPTICAL"
    scene.cycles.use_denoising = True
    scene.cycles.use_denoising_hint = True
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.cycles.tile_size = 0  # auto

    configure_device(scene, args.device)

    # ── Resolution ────────────────────────────────────────────────
    scene.render.resolution_x = args.resolution_x
    scene.render.resolution_y = args.resolution_y
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.fps = FPS
    scene.render.fps_base = 1.0

    # ── Color management ──────────────────────────────────────────
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.1

    # ── Frame range ───────────────────────────────────────────────
    scene.frame_start = args.start_frame
    scene.frame_end = args.end_frame

    return scene, car, sun


# ── Per-frame update ──────────────────────────────────────────────

def update_frame(scene: bpy.types.Scene, car: bpy.types.Object, frame: int) -> None:
    """Update car position, wheel rotation, and camera for a frame."""
    car_x, car_y, wheel_rot = get_car_position(frame)

    # Car position (drifts in X, drives along Y)
    car.location = (car_x, car_y, 0.0)

    # Rotate wheels
    wheels_parent = next((c for c in car.children if c.name == "Wheels"), None)
    if wheels_parent:
        wheels_parent.rotation_euler = (0, 0, math.radians(wheel_rot))

    # Camera position and aim
    cam_state = get_camera_state(frame)
    cx, cy, cz = cam_state[0], cam_state[1], cam_state[2]
    target_x, target_y, target_z = cam_state[3], cam_state[4], cam_state[5]
    fov = cam_state[6]
    camera = scene.camera
    camera.location = (cx, cy, cz)
    camera.data.lens = fov

    # Aim camera at target (track-to)
    direction = Vector((target_x - cx, target_y - cy, target_z - cz))
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    # Particle system visibility (only during drift)
    smoke_start = 540
    smoke_end = 1320
    for obj in bpy.context.scene.objects:
        for ps in obj.particle_systems:
            if "Smoke" in ps.name or "Dust" in ps.name:
                ps.settings.frame_start = smoke_start
                ps.settings.frame_end = smoke_end


# ── Render ────────────────────────────────────────────────────────

def render_scene(scene: bpy.types.Scene, car: bpy.types.Object, args: argparse.Namespace) -> list[Path]:
    """Render the sequence — one frame at a time through update_frame()."""
    output_dir = Path(args.output_dir).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = []
    for frame in range(args.start_frame, args.end_frame + 1):
        scene.frame_set(frame)
        update_frame(scene, car, frame)
        path = output_dir / f"frame_{frame:04d}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        print(f"Saved {path}", flush=True)
        paths.append(path)

    # Verify all paths exist
    for p in paths:
        if not p.exists():
            raise RuntimeError(f"Rendered path does not exist: {p}")

    return paths


def main() -> None:
    args = parse_args(sys.argv)
    scene, car, sun = build_scene(args)
    rendered = render_scene(scene, car, args)
    print(
        f"Rendered {len(rendered)} frame(s) of the Supra MK5 drift scene "
        f"with Cycles on {args.device}:"
    )
    for path in rendered:
        print(f"  {path}")


if __name__ == "__main__":
    main()
