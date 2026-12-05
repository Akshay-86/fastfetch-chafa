"""Configuration and cache directory helpers for fastfetch-chafa."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_MODULES_PRIORITY: list[str] = [
    "Title",
    "Separator",
    "OS",
    "Host",
    "Kernel",
    "Uptime",
    "Shell",
    "Terminal",
    "CPU",
    "GPU",
    "Memory",
    "Disk",
    "Display",
    "WM",
    "Theme",
    "Icons",
    "Font",
    "TerminalFont",
    "Packages",
    "DE",
    "Swap",
    "Battery",
    "PowerAdapter",
    "LocalIp",
    "Locale",
    "Break",
    "Colors",
]


def get_config_dir() -> Path:
    if os.name == "nt":
        xdg = os.environ.get("XDG_CONFIG_HOME")
        if xdg:
            return Path(xdg) / "fastfetch-chafa"
        dot_cfg = Path.home() / ".config" / "fastfetch-chafa"
        if dot_cfg.exists():
            return dot_cfg
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "fastfetch-chafa"
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "fastfetch-chafa"


def get_config_path() -> Path:
    return get_config_dir() / "config.json"


def get_cache_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "fastfetch-chafa" / "cache"


@dataclass
class AppConfig:
    logo: str | None = None
    format: str = "auto"
    padding: dict[str, Any] = field(default_factory=lambda: {"top": "auto", "left": "auto", "right": "auto"})
    text_valign: str = "center"  # "center" | "top"
    max_width_pct: float = 0.38
    max_height_pct: float = 0.72
    min_text_cols: int = 54
    adaptive_modules: bool = True
    auto_stack: bool = True
    disable_linewrap: bool = True
    modules_priority: list[str] = field(default_factory=lambda: list(DEFAULT_MODULES_PRIORITY))
    dither: str = "diffusion"
    work: int = 9
    threshold: float = 0.5
    chafa_args: list[str] = field(default_factory=list)
    fastfetch: dict[str, Any] = field(default_factory=lambda: {"config": None, "extra_args": []})
    fastfetch_path: str | None = None
    chafa_path: str | None = None


def load_config() -> AppConfig:
    path = get_config_path()
    if not path.is_file():
        return AppConfig()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return AppConfig()

    cfg = AppConfig()
    for key in asdict(cfg):
        if key not in data or data[key] is None:
            continue
        if key == "padding" and isinstance(data[key], dict):
            merged = dict(cfg.padding)
            for side in ("top", "left", "right"):
                if side in data[key]:
                    val = data[key][side]
                    merged[side] = "auto" if str(val).lower() == "auto" else max(0, int(val))
            cfg.padding = merged
        elif key == "fastfetch" and isinstance(data[key], dict):
            merged_ff = dict(cfg.fastfetch)
            if "config" in data[key]:
                merged_ff["config"] = data[key]["config"]
            if isinstance(data[key].get("extra_args"), list):
                merged_ff["extra_args"] = [str(x) for x in data[key]["extra_args"]]
            cfg.fastfetch = merged_ff
        else:
            setattr(cfg, key, data[key])
    return cfg


def save_config(cfg: AppConfig) -> Path:
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(cfg), indent=2) + "\n", encoding="utf-8")
    return path
