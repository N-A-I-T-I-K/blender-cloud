"""Kaggle GPU renderer for Inside The Machine (Blender + Cycles CUDA).

This file is uploaded as a Kaggle *script* kernel together with
``kernel-metadata.json`` (GPU and internet enabled). It:

1. Installs Blender on the Kaggle worker.
2. Clones the public blender-cloud repository (no credentials needed).
3. Runs ``scenes/scene.py`` with Cycles on CUDA.
4. Leaves the rendered frame(s) in ``/kaggle/working/output`` so Kaggle
   publishes them as kernel output.

Change the CONFIG values below and push the kernel again to render a
different scene, frame range, resolution, or sample count.

Fetch the results locally with:
    kaggle kernels output <username>/inside-the-machine-gpu -p render/out/kaggle

Never place Kaggle tokens or kaggle.json in this repository.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuration (edit these before pushing, or set the matching ITM_* env vars)
# ---------------------------------------------------------------------------
REPO_URL = os.environ.get(
    "ITM_REPO_URL", "https://github.com/N-A-I-T-I-K/blender-cloud.git"
)
REPO_REF = os.environ.get("ITM_REPO_REF", "main")
SCENE = os.environ.get("ITM_SCENE", "scenes/scene.py")
START_FRAME = int(os.environ.get("ITM_START_FRAME", "1"))
END_FRAME = int(os.environ.get("ITM_END_FRAME", "1"))
SAMPLES = int(os.environ.get("ITM_SAMPLES", "32"))
RESOLUTION_X = int(os.environ.get("ITM_RESOLUTION_X", "1280"))
RESOLUTION_Y = int(os.environ.get("ITM_RESOLUTION_Y", "720"))

BLENDER_VERSION = "4.2.3"
BLENDER_URL = (
    "https://download.blender.org/release/Blender4.2/"
    f"blender-{BLENDER_VERSION}-linux-x64.tar.xz"
)
BLENDER_DIR = Path("/tmp/blender")
REPO_DIR = Path("/tmp/inside-the-machine-repo")
WORK_DIR = (
    Path("/kaggle/working") if Path("/kaggle/working").is_dir() else Path.cwd()
)
OUTPUT_DIR = WORK_DIR / "output"

APT_PACKAGES = [
    "libxi6",
    "libxxf86vm1",
    "libxfixes3",
    "libxrender1",
    "libgl1",
    "libxkbcommon0",
    "libsm6",
    "libice6",
    "libegl1",
    "libgomp1",
]


def run(
    command: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run a subprocess, echoing the command and streaming its output."""
    print("+", " ".join(command), flush=True)
    return subprocess.run(
        command,
        cwd=str(cwd) if cwd is not None else None,
        env=env,
        check=check,
        text=True,
    )


def install_system_libraries() -> None:
    """Install shared libraries needed by the headless Blender binary."""
    env = os.environ.copy()
    env["DEBIAN_FRONTEND"] = "noninteractive"
    try:
        run(["apt-get", "update", "-qq"], env=env)
        run(
            [
                "apt-get",
                "install",
                "-y",
                "-qq",
                "--no-install-recommends",
                *APT_PACKAGES,
            ],
            env=env,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        # The Kaggle image may already contain what Blender needs.
        print(f"Warning: apt-get step did not complete ({exc}); continuing.")


def install_blender() -> Path:
    """Download and extract Blender into /tmp, returning the binary path."""
    blender_bin = BLENDER_DIR / "blender"
    if blender_bin.is_file():
        print(f"Blender already extracted at {BLENDER_DIR}")
        return blender_bin

    archive = Path("/tmp/blender.tar.xz")
    print(f"Downloading Blender {BLENDER_VERSION} ...", flush=True)
    run(["curl", "-fsSL", "--retry", "3", "-o", str(archive), BLENDER_URL])

    if BLENDER_DIR.exists():
        shutil.rmtree(BLENDER_DIR)
    BLENDER_DIR.mkdir(parents=True)

    print("Extracting Blender ...", flush=True)
    run(
        [
            "tar",
            "-xJf",
            str(archive),
            "-C",
            str(BLENDER_DIR),
            "--strip-components=1",
        ]
    )
    archive.unlink(missing_ok=True)
    blender_bin.chmod(0o755)
    run([str(blender_bin), "--version"])
    return blender_bin


def clone_repo() -> None:
    """Clone a clean copy of the render repository into /tmp."""
    if REPO_DIR.exists():
        shutil.rmtree(REPO_DIR)
    run(
        [
            "git",
            "clone",
            "--depth",
            "1",
            "--branch",
            REPO_REF,
            REPO_URL,
            str(REPO_DIR),
        ]
    )


def render(blender_bin: Path) -> list[Path]:
    """Run the scene script with Cycles on CUDA and return rendered frames."""
    scene_path = REPO_DIR / SCENE
    if not scene_path.is_file():
        raise FileNotFoundError(f"Scene script not found: {scene_path}")

    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True)

    run(
        [
            str(blender_bin),
            "-b",
            "-P",
            str(scene_path),
            "--",
            "--device",
            "CUDA",
            "--samples",
            str(SAMPLES),
            "--start-frame",
            str(START_FRAME),
            "--end-frame",
            str(END_FRAME),
            "--resolution-x",
            str(RESOLUTION_X),
            "--resolution-y",
            str(RESOLUTION_Y),
            "--output-dir",
            str(OUTPUT_DIR),
        ],
        cwd=REPO_DIR,
    )

    frames = sorted(OUTPUT_DIR.glob("*.png"))
    if not frames:
        raise RuntimeError(f"No PNG frames were written to {OUTPUT_DIR}")
    return frames


def main() -> None:
    print("=== Inside The Machine - Kaggle GPU render ===", flush=True)
    print(f"Work dir:   {WORK_DIR}")
    print(f"Output dir: {OUTPUT_DIR}")
    print(f"Scene:      {SCENE}")
    print(
        f"Frames:     {START_FRAME}..{END_FRAME} at "
        f"{RESOLUTION_X}x{RESOLUTION_Y}, {SAMPLES} samples"
    )

    # Surface GPU details in the kernel log (best effort only).
    if shutil.which("nvidia-smi"):
        run(["nvidia-smi"], check=False)
    else:
        print("nvidia-smi not found - is this kernel running with a GPU?")

    install_system_libraries()
    blender_bin = install_blender()
    clone_repo()
    frames = render(blender_bin)

    print(f"\nSaved {len(frames)} frame(s) to {OUTPUT_DIR}:", flush=True)
    for frame in frames:
        print(f"  {frame.name} ({frame.stat().st_size / 1024:.1f} KiB)")
    print(
        "\nDownload them with: "
        "kaggle kernels output <username>/inside-the-machine-gpu -p render/out/kaggle",
        flush=True,
    )


if __name__ == "__main__":
    main()
