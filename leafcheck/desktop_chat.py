"""A session-only chat panel for OpenAI-compatible AI servers."""

import json
from dataclasses import dataclass

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from leafcheck.settings import save_settings

MAX_RESPONSE = 1024 * 1024
MAX_MESSAGE = 8000


@dataclass(frozen=True)
class Connection:
    url: str = ""
    model: str = ""

    def endpoint(self):
        url = QUrl(self.url, QUrl.ParsingMode.StrictMode)
        local = url.host().lower() in {"localhost", "127.0.0.1", "::1"}
        if (not url.isValid() or not url.host() or url.userInfo() or url.hasQuery() or url.hasFragment()
                or (url.scheme() != "https" and not (local and url.scheme() == "http"))):
            raise ValueError("HTTPS 주소를 입력하세요. 이 PC의 로컬 AI는 HTTP 주소도 사용할 수 있습니다.")
        if not self.model:
            raise ValueError("서버에서 사용할 모델 이름을 입력하세요.")
        path = url.path().rstrip("/")
        if not path.endswith("/chat/completions"):
            url.setPath(path + "/chat/completions")
        return url


def load_connection(path):
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
        connection = Connection(config["url"], config["model"])
        if isinstance(connection.url, str) and isinstance(connection.model, str):
            connection.endpoint()
            return connection
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return Connection()


def text_label(text="", role="muted"):
    result = QLabel(text, objectName=role)
    result.setTextFormat(Qt.TextFormat.PlainText)
    result.setWordWrap(True)
    return result


class ConnectionDialog(QDialog):
    def __init__(self, connection, key, path, parent):
        super().__init__(parent, objectName="preferences")
        self.path = path
        self.setWindowTitle("AI 연결 설정")
        self.resize(540, 285)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.addWidget(text_label("AI 연결 설정", "heading"))
        layout.addWidget(text_label("OpenAI 호환 서버의 기본 URL과 모델 이름을 입력하세요.\n"
                                    "예: https://api.openai.com/v1 또는 http://127.0.0.1:11434/v1"))
        form = QFormLayout()
        layout.addLayout(form)
        self.url = QLineEdit(connection.url)
        self.url.setPlaceholderText("https://api.openai.com/v1")
        self.url.setMaxLength(500)
        form.addRow("기본 URL", self.url)
        self.model = QLineEdit(connection.model)
        self.model.setMaxLength(200)
        form.addRow("모델 이름", self.model)
        self.key = QLineEdit(key)
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("서버에 키가 필요한 경우 입력")
        self.key.setMaxLength(2048)
        form.addRow("API 키", self.key)
        layout.addWidget(text_label("API 키는 앱을 닫을 때까지 이 세션에만 보관합니다."))
        self.error = text_label(role="error")
        self.error.hide()
        layout.addWidget(self.error)
        buttons = QDialogButtonBox()
        if connection.url:
            disconnect = buttons.addButton("연결 해제", QDialogButtonBox.ButtonRole.ResetRole)
            disconnect.clicked.connect(lambda: self.store(Connection(), ""))
        buttons.addButton("취소", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.addButton("저장", QDialogButtonBox.ButtonRole.AcceptRole).setObjectName("primary")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def accept(self):
        connection = Connection(self.url.text().strip(), self.model.text().strip())
        key = self.key.text().strip()
        try:
            connection.endpoint()
            if any(not 33 <= ord(char) <= 126 for char in key):
                raise ValueError("API 키에 공백이나 줄바꿈이 있는지 확인하세요.")
        except ValueError as error:
            self.error.setText(str(error))
            self.error.show()
            return
        self.store(connection, key)

    def store(self, connection, key):
        try:
            save_settings(self.path, connection)
        except OSError:
            self.error.setText("연결 설정을 저장할 수 없습니다. 폴더의 쓰기 권한을 확인하세요.")
            self.error.show()
            return
        self.connection, self.api_key = connection, key
        super().accept()


class ChatPanel(QFrame):
    dismissed = Signal()

    def __init__(self, path, parent=None):
        super().__init__(parent, objectName="panel")
        self.path = path
        self.connection = load_connection(path)
        self.key = ""
        self.messages = []
        self.reply = None
        self.network = QNetworkAccessManager(self)
        self.deadline = QTimer(self, singleShot=True)
        self.deadline.timeout.connect(self.timeout)
        self.setMinimumWidth(300)
        self.setMaximumWidth(410)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(8)
        title = QHBoxLayout()
        title.addWidget(text_label("AI 채팅", "heading"), 1)
        self.configure = QPushButton("연결 설정")
        self.configure.clicked.connect(self.open_settings)
        title.addWidget(self.configure)
        close = QPushButton("×", objectName="chat_close")
        close.setAccessibleName("AI 채팅 닫기")
        close.clicked.connect(self.dismissed)
        title.addWidget(close)
        layout.addLayout(title)
        self.model_name = text_label()
        layout.addWidget(self.model_name)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        history = QWidget(objectName="chat_history")
        self.bubbles = QVBoxLayout(history)
        self.bubbles.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.bubbles.setContentsMargins(8, 8, 8, 8)
        self.bubbles.setSpacing(8)
        self.empty = text_label()
        self.bubbles.addWidget(self.empty)
        self.scroll.setWidget(history)
        self.scroll.verticalScrollBar().rangeChanged.connect(lambda _, end: self.scroll.verticalScrollBar().setValue(end))
        layout.addWidget(self.scroll, 1)

        self.status = text_label()
        self.status.hide()
        layout.addWidget(self.status)
        self.composer = QPlainTextEdit(objectName="chat_input")
        self.composer.setAccessibleName("AI에게 보낼 메시지")
        self.composer.setPlaceholderText("질문 입력…")
        self.composer.setFixedHeight(70)
        self.composer.textChanged.connect(self.update_buttons)
        shortcut = QShortcut(QKeySequence("Ctrl+Return"), self.composer)
        shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        shortcut.activated.connect(self.send)
        layout.addWidget(self.composer)
        actions = QHBoxLayout()
        self.restart = QPushButton("새 대화")
        self.restart.clicked.connect(self.clear)
        actions.addWidget(self.restart)
        actions.addStretch()
        self.send_button = QPushButton("보내기", objectName="primary")
        self.send_button.setToolTip("Ctrl+Enter")
        self.send_button.clicked.connect(self.send)
        actions.addWidget(self.send_button)
        layout.addLayout(actions)
        layout.addWidget(text_label("메시지와 최근 대화는 연결한 AI 서버로 전송됩니다."))
        self.update_connection()

    def update_connection(self):
        self.model_name.setText(self.connection.model or "연결 정보 없음")
        self.empty.setText("질문을 입력해 대화를 시작하세요." if self.connection.url
                           else "연결 설정에서 AI 서버와 모델을 지정하세요.")
        self.update_buttons()

    def update_buttons(self):
        idle = self.reply is None
        self.configure.setEnabled(idle)
        self.composer.setEnabled(idle and bool(self.connection.url))
        self.send_button.setEnabled(idle and bool(self.connection.url and self.composer.toPlainText().strip()))
        self.restart.setEnabled(idle and bool(self.messages))

    def clear(self):
        self.messages.clear()
        while self.bubbles.count() > 1:
            self.bubbles.takeAt(1).widget().deleteLater()
        self.empty.show()
        self.status.hide()
        self.update_buttons()

    def open_settings(self):
        dialog = ConnectionDialog(self.connection, self.key, self.path, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if (self.connection, self.key) != (dialog.connection, dialog.api_key):
            self.connection, self.key = dialog.connection, dialog.api_key
            self.clear()
        self.update_connection()

    def bubble(self, text, user=False):
        self.empty.hide()
        bubble = text_label(text, "chat_question" if user else "chat_answer")
        bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.bubbles.addWidget(bubble)
        return bubble

    def show_status(self, message):
        self.status.setText(message)
        self.status.setVisible(bool(message))

    def send(self):
        message = self.composer.toPlainText().strip()
        if not self.send_button.isEnabled() or not message:
            return
        if len(message) > MAX_MESSAGE:
            self.show_status(f"메시지를 {MAX_MESSAGE:,}자 이내로 줄여 주세요.")
            return
        self.prompt = {"role": "user", "content": message}
        payload = json.dumps({"model": self.connection.model, "stream": False,
                              "messages": [*self.messages[-12:], self.prompt]}, ensure_ascii=False).encode()
        request = QNetworkRequest(self.connection.endpoint())
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        if self.key:
            request.setRawHeader(b"Authorization", f"Bearer {self.key}".encode("ascii"))
        self.pending = self.bubble(message, user=True)
        self.response = bytearray()
        self.failure = ""
        self.reply = self.network.post(request, payload)
        self.reply.setReadBufferSize(MAX_RESPONSE + 1)
        self.reply.readyRead.connect(self.receive)
        self.reply.finished.connect(self.finish)
        self.deadline.start(45000)
        self.composer.clear()
        self.update_buttons()
        self.show_status("답변을 기다리는 중…")

    def timeout(self):
        self.failure = "응답 시간이 초과되었습니다. 잠시 후 다시 보내세요."
        self.reply.abort()

    def receive(self):
        self.response.extend(self.reply.read(MAX_RESPONSE + 1 - len(self.response)))
        if len(self.response) > MAX_RESPONSE and not self.failure:
            self.failure = "서버 응답이 너무 큽니다. 더 짧은 답변을 요청해 주세요."
            self.reply.abort()

    def finish(self):
        self.deadline.stop()
        reply = self.reply
        if reply.bytesAvailable() and not self.failure:
            self.response.extend(reply.read(MAX_RESPONSE + 1 - len(self.response)))
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        error = self.failure
        if not error and len(self.response) > MAX_RESPONSE:
            error = "서버 응답이 너무 큽니다. 더 짧은 답변을 요청해 주세요."
        if not error:
            if status in (401, 403):
                error = "API 키와 모델 접근 권한을 확인하세요."
            elif status == 404:
                error = "서버의 기본 URL과 모델 이름을 확인하세요."
            elif status == 429:
                error = "서버의 요청 한도 또는 사용량 한도에 도달했습니다."
            elif status and not 200 <= status < 300:
                error = f"서버가 요청을 처리하지 못했습니다 (HTTP {status})."
            elif reply.error() != QNetworkReply.NetworkError.NoError:
                error = "AI 서버에 연결할 수 없습니다. 주소와 네트워크를 확인하세요."
        if not error:
            try:
                answer = json.loads(self.response)["choices"][0]["message"]["content"]
                if not isinstance(answer, str) or not answer.strip():
                    raise ValueError
            except (ValueError, KeyError, IndexError, TypeError):
                error = "텍스트 답변을 받지 못했습니다. OpenAI 호환 채팅 모델인지 확인하세요."

        self.reply = None
        reply.deleteLater()
        if error:
            self.bubbles.removeWidget(self.pending)
            self.pending.deleteLater()
            self.composer.setPlainText(self.prompt["content"])
            self.empty.setVisible(not self.messages)
        else:
            self.messages = [*self.messages[-10:], self.prompt, {"role": "assistant", "content": answer}]
            self.bubble(answer)
        self.update_buttons()
        self.show_status(error)
        self.composer.setFocus()

    def cancel(self):
        if self.reply is not None:
            self.deadline.stop()
            self.reply.finished.disconnect(self.finish)
            self.reply.readyRead.disconnect(self.receive)
            self.reply.abort()
            self.reply.deleteLater()
            self.reply = None
