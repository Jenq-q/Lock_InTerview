#!/usr/bin/env python3
"""
setup.py — Install dependencies for the CV OCR pipeline
=========================================================
Creates two isolated virtual environments to avoid conflicts:

  venv_yolo/  ← ultralytics (YOLOv8) + opencv
  venv_torch/ ← torch + torchvision + opencv  (for CRNN)

The main ocr_pipeline.py runs in whichever Python you invoke it with.
If those libs are already installed there, the venvs are not used.

Usage:
  py setup.py              # install everything
  py setup.py --yolo-only
  py setup.py --torch-only
  py setup.py --check      # only check what is available
"""

import subprocess, sys, os, argparse
from pathlib import Path

ROOT   = Path(__file__).parent
IS_WIN = sys.platform == "win32"


def venv_bin(venv_path: Path, exe: str) -> str:
    """Return correct path to a venv executable — Windows uses Scripts\, Unix uses bin/."""
    if IS_WIN:
        for candidate in [
            venv_path / "Scripts" / (exe + ".exe"),
            venv_path / "Scripts" / exe,
        ]:
            if candidate.exists():
                return str(candidate)
        return str(venv_path / "Scripts" / (exe + ".exe"))
    else:
        return str(venv_path / "bin" / exe)


def venv_exists(venv_path: Path) -> bool:
    return Path(venv_bin(venv_path, "python")).exists()


def run(cmd, **kw):
    cmd = [str(c) for c in cmd]
    print(f"  $ {' '.join(cmd)}")
    subprocess.run(cmd, check=True, **kw)


def check_import(py: str, pkg: str):
    result = subprocess.run(
        [py, "-c",
         f"import {pkg}; print({pkg}.__version__ if hasattr({pkg},'__version__') else 'ok')"],
        capture_output=True, text=True
    )
    return result.returncode == 0, result.stdout.strip()


def create_venv(path: Path):
    if not venv_exists(path):
        print(f"\n[Setup] Creating venv at {path} ...")
        run([sys.executable, "-m", "venv", str(path)])
    else:
        print(f"[Setup] venv already exists: {path}")
    return venv_bin(path, "python"), venv_bin(path, "pip")


def install_yolo_venv():
    py, pip = create_venv(ROOT / "venv_yolo")
    run([pip, "install", "--upgrade", "pip", "-q"])
    run([pip, "install", "ultralytics", "opencv-python-headless", "numpy", "-q"])
    ok, ver = check_import(py, "ultralytics")
    print(f"[Setup] ultralytics {'✓ ' + ver if ok else '✗ FAILED'}")
    return ok


def install_torch_venv():
    py, pip = create_venv(ROOT / "venv_torch")
    run([pip, "install", "--upgrade", "pip", "-q"])
    # CPU torch by default.
    # For GPU, swap the index URL:
    #   CUDA 12.1 → https://download.pytorch.org/whl/cu121
    #   CUDA 11.8 → https://download.pytorch.org/whl/cu118
    run([pip, "install",
         "torch", "torchvision",
         "opencv-python-headless", "numpy",
         "--index-url", "https://download.pytorch.org/whl/cpu", "-q"])
    ok, ver = check_import(py, "torch")
    print(f"[Setup] torch {'✓ ' + ver if ok else '✗ FAILED'}")
    return ok


def check_all():
    print("\n[Check] Main Python environment:")
    for pkg in ["ultralytics", "torch", "cv2", "numpy", "PIL", "craft_text_detector"]:
        ok, ver = check_import(sys.executable, pkg)
        status = f"✓  {ver}" if ok else "✗  not installed"
        print(f"  {pkg:<25} {status}")

    for venv_name in ["venv_yolo", "venv_torch"]:
        venv_path = ROOT / venv_name
        venv_py   = venv_bin(venv_path, "python")
        if Path(venv_py).exists():
            print(f"\n[Check] {venv_name}:")
            pkgs = (["ultralytics"] if "yolo" in venv_name else ["torch"]) + ["cv2", "numpy"]
            for pkg in pkgs:
                ok, ver = check_import(venv_py, pkg)
                status = f"✓  {ver}" if ok else "✗  not installed"
                print(f"  {pkg:<25} {status}")
        else:
            print(f"\n[Check] {venv_name}: not created yet")
    print()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--yolo-only",  action="store_true")
    ap.add_argument("--torch-only", action="store_true")
    ap.add_argument("--check",      action="store_true")
    args = ap.parse_args()

    if args.check:
        check_all()
        sys.exit(0)

    if args.yolo_only:
        install_yolo_venv()
    elif args.torch_only:
        install_torch_venv()
    else:
        print("=" * 55)
        print("  CV OCR Pipeline — Dependency Installer")
        print("=" * 55)
        print(f"  Platform : {'Windows' if IS_WIN else 'Linux/macOS'}")
        print(f"  Venv bin : {'Scripts\\' if IS_WIN else 'bin/'}")
        print("=" * 55)
        print("\n[1/2] YOLOv8 environment...")
        install_yolo_venv()
        print("\n[2/2] CRNN / PyTorch environment...")
        install_torch_venv()
        print("\n✓ Setup complete.")
        print("  Next steps:")
        print("  1. Place your YOLOv8 .pt file anywhere accessible.")
        print("  2. (Optional) Train CRNN:  python train_crnn.py --data data/")
        print("  3. Run OCR:  python ocr_pipeline.py <image> <yolo_model.pt>")