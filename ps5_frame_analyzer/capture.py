"""WGC capture adapter. Captured arrays are copied before leaving native callback."""
import logging
import threading
import time

from PySide6.QtCore import QObject, Signal, Slot
from ps5_frame_analyzer.analysis import LiveFrameAnalyzer

log = logging.getLogger(__name__)


class CaptureWorker(QObject):
    frame_ready = Signal(object)
    metrics_ready = Signal(object)
    status = Signal(str)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, window_title: str):
        super().__init__()
        self.window_title = window_title
        self._control = None
        self._stop_requested = threading.Event()
        self.sensitivity = 12

    @Slot()
    def run(self) -> None:
        try:
            from windows_capture import WindowsCapture

            capture = WindowsCapture(
                cursor_capture=None,
                draw_border=None,
                monitor_index=None,
                window_name=self.window_title,
            )
            analyzer = LiveFrameAnalyzer(self.sensitivity)
            last_preview = 0.0

            @capture.event
            def on_frame_arrived(frame, control) -> None:
                nonlocal last_preview
                self._control = control
                if self._stop_requested.is_set():
                    control.stop()
                    return
                try:
                    # Analyze every delivered frame before the native mapped memory expires.
                    # WGC's callback Frame exposes frame_buffer; to_numpy() belongs to
                    # the library's DXGI duplication frame API, not this window path.
                    pixels = frame.frame_buffer.copy()
                    _, metrics = analyzer.process(pixels, self.sensitivity)
                    now = time.monotonic()
                    if now - last_preview >= 0.08:
                        self.frame_ready.emit(pixels)
                        last_preview = now
                    if metrics is not None:
                        self.metrics_ready.emit(metrics)
                except Exception:
                    log.exception("Could not convert captured frame")

            @capture.event
            def on_closed() -> None:
                self.status.emit("La finestra acquisita è stata chiusa.")

            self.status.emit("Acquisizione Windows Graphics Capture avviata.")
            capture.start()
        except Exception as exc:
            log.exception("Window capture failed")
            self.failed.emit(f"Acquisizione non riuscita: {exc}")
        finally:
            self.finished.emit()

    @Slot()
    def stop(self) -> None:
        self._stop_requested.set()
        if self._control is not None:
            try:
                self._control.stop()
            except Exception:
                log.exception("Error stopping capture")
