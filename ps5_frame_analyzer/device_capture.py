"""Direct capture from Windows video input devices, including capture cards."""
import logging
import threading
import time

import numpy as np
from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QVideoFrame, QVideoSink

from ps5_frame_analyzer.analysis import LiveFrameAnalyzer

log = logging.getLogger(__name__)


class VideoDeviceCaptureWorker(QObject):
    """Capture a camera/capture-card device exposed by Windows to Qt Multimedia."""

    frame_ready = Signal(object)
    metrics_ready = Signal(object)
    status = Signal(str)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, device):
        super().__init__()
        self.device = device
        self.camera = None
        self.session = None
        self.sink = None
        self.sensitivity = 12
        self._stop_requested = threading.Event()
        self._finished = False
        self._analyzer = None
        self._last_preview = 0.0

    @Slot()
    def run(self) -> None:
        try:
            self.camera = QCamera(self.device)
            self.session = QMediaCaptureSession(self)
            self.sink = QVideoSink(self)
            self.session.setCamera(self.camera)
            self.session.setVideoSink(self.sink)
            self.sink.videoFrameChanged.connect(self._on_video_frame)
            self.camera.errorOccurred.connect(self._on_camera_error)
            self._analyzer = LiveFrameAnalyzer(self.sensitivity)
            self.status.emit(f"Acquisizione diretta avviata: {self.device.description()}.")
            self.camera.start()
            if self.camera.error() != QCamera.Error.NoError:
                self._fail(self.camera.errorString())
        except Exception as exc:
            log.exception("Could not start video-device capture")
            self._fail(str(exc))

    @Slot(QVideoFrame)
    def _on_video_frame(self, frame: QVideoFrame) -> None:
        if self._stop_requested.is_set() or not frame.isValid():
            return
        try:
            image = frame.toImage()
            if image.isNull():
                return
            image = image.convertToFormat(QImage.Format.Format_ARGB32)
            width, height = image.width(), image.height()
            stride = image.bytesPerLine()
            pixels = np.frombuffer(image.constBits(), dtype=np.uint8, count=image.sizeInBytes())
            pixels = pixels.reshape(height, stride)[:, :width * 4].reshape(height, width, 4).copy()

            _, metrics = self._analyzer.process(pixels, self.sensitivity)
            now = time.monotonic()
            if now - self._last_preview >= 0.08:
                self.frame_ready.emit(pixels)
                self._last_preview = now
            if metrics is not None:
                self.metrics_ready.emit(metrics)
        except Exception:
            log.exception("Could not process a frame from the video device")

    @Slot(QCamera.Error, str)
    def _on_camera_error(self, _error, message: str) -> None:
        self._fail(message or "Il dispositivo video ha segnalato un errore.")

    def _fail(self, message: str) -> None:
        self.failed.emit(f"Acquisizione dalla scheda/dispositivo non riuscita: {message}")
        self._finish()

    def _finish(self) -> None:
        if self._finished:
            return
        self._finished = True
        if self.camera is not None:
            self.camera.stop()
        self.finished.emit()

    @Slot()
    def stop(self) -> None:
        self._stop_requested.set()
        self._finish()

