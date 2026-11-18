"""Native LeafCheck window for the packaged Windows app."""

import json
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QImage, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QMainWindow, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
    QTabWidget, QVBoxLayout, QWidget,
)

from leafcheck import MODEL_NAMES
from leafcheck.diseases import TOMATO_DISEASES, display_name, health_status

ARTIFACTS = Path(__file__).resolve().parent / "artifacts"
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
QProgressBar {
    min-height: 6px; max-height: 6px; background: #e3ede5; border: 0; border-radius: 3px;
}
QProgressBar::chunk { background: #3c805f; border-radius: 3px; }
QTabWidget::pane { border: 0; }
QTabBar::tab {
    padding: 8px 16px; background: #e2ebe3; color: #456756; margin-right: 4px;
    border-top-left-radius: 7px; border-top-right-radius: 7px;
}
QTabBar::tab:selected { background: #ffffff; color: #204d3b; font-weight: bold; }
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

    def __init__(self, predict, model, image, parent):
        super().__init__(parent)
        self.predict = predict
        self.model = model
        self.image = image

    def run(self):
        try:
            scores = self.predict(self.model, self.image)
        except (OSError, RuntimeError, ValueError, KeyError, ImportError):
            traceback.print_exc()
            self.failed.emit()
        else:
            self.completed.emit(scores)


class LeafCheck(QMainWindow):
    def __init__(self, artifacts=ARTIFACTS):
        super().__init__()
        self.artifacts = artifacts
        self.models = {
            key: artifacts / key / "model.onnx" for key in MODEL_NAMES
            if (artifacts / key / "model.onnx").is_file()
        }
        self.reports = {}
        for key in self.models:
            try:
                self.reports[key] = json.loads((artifacts / key / "metrics.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
        self.predictors = {}
        self.predictor_type = None
        self.image = None
        self.last_folder = str(Path.home())
        self.worker = None
        self.close_when_finished = False
        self.reference = None

        self.setWindowTitle("LeafCheck · 식물 잎 건강 분석")
        self.setWindowIcon(window_icon())
        self.setMinimumSize(780, 620)
        self.resize(940, 730)

        root = QWidget(objectName="surface")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 12)
        layout.setSpacing(12)
        header, header_layout = panel("header")
        header_layout.addWidget(label("LeafCheck", "title"))
        header_layout.addWidget(label("잎 사진으로 식물의 종류와 건강 상태를 확인하세요.", "intro"))
        layout.addWidget(header)
        tabs = QTabWidget()
        layout.addWidget(tabs, 1)
        tabs.addTab(self.analysis_tab(), "사진 분석")
        tabs.addTab(self.performance_tab(), "모델 성능")
        layout.addWidget(wrapping("학습에 포함된 범주를 예측합니다. 실제 병해 판단에 참고용으로 사용하세요.", "muted"))

    def analysis_tab(self):
        tab = QWidget(objectName="surface")
        content = QHBoxLayout(tab)
        content.setContentsMargins(0, 8, 0, 0)
        content.setSpacing(12)

        upload, left = panel()
        left.addWidget(label("잎 사진", "heading"))
        self.preview = Preview()
        self.preview.photo_dropped.connect(self.open_photo)
        left.addWidget(self.preview, 1)
        self.filename = wrapping("JPG, PNG, WEBP · 잎 한 장이 선명한 사진을 선택하세요.", "muted")
        left.addWidget(self.filename)
        self.open_button = QPushButton("사진 열기…")
        self.open_button.setShortcut(QKeySequence.StandardKey.Open)
        self.open_button.clicked.connect(self.choose_photo)
        left.addWidget(self.open_button)
        controls = QHBoxLayout()
        model_label = label("분석 모델")
        controls.addWidget(model_label)
        self.model = QComboBox()
        self.model.setAccessibleName("분석 모델")
        for key in self.models:
            self.model.addItem(MODEL_NAMES[key], key)
        if self.models:
            preferred = max(self.models, key=lambda key: self.reports.get(key, {}).get("validation_macro_f1", -1))
            self.model.setCurrentIndex(self.model.findData(preferred))
        model_label.setBuddy(self.model)
        self.model.currentIndexChanged.connect(self.clear_result)
        controls.addWidget(self.model, 1)
        left.addLayout(controls)
        self.analyze = QPushButton("잎 사진 분석")
        self.analyze.setObjectName("primary")
        self.analyze.setEnabled(False)
        self.analyze.clicked.connect(self.start_analysis)
        left.addWidget(self.analyze)

        outcome, right = panel()
        right.addWidget(label("분석 결과", "heading"))
        self.message = wrapping("사진을 선택한 뒤 분석 버튼을 누르세요." if self.models
                                else "학습된 모델을 찾을 수 없습니다.", "muted")
        right.addWidget(self.message)
        self.results = QWidget()
        results = QVBoxLayout(self.results)
        results.setContentsMargins(0, 0, 0, 0)
        results.setSpacing(7)
        self.category = wrapping(role="result")
        results.addWidget(self.category)
        self.summary = wrapping(role="muted")
        results.addWidget(self.summary)
        self.bars = []
        for _ in range(5):
            caption = wrapping()
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setRange(0, 1000)
            results.addWidget(caption)
            results.addWidget(bar)
            self.bars.append((caption, bar))
        self.details = wrapping(role="muted")
        results.addWidget(self.details)
        self.reference_button = QPushButton("질병 참고 자료 열기")
        self.reference_button.clicked.connect(self.open_reference)
        results.addWidget(self.reference_button)
        results.addStretch(1)
        self.results.hide()
        right.addWidget(self.results, 1)
        right.addStretch(1)
        content.addWidget(upload, 1)
        content.addWidget(outcome, 1)
        return tab

    def performance_tab(self):
        tab = QWidget(objectName="surface")
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 8, 0, 0)
        summary, body = panel()
        body.addWidget(label("테스트 결과", "heading"))
        body.addWidget(wrapping("같은 테스트 세트에서 모델의 정확도와 Macro F1을 비교합니다.", "muted"))
        if not self.reports:
            body.addWidget(label("표시할 평가 결과가 없습니다.", "muted"))
        for key, report in self.reports.items():
            body.addSpacing(10)
            grid = QGridLayout()
            grid.addWidget(label(MODEL_NAMES[key], "heading"), 0, 0)
            info = f"정확도 {report['test_accuracy']:.2%}   ·   Macro F1 {report['test_macro_f1']:.4f}"
            grid.addWidget(label(info), 0, 1, 1, 2)
            for i, (name, title) in enumerate((
                ("learning_curves.png", "학습 곡선"), ("confusion_matrix.png", "혼동 행렬"),
            ), 1):
                path = self.artifacts / key / name
                if path.is_file():
                    button = QPushButton(title)
                    button.clicked.connect(
                        lambda checked=False, path=path, title=title: self.show_chart(path, title),
                    )
                    grid.addWidget(button, 1, i)
            body.addLayout(grid)
        body.addStretch(1)
        layout.addWidget(summary)
        return tab

    def show_chart(self, path, title):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(760, 600)
        layout = QVBoxLayout(dialog)
        scroll = QScrollArea()
        image = QLabel()
        image.setPixmap(QPixmap(str(path)))
        scroll.setWidget(image)
        layout.addWidget(scroll)
        dialog.exec()

    def choose_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "잎 사진 열기", self.last_folder, IMAGE_FILTER)
        if path:
            self.open_photo(path)

    def open_photo(self, path):
        if self.worker is not None:
            return
        try:
            from PIL.Image import DecompressionBombError
            from leafcheck.images import read_image
        except (ImportError, OSError):
            traceback.print_exc()
            self.show_message("사진 처리 기능을 시작할 수 없습니다. LeafCheck를 다시 설치해 주세요.", error=True)
            return
        try:
            photo = read_image(path)
        except (DecompressionBombError, OSError, ValueError):
            self.image = None
            self.preview.set_photo(None)
            self.filename.setText("JPG, PNG, WEBP 파일을 선택하세요.")
            self.clear_result()
            self.show_message("사진을 읽을 수 없습니다. 2,500만 픽셀 이하의 유효한 이미지인지 확인하세요.", error=True)
            return
        self.image = photo
        self.last_folder = str(Path(path).parent)
        self.preview.set_photo(image_pixmap(photo))
        filename = Path(path).name
        self.filename.setText(filename)
        self.filename.setToolTip(filename)
        self.clear_result()
        if self.models:
            self.show_message("사진이 준비되었습니다. 잎 사진 분석을 눌러 주세요.")

    def show_message(self, text, error=False):
        self.message.setObjectName("error" if error else "muted")
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)
        self.message.setText(text)
        self.message.show()

    def clear_result(self):
        self.results.hide()
        self.show_message("사진을 선택한 뒤 분석 버튼을 누르세요." if self.models
                          else "학습된 모델을 찾을 수 없습니다.")
        self.analyze.setEnabled(self.image is not None and bool(self.models))

    def predict(self, model, image):
        if model not in self.predictors:
            self.predictors[model] = self.predictor_type(self.models[model])
        return self.predictors[model].predict(image)

    def start_analysis(self):
        if self.worker is not None or self.image is None or not self.models:
            return
        self.results.hide()
        self.show_message("사진을 분석하고 있습니다…")
        self.analyze.setEnabled(False)
        self.model.setEnabled(False)
        self.open_button.setEnabled(False)
        self.worker = Analysis(self.predict, self.model.currentData(), self.image, self)
        self.worker.completed.connect(self.show_result)
        self.worker.failed.connect(self.analysis_failed)
        self.worker.finished.connect(self.finish_analysis)
        QTimer.singleShot(0, self.start_worker)

    def start_worker(self):
        if self.predictor_type is None:
            # Load native Python extensions on the GUI thread before handing
            # inference to the worker thread. The window is already visible.
            try:
                from leafcheck.onnx_predictor import OnnxPredictor
            except (ImportError, OSError):
                traceback.print_exc()
                self.analysis_failed()
                self.finish_analysis()
                return
            self.predictor_type = OnnxPredictor
        self.worker.start()

    def analysis_failed(self):
        self.show_message("사진 분석을 완료하지 못했습니다. 다른 사진으로 다시 시도해 주세요.", error=True)

    def show_result(self, scores):
        self.message.hide()
        best, probability = scores[0]
        self.category.setText(display_name(best))
        confidence = " · 여러 범주의 점수가 비슷할 수 있습니다." if probability < 0.6 else ""
        self.summary.setText(f"{health_status(best)} · 모델 점수 {probability:.1%}{confidence}")
        for index, (caption, bar) in enumerate(self.bars):
            visible = index < len(scores)
            caption.setVisible(visible)
            bar.setVisible(visible)
            if visible:
                category, score = scores[index]
                text = f"{display_name(category)}   {score:.1%}"
                caption.setText(text)
                bar.setAccessibleName(text)
                bar.setValue(round(score * 1000))
        info = TOMATO_DISEASES.get(best)
        self.reference = info.reference if info else None
        self.reference_button.setVisible(bool(self.reference))
        self.details.setText(info.description if info else "모델 점수는 학습된 범주 간 상대 점수입니다.")
        self.results.show()

    def open_reference(self):
        if self.reference:
            QDesktopServices.openUrl(QUrl(self.reference))

    def finish_analysis(self):
        self.worker.deleteLater()
        self.worker = None
        if self.close_when_finished:
            self.close()
            return
        self.open_button.setEnabled(True)
        self.model.setEnabled(True)
        self.analyze.setEnabled(True)

    def closeEvent(self, event):
        if self.worker is not None:
            self.close_when_finished = True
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
