"""Pure-Python image header reader, Sixel/ANSI output measurer, and layout math."""

from __future__ import annotations

import math
import re
import struct
from pathlib import Path
from typing import Any

_SIXEL_SEQ_RE = re.compile(rb"\x1bP.*?\x1b\\", re.DOTALL)
_SIXEL_RASTER_RE = re.compile(rb'"(\d+);(\d+);(\d+);(\d+)')
_ANSI_ESC_RE = re.compile(r"\x1b(?:\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|P.*?\x1b\\|[@-Z\\-_])", re.DOTALL)


def read_image_dimensions(path: str | Path) -> tuple[int, int] | None:
    """Read (width, height) in pixels from PNG, GIF, JPEG, or WebP headers."""
    p = Path(path)
    with p.open("rb") as f:
        head = f.read(32)
        if len(head) < 12:
            return None

        # PNG
        if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
            w, h = struct.unpack(">II", head[16:24])
            return (w, h) if w > 0 and h > 0 else None

        # GIF
        if head[:6] in (b"GIF87a", b"GIF89a"):
            w, h = struct.unpack("<HH", head[6:10])
            return (w, h) if w > 0 and h > 0 else None

        # WebP
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            chunk = head[12:16]
            if chunk == b"VP8X" and len(head) >= 30:
                w = 1 + int.from_bytes(head[24:27], "little")
                h = 1 + int.from_bytes(head[27:30], "little")
                return (w, h)
            if chunk == b"VP8 " and len(head) >= 30:
                w, h = struct.unpack("<HH", head[26:30])
                return (w & 0x3FFF, h & 0x3FFF)
            if chunk == b"VP8L" and len(head) >= 25:
                bits = int.from_bytes(head[21:25], "little")
                w = (bits & 0x3FFF) + 1
                h = ((bits >> 14) & 0x3FFF) + 1
                return (w, h)

        # JPEG
        if head[:2] == b"\xff\xd8":
            f.seek(2)
            while True:
                marker_start = f.read(1)
                if not marker_start:
                    break
                if marker_start != b"\xff":
                    continue
                marker = f.read(1)
                while marker == b"\xff":
                    marker = f.read(1)
                if not marker:
                    break
                m = marker[0]
                if m in (0xD8, 0xD9, 0x00) or (0xD0 <= m <= 0xD7):
                    continue
                seg_len_bytes = f.read(2)
                if len(seg_len_bytes) < 2:
                    break
                seg_len = struct.unpack(">H", seg_len_bytes)[0]
                if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    sof = f.read(5)
                    if len(sof) < 5:
                        break
                    h, w = struct.unpack(">HH", sof[1:5])
                    return (w, h) if w > 0 and h > 0 else None
                f.seek(max(0, seg_len - 2), 1)
    return None


def resolve_padding(
    term_cols: int,
    term_rows: int,
    cfg_padding: dict[str, Any],
    override_top: int | None = None,
    override_left: int | None = None,
    override_right: int | None = None,
) -> tuple[int, int, int]:
    """Compute (top, left, right) gaps dynamically for 'auto', or apply explicit overrides."""
    auto_top = 0 if term_rows < 20 else 1
    if term_cols < 85:
        auto_left, auto_right = 1, 2
    elif term_cols < 135:
        auto_left, auto_right = 2, 3
    else:
        auto_left, auto_right = 3, 4

    def _pick(val: Any, override: int | None, auto_val: int) -> int:
        if override is not None:
            return max(0, override)
        if val is None or str(val).lower() == "auto":
            return auto_val
        return max(0, int(val))

    return (
        _pick(cfg_padding.get("top", "auto"), override_top, auto_top),
        _pick(cfg_padding.get("left", "auto"), override_left, auto_left),
        _pick(cfg_padding.get("right", "auto"), override_right, auto_right),
    )


def compute_target_cells(
    term_cols: int,
    term_rows: int,
    cell_w: int,
    cell_h: int,
    img_size: tuple[int, int] | None,
    max_width_pct: float = 0.38,
    max_height_pct: float = 0.72,
    min_info_cols: int = 54,
    pad_left: int = 0,
    pad_right: int = 0,
    pad_top: int = 0,
    stacked: bool = False,
) -> tuple[int, int]:
    """Compute balanced (cols, rows) box preserving image aspect ratio inside terminal."""
    avail_cols = max(12, term_cols - pad_left - pad_right)
    avail_rows = max(6, term_rows - pad_top - 2)

    if stacked:
        max_cols = avail_cols
        max_rows = max(6, min(int(avail_rows * 0.45), avail_rows - 8))
    else:
        usable_cols_by_pct = int(avail_cols * max_width_pct)
        usable_cols_by_info = max(12, avail_cols - min_info_cols)
        max_cols = max(12, min(usable_cols_by_pct, usable_cols_by_info))
        max_rows = max(6, min(avail_rows, int(term_rows * max_height_pct)))

    if not img_size or img_size[0] <= 0 or img_size[1] <= 0:
        return (max_cols, max_rows)

    img_w, img_h = img_size
    box_px_w = max_cols * cell_w
    box_px_h = max_rows * cell_h
    scale = min(box_px_w / img_w, box_px_h / img_h)

    fit_cols = max(1, math.ceil((img_w * scale) / cell_w))
    fit_rows = max(1, math.ceil((img_h * scale) / cell_h))
    return (min(max_cols, fit_cols), min(max_rows, fit_rows))


def should_stack_top(
    term_cols: int,
    logo_cols: int,
    pad_left: int,
    pad_right: int,
    min_text_cols: int,
) -> bool:
    """Return True when remaining horizontal space is too narrow for side-by-side text."""
    remaining = term_cols - (pad_left + logo_cols + pad_right)
    return remaining < min_text_cols


def select_adaptive_structure(
    target_lines: int,
    priority: list[str],
    pad_top: int = 0,
    logo_rows: int = 0,
    text_valign: str = "center",
    stacked: bool = False,
) -> str:
    """Select Fastfetch --structure matching available height and align top/vertical center."""
    budget = max(4, target_lines)
    has_break = "Break" in priority
    has_colors = "Colors" in priority
    core = [m for m in priority if m not in ("Break", "Colors")]

    # Fastfetch renders Colors as 2 rows and Break as 1 row (3 rows total).
    footer: list[str] = []
    footer_rows = 0
    if has_colors and budget >= 9:
        if has_break:
            footer = ["Break", "Colors"]
            footer_rows = 3
        else:
            footer = ["Colors"]
            footer_rows = 2

    chosen = core[: max(2, budget - footer_rows)]
    est_rows = len(chosen) + footer_rows

    if stacked:
        top_breaks = 1
    else:
        # Match the logo's top padding so text doesn't start above the image,
        # and vertically center the text block if the image is taller.
        extra_center = max(0, (logo_rows - est_rows) // 2) if text_valign == "center" else 0
        top_breaks = pad_top + extra_center

    prefix = ["Break"] * top_breaks
    return ":".join(prefix + chosen + footer)


def extract_clean_sixel(raw_output: bytes) -> bytes:
    """Extract pure DCS sixel sequence without cursor-hide wrappers or trailing newlines."""
    match = _SIXEL_SEQ_RE.search(raw_output)
    return match.group(0) if match else raw_output.rstrip(b"\r\n")


def measure_sixel_cells(sixel_bytes: bytes, cell_w: int, cell_h: int, fallback: tuple[int, int]) -> tuple[int, int]:
    """Parse Sixel raster dimensions \"Pan;Pad;Ph;Pv and convert to exact terminal cells."""
    m = _SIXEL_RASTER_RE.search(sixel_bytes[:512])
    if not m:
        return fallback
    ph = int(m.group(3))
    pv = int(m.group(4))
    if ph <= 0 or pv <= 0:
        return fallback
    return (max(1, math.ceil(ph / cell_w)), max(1, math.ceil(pv / cell_h)))


def measure_ansi_cells(ansi_bytes: bytes) -> tuple[int, int]:
    """Measure visible (width, height) in cells for ANSI symbol output."""
    text = ansi_bytes.decode("utf-8", "replace").rstrip("\r\n")
    lines = text.splitlines()
    if not lines:
        return (1, 1)
    max_w = 0
    for line in lines:
        stripped = _ANSI_ESC_RE.sub("", line)
        if len(stripped) > max_w:
            max_w = len(stripped)
    return (max(1, max_w), len(lines))
