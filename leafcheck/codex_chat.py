"""Install the official Windows Codex runtime and speak its app-server protocol."""

import base64
import hashlib
import json
import shutil
import tarfile
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.request import urlopen

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QThread, Signal

VERSION = "0.170.0"
PACKAGE_URL = f"https://registry.npmjs.org/@openai/codex/-/codex-{VERSION}-win32-x64.tgz"
PACKAGE_DIGEST = "eNlCGvSTKMegqo1R0PPfAf0jOQp8OGfWH8WX2UyTtRN6E/YOecJnz4n1X9lIb02O8Zda/Lv6/WST7+8mufTVSw=="
MAX_DOWNLOAD = 220 * 1024 * 1024
VENDOR = "package/vendor/x86_64-pc-windows-msvc/"
RUNTIME_FILES = ("bin/codex.exe", "codex-package.json")


class CodexDownload(QThread):
    progress = Signal(int, int)

    def __init__(self, destination, parent):
        super().__init__(parent)
        self.destination = destination
        self.error = ""

    def run(self):
        try:
            self.install()
        except (OSError, ValueError, KeyError, tarfile.TarError):
            self.error = "공식 Codex 파일을 설치할 수 없습니다. 인터넷 연결과 저장 공간을 확인하세요."

    def install(self):
        self.destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=self.destination.parent) as temporary:
            work = Path(temporary)
            package = work / "codex.tgz"
            size = 0
            integrity = hashlib.sha512()
            with urlopen(PACKAGE_URL, timeout=15) as response, package.open("wb") as output:
                total = int(response.headers.get("Content-Length") or 0)
                if not 0 <= total <= MAX_DOWNLOAD:
                    raise ValueError("Unexpected package size")
                while chunk := response.read(256 * 1024):
                    if self.isInterruptionRequested():
                        return
                    size += len(chunk)
                    if size > MAX_DOWNLOAD:
                        raise ValueError("Package too large")
                    output.write(chunk)
                    integrity.update(chunk)
                    self.progress.emit(size, total)
            if base64.b64encode(integrity.digest()).decode("ascii") != PACKAGE_DIGEST:
                self.error = "공식 Codex 파일의 무결성을 확인하지 못했습니다. 다시 시도하세요."
                return

            runtime = work / "runtime"
            with tarfile.open(package, "r:gz") as archive:
                for name in RUNTIME_FILES:
                    if self.isInterruptionRequested():
                        return
                    member = archive.getmember(VENDOR + name)
                    if not member.isfile():
                        raise ValueError("Unexpected archive member")
                    target = runtime / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(member) as source, target.open("wb") as output:
                        while chunk := source.read(1024 * 1024):
                            if self.isInterruptionRequested():
                                return
                            output.write(chunk)
            if not self.destination.exists():
                runtime.rename(self.destination)


class CodexClient(QObject):
    ready = Signal()
    failed = Signal(str)
    notification = Signal(str, object)

    def __init__(self, directory, parent):
        super().__init__(parent)
        self.directory = directory
        self.runtime = directory / VERSION
        self.executable = self.runtime / "bin/codex.exe"
        self.process = None
        self.callbacks = {}
        self.counter = 0

    def start(self):
        if self.process is not None:
            self.ready.emit()
            return
        home = self.directory / "account"
        workspace = self.directory / "chat"
        try:
            home.mkdir(parents=True, exist_ok=True)
            workspace.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.failed.emit("Codex 설정 폴더를 열 수 없습니다.")
            return
        environment = QProcessEnvironment.systemEnvironment()
        for key in environment.keys():
            if key.upper().startswith(("CODEX_", "OPENAI_", "CHATGPT_")):
                environment.remove(key)
        environment.insert("CODEX_HOME", str(home))
        process = QProcess(self)
        self.process = process
        process.setProcessEnvironment(environment)
        process.setWorkingDirectory(str(workspace))
        process.readyReadStandardOutput.connect(self.read)
        process.readyReadStandardError.connect(process.readAllStandardError)
        process.errorOccurred.connect(self.process_failed)
        process.finished.connect(self.process_failed)
        process.started.connect(self.initialize)
        process.start(str(self.executable), [
            "app-server", "--listen", "stdio://", "-c", 'forced_login_method="chatgpt"',
            "-c", 'cli_auth_credentials_store="file"', "-c", 'web_search="disabled"',
            "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "apps",
            "--disable", "plugins", "--disable", "multi_agent", "--disable", "memories",
        ])

    def initialize(self):
        self.request("initialize", {"clientInfo": {"name": "leafcheck", "title": "LeafCheck", "version": "1.6.0"}},
                     self.initialized)

    def initialized(self, result):
        if result is None:
            self.process_failed()
            return
        self.write({"method": "initialized"})
        self.ready.emit()

    def write(self, payload):
        self.process.write(json.dumps(payload, ensure_ascii=False).encode("utf-8") + b"\n")

    def request(self, method, params, callback):
        self.counter += 1
        self.callbacks[self.counter] = callback
        self.write({"id": self.counter, "method": method, "params": params})

    def read(self):
        process = self.process
        while process is self.process and process.canReadLine():
            try:
                message = json.loads(bytes(process.readLine()))
            except (ValueError, UnicodeError):
                self.process_failed()
                return
            if "method" in message and "id" in message:
                self.write({"id": message["id"], "error": {"code": -32601, "message": "LeafCheck supports text chat only"}})
            elif "method" in message:
                self.notification.emit(message["method"], message.get("params") or {})
            elif callback := self.callbacks.pop(message.get("id"), None):
                callback(message.get("result") if "error" not in message else None)

    def process_failed(self, *_):
        self.stop()
        self.failed.emit("Codex 대화 연결이 종료되었습니다. 계정 연결 상태를 다시 확인하세요.")

    def stop(self):
        if self.process is None:
            return
        process, self.process = self.process, None
        process.errorOccurred.disconnect(self.process_failed)
        process.finished.disconnect(self.process_failed)
        process.readyReadStandardOutput.disconnect(self.read)
        self.callbacks.clear()
        if process.state() != QProcess.ProcessState.NotRunning:
            process.kill()
            process.waitForFinished(500)
        process.deleteLater()
