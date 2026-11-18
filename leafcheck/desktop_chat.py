"""The LeafCheck chat panel backed by a ChatGPT account in official Codex."""

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget

from leafcheck.codex_chat import CodexClient, CodexDownload

MAX_MESSAGE = 8000


def text_label(text="", role="muted"):
    result = QLabel(text, objectName=role)
    result.setTextFormat(Qt.TextFormat.PlainText)
    result.setWordWrap(True)
    return result


class ChatPanel(QFrame):
    dismissed = Signal()
    shutdown_ready = Signal()

    def __init__(self, directory, parent=None):
        super().__init__(parent, objectName="panel")
        self.client = CodexClient(directory, self)
        self.client.ready.connect(self.read_account)
        self.client.failed.connect(self.connection_failed)
        self.client.notification.connect(self.notification)
        self.deadline = QTimer(self, singleShot=True)
        self.deadline.timeout.connect(self.timeout)
        self.downloader = None
        self.closing = False
        self.checked = False
        self.connected = False
        self.phase = "idle"
        self.sign_in = False
        self.login_id = None
        self.thread_id = None
        self.pending = None
        self.setMinimumWidth(300)
        self.setMaximumWidth(410)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(8)
        title = QHBoxLayout()
        title.addWidget(text_label("AI 채팅", "heading"), 1)
        self.configure = QPushButton()
        self.configure.clicked.connect(self.account_action)
        close = QPushButton("×", objectName="chat_close")
        close.setAccessibleName("AI 채팅 닫기")
        close.clicked.connect(self.dismissed)
        title.addWidget(close)
        layout.addLayout(title)
        self.account = text_label()
        layout.addWidget(self.account)
        layout.addWidget(self.configure)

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
        layout.addWidget(text_label("대화는 이 ChatGPT 계정의 Codex로 전송됩니다."))
        self.update_connection()

    def showEvent(self, event):
        super().showEvent(event)
        if not self.checked and self.client.executable.is_file():
            self.checked = True
            self.check_account(False)

    def update_connection(self):
        installed = self.client.executable.is_file()
        self.account.setText("ChatGPT 계정 · 연결됨" if self.connected else "ChatGPT 계정 · 로그인 필요")
        button = "로그아웃" if self.connected else "ChatGPT로 로그인"
        if not installed:
            button = "내려받고 ChatGPT로 로그인"
        if self.login_id:
            button = "로그인 취소"
        self.configure.setText(button)
        self.empty.setText("질문을 입력해 대화를 시작하세요." if self.connected
                           else "브라우저에서 ChatGPT 계정으로 로그인하면 여기서 대화할 수 있습니다.")
        self.update_buttons()

    def update_buttons(self):
        idle = self.phase == "idle"
        can_chat = idle and self.connected
        self.configure.setEnabled(idle or bool(self.login_id))
        self.composer.setEnabled(can_chat)
        self.send_button.setEnabled(can_chat and bool(self.composer.toPlainText().strip()))
        self.restart.setEnabled(can_chat and self.bubbles.count() > 1)

    def clear(self):
        self.thread_id = None
        while self.bubbles.count() > 1:
            self.bubbles.takeAt(1).widget().deleteLater()
        self.empty.show()
        self.show_status("")
        self.update_buttons()

    def account_action(self):
        if self.login_id:
            self.client.stop()
            self.connection_failed("로그인을 취소했습니다.")
        elif self.connected:
            self.phase = "logout"
            self.deadline.start(30000)
            self.update_buttons()
            self.client.request("account/logout", {}, self.logged_out)
        elif self.client.executable.is_file():
            self.check_account(True)
        else:
            self.phase = "download"
            self.update_buttons()
            self.show_status("공식 Codex 파일을 내려받는 중…")
            self.downloader = CodexDownload(self.client.runtime, self)
            self.downloader.progress.connect(self.download_progress)
            self.downloader.finished.connect(self.download_finished)
            self.downloader.start()

    def download_progress(self, done, total):
        count = f"{done // 1048576}/{total // 1048576} MB" if total else f"{done // 1048576} MB"
        self.show_status(f"Codex 다운로드 · {count}")

    def download_finished(self):
        worker, self.downloader = self.downloader, None
        worker.deleteLater()
        if self.closing:
            self.shutdown_ready.emit()
        elif not worker.error and self.client.executable.is_file():
            self.check_account(True)
        else:
            self.connection_failed(worker.error or "Codex 설치를 완료하지 못했습니다. 다시 시도하세요.")

    def check_account(self, sign_in):
        self.phase = "checking"
        self.sign_in = sign_in
        self.show_status("Codex 계정 상태를 확인하는 중…")
        self.update_buttons()
        self.deadline.start(30000)
        self.client.start()

    def read_account(self):
        self.client.request("account/read", {"refreshToken": False}, self.account_read)

    def account_read(self, result):
        if result is None:
            self.connection_failed("ChatGPT 계정 상태를 확인할 수 없습니다. 다시 시도하세요.")
            return
        account = result.get("account") or {}
        self.connected = account.get("type") == "chatgpt"
        if self.connected or not self.sign_in:
            self.deadline.stop()
            self.phase = "idle"
            self.show_status("")
            self.update_connection()
        else:
            self.sign_in = False
            self.phase = "login"
            self.client.request("account/login/start", {"type": "chatgpt"}, self.open_browser)

    def open_browser(self, result):
        url = QUrl((result or {}).get("authUrl", ""), QUrl.ParsingMode.StrictMode)
        login = (result or {}).get("loginId")
        if not (login and url.isValid() and url.scheme() == "https" and url.host() == "auth.openai.com"
                and not url.userInfo() and QDesktopServices.openUrl(url)):
            self.client.stop()
            self.connection_failed("공식 로그인 페이지를 열 수 없습니다. 기본 브라우저를 확인하세요.")
            return
        self.login_id = login
        self.deadline.start(300000)
        self.show_status("브라우저에서 로그인을 완료하세요.")
        self.update_connection()

    def logged_out(self, result):
        if result is None:
            self.connection_failed("로그아웃 여부를 확인할 수 없습니다. 계정 상태를 다시 확인하세요.")
            return
        self.connected = False
        self.deadline.stop()
        self.phase = "idle"
        self.clear()
        self.update_connection()

    def connection_failed(self, error):
        self.deadline.stop()
        self.client.stop()
        self.login_id = None
        self.connected = False
        self.phase = "idle"
        if self.pending is not None:
            self.restore_prompt()
        self.clear()
        self.show_status(error)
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
        self.phase = "turn"
        self.prompt = message
        self.answer = ""
        self.pending = self.bubble(message, user=True)
        self.composer.clear()
        self.update_buttons()
        self.show_status("답변을 기다리는 중…")
        self.deadline.start(180000)
        if self.thread_id:
            self.start_turn()
        else:
            self.client.request("thread/start", {
                "ephemeral": True, "sandbox": "read-only", "approvalPolicy": "never",
                "baseInstructions": "You are the text chat assistant in LeafCheck. Answer the user's questions "
                                    "in their language. You have no access to their photos or local analysis results.",
            }, self.thread_started)

    def thread_started(self, result):
        self.thread_id = ((result or {}).get("thread") or {}).get("id")
        if self.thread_id:
            self.start_turn()
        else:
            self.finish_turn(False)

    def start_turn(self):
        self.client.request("turn/start", {"threadId": self.thread_id,
                            "input": [{"type": "text", "text": self.prompt, "text_elements": []}]}, self.turn_started)

    def turn_started(self, result):
        if result is None:
            self.finish_turn(False)

    def notification(self, method, params):
        if method == "account/login/completed" and self.login_id and params.get("loginId") == self.login_id:
            self.login_id = None
            if params.get("success"):
                self.check_account(False)
            else:
                self.connection_failed("ChatGPT 로그인이 완료되지 않았습니다. 다시 시도하세요.")
        elif self.phase == "turn" and params.get("threadId") == self.thread_id:
            if method == "item/completed":
                item = params.get("item") or {}
                if item.get("type") == "agentMessage" and isinstance(item.get("text"), str):
                    self.answer = item["text"]
            elif method == "turn/completed":
                self.finish_turn((params.get("turn") or {}).get("status") == "completed")

    def restore_prompt(self):
        self.bubbles.removeWidget(self.pending)
        self.pending.deleteLater()
        self.pending = None
        self.composer.setPlainText(self.prompt)
        self.empty.setVisible(self.bubbles.count() == 1)

    def finish_turn(self, success):
        self.deadline.stop()
        self.phase = "idle"
        if success and self.answer.strip():
            self.bubble(self.answer)
            self.pending = None
            self.show_status("")
        else:
            self.restore_prompt()
            self.thread_id = None
            self.show_status("답변을 받지 못했습니다. 계정의 Codex 이용 상태를 확인한 뒤 다시 보내세요.")
        self.update_buttons()
        self.composer.setFocus()

    def timeout(self):
        self.connection_failed("응답 시간이 초과되었습니다. 계정 연결을 다시 시도하세요.")

    def shutdown(self):
        self.closing = True
        self.deadline.stop()
        self.client.stop()
        if self.downloader is not None:
            self.downloader.requestInterruption()
            return False
        return True
