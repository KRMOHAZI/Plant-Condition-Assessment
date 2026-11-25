"""Acquire the pinned Windows CUDA runtime for the installed LeafCheck app."""

import ctypes
from hashlib import sha256
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import monotonic
from urllib.request import urlopen
from zipfile import ZipFile

RESTART_EXIT_CODE = 75
WHEEL_NAME = "torch-2.8.0+cu128-cp312-cp312-win_amd64.whl"
WHEEL_URL = "https://download-r2.pytorch.org/whl/cu128/" + WHEEL_NAME.replace("+", "%2B")
WHEEL_SHA256 = "0ad925202387f4e7314302a1b4f8860fa824357f9b1466d7992bf276370ebcff"
WHEEL_SIZE = 3_461_384_651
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


def check_cancelled(cancelled):
    if cancelled():
        raise InterruptedError("GPU 환경 준비를 취소했습니다.")


def download_wheel(destination, progress, cancelled):
    check_cancelled(cancelled)
    digest = sha256()
    size = 0
    last_percent = -1
    with urlopen(WHEEL_URL, timeout=30) as response, destination.open("wb") as out:
        while block := response.read(4 * 1024 * 1024):
            check_cancelled(cancelled)
            size += len(block)
            if size > WHEEL_SIZE:
                raise ValueError("GPU 실행 파일의 크기가 예상과 다릅니다.")
            digest.update(block)
            out.write(block)
            percent = size * 100 // WHEEL_SIZE
            if percent != last_percent:
                progress(percent, "GPU 실행 파일 내려받는 중")
                last_percent = percent
    if size != WHEEL_SIZE or digest.hexdigest() != WHEEL_SHA256:
        raise ValueError("GPU 실행 파일의 무결성을 확인할 수 없습니다.")


def extract_runtime(wheel, target, cancelled):
    with ZipFile(wheel) as archive:
        for entry in archive.infolist():
            check_cancelled(cancelled)
            name = entry.filename
            if (not entry.is_dir() and not name.startswith(("torch/bin/", "torch/include/", "torch/share/"))
                    and not name.endswith((".lib", ".pyi"))):
                archive.extract(entry, target)


def probe_runtime(python, target, cancelled):
    import json
    import subprocess

    script = """
import json
import sys
sys.path.insert(0, sys.argv[1])
import torch
assert torch.version.cuda == '12.8' and torch.cuda.is_available()
device = torch.device('cuda', torch.cuda.current_device())
layer = torch.nn.Conv2d(1, 2, 3).to(device)
layer(torch.ones((1, 1, 8, 8), device=device)).sum().backward()
torch.cuda.synchronize()
print(json.dumps(torch.cuda.get_device_name(device)))
"""
    with subprocess.Popen([str(python), "-I", "-B", "-c", script, str(target)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as probe:
        deadline = monotonic() + 90
        try:
            while True:
                check_cancelled(cancelled)
                try:
                    output, errors = probe.communicate(timeout=1)
                    break
                except subprocess.TimeoutExpired:
                    if monotonic() >= deadline:
                        raise RuntimeError("GPU를 확인하는 시간이 초과됐습니다.")
        finally:
            if probe.poll() is None:
                probe.kill()
        if probe.returncode:
            print(errors.decode(errors="replace"), flush=True)
            raise RuntimeError("GPU에서 학습을 시작할 수 없습니다. NVIDIA 드라이버와 GPU 호환성을 확인하세요.")
        return json.loads(output)


def prepare_runtime(data_directory, python, progress, cancelled):
    check_cancelled(cancelled)
    target = runtime_path(data_directory)
    if runtime_ready(target):
        progress(-1, "저장된 GPU 실행 환경 확인 중")
        return probe_runtime(python, target, cancelled)
    target.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(target.parent).free < 9 * 1024**3:
        raise OSError("GPU 실행 환경을 준비하려면 여유 공간이 9 GiB 이상 필요합니다.")
    with TemporaryDirectory(dir=target.parent) as temporary:
        staging = Path(temporary)
        wheel = staging / WHEEL_NAME
        download_wheel(wheel, progress, cancelled)
        progress(-1, "GPU 실행 파일 확인 및 압축 해제 중")
        runtime = staging / "runtime"
        extract_runtime(wheel, runtime, cancelled)
        progress(-1, "GPU 학습 동작 확인 중")
        name = probe_runtime(python, runtime, cancelled)
        check_cancelled(cancelled)
        (runtime / ".verified").write_text(WHEEL_SHA256, encoding="ascii")
        runtime.rename(target)
        return name
