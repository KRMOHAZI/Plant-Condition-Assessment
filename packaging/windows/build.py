"""Build a portable Windows x64 LeafCheck ZIP from a trained model pair."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PYTHON_VERSION = "3.12.10"
PYTHON_PACKAGE = (
    "https://api.nuget.org/v3-flatcontainer/python/"
    f"{PYTHON_VERSION}/python.{PYTHON_VERSION}.nupkg"
)
PYTHON_SHA256 = "0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8"
TARGET = ["--platform", "win_amd64", "--python-version", "3.12", "--only-binary=:all:"]


def install_python(destination, work):
    package = work / "python.nupkg"
    with urlopen(PYTHON_PACKAGE, timeout=60) as response, package.open("wb") as file:
        shutil.copyfileobj(response, file)
    with package.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != PYTHON_SHA256:
            raise ValueError("The CPython NuGet package checksum did not match.")

    with ZipFile(package) as archive:
        for entry in archive.infolist():
            if not entry.is_dir() and entry.filename.startswith("tools/"):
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
    shutil.copytree(install, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("bin", "Scripts"))


def build(models, output, go):
    sys.path.insert(0, str(ROOT))
    from export_models import export

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as directory:
        work = Path(directory)
        bundle = work / "LeafCheck"
        runtime = bundle / "runtime"
        runtime.mkdir(parents=True)
        export(models, bundle / "artifacts")
        install_python(runtime, work)
        install_packages(runtime, work)

        shutil.copy2(ROOT / "app.py", bundle)
        shutil.copytree(ROOT / "assets", bundle / "assets")
        shutil.copytree(ROOT / ".streamlit", bundle / ".streamlit")
        sources = bundle / "leafcheck"
        sources.mkdir()
        for filename in ("__init__.py", "diseases.py", "images.py", "onnx_predictor.py"):
            shutil.copy2(ROOT / "leafcheck" / filename, sources)
        shutil.copy2(HERE / "USAGE.txt", bundle)

        env = dict(os.environ, GOOS="windows", GOARCH="amd64", CGO_ENABLED="0")
        subprocess.run(
            [go, "build", "-trimpath", "-ldflags=-s -w", "-o", str(bundle / "LeafCheck.exe"),
             str(HERE / "launcher.go")],
            env=env, check=True,
        )
        archive = work / "LeafCheck.zip"
        with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=4) as zip_file:
            for path in sorted(bundle.rglob("*")):
                if path.is_file():
                    zip_file.write(path, path.relative_to(work).as_posix())
        archive.replace(output)
    print(f"Created {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, default=ROOT / "artifacts/multiplant")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/LeafCheck-Windows-x64.zip")
    parser.add_argument("--go", default="go", help="Path to the Go compiler")
    args = parser.parse_args()
    build(args.models.resolve(), args.output.resolve(), args.go)
