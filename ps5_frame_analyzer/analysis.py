"""Lightweight visual frame-change estimator for the Chiaki-ng window."""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import time

import numpy as np


class LiveFrameAnalyzer:
    """Estimate distinct displayed frames from sampled luma images.

    This measures visible changes in the captured window, not the game's internal
    render submissions. A centered ROI reduces HUD/overlay influence.
    """

    def __init__(self, sensitivity: int = 12):
        self.sensitivity = sensitivity
        self.started = time.monotonic()
        self.wall_started = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        self.previous = None
        self.last_change = None
        self.last_emit = 0.0
        self.received = 0
        self.repeated = 0
        self.changes = 0
        self.intervals: deque[float] = deque(maxlen=3600)
        self.fps_history: deque[float] = deque(maxlen=300)
        self.ft_history: deque[float] = deque(maxlen=300)
        self.change_times: deque[float] = deque()
        
        # NUOVE METRICHE PER FRAME STATICI
        self.static_frames = 0      # Frame ricevuti ma senza cambiamenti visivi
        self.total_frame_count = 0 # Conteggio totale di frame ricevuti
        self.last_frame_time = None # Ultimo timestamp del frame ricevuto

    @staticmethod
    def _signature(frame: np.ndarray) -> np.ndarray:
        h, w = frame.shape[:2]
        # Ignore outer 8% where window borders, status UI and overlays often sit.
        y0, y1 = int(h * 0.08), max(int(h * 0.92), 1)
        x0, x1 = int(w * 0.08), max(int(w * 0.92), 1)
        roi = frame[y0:y1:8, x0:x1:8, :3].astype(np.uint16, copy=False)
        # Windows Capture's default SDR buffer is BGRA. Integer luma is cheap.
        return ((29 * roi[..., 0] + 150 * roi[..., 1] + 77 * roi[..., 2]) >> 8).astype(np.uint8)

    def process(self, frame: np.ndarray, sensitivity: int | None = None) -> tuple[bool, dict | None]:
        now = time.monotonic()
        self.received += 1
        self.total_frame_count += 1  # NUOVO: conteggio totale frame
        
        if sensitivity is not None:
            self.sensitivity = sensitivity
        current = self._signature(frame)
        changed = False
        if self.previous is None or current.shape != self.previous.shape:
            changed = True
        else:
            delta = np.abs(current.astype(np.int16) - self.previous.astype(np.int16))
            significant = delta >= self.sensitivity
            changed_fraction = float(np.mean(significant))
            mean_delta = float(np.mean(delta))
            # Pixel fraction catches local motion; mean change rejects compression speckle.
            changed = changed_fraction >= 0.012 and mean_delta >= 1.5

        if changed:
            if self.last_change is not None:
                interval = now - self.last_change
                if interval > 0:
                    self.intervals.append(interval)
                    self.ft_history.append(interval * 1000.0)
            self.last_change = now
            self.change_times.append(now)
            self.changes += 1
            self.previous = current
        else:
            self.repeated += 1
            self.static_frames += 1  # NUOVO: conteggio frame statici

        # NUOVO: tracking timestamp per frame rate temporale
        if self.last_frame_time is not None and now - self.last_frame_time < 0.1:
            # Frame ricevuto troppo presto -> probabilmente duplicato/compresso
            pass
        self.last_frame_time = now

        while self.change_times and now - self.change_times[0] > 1.5:
            self.change_times.popleft()
        # Calculate an event rate over the recent window, avoiding a noisy single-frame counter.
        recent = [stamp for stamp in self.change_times if now - stamp <= 1.0]
        fps = float(max(0, len(recent) - 1) / (recent[-1] - recent[0])) if len(recent) >= 2 else 0.0
        self.fps_history.append(fps)

        if now - self.last_emit < 0.15:
            return changed, None
        self.last_emit = now
        elapsed = max(now - self.started, 1e-6)
        change_age = now - self.last_change if self.last_change is not None else float("inf")
        intervals = np.asarray(self.intervals, dtype=np.float64)
        if intervals.size:
            mean_ms = float(np.mean(intervals) * 1000.0)
            p99_ms = float(np.percentile(intervals * 1000.0, 99))
            p999_ms = float(np.percentile(intervals * 1000.0, 99.9))
            median_ms = float(np.median(intervals) * 1000.0)
            stutters = int(np.count_nonzero(intervals * 1000.0 > max(median_ms * 1.5, median_ms + 8.0)))
        else:
            mean_ms = p99_ms = p999_ms = median_ms = 0.0
            stutters = 0
        
        # NUOVO: calcola frame rate basato sul tempo tra frame totali
        recent_frame_times = [now]
        while len(recent_frame_times) > 10:
            recent_frame_times.pop(0)
        
        frame_rate_fps = 0.0
        if len(recent_frame_times) >= 2:
            time_diff = recent_frame_times[-1] - recent_frame_times[0]
            if time_diff > 0:
                frame_rate_fps = len(recent_frame_times) / time_diff
        
        return changed, {
            "fps": fps,
            "visual_change_age": change_age,
            "average_fps": max(0, self.changes - 1) / elapsed,
            "frame_time_ms": mean_ms,
            "low_1_percent": 1000.0 / p99_ms if p99_ms > 0 else 0.0,
            "low_0_1_percent": 1000.0 / p999_ms if p999_ms > 0 else 0.0,
            "repeated": self.repeated,
            "static_frames": self.static_frames,  # NUOVO
            "total_frame_count": self.total_frame_count,  # NUOVO
            "repeat_percent": self.repeated * 100.0 / self.received if self.received > 0 else 0.0,
            "frame_rate_fps": frame_rate_fps,  # NUOVO: FPS basato su tempo
            "stutters": stutters,
            "duration": elapsed,
            "fps_history": list(self.fps_history),
            "frame_time_history": list(self.ft_history),
            "started_at": self.wall_started,
        }