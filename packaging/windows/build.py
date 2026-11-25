"""Build the Windows x64 LeafCheck desktop installer."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APP_VERSION = "1.8.3.1"
INSTALLER_NAME = f"LeafCheck-Setup-{APP_VERSION}.exe"
PYTHON_VERSION = "3.12.10"
PYTHON_PACKAGE = (
    "https://api.nuget.org/v3-flatcontainer/python/"
    f"{PYTHON_VERSION}/python.{PYTHON_VERSION}.nupkg"
)
PYTHON_SHA256 = "0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8"
TARGET = ["--platform", "win_amd64", "--python-version", "3.12", "--only-binary=:all:"]
TORCH_WHEEL = "torch-2.8.0+cpu-cp312-cp312-win_amd64.whl"
TORCH_URL = "https://download-r2.pytorch.org/whl/cpu/" + TORCH_WHEEL.replace("+", "%2B")
TORCH_SHA256 = "2be20b2c05a0cce10430cc25f32b689259640d273232b2de357c35729132256d"


def install_python(destination, work):
    package = work / "python.nupkg"
    with urlopen(PYTHON_PACKAGE, timeout=60) as response, package.open("wb") as file:
        shutil.copyfileobj(response, file)
    with package.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != PYTHON_SHA256:
            raise ValueError("The CPython NuGet package checksum did not match.")

    build_files = ("tools/include/", "tools/libs/", "tools/Lib/ensurepip/",
                   "tools/Lib/venv/", "tools/Lib/site-packages/pip")
    with ZipFile(package) as archive:
        for entry in archive.infolist():
            if not entry.is_dir() and entry.filename.startswith("tools/") and not entry.filename.startswith(build_files):
                entry.filename = entry.filename.removeprefix("tools/")
                archive.extract(entry, destination)
    (destination / "python312._pth").write_text(
        ".\nDLLs\nLib\nLib\\site-packages\n..\nimport site\n", encoding="ascii",
    )


def install_packages(runtime, work):
    wheelhouse = work / "wheels"
    pip = [sys.executable, "-m", "pip", "--disable-pip-version-check"]
    subprocess.run(
        [*pip, "download", *TARGET, "--index-url", "https://pypi.org/simple",
         "--dest", str(wheelhouse), "-r", str(HERE / "requirements.txt")],
        check=True,
    )
    target = runtime / "Lib/site-packages"
    # Stage separately from the packages shipped by CPython.
    install = work / "packages"
    subprocess.run(
        [*pip, "install", *TARGET, "--no-index", "--no-deps", "--no-compile",
         "--ignore-installed", "--target", str(install), *map(str, sorted(wheelhouse.glob("*.whl")))],
        check=True,
    )
    for dll in install.glob("*.dll"):
        shutil.copy2(dll, runtime / dll.name)
    trim_qt(install / "PySide6")
    # The ONNX exporter uses the runtime modules and compiled bindings, not the upstream test corpus.
    for relative in ("onnx/backend/test", "onnx/test"):
        tests = install / relative
        if tests.is_dir():
            shutil.rmtree(tests)
    shutil.copytree(install, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("bin", "Scripts"))


def install_torch(runtime, work, wheel):
    if wheel is None:
        wheel = work / TORCH_WHEEL
        with urlopen(TORCH_URL, timeout=120) as response, wheel.open("wb") as output:
            shutil.copyfileobj(response, output)
    with wheel.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != TORCH_SHA256:
            raise ValueError("The PyTorch CPU wheel checksum did not match.")

    # Keep the runtime and license, omitting C++ headers, import libraries and build tools.
    build_only = ("torch/bin/", "torch/include/", "torch/share/")
    target = runtime / "Lib/site-packages"
    with ZipFile(wheel) as archive:
        for entry in archive.infolist():
            if not entry.is_dir() and not entry.filename.startswith(build_only) and not entry.filename.endswith((".lib", ".pyi")):
                archive.extract(entry, target)


def trim_qt(package):
    # Keep the desktop bindings and Windows platform plugin.
    modules = {"Core", "Gui", "Widgets"}
    for dll in package.glob("Qt6*.dll"):
        if dll.stem[3:] not in modules:
            dll.unlink()
    for binding in package.glob("Qt*.pyd"):
        if binding.stem[2:] not in modules:
            binding.unlink()
    for entry in (*package.glob("*.exe"), *package.glob("*.pyi")):
        entry.unlink()
    for directory in ("include", "qml", "typesystems", "translations", "metatypes", "resources"):
        path = package / directory
        if path.is_dir():
            shutil.rmtree(path)
    plugins = package / "plugins"
    for plugin in plugins.rglob("*.dll"):
        if plugin.relative_to(plugins).as_posix() != "platforms/qwindows.dll":
            plugin.unlink()


def make_windows_resources(work, go):
    # Match the mark used in the app window and request the current user's permissions.
    icon = Image.new("RGBA", (256, 256))
    ImageDraw.Draw(icon).rounded_rectangle((0, 0, 255, 255), radius=58, fill="#25664c")
    leaf = Image.new("RGBA", icon.size)
    ImageDraw.Draw(leaf).ellipse((89, 48, 170, 207), fill="#dbefad")
    icon.alpha_composite(leaf.rotate(-36, resample=Image.Resampling.BICUBIC))
    icon.save(work / "leafcheck.ico", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    resources = {
        "RT_GROUP_ICON": {"APP": {"0000": "leafcheck.ico"}},
        "RT_MANIFEST": {"#1": {"0409": {
            "description": "LeafCheck",
            "minimum-os": "win10",
            "execution-level": "as invoker",
            "dpi-awareness": "per monitor v2",
            "long-path-aware": True,
        }}},
    }
    (work / "winres.json").write_text(json.dumps(resources), encoding="utf-8")
    subprocess.run(
        [go, "run", "github.com/tc-hib/go-winres@v0.3.3", "make",
         "--in", "winres.json", "--out", "rsrc", "--arch", "amd64"],
        cwd=work, check=True,
    )


def write_install_inventory(work, bundle):
    def quote(path):
        return path.replace("$", "$$").replace('"', '$\\"')

    def windows_path(path):
        return quote(path.replace("/", "\\"))

    install = []
    installed_files = set()
    longest = 0
    folders = sorted(path for path in bundle.rglob("*") if path.is_dir())
    for directory in [bundle, *folders]:
        relative_dir = directory.relative_to(bundle)
        target = windows_path(relative_dir.as_posix())
        destination = "$Payload" if directory == bundle else f"$Payload\\{target}"
        files = sorted(path for path in directory.iterdir() if path.is_file())
        if not files:
            continue
        install.extend((f'StrCpy $FailurePath "{destination}"', f'SetOutPath "{destination}"', "IfErrors InstallFailed"))
        for path in files:
            relative = path.relative_to(bundle)
            longest = max(longest, len(relative.as_posix().encode("utf-16-le")) // 2)
            install.extend((
                f'StrCpy $FailurePath "$OUTDIR\\{quote(path.name)}"',
                f'File "{quote(path.relative_to(work).as_posix())}"',
                "IfErrors InstallFailed",
            ))
            if relative.as_posix() != "LeafCheck.exe":
                installed_files.add(relative.as_posix())
    installed_files.update((HERE / "legacy-runtime.txt").read_text(encoding="utf-8").splitlines())
    dirs = {parent.as_posix() for filename in installed_files for parent in Path(filename).parents
            if parent != Path(".")}
    deletes = [f'Delete "$Payload\\{windows_path(filename)}"'
               for filename in sorted(installed_files)]
    directories = [f'RMDir "$Payload\\{windows_path(directory)}"'
                   for directory in sorted(dirs, key=lambda directory: (-directory.count("/"), directory))]
    (work / "install-files.nsh").write_text("\n".join(install) + "\n", encoding="utf-8")
    (work / "install-info.nsh").write_text(f"!define PAYLOAD_MAX_PATH {longest}\n", encoding="ascii")
    (work / "uninstall-files.nsh").write_text("\n".join(deletes) + "\n", encoding="utf-8")
    (work / "uninstall-dirs.nsh").write_text("\n".join(directories) + "\n", encoding="utf-8")


def build(output, go, makensis, torch_wheel=None):
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as directory:
        work = Path(directory)
        bundle = work / "LeafCheck"
        runtime = bundle / "runtime"
        runtime.mkdir(parents=True)
        install_python(runtime, work)
        install_packages(runtime, work)
        install_torch(runtime, work, torch_wheel)

        shutil.copy2(HERE / "desktop.py", bundle)
        sources = bundle / "leafcheck"
        sources.mkdir()
        for filename in ("__init__.py", "decision.py", "devices.py", "diseases.py", "images.py", "comparison.py",
                         "settings.py", "desktop_model.py", "desktop_chat.py", "codex_chat.py", "windows_cuda.py",
                         "windows_directml.py",
                         "reference_examples.tsv", "online_training_examples.tsv", "desktop_evaluation.tsv"):
            shutil.copy2(ROOT / "leafcheck" / filename, sources)
        shutil.copy2(HERE / "USAGE.txt", bundle)
        shutil.copytree(HERE / "licenses", bundle / "licenses")

        shutil.copy2(HERE / "launcher.go", work)
        (work / "go.mod").write_text("module leafcheck-launcher\n\ngo 1.23\n", encoding="ascii")
        make_windows_resources(work, go)
        env = dict(os.environ, GOOS="windows", GOARCH="amd64", CGO_ENABLED="0")
        executable = bundle / "LeafCheck.exe"
        subprocess.run(
            [go, "build", "-buildvcs=false", "-trimpath", "-ldflags=-s -w -H windowsgui",
             "-o", str(executable), "."],
            cwd=work, env=env, check=True,
        )
        shutil.copy2(HERE / "installer.nsi", work)
        write_install_inventory(work, bundle)
        version_parts = APP_VERSION.split(".")
        windows_version = ".".join(version_parts + ["0"] * (4 - len(version_parts)))
        subprocess.run([makensis, "-V3", f"-DAPP_VERSION={APP_VERSION}",
                        f"-DWINDOWS_VERSION={windows_version}", "installer.nsi"], cwd=work, check=True)
        (work / INSTALLER_NAME).replace(output)
    print(f"Created {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / INSTALLER_NAME)
    parser.add_argument("--go", default="go", help="Path to the Go compiler")
    parser.add_argument("--makensis", default="makensis", help="Path to the NSIS compiler")
    parser.add_argument("--torch-wheel", type=Path, help="Use a local copy of the pinned Windows PyTorch wheel")
    args = parser.parse_args()
    build(args.output.resolve(), args.go, args.makensis, args.torch_wheel)
