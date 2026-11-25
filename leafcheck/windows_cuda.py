"""Reuse a verified CUDA runtime from an earlier Windows LeafCheck release."""

import ctypes
import os

RESTART_EXIT_CODE = 75
WHEEL_SHA256 = "0ad925202387f4e7314302a1b4f8860fa824357f9b1466d7992bf276370ebcff"
RUNTIME_DIRECTORY = "torch-2.8.0-cu128"


def is_installed_app():
    return os.name == "nt" and os.environ.get("LEAFCHECK_MANAGED_LAUNCH") == "1"


def compatible_gpu_name():
    if not is_installed_app():
        return None
    try:
        cuda = ctypes.WinDLL("nvcuda.dll", winmode=0x800)
        version, device = ctypes.c_int(), ctypes.c_int()
        name = ctypes.create_string_buffer(256)
        if (cuda.cuInit(0) or cuda.cuDriverGetVersion(ctypes.byref(version)) or version.value < 12080
                or cuda.cuDeviceGet(ctypes.byref(device), 0)
                or cuda.cuDeviceGetName(name, len(name), device)):
            return None
    except (OSError, AttributeError):
        return None
    return name.value.decode("utf-8", errors="replace") or None


def runtime_path(data_directory):
    return data_directory / "gpu-runtime" / RUNTIME_DIRECTORY


def runtime_ready(path):
    try:
        return (path / ".verified").read_text(encoding="ascii") == WHEEL_SHA256 and (path / "torch" / "__init__.py").is_file()
    except (OSError, UnicodeError):
        return False
