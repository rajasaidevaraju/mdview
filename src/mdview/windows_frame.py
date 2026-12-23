"""Windows only: the system's own window behaviour, without its title bar.

A plain frameless window is not animated when minimized, maximized or
restored, doesn't snap to the screen's edges and has no shadow: Windows does
that only for windows with a caption and a sizing border. So the window gets
both, and then its whole area is claimed for the content, which leaves no
room for them to show.
"""

import ctypes
from ctypes import wintypes

from PyQt6.QtCore import QAbstractNativeEventFilter

WM_NCCALCSIZE = 0x0083
GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
# SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
FRAME_CHANGED = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2
MONITOR_DEFAULTTONEAREST = 2


class MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


_user32 = ctypes.WinDLL("user32")
_dwmapi = ctypes.WinDLL("dwmapi")
_user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.GetWindowLongW.restype = ctypes.c_long
_user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
_user32.SetWindowLongW.restype = ctypes.c_long
_user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, wintypes.UINT]
_user32.IsZoomed.argtypes = [wintypes.HWND]
_user32.MonitorFromRect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
_user32.MonitorFromRect.restype = wintypes.HMONITOR
_user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MonitorInfo)]
_dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                          ctypes.c_void_p, wintypes.DWORD]


def _keep_on_screen(rect):
    """Trim a maximized window's area, whose sizing border Windows puts just
    outside the screen, to what can be seen."""
    info = MonitorInfo(cbSize=ctypes.sizeof(MonitorInfo))
    monitor = _user32.MonitorFromRect(ctypes.byref(rect), MONITOR_DEFAULTTONEAREST)
    if _user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        work = info.rcWork
        rect.left, rect.top = max(rect.left, work.left), max(rect.top, work.top)
        rect.right, rect.bottom = min(rect.right, work.right), min(rect.bottom, work.bottom)


class WindowsFrame(QAbstractNativeEventFilter):
    """Gives one frameless window the system's animations, snapping, shadow
    and, from Windows 11 on, round corners."""

    def __init__(self):
        super().__init__()
        self.handle = None

    def apply(self, handle):
        """Set the styles on the native window; Qt drops them now and then."""
        self.handle = handle
        style = _user32.GetWindowLongW(handle, GWL_STYLE)
        wanted = style | WS_CAPTION | WS_THICKFRAME
        if style == wanted:
            return
        _user32.SetWindowLongW(handle, GWL_STYLE, wanted)
        _user32.SetWindowPos(handle, None, 0, 0, 0, 0, FRAME_CHANGED)
        # Windows 10 doesn't know this one, and keeps square corners
        corners = ctypes.c_int(DWMWCP_ROUND)
        _dwmapi.DwmSetWindowAttribute(handle, DWMWA_WINDOW_CORNER_PREFERENCE,
                                      ctypes.byref(corners), ctypes.sizeof(corners))

    def nativeEventFilter(self, _kind, message):
        if self.handle is not None:
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_NCCALCSIZE and msg.wParam and msg.hWnd == self.handle:
                # The proposed area comes first there; left as it is, all of
                # it is content
                if _user32.IsZoomed(self.handle):
                    _keep_on_screen(wintypes.RECT.from_address(msg.lParam))
                return True, 0
        return False, 0
