"""Native LeafCheck window for the packaged Windows app."""

import os
import sys
import traceback
from dataclasses import replace
from io import BytesIO
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QImage, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from leafcheck.diseases import TOMATO_DISEASES, condition_name, display_name, label_parts, plant_name

DATA_DIRECTORY = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share")) / "LeafCheck"
IMAGE_FILTER = "잎 사진 (*.jpg *.jpeg *.png *.webp)"
STYLE = """
QMainWindow, QWidget#surface { background: #edf2ed; }
QLabel { color: #1c342c; }
QLabel#title { font-size: 25px; font-weight: bold; color: #ffffff; }
QLabel#intro { color: #d3e7d8; }
QFrame#header { background: #183e32; border-radius: 15px; }
QFrame#panel { background: #ffffff; border: 1px solid #d7e3d9; border-radius: 13px; }
QLabel#heading { font-size: 18px; font-weight: bold; }
QLabel#muted { color: #546c60; }
QLabel#preview {
    background: #edf4ef; border: 1px dashed #a6bdab; border-radius: 10px; color: #456756;
}
QLabel#result { color: #1c6045; font-size: 23px; font-weight: bold; }
QLabel#error { color: #a13328; }
QPushButton, QComboBox {
    background: #ffffff; border: 1px solid #9cb7a7; border-radius: 7px; padding: 7px 12px;
    min-height: 24px; color: #1c342c;
}
QPushButton:hover, QComboBox:hover { background: #eaf4ed; }
QPushButton:focus, QComboBox:focus { border: 2px solid #397a5c; }
QPushButton#primary { background: #25664c; color: #ffffff; font-weight: bold; border-color: #25664c; }
QPushButton#primary:hover { background: #174e39; }
QPushButton:disabled, QPushButton#primary:disabled {
    background: #e4ece5; color: #587064; border-color: #d0ddd2;
}
QScrollArea { border: 0; background: #ffffff; }
QWidget#result_content { background: #ffffff; }
QFrame#evidence { background: #f1f6f1; border-radius: 7px; }
"""


def label(text="", role=None):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if role:
        widget.setObjectName(role)
    return widget


def wrapping(text="", role=None):
    widget = label(text, role)
    widget.setWordWrap(True)
    return widget


def panel(role="panel"):
    frame = QFrame()
    frame.setObjectName(role)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 15, 18, 15)
    layout.setSpacing(8)
    return frame, layout


def image_pixmap(image):
    from PIL import Image

    preview = image.copy()
    preview.thumbnail((720, 500), Image.Resampling.LANCZOS)
    view = QImage(preview.tobytes(), preview.width, preview.height,
                  preview.width * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(view.copy())


def window_icon():
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#25664c"))
    painter.drawRoundedRect(0, 0, 48, 48, 11, 11)
    painter.setBrush(QColor("#dbefad"))
    painter.translate(QPoint(25, 23))
    painter.rotate(36)
    painter.drawEllipse(-8, -15, 16, 29)
    painter.end()
    return QIcon(pixmap)


class Preview(QLabel):
    photo_dropped = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("preview")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumHeight(195)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setAcceptDrops(True)
        self.original = None
        self.set_photo(None)

    def set_photo(self, pixmap):
        self.original = pixmap
        self.refresh()

    def refresh(self):
        if self.original is None:
            self.setText("잎 사진을 여기에 끌어다 놓으세요")
        else:
            self.setPixmap(self.original.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh()

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            event.acceptProposedAction()
            self.photo_dropped.emit(urls[0].toLocalFile())


class Analysis(QThread):
    completed = Signal(object)
    failed = Signal()
    fetching = Signal(int, int)

    def __init__(self, library, image, use_public, parent):
        super().__init__(parent)
        self.library = library
        self.image = image
        self.use_public = use_public

    def run(self):
        try:
            result = self.library.compare(self.image, self.use_public, self.fetching.emit,
                                          self.isInterruptionRequested)
        except Exception:
            traceback.print_exc()
            self.failed.emit()
        else:
            self.completed.emit(result)


class FeedbackDialog(QDialog):
    def __init__(self, labels, initial, parent):
        super().__init__(parent)
        self.labels = labels
        self.setWindowTitle("정답 확인·정정")
        self.setMinimumWidth(405)
        layout = QVBoxLayout(self)
        layout.addWidget(wrapping("식물과 잎 상태를 확인한 뒤 저장하세요. "
                                 "목록에 없는 이름은 직접 입력할 수 있습니다.", "muted"))
        form = QFormLayout()
        layout.addLayout(form)
        self.plant = QComboBox()
        self.condition = QComboBox()
        for combo in (self.plant, self.condition):
            combo.setEditable(True)
            combo.lineEdit().setMaxLength(80)
        plants = {label_parts(item)[0] for item in labels} - {None}
        for item in sorted(plants, key=plant_name):
            self.plant.addItem(plant_name(item), item)
        form.addRow("식물", self.plant)
        form.addRow("잎 상태", self.condition)
        self.plant.currentTextChanged.connect(self.update_conditions)
        suggested, condition = label_parts(initial or "")
        self.plant.setCurrentIndex(self.plant.findData(suggested))
        self.update_conditions()
        index = self.condition.findData(condition)
        if index >= 0:
            self.condition.setCurrentIndex(index)
        else:
            self.condition.setEditText("")
        buttons = QDialogButtonBox()
        buttons.addButton("정답 저장", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("취소", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def value(combo):
        entered = combo.currentText().strip()
        index = combo.findText(entered)
        if index >= 0:
            return combo.itemData(index)
        return "_".join(entered.replace("_", " ").split())

    def update_conditions(self):
        plant = self.value(self.plant)
        self.condition.clear()
        self.condition.addItem("정상", "healthy")
        for item in self.labels:
            key, state = label_parts(item)
            if key == plant and state != "healthy":
                self.condition.addItem(condition_name(item), state)
        self.condition.setEditText("")

    def accept(self):
        plant, condition = self.value(self.plant), self.value(self.condition)
        if not plant or not condition:
            QMessageBox.information(self, "LeafCheck", "식물 이름과 잎 상태를 모두 입력하세요.")
            return
        self.result_label = f"{plant}___{condition}"
        super().accept()


class LeafCheck(QMainWindow):
    def __init__(self, database=DATA_DIRECTORY / "reference-library-v1.sqlite3"):
        super().__init__()
        self.database = database
        self.library = None
        self.image = None
        self.result = None
        self.last_folder = str(Path.home())
        self.worker = None
        self.close_when_finished = False
        self.setWindowTitle("LeafCheck · 식물 잎 건강 분석")
        self.setWindowIcon(window_icon())
        self.setMinimumSize(780, 620)
        self.resize(940, 746)

        root = QWidget(objectName="surface")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 12)
        layout.setSpacing(12)
        header, header_layout = panel("header")
        header_layout.addWidget(label("LeafCheck", "title"))
        header_layout.addWidget(label("잎 사진을 참고 자료와 비교하고, 확인한 정답을 저장하세요.", "intro"))
        layout.addWidget(header)
        content = QHBoxLayout()
        content.setSpacing(12)
        layout.addLayout(content, 1)
        content.addWidget(self.photo_panel(), 1)
        content.addWidget(self.result_panel(), 1)
        self.statistics = wrapping("정답을 저장하면 다음 사진을 비교할 때 참고합니다.", "muted")
        layout.addWidget(self.statistics)

    def photo_panel(self):
        card, layout = panel()
        layout.addWidget(label("잎 사진", "heading"))
        self.preview = Preview()
        self.preview.photo_dropped.connect(self.open_photo)
        layout.addWidget(self.preview, 1)
        self.filename = wrapping("JPG, PNG, WEBP · 잎 한 장이 선명한 사진을 선택하세요.", "muted")
        layout.addWidget(self.filename)
        self.open_button = QPushButton("사진 열기…")
        self.open_button.setShortcut(QKeySequence.StandardKey.Open)
        self.open_button.clicked.connect(self.choose_photo)
        layout.addWidget(self.open_button)
        self.public = QCheckBox("PlantVillage 공개 사진과 비교")
        self.public.setChecked(True)
        layout.addWidget(self.public)
        layout.addWidget(wrapping("처음 비교할 때 인터넷으로 참고 사진을 받습니다. 입력한 사진은 PC에서 처리합니다.", "muted"))
        self.analyze = QPushButton("참고 사진 찾고 비교하기")
        self.analyze.setObjectName("primary")
        self.analyze.setEnabled(False)
        self.analyze.clicked.connect(self.start_analysis)
        layout.addWidget(self.analyze)
        return card

    def result_panel(self):
        card, layout = panel()
        layout.addWidget(label("비교 결과", "heading"))
        self.message = wrapping("사진을 선택한 뒤 비교를 시작하세요.", "muted")
        layout.addWidget(self.message)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget(objectName="result_content")
        scroll.setWidget(content)
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 4, 0)
        body.setSpacing(8)
        self.category = wrapping(role="result")
        body.addWidget(self.category)
        self.summary = wrapping(role="muted")
        body.addWidget(self.summary)
        self.matches = []
        for _ in range(3):
            item = QFrame(objectName="evidence")
            row = QHBoxLayout(item)
            row.setContentsMargins(8, 7, 8, 7)
            image = QLabel()
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image.setFixedSize(66, 52)
            row.addWidget(image)
            text = QVBoxLayout()
            caption = wrapping()
            source = QLabel()
            source.setOpenExternalLinks(True)
            source.setWordWrap(True)
            text.addWidget(caption)
            text.addWidget(source)
            row.addLayout(text, 1)
            body.addWidget(item)
            self.matches.append((item, image, caption, source))
        self.details = wrapping(role="muted")
        body.addWidget(self.details)
        self.reference = QLabel()
        self.reference.setOpenExternalLinks(True)
        body.addWidget(self.reference)
        body.addStretch(1)
        layout.addWidget(scroll, 1)
        self.feedback = QPushButton("정답 확인·정정")
        self.feedback.setEnabled(False)
        self.feedback.clicked.connect(self.save_feedback)
        layout.addWidget(self.feedback)
        layout.addWidget(wrapping("정답을 저장하면 축소 사진과 비교 정보가 이 PC에 남습니다.", "muted"))
        self.clear_result()
        return card

    def choose_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "잎 사진 열기", self.last_folder, IMAGE_FILTER)
        if path:
            self.open_photo(path)

    def open_photo(self, path):
        if not self.open_button.isEnabled():
            return
        self.clear_result()
        self.image = None
        self.analyze.setEnabled(False)
        try:
            from PIL.Image import DecompressionBombError
            from leafcheck.images import read_image
        except ImportError:
            traceback.print_exc()
            self.message.setText("사진 처리 기능을 시작할 수 없습니다. LeafCheck를 다시 설치해 주세요.")
            return
        try:
            photo = read_image(path)
        except (DecompressionBombError, OSError, ValueError):
            self.preview.set_photo(None)
            self.filename.setText("JPG, PNG, WEBP 파일을 선택하세요.")
            self.message.setText("사진을 읽을 수 없습니다. 유효한 이미지를 선택해 주세요.")
            return
        self.image = photo
        self.last_folder = str(Path(path).parent)
        self.preview.set_photo(image_pixmap(photo))
        self.filename.setText(Path(path).name)
        self.filename.setToolTip(Path(path).name)
        self.message.setText("사진이 준비되었습니다. 비교를 시작하세요.")
        self.analyze.setEnabled(True)

    def clear_result(self):
        self.result = None
        self.category.clear()
        self.summary.clear()
        self.details.clear()
        self.reference.clear()
        for row, *_ in self.matches:
            row.hide()
        self.feedback.setEnabled(False)

    def start_analysis(self):
        if self.worker is not None or self.image is None:
            return
        self.clear_result()
        self.message.setText("참고 자료를 확인하고 있습니다…")
        self.open_button.setEnabled(False)
        self.analyze.setEnabled(False)
        self.public.setEnabled(False)
        QTimer.singleShot(0, self.start_worker)

    def start_worker(self):
        try:
            if self.library is None:
                from leafcheck.comparison import Library
                self.library = Library(self.database)
        except Exception:
            traceback.print_exc()
            self.analysis_failed()
            self.finish_analysis()
            return
        self.worker = Analysis(self.library, self.image, self.public.isChecked(), self)
        self.worker.completed.connect(self.show_result)
        self.worker.failed.connect(self.analysis_failed)
        self.worker.fetching.connect(self.show_progress)
        self.worker.finished.connect(self.finish_analysis)
        self.worker.start()

    def show_progress(self, checked, total):
        self.message.setText(f"PlantVillage 참고 사진을 확인하는 중… {checked}/{total}")

    def show_result(self, result):
        from leafcheck.images import read_image

        self.result = result
        self.message.setText(result.notice or "사진 비교가 완료되었습니다.")
        self.details.clear()
        self.reference.clear()
        if result.confirmed:
            self.category.setText(display_name(result.confirmed))
            self.summary.setText("이 사진에 저장된 정답")
        elif result.guess:
            self.category.setText(display_name(result.guess))
            self.summary.setText("비교 후보 · 아래 참고 사진으로 결과를 확인하세요.")
        else:
            self.category.setText("비교할 사진이 없습니다")
            self.summary.setText("사진의 정답을 저장하면 다음 사진과 비교할 수 있습니다.")
        for match, (row, image, caption, source) in zip(result.matches, self.matches):
            thumbnail = image_pixmap(read_image(BytesIO(match.thumbnail)))
            image.setPixmap(thumbnail.scaled(image.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))
            caption.setText(f"{display_name(match.label)} · 유사도 {match.similarity:.0%}")
            if match.source:
                source.setText(f'<a href="{match.source}">PlantVillage 원본 열기</a>')
            else:
                source.setText("내가 확인한 사진")
            row.show()
        info = TOMATO_DISEASES.get(result.confirmed or result.guess)
        if info:
            self.details.setText(info.description)
            self.reference.setText(f'<a href="{info.reference}">질병 참고 자료 열기</a>')
        self.feedback.setEnabled(True)
        self.refresh_summary()

    def save_feedback(self):
        if self.result is None:
            return
        dialog = FeedbackDialog(self.library.labels(), self.result.confirmed or self.result.guess, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.library.remember(self.result.photo, dialog.result_label, self.result.guess)
        except Exception:
            traceback.print_exc()
            self.message.setText("정답을 저장할 수 없습니다.")
            return
        self.show_result(replace(self.result, confirmed=dialog.result_label, notice="정답을 저장했습니다."))

    def refresh_summary(self):
        public, remembered, measured, correct = self.library.summary()
        accuracy = f" · 직접 확인한 첫 후보 {correct}/{measured}건 일치" if measured else ""
        self.statistics.setText(f"저장된 공개 사진 {public}장 · 내가 확인한 사진 {remembered}장{accuracy}")

    def analysis_failed(self):
        self.message.setText("사진을 비교할 수 없습니다. 저장 공간이나 앱 실행 기록을 확인하세요.")

    def finish_analysis(self):
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None
        if self.close_when_finished:
            self.close()
            return
        self.open_button.setEnabled(True)
        self.public.setEnabled(True)
        self.analyze.setEnabled(self.image is not None)

    def closeEvent(self, event):
        if not self.open_button.isEnabled():
            self.close_when_finished = True
            if self.worker is not None:
                self.worker.requestInterruption()
            event.ignore()
            return
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("LeafCheck")
    app.setApplicationDisplayName("LeafCheck")
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(["Segoe UI", "Malgun Gothic", "Noto Sans CJK KR", "Arial"])
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(STYLE)
    window = LeafCheck()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
