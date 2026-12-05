"""CLI entry point for fastfetch-chafa (ffetch)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from .config import AppConfig, get_cache_dir, get_config_path, load_config, save_config
from .discovery import find_chafa, find_fastfetch
from .image_info import (
    compute_target_cells,
    extract_clean_sixel,
    measure_ansi_cells,
    measure_sixel_cells,
    read_image_dimensions,
    resolve_padding,
    select_adaptive_structure,
    should_stack_top,
)
from .terminal import TerminalInfo, get_terminal_info


def _build_cache_key(
    image_path: Path,
    protocol: str,
    target_w: int,
    target_h: int,
    cell_w: int,
    cell_h: int,
    cfg: AppConfig,
) -> str:
    st = image_path.stat()
    payload = json.dumps(
        {
            "path": str(image_path.resolve()),
            "mtime_ns": st.st_mtime_ns,
            "size": st.st_size,
            "protocol": protocol,
            "target": [target_w, target_h],
            "cell": [cell_w, cell_h],
            "dither": cfg.dither,
            "work": cfg.work,
            "threshold": cfg.threshold,
            "extra": cfg.chafa_args,
        },
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:24]


def _render_with_chafa(
    chafa_bin: str,
    image_path: Path,
    term: TerminalInfo,
    target_w: int,
    target_h: int,
    cfg: AppConfig,
    use_cache: bool = True,
) -> tuple[bytes, int, int, bool]:
    cache_dir = get_cache_dir()
    key = _build_cache_key(image_path, term.protocol, target_w, target_h, term.cell_w, term.cell_h, cfg)
    data_cache = cache_dir / f"{key}.bin"
    meta_cache = cache_dir / f"{key}.json"

    if use_cache and data_cache.is_file() and meta_cache.is_file():
        try:
            meta = json.loads(meta_cache.read_text(encoding="utf-8"))
            return data_cache.read_bytes(), int(meta["width"]), int(meta["height"]), True
        except Exception:
            pass

    cmd = [
        chafa_bin,
        "--probe=off",
        "--polite=on",
        "-f",
        term.protocol,
        "--font-ratio",
        f"{term.cell_w}/{term.cell_h}",
        "--size",
        f"{target_w}x{target_h}",
        "-w",
        str(cfg.work),
        "-t",
        str(cfg.threshold),
    ]
    if term.protocol == "sixels" and cfg.dither:
        cmd.extend(["--dither", cfg.dither])
    if cfg.chafa_args:
        cmd.extend(cfg.chafa_args)
    cmd.append(str(image_path))

    raw = subprocess.check_output(cmd)

    if term.protocol == "sixels":
        clean = extract_clean_sixel(raw)
        actual_w, actual_h = measure_sixel_cells(clean, term.cell_w, term.cell_h, (target_w, target_h))
    elif term.protocol == "symbols":
        clean = raw.rstrip(b"\r\n")
        actual_w, actual_h = measure_ansi_cells(clean)
    else:
        clean = raw.rstrip(b"\r\n")
        actual_w, actual_h = (target_w, target_h)

    if use_cache:
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            data_cache.write_bytes(clean)
            meta_cache.write_text(json.dumps({"width": actual_w, "height": actual_h}), encoding="utf-8")
        except Exception:
            pass

    return clean, actual_w, actual_h, False


def _has_user_structure_or_config(args: list[str]) -> bool:
    for arg in args:
        if arg in ("-s", "--structure", "-c", "--config"):
            return True
        if arg.startswith(("--structure=", "--config=")):
            return True
    return False


def _print_help() -> None:
    print(
        """ffetch (fastfetch-chafa) - Dynamic transparent Chafa logo wrapper for Fastfetch

Usage:
  python -m fastfetch_chafa [ffetch-options] [fastfetch-options...]
  ffetch [ffetch-options] [fastfetch-options...]

Wrapper options:
  --ff-logo PATH         Image path (PNG/WebP/JPEG/GIF) to render dynamically
  --ff-set-logo PATH     Save default logo path to config.json and exit
  --ff-init-config       Create/write config.json with default auto-layout settings
  --ff-config            Show config.json path and active settings
  --ff-format FMT        Override Chafa format: auto, sixels, kitty, iterm, symbols
  --ff-pad-top N         Override top logo padding in rows
  --ff-pad-left N        Override left logo padding in columns
  --ff-pad-right N       Override gap between logo and info text in columns
  --ff-valign MODE       Vertical text alignment: center or top (default: center)
  --ff-width-pct FLOAT   Max logo fraction of available terminal width (default: 0.38)
  --ff-height-pct FLOAT  Max logo fraction of terminal height (default: 0.72)
  --ff-no-adaptive       Disable automatic height-matched module trimming
  --ff-no-stack          Disable automatic top-stacking on very narrow terminals
  --ff-no-cache          Disable rendered logo cache for this run
  --ff-dry-run           Print detected geometry, layout, and command without running fastfetch
  --ff-help              Show this help message

Any other flags (e.g. -s OS:CPU, --config ...) are passed directly to fastfetch.
"""
    )


def _parse_args(argv: list[str]) -> tuple[dict, list[str]]:
    opts: dict = {
        "logo": None,
        "set_logo": None,
        "init_config": False,
        "format": None,
        "pad_top": None,
        "pad_left": None,
        "pad_right": None,
        "valign": None,
        "width_pct": None,
        "height_pct": None,
        "no_adaptive": False,
        "no_stack": False,
        "no_cache": False,
        "dry_run": False,
        "show_config": False,
        "help": False,
    }
    passthrough: list[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--ff-help":
            opts["help"] = True
        elif arg == "--ff-init-config":
            opts["init_config"] = True
        elif arg == "--ff-no-adaptive":
            opts["no_adaptive"] = True
        elif arg == "--ff-no-stack":
            opts["no_stack"] = True
        elif arg == "--ff-no-cache":
            opts["no_cache"] = True
        elif arg == "--ff-dry-run":
            opts["dry_run"] = True
        elif arg == "--ff-config":
            opts["show_config"] = True
        elif arg == "--ff-logo" and i + 1 < len(argv):
            i += 1
            opts["logo"] = argv[i]
        elif arg.startswith("--ff-logo="):
            opts["logo"] = arg.split("=", 1)[1]
        elif arg == "--ff-set-logo" and i + 1 < len(argv):
            i += 1
            opts["set_logo"] = argv[i]
        elif arg.startswith("--ff-set-logo="):
            opts["set_logo"] = arg.split("=", 1)[1]
        elif arg == "--ff-format" and i + 1 < len(argv):
            i += 1
            opts["format"] = argv[i]
        elif arg.startswith("--ff-format="):
            opts["format"] = arg.split("=", 1)[1]
        elif arg == "--ff-valign" and i + 1 < len(argv):
            i += 1
            opts["valign"] = argv[i]
        elif arg.startswith("--ff-valign="):
            opts["valign"] = arg.split("=", 1)[1]
        elif arg == "--ff-pad-top" and i + 1 < len(argv):
            i += 1
            opts["pad_top"] = max(0, int(argv[i]))
        elif arg.startswith("--ff-pad-top="):
            opts["pad_top"] = max(0, int(arg.split("=", 1)[1]))
        elif arg == "--ff-pad-left" and i + 1 < len(argv):
            i += 1
            opts["pad_left"] = max(0, int(argv[i]))
        elif arg.startswith("--ff-pad-left="):
            opts["pad_left"] = max(0, int(arg.split("=", 1)[1]))
        elif arg == "--ff-pad-right" and i + 1 < len(argv):
            i += 1
            opts["pad_right"] = max(0, int(argv[i]))
        elif arg.startswith("--ff-pad-right="):
            opts["pad_right"] = max(0, int(arg.split("=", 1)[1]))
        elif arg == "--ff-width-pct" and i + 1 < len(argv):
            i += 1
            opts["width_pct"] = float(argv[i])
        elif arg.startswith("--ff-width-pct="):
            opts["width_pct"] = float(arg.split("=", 1)[1])
        elif arg == "--ff-height-pct" and i + 1 < len(argv):
            i += 1
            opts["height_pct"] = float(argv[i])
        elif arg.startswith("--ff-height-pct="):
            opts["height_pct"] = float(arg.split("=", 1)[1])
        else:
            passthrough.append(arg)
        i += 1
    return opts, passthrough


def main(argv: list[str] | None = None) -> int:
    opts, passthrough = _parse_args(sys.argv[1:] if argv is None else argv)

    if opts["help"]:
        _print_help()
        return 0

    cfg = load_config()

    if opts["init_config"]:
        saved = save_config(cfg)
        print(f"Wrote config file to {saved}")
        return 0

    if opts["set_logo"]:
        p = Path(opts["set_logo"]).expanduser()
        cfg.logo = str(p.resolve()) if p.exists() else str(p)
        if opts["format"]:
            cfg.format = opts["format"]
        saved = save_config(cfg)
        print(f"Saved default logo to {saved}: {cfg.logo}")
        return 0

    if opts["show_config"]:
        print(f"Config path: {get_config_path()}")
        print(json.dumps(cfg.__dict__, indent=2))
        return 0

    fastfetch_bin = find_fastfetch(cfg.fastfetch_path)
    if not fastfetch_bin:
        print("Error: fastfetch executable not found in PATH or standard locations.", file=sys.stderr)
        return 1

    merged_passthrough: list[str] = []
    if cfg.fastfetch.get("config"):
        merged_passthrough.extend(["--config", str(cfg.fastfetch["config"])])
    if cfg.fastfetch.get("extra_args"):
        merged_passthrough.extend(cfg.fastfetch["extra_args"])
    merged_passthrough.extend(passthrough)

    logo_str = opts["logo"] or cfg.logo
    if not logo_str:
        proc = subprocess.run([fastfetch_bin, *merged_passthrough])
        return proc.returncode

    image_path = Path(logo_str).expanduser()
    if not image_path.is_file():
        print(f"Error: logo image not found: {image_path}", file=sys.stderr)
        return 1

    chafa_bin = find_chafa(cfg.chafa_path)
    if not chafa_bin:
        print("Error: chafa executable not found in PATH or standard locations.", file=sys.stderr)
        return 1

    fmt = opts["format"] or cfg.format
    valign = opts["valign"] or cfg.text_valign
    width_pct = opts["width_pct"] if opts["width_pct"] is not None else cfg.max_width_pct
    height_pct = opts["height_pct"] if opts["height_pct"] is not None else cfg.max_height_pct
    use_adaptive = cfg.adaptive_modules and not opts["no_adaptive"] and not _has_user_structure_or_config(merged_passthrough)
    use_auto_stack = cfg.auto_stack and not opts["no_stack"]

    term = get_terminal_info(format_override=fmt, probe_cells=True)
    pad_top, pad_left, pad_right = resolve_padding(
        term.cols,
        term.rows,
        cfg.padding,
        override_top=opts["pad_top"],
        override_left=opts["pad_left"],
        override_right=opts["pad_right"],
    )
    img_size = read_image_dimensions(image_path)

    target_w, target_h = compute_target_cells(
        term_cols=term.cols,
        term_rows=term.rows,
        cell_w=term.cell_w,
        cell_h=term.cell_h,
        img_size=img_size,
        max_width_pct=width_pct,
        max_height_pct=height_pct,
        min_info_cols=cfg.min_text_cols,
        pad_left=pad_left,
        pad_right=pad_right,
        pad_top=pad_top,
        stacked=False,
    )

    stacked = use_auto_stack and should_stack_top(
        term_cols=term.cols,
        logo_cols=target_w,
        pad_left=pad_left,
        pad_right=pad_right,
        min_text_cols=cfg.min_text_cols,
    )

    if stacked:
        target_w, target_h = compute_target_cells(
            term_cols=term.cols,
            term_rows=term.rows,
            cell_w=term.cell_w,
            cell_h=term.cell_h,
            img_size=img_size,
            max_width_pct=width_pct,
            max_height_pct=height_pct,
            min_info_cols=cfg.min_text_cols,
            pad_left=pad_left,
            pad_right=pad_right,
            pad_top=pad_top,
            stacked=True,
        )

    rendered, actual_w, actual_h, cache_hit = _render_with_chafa(
        chafa_bin=chafa_bin,
        image_path=image_path,
        term=term,
        target_w=target_w,
        target_h=target_h,
        cfg=cfg,
        use_cache=not opts["no_cache"],
    )

    ff_cmd = [
        fastfetch_bin,
        "--raw",
        "-",
        "--logo-width",
        str(actual_w),
        "--logo-height",
        str(actual_h),
        "--logo-padding-top",
        str(pad_top),
        "--logo-padding-left",
        str(pad_left),
        "--logo-padding-right",
        str(pad_right),
        "--logo-position",
        "top" if stacked else "left",
    ]
    if cfg.disable_linewrap:
        ff_cmd.extend(["--disable-linewrap", "true"])

    adaptive_structure = None
    if use_adaptive:
        if stacked:
            text_budget = max(5, term.rows - pad_top - actual_h - 3)
        else:
            text_budget = max(6, min(term.rows - pad_top - 2, actual_h))
        adaptive_structure = select_adaptive_structure(
            text_budget,
            cfg.modules_priority,
            pad_top=pad_top,
            logo_rows=actual_h,
            text_valign=valign,
            stacked=stacked,
        )
        ff_cmd.extend(["-s", adaptive_structure])

    ff_cmd.extend(merged_passthrough)

    if opts["dry_run"]:
        print(f"fastfetch : {fastfetch_bin}")
        print(f"chafa     : {chafa_bin}")
        print(f"image     : {image_path} ({img_size})")
        print(
            f"terminal  : {term.cols}x{term.rows} cells, cell={term.cell_w}x{term.cell_h}px, "
            f"tty={term.is_tty}, protocol={term.protocol}"
        )
        print(f"padding   : top={pad_top}, left={pad_left}, right={pad_right} (valign={valign})")
        print(f"layout    : position={'top' if stacked else 'left'}, target={target_w}x{target_h}, measured={actual_w}x{actual_h}")
        print(f"cache     : bytes={len(rendered)}, cache_hit={cache_hit}")
        if adaptive_structure:
            print(f"structure : {adaptive_structure}")
        print(f"command   : {' '.join(ff_cmd)}")
        return 0

    if os.name != "nt":
        r_fd, w_fd = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(r_fd)
            os.write(w_fd, rendered)
            os.close(w_fd)
            os._exit(0)
        os.close(w_fd)
        os.dup2(r_fd, 0)
        os.close(r_fd)
        os.execvp(fastfetch_bin, ff_cmd)

    proc = subprocess.run(ff_cmd, input=rendered)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
