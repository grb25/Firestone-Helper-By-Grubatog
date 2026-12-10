"""Win32 helpers: find the Firestone window, screenshot its client area, click."""

import ctypes
import os
import time
from ctypes import wintypes
from dataclasses import dataclass

from PIL import ImageGrab

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

GA_ROOT = 2
GWL_STYLE = -16
GWL_EXSTYLE = -20
SW_RESTORE = 9
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
user32.GetAncestor.restype = wintypes.HWND
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = wintypes.LONG
user32.GetMenu.argtypes = [wintypes.HWND]
user32.GetMenu.restype = wintypes.HMENU
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.AdjustWindowRectEx.argtypes = [
    ctypes.POINTER(wintypes.RECT), wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
user32.AdjustWindowRectEx.restype = wintypes.BOOL
try:
    user32.GetDpiForWindow.argtypes = [wintypes.HWND]
    user32.GetDpiForWindow.restype = wintypes.UINT
    user32.AdjustWindowRectExForDpi.argtypes = [
        ctypes.POINTER(wintypes.RECT), wintypes.DWORD, wintypes.BOOL, wintypes.DWORD, wintypes.UINT]
    user32.AdjustWindowRectExForDpi.restype = wintypes.BOOL
except AttributeError:
    pass


def enable_dpi_awareness():
    """Make window, cursor and screenshot coordinates all physical pixels."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # per-monitor v2
        return
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        user32.SetProcessDPIAware()


@dataclass
class GameWindow:
    hwnd: int
    title: str
    left: int
    top: int
    width: int
    height: int

    def to_screen(self, x, y):
        return self.left + x, self.top + y


def _window_title(hwnd):
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _window_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _process_exe(pid):
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    size = wintypes.DWORD(1024)
    buf = ctypes.create_unicode_buffer(size.value)
    ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
    kernel32.CloseHandle(handle)
    return buf.value if ok else ""


def _client_size(hwnd):
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return 0, 0
    return rect.right - rect.left, rect.bottom - rect.top


_SKIP_TITLE = (
    "discord", "chrome", "firefox", "helper", "cursor",
    "microsoft edge", "brave", "opera", "vivaldi", "mozilla",
)
_SKIP_EXE = {
    "chrome.exe", "msedge.exe", "msedgewebview2.exe", "firefox.exe",
    "brave.exe", "opera.exe", "vivaldi.exe", "chromium.exe", "iexplore.exe",
    "waterfox.exe", "librewolf.exe", "arc.exe",
}
_SKIP_CLASS = {
    "Chrome_WidgetWin_0", "Chrome_WidgetWin_1", "MozillaWindowClass",
}


def find_game_window(title_part="Firestone"):
    """Return the game's top-level window (Unity / Firestone.exe), not chat or this helper."""
    own_pid = os.getpid()
    found = []
    needle = title_part.lower()

    def callback(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == own_pid:
            return True
        title = _window_title(hwnd)
        title_l = title.lower()
        if any(bit in title_l for bit in _SKIP_TITLE):
            return True
        cls = _window_class(hwnd)
        if cls in _SKIP_CLASS:
            return True
        exe = os.path.basename(_process_exe(pid.value)).lower()
        if exe in _SKIP_EXE:
            return True
        is_unity = cls == "UnityWndClass"
        is_exe = exe == "firestone.exe"
        is_title = needle in title_l
        if not (is_unity or is_exe or is_title):
            return True
        cw, ch = _client_size(hwnd)
        if cw < 200 or ch < 200:
            return True
        found.append((hwnd, title, is_unity, is_exe, title_l.strip() == needle, cw, ch))
        return True

    proc = WNDENUMPROC(callback)
    user32.EnumWindows(proc, 0)
    if not found:
        return None
    found.sort(key=lambda item: (
        not item[2], not item[3], not item[4],
        abs(item[5] - 1280) + abs(item[6] - 800), len(item[1]),
    ))
    return found[0][0], found[0][1]


def is_minimized(hwnd):
    return bool(user32.IsIconic(hwnd))


def client_geometry(hwnd, title=""):
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    origin = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    return GameWindow(hwnd, title, origin.x, origin.y, rect.right - rect.left, rect.bottom - rect.top)


def grab_client(win):
    bbox = (win.left, win.top, win.left + win.width, win.top + win.height)
    return ImageGrab.grab(bbox=bbox, all_screens=True).convert("RGB")


def is_point_visible(win, x, y):
    """True when the client point (x, y) is not covered by another window."""
    sx, sy = win.to_screen(x, y)
    hit = user32.WindowFromPoint(wintypes.POINT(sx, sy))
    if not hit:
        return False
    return user32.GetAncestor(hit, GA_ROOT) == win.hwnd


def nudge_window(hwnd, dy=-20, hold=0.3):
    """Move a window dy pixels vertically, wait, and move it back to where it was."""
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return False
    flags = SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
    user32.SetWindowPos(hwnd, None, rect.left, rect.top + dy, 0, 0, flags)
    time.sleep(hold)
    user32.SetWindowPos(hwnd, None, rect.left, rect.top, 0, 0, flags)
    return True


def _adjust_window_rect(rect, style, has_menu, exstyle, hwnd):
    """Grow a client RECT to the matching outer window RECT, DPI-aware when possible."""
    try:
        dpi = user32.GetDpiForWindow(hwnd)
        return bool(user32.AdjustWindowRectExForDpi(
            ctypes.byref(rect), style, has_menu, exstyle, dpi))
    except (AttributeError, OSError):
        return bool(user32.AdjustWindowRectEx(ctypes.byref(rect), style, has_menu, exstyle))


def resize_client(hwnd, width, height):
    """Resize so the client area is exactly width x height. True if SetWindowPos ran."""
    if user32.IsZoomed(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.15)
    style = user32.GetWindowLongW(hwnd, GWL_STYLE) & 0xFFFFFFFF
    exstyle = user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
    has_menu = bool(user32.GetMenu(hwnd))
    rect = wintypes.RECT(0, 0, width, height)
    if not _adjust_window_rect(rect, style, has_menu, exstyle, hwnd):
        return False
    flags = SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE
    return bool(user32.SetWindowPos(
        hwnd, None, 0, 0, rect.right - rect.left, rect.bottom - rect.top, flags))


def cursor_pos():
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
user32.GetLastInputInfo.restype = wintypes.BOOL
kernel32.GetTickCount.argtypes = []
kernel32.GetTickCount.restype = wintypes.DWORD


def user_idle_seconds():
    """Seconds since the last mouse or keyboard input in this Windows session.

    Helper cursor moves use SetCursorPos, which does not count as input.
    """
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    elapsed = (int(kernel32.GetTickCount()) - int(info.dwTime)) & 0xFFFFFFFF
    return elapsed / 1000.0


_MOUSE_VKS = (0x01, 0x02, 0x04, 0x05, 0x06)


def drain_input_state():
    """Clear GetAsyncKeyState 'pressed since last call' bits."""
    for vk in range(1, 256):
        user32.GetAsyncKeyState(vk)


def mouse_buttons_down():
    for vk in _MOUSE_VKS:
        if user32.GetAsyncKeyState(vk) & 0x8000:
            return True
    return False


_LOCK_VKS = {0x14, 0x90, 0x91}  # Caps/Num/Scroll lock


def keyboard_used():
    """True if a key is down or was pressed since the last check. Skips mouse buttons."""
    for vk in range(8, 256):
        if vk in _LOCK_VKS:
            continue
        if user32.GetAsyncKeyState(vk) & 0x8001:
            return True
    return False


def _abs_mouse_move(sx, sy):
    """WM_MOUSEMOVE to a screen pixel. SetCursorPos does not send that."""
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = max(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN), 2)
    vh = max(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN), 2)
    nx = int(round((sx - vx) * 65535 / (vw - 1)))
    ny = int(round((sy - vy) * 65535 / (vh - 1)))
    user32.mouse_event(
        MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, nx, ny, 0, 0)


def drag_and_return(sx0, sy0, sx1, sy1, abort_if_moved=True, steps=16,
                    pause_before=0.0, step_sleep=0.012, smooth=False):
    """Press at screen (sx0, sy0), drag to (sx1, sy1), release, restore cursor."""
    original = cursor_pos()
    user32.SetCursorPos(sx0, sy0)
    time.sleep(pause_before if pause_before > 0 else 0.05)
    if abort_if_moved and cursor_pos() != (sx0, sy0):
        return False
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.06)
    if smooth:
        dist = max(abs(sx1 - sx0), abs(sy1 - sy0), 1)
        delay = (16 * 0.012 * 3) / dist
        for i in range(1, dist + 1):
            x = sx0 + int(round((sx1 - sx0) * i / dist))
            y = sy0 + int(round((sy1 - sy0) * i / dist))
            _abs_mouse_move(x, y)
            time.sleep(delay)
    else:
        for i in range(1, steps + 1):
            t = i / steps
            user32.SetCursorPos(int(sx0 + (sx1 - sx0) * t), int(sy0 + (sy1 - sy0) * t))
            time.sleep(step_sleep)
        user32.SetCursorPos(sx1, sy1)
    time.sleep(1.0)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    time.sleep(0.04)
    user32.SetCursorPos(*original)
    return True


def restore_cursor(pos):
    user32.SetCursorPos(*pos)


def move_cursor(sx, sy):
    """Move to screen (sx, sy) without clicking."""
    user32.SetCursorPos(int(sx), int(sy))


def burst_left_click(sx, sy, times=10, restore=True, abort_if_moved=False, hold=0.01):
    """Left-click screen (sx, sy) `times` with `hold` seconds between down and up."""
    original = cursor_pos()
    if original != (sx, sy):
        user32.SetCursorPos(sx, sy)
    if abort_if_moved and cursor_pos() != (sx, sy):
        return False
    for _ in range(times):
        user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(hold)
        user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    if restore:
        user32.SetCursorPos(*original)
    return True


def click_and_return(sx, sy, abort_if_moved=True, fast=False, restore=True):
    """Click at screen (sx, sy). By default put the cursor back.

    With abort_if_moved, returns False without clicking if the user grabbed the mouse mid-move.
    fast=True is for green upgrade sweeps only; research and other UI keep the slower click.
    restore=False leaves the cursor on the button (upgrade sequence); skips the post-click wait.
    """
    settle = hold = after = 0.03 if fast else 0.05
    if not fast:
        settle = 0.04
    original = cursor_pos()
    if original != (sx, sy):
        user32.SetCursorPos(sx, sy)
        time.sleep(settle)
    if cursor_pos() != (sx, sy):
        if abort_if_moved:
            return False
        user32.SetCursorPos(sx, sy)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(hold)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    if restore:
        time.sleep(after)
        user32.SetCursorPos(*original)
    return True


VK_ESCAPE = 0x1B
VK_3 = 0x33
VK_E = 0x45
VK_U = 0x55
VK_M = 0x4D
KEYEVENTF_KEYUP = 0x0002


def press_key(vk, hwnd=None):
    """Send a virtual-key tap to the game. Focuses hwnd first when given."""
    if hwnd:
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.05)
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
    user32.GetAsyncKeyState(vk)


def press_escape(hwnd=None):
    """Send ESC to the game. Focuses hwnd first when given."""
    press_key(VK_ESCAPE, hwnd)
