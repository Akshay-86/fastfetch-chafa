"""Locate fastfetch and chafa binaries across PATH and common Windows install paths."""

from __future__ import annotations

import os
import shutil
from pathlib import Path


def _first_existing(patterns: list[Path]) -> str | None:
    for path in patterns:
        if path.is_file():
            return str(path)
    return None


def find_fastfetch(explicit: str | None = None) -> str | None:
    """Return path to fastfetch executable if found."""
    if explicit:
        p = Path(explicit).expanduser()
        return str(p) if p.is_file() else shutil.which(explicit)

    found = shutil.which("fastfetch")
    if found:
        return found

    if os.name == "nt":
        local_app = Path(os.environ.get("LOCALAPPDATA", ""))
        user_home = Path.home()
        candidates: list[Path] = []
        winget_pkgs = local_app / "Microsoft" / "WinGet" / "Packages"
        if winget_pkgs.is_dir():
            candidates.extend(winget_pkgs.glob("Fastfetch-cli.Fastfetch*/fastfetch.exe"))
        candidates.extend([
            local_app / "Microsoft" / "WinGet" / "Links" / "fastfetch.exe",
            user_home / "scoop" / "shims" / "fastfetch.exe",
            Path(r"C:\ProgramData\chocolatey\bin\fastfetch.exe"),
            Path(r"C:\Program Files\fastfetch\fastfetch.exe"),
        ])
        return _first_existing(candidates)
    return None


def find_chafa(explicit: str | None = None) -> str | None:
    """Return path to chafa executable if found."""
    if explicit:
        p = Path(explicit).expanduser()
        return str(p) if p.is_file() else shutil.which(explicit)

    found = shutil.which("chafa")
    if found:
        return found

    if os.name == "nt":
        local_app = Path(os.environ.get("LOCALAPPDATA", ""))
        user_home = Path.home()
        candidates: list[Path] = []
        programs_chafa = local_app / "Programs" / "chafa"
        if programs_chafa.is_dir():
            candidates.extend(programs_chafa.rglob("Chafa.exe"))
        winget_pkgs = local_app / "Microsoft" / "WinGet" / "Packages"
        if winget_pkgs.is_dir():
            candidates.extend(winget_pkgs.glob("hpjansson.Chafa*/**/Chafa.exe"))
        candidates.extend([
            local_app / "Microsoft" / "WinGet" / "Links" / "chafa.exe",
            user_home / "scoop" / "shims" / "chafa.exe",
            Path(r"C:\ProgramData\chocolatey\bin\chafa.exe"),
        ])
        return _first_existing(candidates)
    return None
