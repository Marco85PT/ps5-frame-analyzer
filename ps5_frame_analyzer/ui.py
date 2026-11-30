"""Live Chiaki-ng preview and visual frame-pacing estimate dashboard."""
import logging
import sys

import numpy as np
from PySide6.QtCore import QThread, Qt, QRectF, QPointF, QTimer
from PySide6.QtGui import QImage, QPainter, QPen, QPixmap, QColor, QFont
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPushButton, QSlider, QVBoxLayout, QWidget,
)

from ps5_frame_analyzer.capture import CaptureWorker
from ps5_frame_analyzer.windows import list_windows

log = logging.getLogger(__name__)


class MetricCard(QWidget):
    def __init__(self, title: str, value: str = "—", suffix: str = ""):
        super().__init__()
        self.setStyleSheet("background:#182230;border:1px solid #28384d;border-radius:9px")
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 10, 14, 10)
        self.title = QLabel(title)
        self.title.setStyleSheet("color:#9aa8bb;border:0;font-size:12px")
        self.value = QLabel(value + suffix)
        self.value.setStyleSheet("color:#e8edf5;border:0;font-size:21px;font-weight:600")
        box.addWidget(self.title)
        box.addWidget(self.value)

    def set_value(self, value: str):
        self.value.setText(value)


class HistoryChart(QWidget):
    def __init__(self, title: str, color: str, unit: str):
        super().__init__()
        self.title, self.color, self.unit = title, QColor(color), unit
        self.values: list[float] = []
        self.setMinimumHeight(140)
        self.setStyleSheet("background:#101722;border:1px solid #28384d;border-radius:8px")

    def set_values(self, values: list[float]):
        self.values = values[-180:]
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor("#aab6c8"))
        p.drawText(12, 22, self.title)
        p.setPen(QColor("#526174"))
        area = QRectF(40, 34, max(1, self.width() - 54), max(1, self.height() - 52))
        for row in range(1, 4):
            y = area.top() + area.height() * row / 4
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
        if len(self.values) >= 2:
            top = max(self.values) * 1.08 or 1.0
            points = [QPointF(area.left() + i * area.width() / (len(self.values) - 1),
                              area.bottom() - max(0.0, val) / top * area.height())
                      for i, val in enumerate(self.values)]
            pen = QPen(self.color, 2)
            p.setPen(pen)
            for first, second in zip(points, points[1:]):
                p.drawLine(first, second)
            p.setPen(QColor("#77869a"))
            p.setFont(QFont("Segoe UI", 8))
            p.drawText(8, int(area.top() + 10), f"{top:.0f} {self.unit}")
        else:
            p.setPen(QColor("#77869a"))
            p.drawText(area, Qt.AlignmentFlag.AlignCenter, "In attesa dei fotogrammi…")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PS5 Frame Analyzer — Chiaki-ng")
        self.resize(1160, 900)
        self._thread = None
        self._worker = None
        self._capture_running = False
        self._last_metrics_arrival = None

        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setSpacing(10)
        top = QHBoxLayout()
        self.windows = QComboBox()
        self.refresh_button = QPushButton("Aggiorna finestre")
        self.start_button = QPushButton("Avvia monitor")
        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        top.addWidget(QLabel("Finestra Chiaki-ng"))
        top.addWidget(self.windows, 1)
        top.addWidget(self.refresh_button)
        top.addWidget(self.start_button)
        top.addWidget(self.stop_button)
        layout.addLayout(top)

        stats = QHBoxLayout()
        hero = QWidget()
        hero.setStyleSheet("background:#182230;border:1px solid #28384d;border-radius:9px")
        hero_box = QVBoxLayout(hero)
        self.fps = QLabel("—")
        self.fps.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.fps.setStyleSheet("color:#65e0b2;border:0;font-size:50px;font-weight:700")
        self.fps_caption = QLabel("FPS VISUALI STIMATI")
        self.fps_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.fps_caption.setStyleSheet("color:#aab6c8;border:0;font-size:12px")
        hero_box.addWidget(self.fps)
        hero_box.addWidget(self.fps_caption)
        stats.addWidget(hero, 2)
        self.cards = {
            "average_fps": MetricCard("Media cambiamenti/s"),
            "low_1_percent": MetricCard("1% low stimati"),
            "low_0_1_percent": MetricCard("0,1% low stimati"),
            "frame_time_ms": MetricCard("Frame time medio", suffix=" ms"),
            "repeat_percent": MetricCard("Frame invariati", suffix="%"),
            "stutters": MetricCard("Stutter stimati"),
        }
        for card in self.cards.values():
            stats.addWidget(card, 1)
        layout.addLayout(stats)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Filtro rumore (più alto = meno sensibile)"))
        self.sensitivity = QSlider(Qt.Orientation.Horizontal)
        self.sensitivity.setRange(4, 16)
        self.sensitivity.setValue(12)
        self.sensitivity.setFixedWidth(180)
        controls.addWidget(self.sensitivity)
        self.sensitivity_value = QLabel("12 / 16")
        controls.addWidget(self.sensitivity_value)
        controls.addStretch(1)
        self.duration = QLabel("Sessione: 00:00")
        controls.addWidget(self.duration)
        layout.addLayout(controls)

        self.preview = QLabel("Apri Chiaki-ng, connettiti alla PS5, seleziona la finestra e avvia il monitor")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(300)
        self.preview.setStyleSheet("background:#090d14;border:1px solid #253044;border-radius:10px;color:#8995a8")
        layout.addWidget(self.preview, 2)

        charts = QHBoxLayout()
        self.fps_chart = HistoryChart("FPS visuali nel tempo", "#65e0b2", "FPS")
        self.ft_chart = HistoryChart("Frame time tra cambiamenti", "#ffb86b", "ms")
        charts.addWidget(self.fps_chart)
        charts.addWidget(self.ft_chart)
        layout.addLayout(charts, 1)

        self.status = QLabel("Stima dei fotogrammi distinti visibili nella finestra di Chiaki-ng; non legge i dati interni della PS5.")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color:#9aa8bb;padding:4px")
        layout.addWidget(self.status)
        self.setCentralWidget(root)
        self.setStyleSheet("QMainWindow,QWidget{background:#111722;color:#e8edf5} QPushButton,QComboBox{background:#202b3a;border:1px solid #33435a;border-radius:6px;padding:8px} QPushButton:hover{background:#2b3a4d} QSlider::groove:horizontal{height:5px;background:#33435a} QSlider::handle:horizontal{background:#65e0b2;width:13px;margin:-5px 0;border-radius:6px}")

        self.refresh_button.clicked.connect(self.refresh_windows)
        self.start_button.clicked.connect(self.start_capture)
        self.stop_button.clicked.connect(self.stop_capture)
        self.sensitivity.valueChanged.connect(self.change_sensitivity)
        self.notice_timer = QTimer(self)
        self.notice_timer.setInterval(400)
        self.notice_timer.timeout.connect(self.refresh_measurement_notice)
        self.notice_timer.start()
        self.refresh_windows()

    def refresh_windows(self):
        self.windows.clear()
        try:
            for hwnd, title in list_windows():
                self.windows.addItem(title, hwnd)
            self.status.setText(f"Finestre visibili trovate: {self.windows.count()} · Seleziona la finestra di Chiaki-ng.")
        except Exception as exc:
            QMessageBox.critical(self, "Finestre non disponibili", str(exc))

    def start_capture(self):
        title = self.windows.currentText()
        if not title:
            QMessageBox.information(self, "Selezione richiesta", "Apri Chiaki-ng e seleziona una finestra visibile.")
            return
        self._thread = QThread(self)
        self._capture_running = True
        self._last_metrics_arrival = __import__("time").monotonic()
        self._worker = CaptureWorker(title)
        self._worker.sensitivity = self.sensitivity.value()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.frame_ready.connect(self.show_frame)
        self._worker.metrics_ready.connect(self.show_metrics)
        self._worker.status.connect(self.status.setText)
        self._worker.failed.connect(lambda message: QMessageBox.critical(self, "Errore WGC", message))
        self._worker.finished.connect(self._thread.quit)
        self._thread.finished.connect(self.capture_finished)
        self._thread.start()
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)

    def change_sensitivity(self, value: int):
        self.sensitivity_value.setText(f"{value} / 16")
        if self._worker:
            self._worker.sensitivity = value

    def show_frame(self, array: np.ndarray):
        height, width, channels = array.shape
        if channels != 4:
            return
        image = QImage(array.data, width, height, array.strides[0], QImage.Format.Format_ARGB32).copy()
        pixmap = QPixmap.fromImage(image).scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.preview.setPixmap(pixmap)

    def show_metrics(self, data: dict):
        import time
        self._last_metrics_arrival = time.monotonic()
        if data["visual_change_age"] <= 1.0:
            self.fps.setText(f"{data['fps']:.1f}")
            self.status.setText("FPS stimati dai cambiamenti visivi rilevati nel flusso Chiaki-ng; non sono gli FPS interni della PS5.")
        else:
            self.fps.setText("—")
            self.status.setText("Scena quasi immobile: FPS non stimabili dai pixel in questo momento. Non significa necessariamente che il gioco stia andando a pochi FPS.")
        self.cards["average_fps"].set_value(f"{data['average_fps']:.1f} FPS")
        self.cards["low_1_percent"].set_value(f"{data['low_1_percent']:.1f} FPS")
        self.cards["low_0_1_percent"].set_value(f"{data['low_0_1_percent']:.1f} FPS")
        self.cards["frame_time_ms"].set_value(f"{data['frame_time_ms']:.2f} ms")
        self.cards["repeat_percent"].set_value(f"{data['repeat_percent']:.1f}% ({data['repeated']})")
        self.cards["stutters"].set_value(str(data["stutters"]))
        seconds = int(data["duration"])
        self.duration.setText(f"Sessione: {seconds // 60:02d}:{seconds % 60:02d}")
        self.fps_chart.set_values(data["fps_history"])
        self.ft_chart.set_values(data["frame_time_history"])

    def refresh_measurement_notice(self):
        import time
        if not self._capture_running or self._last_metrics_arrival is None:
            return
        if time.monotonic() - self._last_metrics_arrival > 1.2:
            self.fps.setText("—")
            self.status.setText("Nessun cambiamento visivo acquisito di recente: FPS non stimabili finché la scena non cambia.")

    def stop_capture(self):
        if self._worker:
            self._worker.stop()
        self.stop_button.setEnabled(False)
        self.status.setText("Arresto acquisizione…")

    def capture_finished(self):
        self._capture_running = False
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        if self._worker is not None:
            self._worker = None
        self._thread = None
        self.status.setText("Acquisizione terminata. Le misure descrivono solo la sessione visualizzata in Chiaki-ng.")

    def closeEvent(self, event):
        if self._worker:
            self._worker.stop()
            if self._thread:
                self._thread.quit()
                self._thread.wait(2000)
        event.accept()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", filename="ps5-frame-analyzer.log")
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
