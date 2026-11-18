"""The LeafCheck chat panel backed by a ChatGPT account in official Codex."""

from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, Qt, QSignalBlocker, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPainter, QPen, QPixmap, QPolygonF, QShortcut
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from leafcheck.codex_chat import CodexClient, CodexDownload

MAX_MESSAGE = 8000
EFFORT_NAMES = {"none": "끔", "minimal": "최소", "low": "낮음", "medium": "중간", "high": "높음",
                "xhigh": "매우 높음", "max": "최대", "ultra": "Ultra"}

CHAT_STYLE = """
QFrame#chat_panel, QDialog#chat_options { background: #192220; color: #e7efea; }
QFrame#chat_panel { border: 1px solid #394c43; border-radius: 13px; }
QFrame#chat_panel QLabel, QDialog#chat_options QLabel { color: #e7efea; }
QFrame#chat_panel QLabel#muted, QDialog#chat_options QLabel#muted { color: #aebfb5; }
QFrame#chat_panel QScrollArea, QWidget#chat_history { background: #192220; }
QFrame#chat_panel QLabel#chat_question, QFrame#chat_panel QLabel#chat_answer {
    padding: 9px; border: 1px solid #3c4c46; border-radius: 8px; background: #222e2a;
}
QFrame#chat_panel QLabel#chat_question { background: #263c31; border-color: #416650; }
QFrame#chat_panel QPushButton, QFrame#chat_panel QComboBox, QDialog#chat_options QPushButton,
QDialog#chat_options QComboBox, QDialog#chat_options QLineEdit, QDialog#chat_options QListWidget,
QFrame#chat_panel QPlainTextEdit#chat_input {
    background: #131b19; color: #e7efea; border: 1px solid #43554b; border-radius: 7px;
    selection-background-color: #38684c; selection-color: #ffffff; placeholder-text-color: #9cafA4;
}
QFrame#chat_panel QPushButton:hover, QDialog#chat_options QPushButton:hover { background: #293b32; }
QFrame#chat_panel QPushButton:focus, QFrame#chat_panel QComboBox:focus,
QFrame#chat_panel QPlainTextEdit#chat_input:focus, QDialog#chat_options QLineEdit:focus {
    border-color: #91bd9e;
}
QFrame#chat_panel QPushButton:disabled { background: #1e2925; color: #86988e; border-color: #34443c; }
QFrame#chat_panel QPushButton#chat_tool { padding: 4px; min-width: 24px; }
QFrame#chat_panel QPushButton#chat_send, QDialog#chat_options QPushButton#chat_apply {
    background: #b7dcc1; color: #14251b; border-color: #b7dcc1; font-weight: bold;
}
QFrame#chat_panel QPushButton#chat_send:disabled { background: #283831; color: #96ad9f; border-color: #42564a; }
QFrame#chat_panel QPushButton#chat_send:hover:enabled, QDialog#chat_options QPushButton#chat_apply:hover {
    background: #d1edda;
}
QFrame#chat_panel QComboBox QAbstractItemView, QDialog#chat_options QComboBox QAbstractItemView {
    background: #141e1a; color: #e7efea; border: 1px solid #43554b;
    selection-background-color: #38684c; selection-color: #ffffff;
}
QDialog#chat_options QListWidget::item { padding: 8px; }
QDialog#chat_options QListWidget::item:selected { background: #38684c; color: #ffffff; }
QFrame#chat_panel QFrame#chat_divider { color: #394c43; }
"""


@dataclass
class Conversation:
    title: str = "새 대화"
    messages: list = field(default_factory=list)
    thread_id: str | None = None
    draft: str = ""


def tool_icon(name):
    paths = {
        "new": (((4, 10), (16, 10)), ((10, 4), (10, 16))),
        "delete": (((4, 6), (16, 6)), ((7, 6), (7, 3), (13, 3), (13, 6)),
                   ((6, 6), (7, 17), (13, 17), (14, 6)), ((10, 9), (10, 14))),
        "expand": (((7, 4), (4, 4), (4, 7)), ((13, 4), (16, 4), (16, 7)),
                   ((16, 13), (16, 16), (13, 16)), ((7, 16), (4, 16), (4, 13))),
        "collapse": (((4, 7), (7, 7), (7, 4)), ((13, 4), (13, 7), (16, 7)),
                     ((16, 13), (13, 13), (13, 16)), ((7, 16), (7, 13), (4, 13))),
        "close": (((5, 5), (15, 15)), ((15, 5), (5, 15))),
    }
    pixmap = QPixmap(20, 20)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("#c5decc"))
    pen.setWidthF(1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    for path in paths[name]:
        painter.drawPolyline(QPolygonF([QPointF(*point) for point in path]))
    painter.end()
    return QIcon(pixmap)


def text_label(text="", role="muted"):
    result = QLabel(text, objectName=role)
    result.setTextFormat(Qt.TextFormat.PlainText)
    result.setWordWrap(True)
    return result


class ChatOptions(QDialog):
    def __init__(self, models, selected_model, selected_effort, parent):
        super().__init__(parent, objectName="chat_options")
        self.setWindowTitle("Codex 대화 설정")
        self.resize(430, 480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.addWidget(text_label("Codex 대화 설정", "heading"))
        self.search = QLineEdit(placeholderText="모델 검색…")
        self.search.setAccessibleName("모델 검색")
        layout.addWidget(self.search)
        self.models = QListWidget()
        self.models.setAccessibleName("Codex 모델")
        layout.addWidget(self.models, 1)
        self.effort = QComboBox()
        self.effort.setAccessibleName("추론 수준")
        layout.addWidget(text_label("추론 수준"))
        layout.addWidget(self.effort)
        self.default_row = self.add_model("계정 기본 모델", next((model for model in models if model.get("isDefault")), None))
        self.models.setCurrentRow(0)
        for model in models:
            row = self.add_model(model.get("displayName") or model["model"], model)
            if model["model"] == selected_model:
                self.models.setCurrentItem(row)
        self.populate_effort(selected_effort)
        self.models.currentItemChanged.connect(lambda *_: self.populate_effort())
        self.search.textChanged.connect(self.filter_models)
        buttons = QDialogButtonBox()
        buttons.addButton("취소", QDialogButtonBox.ButtonRole.RejectRole)
        self.apply = buttons.addButton("적용", QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply.setObjectName("chat_apply")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def add_model(self, name, model):
        row = QListWidgetItem(name, self.models)
        row.setData(Qt.ItemDataRole.UserRole, model)
        return row

    def filter_models(self, query):
        query = query.strip().casefold()
        visible = []
        for index in range(self.models.count()):
            row = self.models.item(index)
            model = row.data(Qt.ItemDataRole.UserRole) or {}
            match = query in row.text().casefold() or query in model.get("model", "").casefold()
            row.setHidden(not match)
            if match:
                visible.append(row)
        if self.models.currentItem() not in visible:
            self.models.setCurrentItem(visible[0] if visible else None)
        self.apply.setEnabled(bool(visible))

    def populate_effort(self, selected=None):
        item = self.models.currentItem()
        model = (item.data(Qt.ItemDataRole.UserRole) if item is not None else None) or {}
        self.effort.clear()
        self.effort.addItem("모델 기본값", None)
        for option in model.get("supportedReasoningEfforts", []):
            effort = option.get("reasoningEffort")
            if effort:
                self.effort.addItem(EFFORT_NAMES.get(effort, effort), effort)
        self.effort.setEnabled(self.effort.count() > 1)
        self.effort.setCurrentIndex(max(0, self.effort.findData(selected)))

    def accept(self):
        item = self.models.currentItem()
        if item is not None and not item.isHidden():
            model = item.data(Qt.ItemDataRole.UserRole) or {}
            model_id = None if item == self.default_row else model.get("model")
            self.selection = model_id, item.text(), self.effort.currentData()
            super().accept()


class ChatPanel(QFrame):
    dismissed = Signal()
    shutdown_ready = Signal()
    expanded_changed = Signal(bool)

    def __init__(self, directory, parent=None):
        super().__init__(parent, objectName="chat_panel")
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
        self.pending = None
        self.conversations = [Conversation()]
        self.current = 0
        self.models = []
        self.catalog_request = 0
        self.model, self.model_name, self.effort = None, "계정 기본 모델", None
        self.setMinimumWidth(300)
        self.setMaximumWidth(410)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(8)
        title = QHBoxLayout()
        self.selector = QComboBox()
        self.selector.setMinimumContentsLength(10)
        self.selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.selector.setAccessibleName("대화 선택")
        self.selector.currentIndexChanged.connect(self.switch_conversation)
        title.addWidget(self.selector, 1)
        self.restart = self.toolbar_button(title, "new", "새 대화", self.new_conversation)
        self.delete = self.toolbar_button(title, "delete", "현재 대화 삭제", self.delete_conversation)
        self.expand = self.toolbar_button(title, "expand", "채팅 확대", self.toggle_expanded)
        self.expand.setCheckable(True)
        self.toolbar_button(title, "close", "AI 채팅 닫기", self.dismissed.emit)
        layout.addLayout(title)
        self.configure = QPushButton()
        self.configure.clicked.connect(self.account_action)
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
        divider = QFrame(objectName="chat_divider")
        divider.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(divider)
        self.composer = QPlainTextEdit(objectName="chat_input")
        self.composer.setAccessibleName("AI에게 보낼 메시지")
        self.composer.setPlaceholderText("질문 입력…")
        self.composer.setFixedHeight(88)
        self.composer.textChanged.connect(self.update_buttons)
        shortcut = QShortcut(QKeySequence("Ctrl+Return"), self.composer)
        shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        shortcut.activated.connect(self.send)
        layout.addWidget(self.composer)
        actions = QHBoxLayout()
        self.options = QPushButton()
        self.options.clicked.connect(self.open_options)
        actions.addWidget(self.options, 1)
        self.send_button = QPushButton("보내기", objectName="chat_send")
        self.send_button.setToolTip("Ctrl+Enter")
        self.send_button.clicked.connect(self.send)
        actions.addWidget(self.send_button)
        layout.addLayout(actions)
        self.render_conversation()
        self.update_connection()

    def toolbar_button(self, layout, icon, label, action):
        button = QPushButton(tool_icon(icon), "", objectName="chat_tool")
        button.setToolTip(label)
        button.setAccessibleName(label)
        button.clicked.connect(action)
        layout.addWidget(button)
        return button

    @property
    def conversation(self):
        return self.conversations[self.current]

    def toggle_expanded(self, expanded):
        self.expand.setIcon(tool_icon("collapse" if expanded else "expand"))
        text = "채팅 축소" if expanded else "채팅 확대"
        self.expand.setToolTip(text)
        self.expand.setAccessibleName(text)
        self.setMaximumWidth(16777215 if expanded else 410)
        self.expanded_changed.emit(expanded)

    def reset_expanded(self):
        if self.expand.isChecked():
            self.expand.setChecked(False)
            self.toggle_expanded(False)

    def update_selector(self):
        with QSignalBlocker(self.selector):
            self.selector.clear()
            for conversation in self.conversations:
                self.selector.addItem(conversation.title)
            self.selector.setCurrentIndex(self.current)

    def render_conversation(self):
        self.update_selector()
        while self.bubbles.count() > 1:
            bubble = self.bubbles.takeAt(1).widget()
            bubble.hide()
            bubble.deleteLater()
        self.empty.show()
        for text, user in self.conversation.messages:
            self.bubble(text, user)
        self.composer.setPlainText(self.conversation.draft)
        self.show_status("")
        self.update_buttons()

    def switch_conversation(self, index):
        if 0 <= index < len(self.conversations) and index != self.current:
            self.conversation.draft = self.composer.toPlainText()
            self.current = index
            self.render_conversation()

    def new_conversation(self):
        self.conversation.draft = self.composer.toPlainText()
        self.conversations.append(Conversation())
        self.current = len(self.conversations) - 1
        self.render_conversation()
        self.composer.setFocus()

    def delete_conversation(self):
        if self.conversation.thread_id and self.connected:
            self.client.request("thread/unsubscribe", {"threadId": self.conversation.thread_id}, lambda _: None)
        del self.conversations[self.current]
        if not self.conversations:
            self.conversations.append(Conversation())
        self.current = min(self.current, len(self.conversations) - 1)
        self.render_conversation()

    def update_options(self):
        effort = EFFORT_NAMES.get(self.effort, self.effort) or "기본 추론"
        self.options.setText(f"Codex · {self.model_name[:19]} · {effort}")
        self.options.setToolTip(f"모델과 추론 수준 선택 · {self.model_name}")

    def open_options(self):
        if self.models:
            self.pick_options()
            return
        self.phase = "catalog"
        self.catalog_request += 1
        self.show_status("사용 가능한 Codex 모델을 확인하는 중…")
        self.update_buttons()
        self.deadline.start(30000)
        self.request_models()

    def request_models(self, cursor=None):
        params = {"includeHidden": False, "limit": 100}
        if cursor:
            params["cursor"] = cursor
        request = self.catalog_request
        self.client.request("model/list", params, lambda result: self.models_received(request, result))

    def models_received(self, request, result):
        if self.phase != "catalog" or request != self.catalog_request:
            return
        if result is not None:
            found = {model["model"] for model in self.models}
            page = [model for model in result.get("data", [])
                    if model.get("model") and not model.get("hidden") and model["model"] not in found
                    and "text" in model.get("inputModalities", ["text"])]
            self.models.extend(page)
            if page and result.get("nextCursor"):
                self.request_models(result["nextCursor"])
                return
        self.deadline.stop()
        self.phase = "idle"
        self.update_buttons()
        if self.models:
            self.show_status("")
            self.pick_options()
        else:
            self.show_status("모델 목록을 불러오지 못했습니다. 계정 기본 모델로 대화할 수 있습니다.")

    def pick_options(self):
        dialog = ChatOptions(self.models, self.model, self.effort, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.model, self.model_name, self.effort = dialog.selection
            self.update_options()

    def model_parameters(self):
        selected = next((model for model in self.models
                         if model["model"] == self.model or (self.model is None and model.get("isDefault"))), {})
        values = {"model": self.model or selected.get("model"),
                  "effort": self.effort or selected.get("defaultReasoningEffort")}
        return {name: value for name, value in values.items() if value}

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
        self.update_options()
        self.update_buttons()

    def update_buttons(self):
        idle = self.phase == "idle"
        can_chat = idle and self.connected
        self.configure.setEnabled(idle or bool(self.login_id))
        self.composer.setEnabled(can_chat)
        self.send_button.setEnabled(can_chat and bool(self.composer.toPlainText().strip()))
        self.restart.setEnabled(can_chat)
        self.selector.setEnabled(idle)
        self.delete.setEnabled(idle and bool(self.conversation.messages or self.conversation.draft
                                             or self.composer.toPlainText() or len(self.conversations) > 1))
        self.options.setEnabled(can_chat)

    def clear(self, keep_draft=False):
        self.conversations = [Conversation(draft=self.composer.toPlainText() if keep_draft else "")]
        self.current = 0
        self.models.clear()
        self.model, self.model_name, self.effort = None, "계정 기본 모델", None
        self.render_conversation()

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
        self.clear(keep_draft=True)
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
        if self.conversation.thread_id:
            self.start_turn()
        else:
            params = {
                "ephemeral": True, "sandbox": "read-only", "approvalPolicy": "never",
                "baseInstructions": "You are the text chat assistant in LeafCheck. Answer the user's questions "
                                    "in their language. You have no access to their photos or local analysis results.",
            }
            model = self.model_parameters().get("model")
            if model:
                params["model"] = model
            self.client.request("thread/start", params, self.thread_started)

    def thread_started(self, result):
        self.conversation.thread_id = ((result or {}).get("thread") or {}).get("id")
        if self.conversation.thread_id:
            self.start_turn()
        else:
            self.finish_turn(False)

    def start_turn(self):
        self.client.request("turn/start", {"threadId": self.conversation.thread_id, **self.model_parameters(),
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
        elif self.phase == "turn" and params.get("threadId") == self.conversation.thread_id:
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
            if not self.conversation.messages:
                title = " ".join(self.prompt.split())
                self.conversation.title = title[:24] + ("…" if len(title) > 24 else "")
                self.update_selector()
            self.conversation.messages.extend(((self.prompt, True), (self.answer, False)))
            self.bubble(self.answer)
            self.pending = None
            self.show_status("")
        else:
            self.restore_prompt()
            self.conversation.thread_id = None
            self.show_status("답변을 받지 못했습니다. 계정의 Codex 이용 상태를 확인한 뒤 다시 보내세요.")
        self.update_buttons()
        self.composer.setFocus()

    def timeout(self):
        if self.phase == "catalog":
            self.phase = "idle"
            self.update_buttons()
            self.show_status("모델 목록을 불러오는 시간이 초과되었습니다. 잠시 후 다시 시도하세요.")
        else:
            self.connection_failed("응답 시간이 초과되었습니다. 계정 연결을 다시 시도하세요.")

    def shutdown(self):
        self.closing = True
        self.deadline.stop()
        self.client.stop()
        if self.downloader is not None:
            self.downloader.requestInterruption()
            return False
        return True
