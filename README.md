# fastfetch-chafa (`ffetch`)

Render **transparent PNG / WebP / JPEG / GIF logos** dynamically inside **Fastfetch** on **Windows Terminal (v1.22+)** and **Linux** (`foot`, `kitty`, `wezterm`) — with **zero hardcoded image sizes**, **true transparency**, and **self-adjusting gaps & layout**.

---

## Why You're Here

If you tried putting a custom transparent PNG into Fastfetch on Windows, you probably hit one (or all) of these:
- Fastfetch's built-in image rendering fails, drops transparency, or crops/pixelates compared to `chafa`.
- Saving `chafa > logo.txt` and passing `--file-raw` forces hardcoded `--logo-width` / `--logo-height` and loses sharp Sixel graphics.
- Resizing your terminal breaks alignment—either text wraps onto the image, leaves awkward gaps, or scrolls the top of your logo off-screen.

**`fastfetch-chafa` fixes all of it in 4 steps.**

---

## Follow These Steps (Setup in 2 Minutes)

### Step 1: Install the 3 Requirements
You need **Python 3.9+**, **Fastfetch**, and **Chafa** (plus **Windows Terminal v1.22+** on Windows, or `foot`/`kitty`/`wezterm` on Linux).

**On Windows (PowerShell):**
```powershell
winget install --exact --id Fastfetch-cli.Fastfetch
winget install --exact --id hpjansson.Chafa
```
*(Or download Chafa's static Windows ZIP from [hpjansson.org/chafa](https://hpjansson.org/chafa/) if `winget` prompts for elevation.)*

**On Arch Linux:**
```bash
sudo pacman -S fastfetch chafa python
```

---

### Step 2: Install `fastfetch-chafa`
```powershell
git clone https://github.com/akshay-86/fastfetch-chafa.git
cd fastfetch-chafa
pip install -e .
```

---

### Step 3: Set Your Image & Test It
Point it to your transparent PNG once, then test it:
```powershell
python -m fastfetch_chafa --ff-set-logo "D:\path\to\your\logo.png"
python -m fastfetch_chafa
```
Awesome — it works! Right now you'd have to type `python -m fastfetch_chafa` every time. Do **Step 4** below so you can just type `fastfetch` instead (or skip Step 4 if you prefer running `python -m fastfetch_chafa` manually).

---

### Step 4: Make `fastfetch` Use It Automatically *(One-Line Setup)*

Run **this single command** so typing `fastfetch` (or `ffetch`) automatically runs `fastfetch-chafa`:

**On Windows (PowerShell):**
```powershell
if ((Get-ExecutionPolicy) -in 'Restricted','AllSigned') { Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser -Force }; if (!(Test-Path $PROFILE)) { New-Item -ItemType File -Path $PROFILE -Force | Out-Null }; if (-not (Select-String -Path $PROFILE -Pattern 'fastfetch_chafa' -Quiet)) { Add-Content $PROFILE "`nfunction ffetch { python -m fastfetch_chafa @args }`nfunction fastfetch { python -m fastfetch_chafa @args }" }; . $PROFILE
```
*(Note: Fresh Windows installs block PowerShell profile scripts by default, so this automatically sets `RemoteSigned` for your current user without needing Admin rights.)*

**On Arch Linux / Bash (or replace `~/.bashrc` with `~/.zshrc` for Zsh):**
```bash
grep -q 'alias fastfetch=' ~/.bashrc 2>/dev/null || echo 'alias fastfetch="ffetch"' >> ~/.bashrc; source ~/.bashrc
```

**Done!** Just type `fastfetch` — resize your terminal (fullscreen, medium, narrow) and run `fastfetch` again to watch the logo, gaps, centering, and modules adapt automatically.

---

### Step 5: Auto-Run `fastfetch` Every Time You Open a Terminal *(Optional)*

Want it to greet you automatically on every new terminal tab/window? Run this single command after Step 4:

**On Windows (PowerShell):**
```powershell
if (-not (Select-String -Path $PROFILE -Pattern '^\s*fastfetch\s*$' -Quiet)) { Add-Content $PROFILE "`nfastfetch" }
```

**On Arch Linux / Bash (or replace `~/.bashrc` with `~/.zshrc` for Zsh):**
```bash
grep -qx 'fastfetch' ~/.bashrc 2>/dev/null || echo 'fastfetch' >> ~/.bashrc
```

Open a new terminal tab and your transparent Fastfetch logo will appear automatically!

---

## How the Auto-Layout Works

Every time you run it, `fastfetch-chafa`:
1. Reads your live terminal size (`cols × rows`) and probes actual character cell pixel dimensions (`CSI 16 t` / `CSI 14 t`).
2. Picks the best graphics protocol (`sixels` for Windows Terminal & `foot`, `kitty` for Kitty/Ghostty, `iterm` for iTerm2, `symbols` as fallback).
3. Computes `"auto"` gaps (`padding.top`, `padding.left`, `padding.right`) scaled to your current window width/height.
4. Scales the image proportionally inside the available space using Chafa (`P2=1` Sixel transparency + diffusion dithering) and measures exact cell dimensions from the Sixel raster header.
5. Aligns the text top edge with `padding.top` and **vertically centers** the text block (`text_valign: "center"`) when the image is taller (e.g., in fullscreen).
6. Prevents wrapping (`--disable-linewrap true`), trims modules to fit height (`adaptive_modules`), and switches to `--logo-position top` automatically if the terminal gets too narrow (`auto_stack`).

---

## Single-File Configuration (`config.json`)

Everything lives in **one** config file—you don't have to juggle two configs unless you want to link an existing Fastfetch `config.jsonc`.

Create the default config file:
```powershell
python -m fastfetch_chafa --ff-init-config
python -m fastfetch_chafa --ff-config   # prints path & active settings
```

Location:
- **Windows:** `%APPDATA%\fastfetch-chafa\config.json` (or `~/.config/fastfetch-chafa/config.json` if present)
- **Linux:** `~/.config/fastfetch-chafa/config.json`

### Key Settings (All `"auto"` by Default, Override Anytime)
```json
{
  "logo": "D:\\Wallpaper\\Mobile\\favicon.png",
  "format": "auto",
  "padding": {
    "top": "auto",
    "left": "auto",
    "right": "auto"
  },
  "text_valign": "center",
  "max_width_pct": 0.38,
  "max_height_pct": 0.72,
  "min_text_cols": 54,
  "adaptive_modules": true,
  "auto_stack": true,
  "disable_linewrap": true,
  "dither": "diffusion",
  "work": 9,
  "threshold": 0.5,
  "fastfetch": {
    "config": null,
    "extra_args": []
  }
}
```

| Setting | Default | What it does |
| --- | --- | --- |
| `padding.top/left/right` | `"auto"` | Auto-scales gaps to terminal size, or set any integer (e.g. `2`) |
| `text_valign` | `"center"` | `"center"` vertically centers text beside tall images; `"top"` aligns top edges |
| `max_width_pct` / `max_height_pct` | `0.38` / `0.72` | Maximum fraction of terminal width/height the logo can use |
| `min_text_cols` | `54` | Minimum columns reserved for text before auto-stacking logo on top |
| `adaptive_modules` | `true` | Trims module count to match image height (disabled if you pass `-s` or `--config`) |
| `auto_stack` | `true` | Switches to `--logo-position top` on very narrow terminals |
| `fastfetch.config` | `null` | Optional path to your own Fastfetch `config.jsonc` |
| `fastfetch.extra_args` | `[]` | Extra Fastfetch flags applied every run |

---

## Useful Commands

```powershell
# Debug detected terminal geometry, auto gaps, and exact fastfetch command:
python -m fastfetch_chafa --ff-dry-run

# Override padding for a single run:
python -m fastfetch_chafa --ff-pad-top 2 --ff-pad-left 4 --ff-pad-right 4

# Align text to the top edge instead of vertically centering:
python -m fastfetch_chafa --ff-valign top

# Test another image without changing your saved default:
python -m fastfetch_chafa --ff-logo "C:\path\to\other.png"

# Force symbol/ASCII mode or Kitty protocol:
python -m fastfetch_chafa --ff-format symbols
```

---

## Troubleshooting

- **PowerShell says `running scripts is disabled on this system`:** Run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once, then reload with `. $PROFILE`.
- **I see ASCII text instead of an image on Windows:** Make sure you are running **Windows Terminal v1.22+** (not legacy `cmd.exe` / old conhost). Check with `wt --version` or Windows Terminal Settings -> About.
- **I see `chafa` or `fastfetch` not found:** Confirm `chafa --version` and `fastfetch --version` work, or set `"chafa_path"` / `"fastfetch_path"` in `config.json`.
- **The image looks slightly stretched:** Check what `python -m fastfetch_chafa --ff-dry-run` reports for `cell=...px`. Most fonts are `1:2` (e.g. `10x20`).

---

## Development & Tests

```text
fastfetch-chafa/
├── src/fastfetch_chafa/
│   ├── __main__.py      # `python -m fastfetch_chafa` entry point
│   ├── cli.py           # CLI flags, caching, layout orchestration
│   ├── config.py        # Single config.json load/save & cache paths
│   ├── discovery.py     # Binary lookup (PATH, WinGet, Scoop, Choco)
│   ├── image_info.py    # PNG/JPG/GIF/WebP reader, auto gaps, Sixel measurer
│   └── terminal.py      # Terminal size, CSI 16t cell probe, protocol detect
├── tests/test_layout.py
├── config.example.json
├── pyproject.toml
├── LICENSE
└── README.md
```

Run tests:
```bash
python -m unittest discover -s tests -v
```
