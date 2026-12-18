"""Supra MK5 Drift - cinematic 60-second sunset drift scene.

Headless Blender scene (Blender 4.2, Cycles, CPU):

- A low-poly sports car (built from primitives) drives down a sunset road
- 6 camera shots, always aimed at the car:
  1. Wide establishing (car approaches)
  2. Low-angle pass-by
  3. Drift sequence (side view)
  4. Brake moment (behind the car, brake lights)
  5. Drift exit
  6. Final shot (car drives away)
- Sunset sky gradient + low golden sun + purple fill light

Usage:
    blender -b --python-exit-code 1 -P scenes/supra_drift.py -- --samples 32

    # quick test
    blender -b --python-exit-code 1 -P scenes/supra_drift.py -- --start-frame 1 --end-frame 3 --samples 8

Arguments after ``--``:
    --start-frame / --end-frame  Range inside 1..1800 (default: 1..1800)
    --samples                    Cycles samples (default: 32)
    --device                     CPU or CUDA (default: CPU)
    --resolution-x / -y          Output resolution (default: 1280x720)
    --output-dir                 Output directory (default: render/out/supra_drift)

Every frame (even a single one) is written as ``<output-dir>/frame_NNNN.png``.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

# Relative on purpose: GitHub Actions runs from the repo root and the upload
# step globs a relative path.
DEFAULT_OUTPUT_DIR = Path("render") / "out" / "supra_drift"

FPS = 30
TOTAL_FRAMES = 1800  # 60 seconds

# -- Scene layout ---------------------------------------------------
ROAD_WIDTH = 10.0
ROAD_Y_MIN = -60.0
ROAD_Y_MAX = 40.0
ROAD_LENGTH = ROAD_Y_MAX - ROAD_Y_MIN
ROAD_Y_CENTER = (ROAD_Y_MAX + ROAD_Y_MIN) / 2.0
GUARD_X = ROAD_WIDTH / 2.0 + 0.5
WHEEL_RADIUS = 0.34
CAR_START_Y = 30.0
DRIFT_YAW_DEG_PER_UNIT = 12.0   # extra yaw (deg) per unit of sideways slide

# -- Camera keyframes -----------------------------------------------
# (frame, cam_x, cam_y, cam_z, focal_length_mm). The camera always looks at the car.
CAM_KEYFRAMES = (
    (1,     4.0,  -8.0, 2.0, 35.0),   # 1. wide establishing
    (240,   4.0,  -8.0, 1.8, 35.0),
    (480,  -5.0, -12.0, 0.8, 45.0),   # 2. low-angle pass-by
    (720,   9.0,  -6.0, 1.5, 50.0),   # 3. drift, side view
    (1080, 10.0, -12.0, 1.5, 50.0),
    (1320,  2.0, -14.0, 1.4, 55.0),   # 4. behind the car, braking
    (1560,  6.0, -22.0, 2.5, 40.0),   # 5. drift exit
    (1800,  4.0, -34.0, 3.5, 35.0),   # 6. final shot
)

# -- Car keyframes ----------------------------------------------------
# (frame, car_y, drift_x). Car drives toward -Y and slides sideways in X.
CAR_KEYFRAMES = (
    (1,     30.0, 0.0),
    (240,   15.0, 0.0),
    (480,   -5.0, 0.0),
    (720,  -15.0, 1.5),
    (1080, -20.0, 3.0),
    (1320, -25.0, 2.0),
    (1560, -35.0, 1.0),
    (1800, -50.0, 0.0),
)

# -- Colours (linear RGB) -------------------------------------------
SKY_TOP = (0.12, 0.05, 0.22)       # purple
SKY_MID = (0.75, 0.30, 0.15)       # orange
SKY_BOT = (1.00, 0.60, 0.25)       # warm yellow at the horizon
SUN_COLOR = (1.0, 0.70, 0.35)
SUN_DIR = Vector((0.5, -0.3, -0.8)).normalized()    # direction the light travels
FILL_COLOR = (0.35, 0.30, 0.70)
FILL_DIR = Vector((-0.4, 0.5, -0.6)).normalized()
TAILLIGHT_COLOR = (1.0, 0.10, 0.05)
ROAD_COLOR = (0.08, 0.08, 0.09)
LINE_COLOR = (0.90, 0.90, 0.85)
GUARDRAIL_COLOR = (0.55, 0.55, 0.58)
MOUNTAIN_COLOR = (0.20, 0.12, 0.25)
GROUND_COLOR = (0.10, 0.07, 0.09)
CAR_PAINT = (0.60, 0.02, 0.02)
WHEEL_COLOR = (0.55, 0.55, 0.58)
TIRE_COLOR = (0.02, 0.02, 0.02)
WINDOW_COLOR = (0.05, 0.08, 0.12)


# -- Arguments / device ---------------------------------------------

def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse arguments passed to Blender after the ``--`` separator."""
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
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


def configure_device(scene, device: str) -> None:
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


# -- Materials ----------------------------------------------------------

def make_material(
    name: str,
    base_color: tuple[float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.5,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
):
    """Create a Principled BSDF material."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Alpha"].default_value = alpha
        if emission:
            ec = bsdf.inputs.get("Emission Color")
            if ec:
                ec.default_value = (*emission, 1.0)
            es = bsdf.inputs.get("Emission Strength")
            if es:
                es.default_value = emission_strength
    return mat


# -- Geometry helpers (no bpy.ops: they depend on UI context) -----------

def _link(obj) -> None:
    bpy.context.scene.collection.objects.link(obj)


def _box_mesh(name: str, size):
    """Cuboid mesh centred on the origin, faces wound outward."""
    sx, sy, sz = (size[0] / 2.0, size[1] / 2.0, size[2] / 2.0)
    verts = [
        (-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
        (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz),
    ]
    faces = [
        (0, 3, 2, 1),  # bottom
        (4, 5, 6, 7),  # top
        (0, 1, 5, 4),  # -Y
        (1, 2, 6, 5),  # +X
        (2, 3, 7, 6),  # +Y
        (3, 0, 4, 7),  # -X
    ]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    return mesh


def _cylinder_mesh(name: str, radius: float, depth: float, segments: int):
    """Cylinder along Z, centred on the origin, faces wound outward."""
    n = segments
    half = depth / 2.0
    verts = []
    for z in (-half, half):
        for i in range(n):
            a = 2.0 * math.pi * i / n
            verts.append((radius * math.cos(a), radius * math.sin(a), z))
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))                 # side
    faces.append(tuple(range(n, 2 * n)))                   # top cap
    faces.append(tuple(reversed(range(n))))                # bottom cap
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    return mesh


def add_empty(name: str, location, parent=None):
    obj = bpy.data.objects.new(name, None)
    obj.location = location
    _link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def add_box(name, size, location, material, *, parent=None, rotation=(0.0, 0.0, 0.0)):
    """Add an axis-aligned box."""
    mesh = _box_mesh(name, size)
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    _link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def add_cylinder(name, radius, depth, location, material, *, segments=16,
                 parent=None, rotation=(0.0, 0.0, 0.0)):
    """Add a cylinder (axis along local Z)."""
    mesh = _cylinder_mesh(name, radius, depth, segments)
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = rotation
    _link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def point_at(obj, target) -> None:
    """Rotate object so its local -Z axis looks at target."""
    direction = Vector(target) - Vector(obj.location)
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


# -- Car ----------------------------------------------------------------

def build_supra():
    """Build a low-poly sports car from primitives. Car faces +X."""
    root = add_empty("Supra_Root", (0.0, 0.0, 0.0))

    car_mat = make_material("CarPaint", CAR_PAINT, metallic=0.6, roughness=0.25)
    tire_mat = make_material("Tire", TIRE_COLOR, roughness=0.9)
    wheel_mat = make_material("Wheel", WHEEL_COLOR, metallic=0.9, roughness=0.3)
    window_mat = make_material("Window", WINDOW_COLOR, roughness=0.05, alpha=0.8)
    light_mat = make_material(
        "Taillight", (0.5, 0.05, 0.02),
        emission=TAILLIGHT_COLOR, emission_strength=8.0,
    )
    head_mat = make_material(
        "Headlight", (0.8, 0.85, 0.9),
        emission=(0.9, 0.95, 1.0), emission_strength=6.0,
    )

    # Body
    add_box("Body_Lower", (4.4, 1.85, 0.50), (0.0, 0.0, 0.55), car_mat, parent=root)
    add_box("Body_Hood", (1.3, 1.70, 0.14), (1.45, 0.0, 0.87), car_mat, parent=root)
    add_box("Body_Cabin", (1.9, 1.60, 0.46), (-0.25, 0.0, 1.03), car_mat, parent=root)
    add_box("Body_Deck", (1.2, 1.70, 0.20), (-1.50, 0.0, 0.90), car_mat, parent=root)
    add_box("Body_FrontBumper", (0.25, 1.80, 0.40), (2.15, 0.0, 0.45), car_mat, parent=root)
    add_box("Body_RearBumper", (0.25, 1.80, 0.40), (-2.15, 0.0, 0.45), car_mat, parent=root)

    # Glass
    add_box("Window_Windshield", (0.06, 1.50, 0.46), (0.72, 0.0, 1.03), window_mat,
            parent=root, rotation=(0.0, math.radians(-30), 0.0))
    add_box("Window_Rear", (0.06, 1.50, 0.40), (-1.20, 0.0, 1.03), window_mat,
            parent=root, rotation=(0.0, math.radians(30), 0.0))
    add_box("Window_Side_L", (1.5, 0.03, 0.32), (-0.20, 0.81, 1.03), window_mat, parent=root)
    add_box("Window_Side_R", (1.5, 0.03, 0.32), (-0.20, -0.81, 1.03), window_mat, parent=root)

    # Wheels: an empty pivot per wheel (spun about its local Y axis) with the
    # tyre and rim as children, rotated so the cylinder axis lies along Y.
    wheel_positions = (
        ("FL", 1.35, 0.92), ("FR", 1.35, -0.92),
        ("RL", -1.35, 0.92), ("RR", -1.35, -0.92),
    )
    axle = (math.radians(90), 0.0, 0.0)
    for tag, x, y in wheel_positions:
        pivot = add_empty(f"WheelPivot_{tag}", (x, y, WHEEL_RADIUS), parent=root)
        add_cylinder(f"Tire_{tag}", WHEEL_RADIUS, 0.26, (0.0, 0.0, 0.0), tire_mat,
                     segments=24, parent=pivot, rotation=axle)
        add_cylinder(f"Rim_{tag}", WHEEL_RADIUS * 0.7, 0.28, (0.0, 0.0, 0.0), wheel_mat,
                     segments=8, parent=pivot, rotation=axle)

    # Lights
    add_box("Taillight_L", (0.06, 0.50, 0.12), (-2.22, 0.55, 0.75), light_mat, parent=root)
    add_box("Taillight_R", (0.06, 0.50, 0.12), (-2.22, -0.55, 0.75), light_mat, parent=root)
    add_box("Headlight_L", (0.06, 0.40, 0.12), (2.28, 0.60, 0.65), head_mat, parent=root)
    add_box("Headlight_R", (0.06, 0.40, 0.12), (2.28, -0.60, 0.65), head_mat, parent=root)

    return root


# -- Road, sky ------------------------------------------------------------

def build_road() -> None:
    """Build ground, road, guardrails, mountains and the sky."""
    road_mat = make_material("Road", ROAD_COLOR, roughness=0.85)
    line_mat = make_material("RoadLine", LINE_COLOR, roughness=0.6)
    guard_mat = make_material("Guardrail", GUARDRAIL_COLOR, metallic=0.7, roughness=0.4)
    ground_mat = make_material("Ground", GROUND_COLOR, roughness=1.0)
    mountain_mat = make_material("Mountains", MOUNTAIN_COLOR, roughness=0.95)

    add_box("Ground", (600.0, 600.0, 0.1), (0.0, ROAD_Y_CENTER, -0.12), ground_mat)
    add_box("Road_Surface", (ROAD_WIDTH, ROAD_LENGTH, 0.05), (0.0, ROAD_Y_CENTER, -0.025), road_mat)

    # Dashed centre line
    for i in range(29):
        y = ROAD_Y_MIN + 2.0 + i * 3.5
        add_box("RoadLine", (0.15, 1.6, 0.01), (0.0, y, 0.006), line_mat)
    # Solid edge lines
    for side in (-1, 1):
        add_box("EdgeLine", (0.12, ROAD_LENGTH, 0.01),
                (side * (ROAD_WIDTH / 2.0 - 0.3), ROAD_Y_CENTER, 0.006), line_mat)

    # Guardrails and posts
    for side in (-1, 1):
        add_box("Guardrail", (0.12, ROAD_LENGTH, 0.35),
                (side * GUARD_X, ROAD_Y_CENTER, 0.70), guard_mat)
        for i in range(29):
            y = ROAD_Y_MIN + 2.0 + i * 3.5
            add_box("GuardrailPost", (0.12, 0.12, 0.8), (side * GUARD_X, y, 0.4), guard_mat)

    # Distant mountain silhouettes (side rows + far backdrops)
    for side in (-1, 1):
        for i in range(-5, 6):
            h = 6.0 + 6.0 * abs(math.sin(i * 0.9))
            add_box("Mountain", (8.0, 10.0, h),
                    (side * 45.0, ROAD_Y_CENTER + i * 12.0, h / 2.0 - 0.5), mountain_mat)
    for end_y in (-110.0, 90.0):
        for i in range(-6, 7):
            h = 8.0 + 8.0 * abs(math.sin(i * 1.3))
            add_box("Mountain", (12.0, 8.0, h), (i * 12.0, end_y, h / 2.0 - 0.5), mountain_mat)

    build_sky()


def build_sky() -> None:
    """World gradient: horizon yellow -> orange -> purple overhead."""
    world = bpy.data.worlds.new("SunsetSky")
    bpy.context.scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputWorld")
    bg = nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.0

    coords = nodes.new("ShaderNodeTexCoord")
    sep = nodes.new("ShaderNodeSeparateXYZ")
    map_range = nodes.new("ShaderNodeMapRange")
    map_range.inputs["From Min"].default_value = -0.10
    map_range.inputs["From Max"].default_value = 0.85
    map_range.inputs["To Min"].default_value = 0.0
    map_range.inputs["To Max"].default_value = 1.0
    ramp = nodes.new("ShaderNodeValToRGB")
    elements = ramp.color_ramp.elements
    elements[0].position = 0.0
    elements[0].color = (*SKY_BOT, 1.0)
    elements[1].position = 1.0
    elements[1].color = (*SKY_TOP, 1.0)
    mid = elements.new(0.40)
    mid.color = (*SKY_MID, 1.0)

    links.new(coords.outputs["Generated"], sep.inputs["Vector"])
    links.new(sep.outputs["Z"], map_range.inputs["Value"])
    links.new(map_range.outputs["Result"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bg.inputs["Color"])
    links.new(bg.outputs["Background"], output.inputs["Surface"])


# -- Lights -----------------------------------------------------------------

def _sun_light(name: str, energy: float, color, direction: Vector, angle_deg: float):
    data = bpy.data.lights.new(name=name, type="SUN")
    data.energy = energy
    data.color = color
    data.angle = math.radians(angle_deg)
    obj = bpy.data.objects.new(name=name, object_data=data)
    obj.location = (0.0, 0.0, 20.0)
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    _link(obj)
    return obj


def build_sun():
    """Low golden sun."""
    return _sun_light("Sun_Light", 5.0, SUN_COLOR, SUN_DIR, 3.0)


def build_fill_light():
    """Purple-blue fill light from the opposite side."""
    return _sun_light("Fill_Light", 1.0, FILL_COLOR, FILL_DIR, 10.0)


# -- Animation helpers ----------------------------------------------------

def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smoothstep(t: float) -> float:
    return t * t * (3 - 2 * t)


def _interpolate(keyframes, frame: float) -> tuple:
    """Smoothly interpolate all columns after the frame number."""
    for i in range(len(keyframes) - 1):
        f0, f1 = keyframes[i][0], keyframes[i + 1][0]
        if f0 <= frame <= f1:
            t = smoothstep((frame - f0) / (f1 - f0))
            return tuple(
                lerp(keyframes[i][j], keyframes[i + 1][j], t)
                for j in range(1, len(keyframes[i]))
            )
    return tuple(keyframes[-1][1:])


def get_camera_state(frame: float) -> tuple[float, float, float, float]:
    """Return (cam_x, cam_y, cam_z, focal_length_mm)."""
    return _interpolate(CAM_KEYFRAMES, frame)


def get_car_position(frame: float) -> tuple[float, float]:
    """Return (car_x, car_y)."""
    car_y, drift_x = _interpolate(CAR_KEYFRAMES, frame)
    return drift_x, car_y


def update_frame(scene, car, frame: int) -> None:
    """Pose the car and camera for one frame."""
    car_x, car_y = get_car_position(frame)

    car.location = (car_x, car_y, 0.0)
    car.rotation_euler = (0.0, 0.0, math.radians(-90.0 + DRIFT_YAW_DEG_PER_UNIT * car_x))

    # Wheels roll with the distance travelled
    spin = (CAR_START_Y - car_y) / WHEEL_RADIUS
    for child in car.children:
        if child.name.startswith("WheelPivot"):
            child.rotation_euler = (0.0, spin, 0.0)

    cx, cy, cz, lens = get_camera_state(frame)
    camera = scene.camera
    camera.location = (cx, cy, cz)
    camera.data.lens = lens
    point_at(camera, (car_x, car_y, 0.8))


# -- Scene build ----------------------------------------------------------

def build_scene(args: argparse.Namespace):
    """Build the complete drift scene."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    build_road()
    car = build_supra()
    sun = build_sun()
    build_fill_light()

    camera_data = bpy.data.cameras.new(name="Camera")
    camera_data.lens = 35.0
    camera_data.clip_end = 1000.0
    camera = bpy.data.objects.new(name="Camera", object_data=camera_data)
    _link(camera)
    scene.camera = camera

    # Cycles
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.cycles.max_bounces = 4
    configure_device(scene, args.device)

    # Output
    scene.render.resolution_x = args.resolution_x
    scene.render.resolution_y = args.resolution_y
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.fps = FPS
    scene.render.fps_base = 1.0

    # Colour management (AgX is the 4.x default; look is left at its default)
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.0

    scene.frame_start = args.start_frame
    scene.frame_end = args.end_frame

    return scene, car, sun


# -- Render ---------------------------------------------------------------

def render_scene(scene, car, args: argparse.Namespace) -> list[Path]:
    """Render each frame as frame_NNNN.png (relative to the working dir)."""
    output_dir = Path(args.output_dir).expanduser()   # keep it relative (do not make it absolute)
    output_dir.mkdir(parents=True, exist_ok=True)

    rendered: list[Path] = []
    for frame in range(args.start_frame, args.end_frame + 1):
        scene.frame_set(frame)
        update_frame(scene, car, frame)
        path = output_dir / f"frame_{frame:04d}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        if not path.exists():
            raise RuntimeError(f"Blender did not write {path}")
        print(f"Saved {path}", flush=True)
        rendered.append(path)
    return rendered


def main() -> None:
    args = parse_args(sys.argv)
    scene, car, _sun = build_scene(args)
    rendered = render_scene(scene, car, args)
    print(f"Rendered {len(rendered)} frame(s) with Cycles on {args.device}.", flush=True)


if __name__ == "__main__":
    main()
