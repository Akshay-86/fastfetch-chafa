"""Live terminal geometry, cell pixel probing, and graphics protocol detection."""

from __future__ import annotations

import os
import re
import sys
import time
from dataclasses import dataclass

_CSI_16T_RE = re.compile(r"\x1b\[6;(\d+);(\d+)t")
_CSI_14T_RE = re.compile(r"\x1b\[4;(\d+);(\d+)t")


@dataclass(frozen=True)
class TerminalInfo:
    cols: int
    rows: int
    cell_w: int
    cell_h: int
    protocol: str
    is_tty: bool


def detect_protocol(explicit: str = "auto") -> str:
    """Detect the best Chafa output format for the current terminal."""
    if explicit and explicit != "auto":
        return explicit

    term = os.environ.get("TERM", "").lower()
    term_prog = os.environ.get("TERM_PROGRAM", "").lower()

    if os.environ.get("KITTY_WINDOW_ID") or "kitty" in term or "ghostty" in term_prog or "ghostty" in term:
        return "kitty"
    if term_prog in ("iterm.app", "wezterm") or os.environ.get("WEZTERM_EXECUTABLE"):
        # WezTerm supports sixels and iterm; sixels is widely reliable across versions
        return "iterm" if term_prog == "iterm.app" else "sixels"
    if os.environ.get("WT_SESSION"):
        return "sixels"
    if term.startswith("foot") or "mlterm" in term or "mintty" in term or "sixel" in term:
        return "sixels"
    if os.name == "nt":
        # Windows Terminal sets WT_SESSION; fallback to sixels if TERM looks modern, else symbols
        return "sixels" if "xterm" in term else "symbols"
    return "symbols"


def _query_vt_windows(timeout_ms: int = 80) -> str:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    STD_INPUT_HANDLE = -10
    STD_OUTPUT_HANDLE = -11
    ENABLE_ECHO_INPUT = 0x0004
    ENABLE_LINE_INPUT = 0x0002
    ENABLE_VIRTUAL_TERMINAL_INPUT = 0x0200
    ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
    KEY_EVENT = 0x0001

    class KEY_EVENT_RECORD(ctypes.Structure):
        _fields_ = [
            ("bKeyDown", wintypes.BOOL),
            ("wRepeatCount", wintypes.WORD),
            ("wVirtualKeyCode", wintypes.WORD),
            ("wVirtualScanCode", wintypes.WORD),
            ("uChar", wintypes.WCHAR),
            ("dwControlKeyState", wintypes.DWORD),
        ]

    class EVENT_UNION(ctypes.Union):
        _fields_ = [("KeyEvent", KEY_EVENT_RECORD), ("_pad", wintypes.BYTE * 16)]

    class INPUT_RECORD(ctypes.Structure):
        _fields_ = [("EventType", wintypes.WORD), ("Event", EVENT_UNION)]

    h_in = kernel32.GetStdHandle(STD_INPUT_HANDLE)
    h_out = kernel32.GetStdHandle(STD_OUTPUT_HANDLE)
    orig_in = wintypes.DWORD()
    orig_out = wintypes.DWORD()
    if not kernel32.GetConsoleMode(h_in, ctypes.byref(orig_in)):
        return ""
    has_out_mode = bool(kernel32.GetConsoleMode(h_out, ctypes.byref(orig_out)))

    buf: list[str] = []
    try:
        new_in = (orig_in.value & ~(ENABLE_LINE_INPUT | ENABLE_ECHO_INPUT)) | ENABLE_VIRTUAL_TERMINAL_INPUT
        kernel32.SetConsoleMode(h_in, new_in)
        if has_out_mode:
            kernel32.SetConsoleMode(h_out, orig_out.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING)

        kernel32.FlushConsoleInputBuffer(h_in)
        sys.stdout.write("\x1b[16t\x1b[14t\x1b[5n")
        sys.stdout.flush()

        deadline = time.monotonic() + timeout_ms / 1000.0
        rec = INPUT_RECORD()
        read_count = wintypes.DWORD()
        while time.monotonic() < deadline:
            rem_ms = max(1, int((deadline - time.monotonic()) * 1000))
            if kernel32.WaitForSingleObject(h_in, rem_ms) != 0:
                break
            available = wintypes.DWORD()
            if not kernel32.GetNumberOfConsoleInputEvents(h_in, ctypes.byref(available)) or available.value == 0:
                continue
            for _ in range(available.value):
                if kernel32.ReadConsoleInputW(h_in, ctypes.byref(rec), 1, ctypes.byref(read_count)) and read_count.value:
                    if rec.EventType == KEY_EVENT and rec.Event.KeyEvent.bKeyDown:
                        ch = rec.Event.KeyEvent.uChar
                        if ch and ch != "\x00":
                            buf.append(ch)
            joined = "".join(buf)
            if "\x1b[0n" in joined or "\x1b[3n" in joined:
                return joined
        return "".join(buf)
    finally:
        kernel32.SetConsoleMode(h_in, orig_in.value)
        if has_out_mode:
            kernel32.SetConsoleMode(h_out, orig_out.value)


def _query_vt_posix(timeout_ms: int = 80) -> str:
    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    old_attrs = termios.tcgetattr(fd)
    chunks: list[bytes] = []
    try:
        tty.setraw(fd)
        os.write(sys.stdout.fileno(), b"\x1b[16t\x1b[14t\x1b[5n")
        deadline = time.monotonic() + timeout_ms / 1000.0
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                break
            ready, _, _ = select.select([fd], [], [], rem)
            if not ready:
                break
            data = os.read(fd, 256)
            if not data:
                break
            chunks.append(data)
            joined = b"".join(chunks)
            if b"\x1b[0n" in joined or b"\x1b[3n" in joined:
                return joined.decode("ascii", "ignore")
        return b"".join(chunks).decode("ascii", "ignore")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_attrs)


def _probe_cell_pixels(cols: int, rows: int) -> tuple[int, int]:
    try:
        raw = _query_vt_windows() if os.name == "nt" else _query_vt_posix()
    except Exception:
        return (10, 20)

    m16 = _CSI_16T_RE.search(raw)
    if m16:
        ch, cw = int(m16.group(1)), int(m16.group(2))
        if 3 <= cw <= 100 and 5 <= ch <= 200:
            return (cw, ch)

    m14 = _CSI_14T_RE.search(raw)
    if m14 and cols > 0 and rows > 0:
        ah, aw = int(m14.group(1)), int(m14.group(2))
        cw = max(4, round(aw / cols))
        ch = max(8, round(ah / rows))
        if 3 <= cw <= 100 and 5 <= ch <= 200:
            return (cw, ch)

    return (10, 20)


def get_terminal_info(format_override: str = "auto", probe_cells: bool = True) -> TerminalInfo:
    """Query live terminal columns, rows, cell pixel dimensions, and protocol."""
    is_tty = sys.stdout.isatty() and sys.stdin.isatty()
    try:
        ts = os.get_terminal_size()
        cols, rows = ts.columns, ts.lines
    except OSError:
        cols, rows = 120, 34

    if is_tty and probe_cells:
        cell_w, cell_h = _probe_cell_pixels(cols, rows)
    else:
        cell_w, cell_h = (10, 20)

    protocol = detect_protocol(format_override)
    return TerminalInfo(
        cols=cols,
        rows=rows,
        cell_w=cell_w,
        cell_h=cell_h,
        protocol=protocol,
        is_tty=is_tty,
    )
