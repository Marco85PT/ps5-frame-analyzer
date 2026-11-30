"""Windows-specific enumeration of visible top-level windows."""
import logging

log = logging.getLogger(__name__)


def list_windows() -> list[tuple[int, str]]:
    try:
        import win32gui
        import win32con
    except ImportError as exc:
        raise RuntimeError("Install pywin32 to enumerate Windows windows") from exc

    results: list[tuple[int, str]] = []

    def visit(hwnd: int, _extra: object) -> None:
        if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
            return
        title = win32gui.GetWindowText(hwnd).strip()
        if title and win32gui.GetWindow(hwnd, win32con.GW_OWNER) == 0:
            results.append((hwnd, title))

    win32gui.EnumWindows(visit, None)
    return sorted(results, key=lambda item: item[1].casefold())
