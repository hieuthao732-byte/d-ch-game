"""Tìm cửa sổ game trên Windows."""
import ctypes
import os
import sys

WINDOWS = sys.platform == "win32"


def list_windows():
    """{tiêu đề: mã cửa sổ} của các cửa sổ đang mở (trừ app này)."""
    if not WINDOWS:
        return {}
    from ctypes import wintypes
    u = ctypes.windll.user32
    found = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        length = u.GetWindowTextLengthW(hwnd)
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if length and u.IsWindowVisible(hwnd) and pid.value != os.getpid():
            buf = ctypes.create_unicode_buffer(length + 1)
            u.GetWindowTextW(hwnd, buf, length + 1)
            if buf.value != "Program Manager":
                found.setdefault(buf.value, hwnd)
        return True

    u.EnumWindows(visit, 0)
    return found


class GameWindow:
    def __init__(self):
        self.title = None
        self.hwnd = None

    def locate(self, title):
        """Trả về (vùng bên trong cửa sổ, ghi chú). Vùng là None nếu chưa quét được."""
        u = ctypes.windll.user32
        if title != self.title or not self.hwnd or not u.IsWindow(self.hwnd):
            self.title, self.hwnd = title, list_windows().get(title)
        if not self.hwnd:
            return None, "Không thấy cửa sổ game. Chọn lại trong danh sách."
        if u.IsIconic(self.hwnd) or u.GetForegroundWindow() != self.hwnd:
            return None, "Đang chờ bạn chuyển sang cửa sổ game…"
        from ctypes import wintypes
        rect, origin = wintypes.RECT(), wintypes.POINT(0, 0)
        u.GetClientRect(self.hwnd, ctypes.byref(rect))
        u.ClientToScreen(self.hwnd, ctypes.byref(origin))
        if rect.right < 50 or rect.bottom < 50:
            return None, "Cửa sổ game quá nhỏ."
        return [origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom], ""
