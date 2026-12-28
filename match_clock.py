"""Watch a single FM27 checkpoint. Optional clicks require the foreground game."""

import ctypes
from ctypes import wintypes
import sys
import time
from pathlib import Path

from coach_bridge import local_json, session

CLOCK = "http://localhost:5121/get?root=Match&props=MatchTime,MatchStatePeriod,MatchHomeScore,MatchAwayScore"


def read_clock():
    return local_json(CLOCK, timeout=3)["values"]


def seconds(clock):
    minute, second = map(int, clock.split(":"))
    return minute * 60 + second


class GameButton:
    """Bind to the exact window and cursor point the user selected in this invocation."""

    def __init__(self, label):
        if sys.platform != "win32" or not sys.stdin.isatty():
            raise RuntimeError("Interactive Windows terminal required")
        if input(f"Type CLICK to arm one click on {label}: ") != "CLICK":
            raise RuntimeError("Cancelled")
        self.save = session()
        if not self.save:
            raise RuntimeError("Load a career first")
        print(f"Switch to FM and hover over {label} within 6 seconds. Keep the pointer there.", flush=True)
        time.sleep(6)
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.user.SetProcessDPIAware()
        self.user.GetForegroundWindow.restype = wintypes.HWND
        self.user.WindowFromPoint.argtypes = [wintypes.POINT]
        self.user.WindowFromPoint.restype = wintypes.HWND
        self.hwnd = self.user.GetForegroundWindow()
        self.user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        pid = wintypes.DWORD()
        self.user.GetWindowThreadProcessId(self.hwnd, ctypes.byref(pid))
        kernel.OpenProcess.restype = wintypes.HANDLE
        handle = kernel.OpenProcess(0x1000, False, pid.value)
        if not handle:
            raise RuntimeError("Could not identify the foreground application")
        try:
            text = ctypes.create_unicode_buffer(32768)
            length = wintypes.DWORD(len(text))
            ok = kernel.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, text, ctypes.byref(length))
            if not ok or Path(text.value).name.lower() != "fm.exe":
                raise RuntimeError("The foreground application must be fm.exe")
        finally:
            kernel.CloseHandle(wintypes.HANDLE(handle))
        self.point = self.position()
        self.armed = True

    def position(self):
        p = wintypes.POINT()
        if (not self.user.GetCursorPos(ctypes.byref(p)) or self.user.GetForegroundWindow() != self.hwnd
                or self.user.WindowFromPoint(p) != self.hwnd):
            raise RuntimeError("FM must remain in front and under the pointer")
        return p.x, p.y

    def click(self):
        if not self.armed or session() != self.save or self.position() != self.point:
            raise RuntimeError("Save or pointer changed, or button already used")
        self.armed = False
        self.user.mouse_event(2, 0, 0, 0, 0)
        try:
            time.sleep(0.06)
        finally:
            self.user.mouse_event(4, 0, 0, 0, 0)


def watch(minute, button=None, timeout=600):
    if minute not in (15, 30, 60, 75):
        raise ValueError("Use 15, 30, 60 or 75. Handle half-time and full-time in FM.")
    phase = "FirstHalf" if minute < 45 else "SecondHalf"
    target = minute * 60
    end = time.monotonic() + timeout
    previous = None
    while time.monotonic() < end:
        sample = read_clock()
        now = seconds(sample["MatchTime"])
        if sample["MatchStatePeriod"] != phase or (previous is not None and now < previous):
            raise RuntimeError("Match period or clock changed unexpectedly")
        if previous is None and now >= target:
            raise RuntimeError("Checkpoint has passed")
        if now >= target:
            if button:
                if now <= previous or now > target + 45:
                    raise RuntimeError("Clock jumped, check FM manually")
                button.click()
                time.sleep(0.45)
                sample = read_clock()
            return sample
        previous = now
        time.sleep(0.09 if target - now < 90 else 0.3)
    raise TimeoutError("Checkpoint not reached. Check for a stoppage or paused game.")
