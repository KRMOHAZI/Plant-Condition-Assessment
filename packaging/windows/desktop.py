"""Native LeafCheck window for the packaged Windows app."""

import os
import sys
import traceback
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from sqlite3 import Error as DatabaseError

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from leafcheck.decision import ABSTAIN_TITLE, RETAKE_MESSAGE
from leafcheck.desktop_chat import CHAT_STYLE, ChatPanel
from leafcheck.devices import DEVICE_LABELS, DeviceUnavailableError, cuda_device_name, resolve_device
from leafcheck.diseases import TOMATO_DISEASES, condition_name, display_name, label_parts, plant_name
from leafcheck.settings import AnalysisSettings, EPOCHS, EXAMPLE_LIMITS, load_settings, save_settings
from leafcheck.windows_cuda import (
    RESTART_EXIT_CODE, compatible_gpu_name, is_installed_app, prepare_runtime, runtime_path, runtime_ready,
)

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
QProgressBar {
    background: #edf4ef; border: 1px solid #bed2c2; border-radius: 6px;
    color: #1c342c; min-height: 21px; text-align: center;
}
QProgressBar::chunk { background: #bedfc7; border-radius: 5px; }
QProgressBar#previous_metric::chunk { background: #91a9bb; }
QProgressBar#current_metric::chunk { background: #66aa83; }
QPushButton, QComboBox {
    background: #ffffff; border: 1px solid #9cb7a7; border-radius: 7px; padding: 7px 12px;
    min-height: 24px; color: #1c342c;
}
QPushButton:hover, QComboBox:hover { background: #eaf4ed; }
QPushButton:focus, QComboBox:focus { border: 2px solid #397a5c; }
QComboBox { combobox-popup: 0; }
QComboBox QAbstractItemView {
    background: #ffffff; color: #1c342c; border: 1px solid #9cb7a7;
    selection-background-color: #25664c; selection-color: #ffffff;
}
QComboBox QAbstractItemView::item { min-height: 28px; padding: 0 8px; }
QPushButton#primary { background: #25664c; color: #ffffff; font-weight: bold; border-color: #25664c; }
QPushButton#primary:hover { background: #174e39; }
QPushButton:disabled, QPushButton#primary:disabled {
    background: #e4ece5; color: #587064; border-color: #d0ddd2;
}
QScrollArea { border: 0; background: #ffffff; }
QWidget#result_content { background: #ffffff; }
QFrame#evidence { background: #f1f6f1; border-radius: 7px; }
QDialog#preferences { background: #edf2ed; }
QListWidget#settings_navigation {
    background: #e2ebe3; border: 0; border-radius: 10px; color: #214a38; padding: 7px;
}
QListWidget#settings_navigation::item { padding: 11px 9px; border-radius: 6px; }
QListWidget#settings_navigation::item:selected { background: #25664c; color: white; }
QPushButton#settings_button { background: #dcEEE0; border-color: #dcEEE0; font-weight: bold; }
QPushButton#settings_button:hover { background: #c0dec9; }
QPushButton#chat_toggle { background: #dcEEE0; border-color: #dcEEE0; font-weight: bold; }
QPushButton#chat_toggle:hover, QPushButton#chat_toggle:checked { background: #c0dec9; }
QLineEdit {
    padding: 6px; background: #ffffff; color: #1c342c; border: 1px solid #9cb7a7; border-radius: 6px;
    selection-background-color: #25664c; selection-color: #ffffff; placeholder-text-color: #546c60;
}
QLineEdit:focus { border-color: #25664c; }
""" + CHAT_STYLE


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


class TrainingChart(QWidget):
    def __init__(self):
        super().__init__()
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setColumnStretch(1, 1)
        self.heading = label(role="heading")
        layout.addWidget(self.heading, 0, 0, 1, 3)
        self.bars = []
        for index, metric in enumerate(("보류 전 정확도", "판별률", "판별 정확도")):
            row = 1 + index * 3
            layout.addWidget(label(metric), row, 0, 1, 3)
            pair = []
            for offset, (name, style) in enumerate((("이전", "previous_metric"), ("새 모델", "current_metric")), 1):
                bar = QProgressBar(objectName=style)
                bar.setRange(0, 1000)
                bar.setTextVisible(False)
                bar.setAccessibleName(f"{metric} · {name}")
                value = label(role="muted")
                layout.addWidget(label(name, "muted"), row + offset, 0)
                layout.addWidget(bar, row + offset, 1)
                layout.addWidget(value, row + offset, 2)
                pair.append((bar, value))
            self.bars.append(pair)

    def show_metrics(self, before, after):
        self.heading.setText(f"학습 전후 비교 · 평가 사진 {before['total']}장")
        for column, counts in enumerate((before, after)):
            total, judged = counts["total"], counts["judged"]
            pairs = ((counts["top_correct"], total), (judged, total), (counts["correct"], judged))
            for index, (numerator, denominator) in enumerate(pairs):
                bar, value = self.bars[index][column]
                bar.setVisible(bool(denominator))
                if denominator:
                    rate = numerator / denominator
                    bar.setValue(round(rate * 1000))
                    bar.setToolTip(f"{numerator}/{denominator}장")
                    value.setText(f"{rate:.1%}")
                else:
                    value.setText("판별 0건" if index == 2 else "평가 사진 없음")
        self.show()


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


def chat_icon():
    pixmap = QPixmap(20, 20)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#21563f"))
    bubble = QPainterPath()
    bubble.addRoundedRect(QRectF(1, 2, 18, 12), 4, 4)
    tail = QPainterPath()
    tail.moveTo(5, 12)
    tail.lineTo(5, 18)
    tail.lineTo(11, 12)
    tail.closeSubpath()
    painter.drawPath(bubble.united(tail))
    painter.setBrush(QColor("#ffffff"))
    for x in (5, 10, 15):
        painter.drawEllipse(QPoint(x, 8), 1, 1)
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
        self.box = None
        self.set_photo(None)

    def set_photo(self, pixmap):
        self.original = pixmap
        self.box = None
        self.refresh()

    def set_box(self, box):
        self.box = box
        self.refresh()

    def refresh(self):
        if self.original is None:
            self.setText("잎 사진을 여기에 끌어다 놓으세요")
        else:
            scaled = self.original.scaled(
                self.contentsRect().size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            if self.box and not scaled.isNull():
                x1, y1, x2, y2 = self.box
                width, height = scaled.width() - 1, scaled.height() - 1
                bounds = QRectF(x1 * width, y1 * height, (x2 - x1) * width, (y2 - y1) * height)
                painter = QPainter(scaled)
                painter.setPen(QPen(QColor("#18352b"), 5))
                painter.drawRect(bounds)
                painter.setPen(QPen(QColor("#d4ff9f"), 2))
                painter.drawRect(bounds)
                painter.end()
            self.setPixmap(scaled)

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
    failed = Signal(str)
    fetching = Signal(int, int)
    saving = Signal(int, int, int)
    training = Signal(int, int, int)
    evaluating = Signal()

    def __init__(self, library, image, settings, parent, *, restore=False):
        super().__init__(parent)
        self.library = library
        self.image = image
        self.settings = settings
        self.restore = restore

    def run(self):
        try:
            if not self.restore and self.settings.device == "cuda":
                resolve_device("cuda")
            arguments = self.settings, self.fetching.emit, self.training.emit, self.isInterruptionRequested
            if self.restore:
                result = self.library.restore_model(self.settings)
            elif self.image is None:
                result = self.library.train_online(*arguments, evaluating=self.evaluating.emit, saving=self.saving.emit)
            else:
                result = self.library.compare(self.image, *arguments, saving=self.saving.emit)
        except DeviceUnavailableError as error:
            self.failed.emit(str(error))
        except Exception:
            traceback.print_exc()
            self.failed.emit("")
        else:
            self.completed.emit(result)


def active_gpu_name():
    try:
        return cuda_device_name()
    except (ImportError, OSError, RuntimeError):
        traceback.print_exc()
        return None


class GPUPreparation(QThread):
    progress = Signal(int, str)

    def __init__(self, data_directory, parent):
        super().__init__(parent)
        self.data_directory = data_directory
        self.name = None
        self.error = None

    def run(self):
        try:
            python = Path(sys.executable).with_name("python.exe")
            self.name = prepare_runtime(self.data_directory, python, self.progress.emit,
                                        self.isInterruptionRequested)
        except InterruptedError:
            pass
        except (OSError, ValueError, RuntimeError) as error:
            traceback.print_exc()
            self.error = str(error)
        except Exception:
            traceback.print_exc()
            self.error = "GPU 실행 환경을 준비할 수 없습니다. 앱 실행 기록을 확인해 주세요."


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


class SettingsDialog(QDialog):
    def __init__(self, settings, path, parent):
        super().__init__(parent)
        self.path = path
        self.preparation = None
        self.preparation_cancelled = False
        self.pending_settings = None
        self.restart_required = False
        self.setObjectName("preferences")
        self.setWindowTitle("분석 설정")
        self.setMinimumSize(580, 500)
        self.resize(690, 570)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 17, 18, 15)
        layout.setSpacing(12)
        layout.addWidget(label("분석 설정", "heading"))
        content = QHBoxLayout()
        content.setSpacing(12)
        layout.addLayout(content, 1)
        navigation = QListWidget(objectName="settings_navigation")
        navigation.setAccessibleName("설정 항목")
        navigation.setFixedWidth(132)
        navigation.addItems(["학습 자료", "분류기"])
        for index in range(navigation.count()):
            navigation.item(index).setSizeHint(QSize(0, 48))
        content.addWidget(navigation)
        self.settings_pages = QStackedWidget()
        content.addWidget(self.settings_pages, 1)
        self.settings_pages.addWidget(self.sources_panel())
        self.settings_pages.addWidget(self.classifier_panel())
        navigation.currentRowChanged.connect(self.settings_pages.setCurrentIndex)
        navigation.setCurrentRow(0)

        self.error = wrapping(role="error")
        self.error.hide()
        layout.addWidget(self.error)
        self.gpu_progress = QProgressBar()
        self.gpu_progress.hide()
        layout.addWidget(self.gpu_progress)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.reset_button = QPushButton("기본값 복원")
        self.reset_button.clicked.connect(lambda: self.populate(AnalysisSettings()))
        actions.addWidget(self.reset_button)
        actions.addStretch()
        cancel = QPushButton("취소")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.save_button = QPushButton("저장", objectName="primary")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.accept)
        actions.addWidget(self.save_button)
        self.public.toggled.connect(self.validate_sources)
        self.feedback.toggled.connect(self.validate_sources)
        self.populate(settings)

    def sources_panel(self):
        card, layout = panel()
        layout.addWidget(label("학습 자료", "heading"))
        self.public = QCheckBox("PlantVillage 공개 사진")
        layout.addWidget(self.public)
        layout.addWidget(wrapping("첫 비교에서 참고 사진을 다운로드하고, 받은 사진은 이후에도 사용합니다.", "muted"))
        layout.addSpacing(12)
        self.feedback = QCheckBox("내가 확인한 사진 반영")
        layout.addWidget(self.feedback)
        layout.addWidget(wrapping("직접 확인하거나 정정한 사례를 새 사진을 분류할 때 사용합니다.", "muted"))
        layout.addStretch(1)
        return card

    def classifier_panel(self):
        card, layout = panel()
        layout.addWidget(label("CNN 학습 및 분석", "heading"))
        device_layout = QFormLayout()
        self.device = QComboBox()
        self.device.setAccessibleName("실행 장치")
        self.active_gpu = active_gpu_name()
        self.detected_gpu = self.active_gpu or compatible_gpu_name()
        self.gpu_available = self.detected_gpu is not None
        for value, name in DEVICE_LABELS.items():
            self.device.addItem(name, value)
        if not self.gpu_available:
            self.device.model().item(self.device.findData("cuda")).setEnabled(False)
            self.device.setToolTip("GPU를 사용하려면 호환 NVIDIA GPU와 최신 드라이버가 필요합니다."
                                   if is_installed_app() else
                                   "GPU를 사용하려면 CUDA 지원 PyTorch와 NVIDIA 드라이버가 필요합니다.")
        device_layout.addRow("실행 장치", self.device)
        layout.addLayout(device_layout)
        self.gpu_note = wrapping(role="muted")
        layout.addWidget(self.gpu_note)
        self.device.currentIndexChanged.connect(self.update_gpu_note)
        limit_label = label("최대 학습 사례")
        self.limit = QComboBox()
        self.limit.setAccessibleName("최대 학습 사례")
        for count in EXAMPLE_LIMITS:
            self.limit.addItem(f"{count:,}장", count)
        limit_label.setBuddy(self.limit)
        layout.addWidget(limit_label)
        layout.addWidget(self.limit)
        layout.addWidget(wrapping("식물·상태별로 고르게 선택하며, 같은 범주에서는 확인한 사진을 우선합니다.", "muted"))
        epochs_label = label("학습 반복 횟수")
        self.epochs = QComboBox()
        self.epochs.setAccessibleName("학습 반복 횟수")
        for count in EPOCHS:
            self.epochs.addItem(f"{count}회", count)
        epochs_label.setBuddy(self.epochs)
        layout.addWidget(epochs_label)
        layout.addWidget(self.epochs)
        layout.addWidget(wrapping("새로 학습할 때 전체 자료를 반복해서 보는 횟수입니다.", "muted"))
        layout.addSpacing(6)
        preset_label = label("정규화 강도")
        self.preset = QComboBox()
        self.preset.setAccessibleName("정규화 강도")
        self.preset.addItem("기본", "balanced")
        self.preset.addItem("강하게", "conservative")
        preset_label.setBuddy(self.preset)
        layout.addWidget(preset_label)
        layout.addWidget(self.preset)
        layout.addWidget(wrapping("강도를 높이면 일부 사례에 지나치게 맞춰지는 정도를 줄입니다.", "muted"))
        for combo in (self.device, self.limit, self.epochs, self.preset):
            combo.setMinimumHeight(40)
        layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(card)
        return scroll

    def populate(self, settings):
        self.public.setChecked(settings.use_public)
        self.feedback.setChecked(settings.use_feedback)
        self.limit.setCurrentIndex(self.limit.findData(settings.example_limit))
        self.preset.setCurrentIndex(self.preset.findData(settings.preset))
        self.epochs.setCurrentIndex(self.epochs.findData(settings.epochs))
        device = settings.device if self.gpu_available else "cpu"
        self.device.setCurrentIndex(self.device.findData(device))
        self.update_gpu_note()
        self.validate_sources()

    def update_gpu_note(self):
        if self.device.currentData() != "cuda":
            self.gpu_note.hide()
            return
        if self.active_gpu:
            message = f"사용할 GPU · {self.active_gpu}"
        elif runtime_ready(runtime_path(self.path.parent)):
            message = f"감지된 GPU · {self.detected_gpu}\n저장하면 GPU를 확인한 뒤 앱을 다시 엽니다."
        else:
            message = (f"감지된 GPU · {self.detected_gpu}\n"
                       "저장하면 GPU 실행 파일 약 3.46 GB를 자동으로 받고 앱을 다시 엽니다.")
        self.gpu_note.setText(message)
        self.gpu_note.show()

    def validate_sources(self):
        valid = self.public.isChecked() or self.feedback.isChecked()
        self.save_button.setEnabled(valid and self.preparation is None)
        self.error.setText("" if valid else "학습 자료를 하나 이상 선택하세요.")
        self.error.setVisible(not valid)
        return valid

    def accept(self):
        if self.preparation is not None or not self.validate_sources():
            return
        settings = AnalysisSettings(self.public.isChecked(), self.feedback.isChecked(),
                                    self.limit.currentData(), self.preset.currentData(), self.epochs.currentData(),
                                    self.device.currentData())
        if settings.device == "cuda" and not self.active_gpu:
            self.pending_settings = settings
            self.preparation_cancelled = False
            self.preparation = GPUPreparation(self.path.parent, self)
            self.preparation.progress.connect(self.show_gpu_progress)
            self.preparation.finished.connect(self.finish_gpu_preparation)
            self.save_button.setEnabled(False)
            self.settings_pages.setEnabled(False)
            self.reset_button.setEnabled(False)
            self.show_gpu_progress(-1, "GPU 실행 환경 준비 중")
            self.preparation.start()
            return
        if settings.device == "cpu" and not self.active_gpu and str(runtime_path(self.path.parent)) in sys.path:
            self.restart_required = True
        self.save_selection(settings)

    def show_gpu_progress(self, percent, message):
        if self.preparation_cancelled:
            return
        self.gpu_progress.setRange(0, 0 if percent < 0 else 100)
        self.gpu_progress.setFormat(message if percent < 0 else f"{message} · %p%")
        if percent >= 0:
            self.gpu_progress.setValue(percent)
        self.gpu_progress.show()
        self.gpu_note.setText(message)
        self.gpu_note.show()

    def reject(self):
        if self.preparation is not None:
            self.preparation_cancelled = True
            self.preparation.requestInterruption()
            self.gpu_progress.setRange(0, 0)
            self.gpu_note.setText("GPU 환경 준비를 취소하는 중…")
            return
        super().reject()

    def finish_gpu_preparation(self):
        worker = self.preparation
        self.preparation = None
        worker.deleteLater()
        self.gpu_progress.hide()
        self.settings_pages.setEnabled(True)
        self.reset_button.setEnabled(True)
        if self.preparation_cancelled:
            super().reject()
            return
        self.validate_sources()
        self.update_gpu_note()
        if not worker.name:
            self.error.setText(worker.error or "GPU 실행 환경을 준비할 수 없습니다.")
            self.error.show()
            return
        self.restart_required = True
        self.save_selection(self.pending_settings)

    def save_selection(self, settings):
        try:
            save_settings(self.path, settings)
        except OSError:
            self.restart_required = False
            self.error.setText("설정을 저장할 수 없습니다. 쓰기 권한이나 저장 공간을 확인하세요.")
            self.error.show()
            return
        self.settings = settings
        super().accept()


class LeafCheck(QMainWindow):
    def __init__(self, database=DATA_DIRECTORY / "reference-library-v1.sqlite3"):
        super().__init__()
        self.database = database
        self.settings_path = self.database.with_name("analysis-settings.json")
        self.settings = load_settings(self.settings_path)
        self.library = None
        self.image = None
        self.quality_issue = None
        self.result = None
        self.last_folder = str(Path.home())
        self.worker = None
        self.close_when_finished = False
        self.restart_requested = False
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
        brand = QHBoxLayout()
        brand.addWidget(label("LeafCheck", "title"))
        brand.addStretch()
        self.chat_button = QPushButton(chat_icon(), "AI 채팅", objectName="chat_toggle")
        self.chat_button.setCheckable(True)
        self.chat_button.toggled.connect(self.toggle_chat)
        brand.addWidget(self.chat_button)
        self.settings_button = QPushButton("설정", objectName="settings_button")
        self.settings_button.clicked.connect(self.open_settings)
        brand.addWidget(self.settings_button)
        header_layout.addLayout(brand)
        header_layout.addWidget(label("잎 사진을 CNN으로 분석하고, 확인한 정답을 다음 학습에 반영하세요.", "intro"))
        layout.addWidget(header)
        content = QHBoxLayout()
        content.setSpacing(12)
        layout.addLayout(content, 1)
        self.photo_card, self.result_card = self.photo_panel(), self.result_panel()
        content.addWidget(self.photo_card, 1)
        content.addWidget(self.result_card, 1)
        self.chat = ChatPanel(self.database.with_name("Codex"), self)
        self.chat.dismissed.connect(lambda: self.chat_button.setChecked(False))
        self.chat.expanded_changed.connect(self.expand_chat)
        self.chat.shutdown_ready.connect(self.close)
        content.addWidget(self.chat, 1)
        self.chat.hide()
        self.statistics = wrapping("첫 분석에서 학습하고, 이후 분석에서는 저장한 모델을 사용합니다.", "muted")
        layout.addWidget(self.statistics)

    def toggle_chat(self, opened):
        self.chat.setVisible(opened)
        if not opened:
            self.chat.reset_expanded()
        if opened and self.chat.composer.isEnabled():
            self.chat.composer.setFocus()

    def expand_chat(self, expanded):
        self.photo_card.setVisible(not expanded)
        self.result_card.setVisible(not expanded)
        self.statistics.setVisible(not expanded)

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
        self.sources = wrapping(role="muted")
        layout.addWidget(self.sources)
        self.current_device = wrapping("실행 장치 · CPU", "muted")
        layout.addWidget(self.current_device)
        if self.settings.device == "cuda":
            self.current_device.setText("실행 장치 · GPU 확인 중")
            QTimer.singleShot(250, self.refresh_device)
        self.download_progress = QProgressBar()
        self.download_progress.setAccessibleName("PlantVillage 공개 사진 다운로드 진행률")
        layout.addWidget(self.download_progress)
        self.download_note = wrapping(role="muted")
        layout.addWidget(self.download_note)
        self.train = QPushButton("온라인 자료로 학습")
        self.train.clicked.connect(self.start_training)
        layout.addWidget(self.train)
        self.restore_model = QPushButton("이전 모델 복원")
        self.restore_model.setToolTip("마지막 온라인 학습 직전의 모델을 불러옵니다.")
        self.restore_model.clicked.connect(self.start_restore)
        self.restore_model.setEnabled(self.database.with_name("image-cnn-v1.pt").is_file())
        layout.addWidget(self.restore_model)
        self.update_sources()
        self.analyze = QPushButton("잎 사진 분석하기")
        self.analyze.setObjectName("primary")
        self.analyze.setEnabled(False)
        self.analyze.clicked.connect(self.start_analysis)
        layout.addWidget(self.analyze)
        return card

    def update_sources(self):
        names = []
        if self.settings.use_public:
            names.append("PlantVillage 공개 사진")
        if self.settings.use_feedback:
            names.append("내가 확인한 사진")
        self.sources.setText("학습 자료  " + " · ".join(names))
        self.train.setEnabled(self.settings.use_public)
        self.train.setToolTip("PlantVillage 공개 사진을 모아 CNN을 학습합니다." if self.settings.use_public
                              else "설정에서 PlantVillage 공개 사진을 켜면 온라인 자료를 받을 수 있습니다.")
        self.refresh_download_status()

    def set_download_progress(self, saved, total):
        self.download_progress.setRange(0, total)
        self.download_progress.setValue(saved)
        self.download_progress.setFormat(f"저장 {saved:,} / {total:,}장")

    def refresh_download_status(self):
        enabled = self.settings.use_public
        self.download_note.setVisible(enabled)
        self.download_progress.hide()
        if not enabled:
            return
        try:
            from leafcheck.comparison import download_status

            status = download_status(self.database)
        except (OSError, DatabaseError, ImportError, ValueError):
            self.download_note.setText("저장된 공개 사진 장수를 확인할 수 없습니다.")
            return
        self.set_download_progress(status.saved, status.total)
        self.download_progress.show()
        if status.next_count == 0:
            self.download_note.setText("모든 공개 사진을 저장했습니다. 온라인 학습은 저장된 사진으로 진행합니다.")
        elif status.saved:
            self.download_note.setText(f"남은 {status.total - status.saved:,}장 · 다음 온라인 학습에서 최대 "
                                       f"{status.next_count:,}장 이어받기")
        else:
            self.download_note.setText(f"첫 온라인 학습에서 최대 {status.next_count:,}장 다운로드")

    def open_settings(self):
        dialog = SettingsDialog(self.settings, self.settings_path, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if dialog.restart_required:
            self.restart_requested = True
            self.close()
            return
        if self.settings == dialog.settings:
            return
        self.settings = dialog.settings
        self.refresh_device()
        self.update_sources()
        self.clear_result()
        if not self.quality_issue:
            self.message.setText("설정이 저장되었습니다. 사진을 선택한 뒤 분석하세요." if self.image is None
                                 else "설정이 저장되었습니다. 새 설정으로 다시 분석할 수 있습니다.")

    def refresh_device(self):
        if self.settings.device == "cpu":
            self.current_device.setText("실행 장치 · CPU")
            return
        name = active_gpu_name()
        self.current_device.setText(f"실행 장치 · GPU (CUDA) · {name}" if name else "실행 장치 · GPU를 사용할 수 없습니다.")

    def result_panel(self):
        card, layout = panel()
        heading = QHBoxLayout()
        heading.addWidget(label("분석 결과", "heading"), 1)
        self.box_toggle = QPushButton("예측 박스 켜짐")
        self.box_toggle.setCheckable(True)
        self.box_toggle.setChecked(True)
        self.box_toggle.toggled.connect(self.update_box)
        self.box_toggle.setToolTip("CNN이 가장 높은 예측을 내릴 때 반응한 영역입니다.")
        heading.addWidget(self.box_toggle)
        layout.addLayout(heading)
        self.message = wrapping("사진을 선택한 뒤 분석을 시작하세요.", "muted")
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
        self.training_chart = TrainingChart()
        body.addWidget(self.training_chart)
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
        layout.addWidget(wrapping("정답과 축소 사진은 이 PC에 저장됩니다.", "muted"))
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
        self.quality_issue = None
        self.analyze.setEnabled(False)
        try:
            from PIL.Image import DecompressionBombError
            from leafcheck.images import PHOTO_QUALITY_MESSAGES, photo_quality_issue, read_image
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
        self.quality_issue = photo_quality_issue(photo)
        self.message.setText(PHOTO_QUALITY_MESSAGES.get(self.quality_issue, "사진이 준비되었습니다. 분석을 시작하세요."))
        self.analyze.setEnabled(self.quality_issue is None)

    def clear_result(self):
        self.result = None
        self.category.clear()
        self.summary.clear()
        self.training_chart.hide()
        self.details.clear()
        self.reference.clear()
        for row, *_ in self.matches:
            row.hide()
        self.feedback.setEnabled(False)
        self.update_box()

    def update_box(self):
        box = self.result.box if self.result else None
        visible = self.box_toggle.isChecked()
        self.preview.set_box(box if visible else None)
        self.box_toggle.setText("예측 박스 켜짐" if visible else "예측 박스 꺼짐")
        self.box_toggle.setEnabled(box is not None)

    def start_analysis(self):
        if self.image is not None and self.quality_issue is None:
            self.start_operation(online=False)

    def start_training(self):
        if self.settings.use_public:
            self.start_operation(online=True)

    def start_restore(self):
        self.start_operation(online=False, restore=True)

    def start_operation(self, *, online, restore=False):
        if not self.open_button.isEnabled():
            return
        self.clear_result()
        self.message.setText("이전 모델을 확인하는 중…" if restore else
                             "온라인 학습 자료를 확인하는 중…" if online else "참고 자료를 확인하는 중…")
        self.open_button.setEnabled(False)
        self.train.setEnabled(False)
        self.restore_model.setEnabled(False)
        self.analyze.setEnabled(False)
        self.settings_button.setEnabled(False)
        QTimer.singleShot(0, lambda: self.start_worker(online, restore))

    def start_worker(self, online, restore=False):
        if self.close_when_finished:
            self.finish_analysis()
            return
        try:
            if self.library is None:
                from leafcheck.comparison import Library
                self.library = Library(self.database)
        except Exception:
            traceback.print_exc()
            self.operation_failed(online, restore=restore)
            self.finish_analysis()
            return
        self.worker = Analysis(self.library, None if online else self.image, self.settings, self, restore=restore)
        handler = self.show_restore_result if restore else self.show_training_result if online else self.show_result
        self.worker.completed.connect(handler)
        self.worker.failed.connect(lambda message: self.operation_failed(online, message, restore=restore))
        self.worker.fetching.connect(self.show_progress)
        self.worker.saving.connect(self.show_saved_progress)
        self.worker.training.connect(self.show_training_progress)
        self.worker.evaluating.connect(self.show_evaluation_progress)
        self.worker.finished.connect(self.finish_analysis)
        self.worker.start()

    def show_progress(self, checked, total):
        self.message.setText(f"PlantVillage 공개 사진 확인 중… {checked:,}/{total:,}장")

    def show_saved_progress(self, saved, total, downloaded):
        self.set_download_progress(saved, total)
        self.download_progress.show()
        self.download_note.setText(f"이번 실행에서 {downloaded:,}장 추가 저장")

    def show_training_progress(self, epoch, total, count):
        self.message.setText(f"CNN 학습 중… {epoch}/{total}회 · 사진 {count}장")

    def show_evaluation_progress(self):
        self.message.setText("같은 평가 사진으로 학습 전후 모델을 비교하는 중…")

    def show_training_result(self, result):
        if result.trained:
            self.category.setText("온라인 학습 완료")
            self.message.setText(f"사진 {result.examples}장으로 CNN을 갱신했습니다.")
        else:
            self.category.setText("학습을 완료하지 못했습니다")
            self.message.setText("학습에 필요한 식물·상태 범주를 두 가지 이상 확보한 뒤 다시 시도하세요.")
        received = f"새 공개 사진 {result.downloaded}장 저장" if result.downloaded else "저장된 공개 사진 사용"
        if not result.complete:
            received = f"공개 사진 일부를 받지 못했습니다. {received} · 다음 실행에서 남은 사진부터 이어받습니다."
        self.summary.setText(received)
        if result.trained:
            if result.evaluation:
                self.show_training_comparison(*result.evaluation)
            elif result.compared:
                self.details.setText("비교에 사용할 평가 사진을 확보하지 못했습니다. 이전 모델은 복원할 수 있습니다.")
            else:
                self.details.setText("첫 모델을 학습했습니다. 다음 온라인 학습에서 결과를 비교합니다.")
        self.refresh_summary()

    def show_training_comparison(self, before, after):
        self.training_chart.show_metrics(before, after)
        declined = [f"{display_name(label)} {count}/{total} → {after['per_class'][label][0]}/{total}"
                    for label, (count, total) in before["per_class"].items()
                    if after["per_class"][label][0] < count]
        self.details.setText("\n".join(["보류 전 정답이 줄어든 범주", *declined]) if declined else "")

    def show_restore_result(self, restored):
        if restored:
            self.category.setText("이전 모델 복원 완료")
            self.message.setText("다음 사진 분석부터 복원한 모델을 사용합니다.")
        else:
            self.message.setText("현재 학습 자료 설정으로 복원할 수 있는 이전 모델이 없습니다.")

    def show_result(self, result):
        from leafcheck.images import read_image

        self.result = result
        self.update_box()
        self.message.setText(result.notice or ("CNN 분석이 완료되었습니다." if result.guess else ""))
        self.details.clear()
        self.reference.clear()
        if result.confirmed:
            self.category.setText(display_name(result.confirmed))
            self.summary.setText("이 사진에 저장된 정답")
        elif result.abstained:
            self.category.setText(ABSTAIN_TITLE)
            self.summary.setText(RETAKE_MESSAGE)
        elif result.guess:
            self.category.setText(display_name(result.guess))
            self.summary.setText("CNN 예측 후보 · 모델 점수와 참고 사진을 확인하세요.")
        else:
            self.category.setText("학습 자료가 부족합니다")
            self.summary.setText("분류를 시작하려면 식물·상태 조합이 두 가지 이상 필요합니다. "
                                 "공개 사진을 켜거나 서로 다른 범주의 정답 사진을 저장하세요.")
        for match, (row, image, caption, source) in zip(result.matches, self.matches):
            thumbnail = image_pixmap(read_image(BytesIO(match.thumbnail)))
            image.setPixmap(thumbnail.scaled(image.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation))
            caption.setText(f"{display_name(match.label)} · 모델 점수 {match.score:.0%}")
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
        self.show_result(replace(self.result, confirmed=dialog.result_label, box=None, abstained=False,
                                 notice="정답을 저장했습니다. 내 사진을 사용하면 다음 새 사진 분석 전에 다시 학습합니다."))

    def refresh_summary(self):
        public, remembered, measured, correct = self.library.summary()
        accuracy = f" · 직접 확인한 첫 후보 {correct}/{measured}건 일치" if measured else ""
        self.statistics.setText(f"저장된 공개 사진 {public}장 · 내가 확인한 사진 {remembered}장{accuracy}")

    def operation_failed(self, online, message="", *, restore=False):
        self.message.setText(message or (
            "이전 모델을 복원할 수 없습니다. 저장 공간이나 앱 실행 기록을 확인하세요."
            if restore else "온라인 학습을 완료할 수 없습니다. 저장 공간이나 앱 실행 기록을 확인하세요."
            if online else "사진을 분석할 수 없습니다. 저장 공간이나 앱 실행 기록을 확인하세요."
        ))

    def finish_analysis(self):
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None
        self.open_button.setEnabled(True)
        if self.close_when_finished:
            self.close()
            return
        self.settings_button.setEnabled(True)
        self.refresh_download_status()
        self.train.setEnabled(self.settings.use_public)
        self.restore_model.setEnabled(self.database.with_name("image-cnn-v1.pt").is_file())
        self.analyze.setEnabled(self.image is not None and self.quality_issue is None)

    def closeEvent(self, event):
        chat_stopped = self.chat.shutdown()
        if not self.open_button.isEnabled() or not chat_stopped:
            self.close_when_finished = True
            if self.worker is not None:
                self.worker.requestInterruption()
            event.ignore()
            return
        super().closeEvent(event)


def main():
    if is_installed_app() and load_settings(DATA_DIRECTORY / "analysis-settings.json").device == "cuda":
        runtime = runtime_path(DATA_DIRECTORY)
        if runtime_ready(runtime):
            # Select the wheel before the first PyTorch import in this process.
            sys.path.insert(0, str(runtime))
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
    result = app.exec()
    return RESTART_EXIT_CODE if window.restart_requested else result


if __name__ == "__main__":
    sys.exit(main())
