#!/usr/bin/env python3
"""Easy graphical installer for AOS Lite on iPad 6 (j71b / j72b) on Windows.

Double-click Install-AOS-Lite-iPad6.bat (or run `python install-ipad6-gui.py`).
Uses Python standard library tkinter only (zero extra downloads).
"""

from __future__ import annotations

import ctypes
import hashlib
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk
import urllib.error
import urllib.request
import webbrowser

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_REPO = "georgesojan/aos-lite"
DEFAULT_TAG = "dev"

_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
_TAG_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_BUSID_RE = re.compile(r"^[0-9]+-[0-9]+(\.[0-9]+)*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

APPLE_HWIDS = [
    f"05ac:{pid:04x}"
    for pid in (0x1227, 0x1281, 0x1014, 0x4141, 0x4142, 0x4144, 0x4145, 0x4146, *range(0x1290, 0x12B0))
] + ["1209:316d"]

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) if os.name == "nt" else 0

# High-contrast palette inspired by AOS Lite (#a6d870 accent on dark slate)
BG = "#11161f"
CARD = "#1a2230"
CARD_ALT = "#263144"
BORDER = "#384862"
TEXT = "#f1f5f9"
MUTED = "#b8c7db"
FIELD_BG = "#0d121a"
ACCENT = "#a6d870"
ACCENT_DARK = "#0f170c"
BLUE = "#82aaff"
WARN = "#ffcb6b"
ERR = "#ff7b93"


def enable_windows_dpi_awareness() -> None:
    """Enable native DPI scaling on Windows so tkinter text renders sharp, not blurry."""
    if os.name != "nt":
        return
    try:
        # 1 = PROCESS_SYSTEM_DPI_AWARE (sharp ClearType scaling across standard laptop displays)
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def validate_repo(value: str) -> str:
    clean = (value or "").strip()
    if not _REPO_RE.fullmatch(clean):
        raise ValueError("Repo must look like 'username/reponame'.")
    owner, name = clean.split("/", 1)
    if owner in {".", ".."} or name in {".", ".."} or ".." in clean:
        raise ValueError("Repo owner and name cannot contain '.' or '..'.")
    return clean


def validate_tag(value: str) -> str:
    clean = (value or "").strip()
    if not _TAG_RE.fullmatch(clean) or clean in {".", ".."} or ".." in clean:
        raise ValueError("Tag contains invalid characters.")
    return clean


def validate_busid(value: str) -> str:
    clean = (value or "").strip()
    if not _BUSID_RE.fullmatch(clean):
        raise ValueError("BUSID must look like '1-4' or '2-1.3'.")
    return clean


def find_usbipd_exe() -> str | None:
    found = shutil.which("usbipd")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        cand = Path(base) / "usbipd-win" / "usbipd.exe"
        if cand.is_file():
            return str(cand)
    return None


def parse_usbipd_list(text: str) -> list[dict[str, str]]:
    """Parse `usbipd list` Connected section into structured device rows."""
    devices: list[dict[str, str]] = []
    in_connected = False
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.lower().startswith("connected:"):
            in_connected = True
            continue
        if line.lower().startswith("persisted:"):
            break
        if not in_connected or line.upper().startswith("BUSID"):
            continue
        m = re.match(r"^([0-9]+-[0-9]+(?:\.[0-9]+)*)\s+([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\s+(.+?)\s{2,}(.+)$", line)
        if not m:
            continue
        busid, vidpid, desc, state = m.groups()
        is_apple = vidpid.lower().startswith(("05ac:", "1209:316d"))
        devices.append({
            "busid": busid,
            "vidpid": vidpid.lower(),
            "desc": desc.strip(),
            "state": state.strip(),
            "is_apple": "1" if is_apple else "0",
        })
    return devices


def parse_wsl_distros_output(raw_bytes: bytes) -> list[str]:
    text = raw_bytes.decode("utf-16-le", errors="ignore").replace("\x00", "")
    if not text.strip():
        text = raw_bytes.decode("utf-8", errors="ignore")
    cleaned: list[str] = []
    for ln in text.splitlines():
        item = ln.replace("\ufeff", "").strip()
        if item:
            cleaned.append(item)
    return cleaned


def detect_wsl_distros() -> list[str]:
    if not shutil.which("wsl"):
        return []
    try:
        proc = subprocess.run(["wsl", "--list", "--quiet"], capture_output=True, timeout=6, creationflags=_NO_WINDOW)
        return parse_wsl_distros_output(proc.stdout)
    except Exception:
        return []


def detect_apple_pnp() -> list[str]:
    try:
        cmd = (
            "Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | "
            "Where-Object { $_.InstanceId -match 'VID_05AC' -or $_.FriendlyName -match 'Apple|iPad|Recovery|DFU' } | "
            "ForEach-Object { $_.FriendlyName }"
        )
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=_NO_WINDOW,
        )
        return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    except Exception:
        return []


def windows_to_wsl_path(path: Path) -> str:
    s = str(path.resolve())
    m = re.match(r"^([A-Za-z]):\\(.*)$", s)
    if not m:
        return s.replace("\\", "/")
    drive = m.group(1).lower()
    rest = m.group(2).replace("\\", "/")
    return f"/mnt/{drive}/{rest}"


def build_setup_usb_ps1() -> str:
    lines = [
        "$ErrorActionPreference = 'Continue'",
        "function Get-UsbipdPath {",
        "  $cmd = Get-Command usbipd -ErrorAction SilentlyContinue",
        "  if ($cmd) { return $cmd.Source }",
        "  $p = Join-Path $env:ProgramFiles 'usbipd-win\\usbipd.exe'",
        "  if (Test-Path $p) { return $p }",
        "  return $null",
        "}",
        "$exe = Get-UsbipdPath",
        "if (-not $exe) {",
        "  Write-Host 'Installing usbipd-win via winget...' -ForegroundColor Cyan",
        "  winget install --exact --id dorssel.usbipd-win --accept-package-agreements --accept-source-agreements",
        "  $exe = Get-UsbipdPath",
        "}",
        "if ($exe) {",
        "  Write-Host \"Applying Apple DFU/Recovery auto-bind policies using $exe...\" -ForegroundColor Cyan",
    ]
    for hwid in APPLE_HWIDS:
        lines.append(f"  & $exe policy add --effect Allow --operation AutoBind --hardware-id {hwid} 2>$null | Out-Null")
    lines.extend([
        "  Write-Host 'Done! Plug in your iPad 6 and click Refresh Status, then Step 2.' -ForegroundColor Green",
        "} else {",
        "  Write-Host 'Could not locate usbipd.exe yet. Re-open the installer or install from GitHub Releases.' -ForegroundColor Yellow",
        "}",
        "Write-Host ''",
        "Read-Host 'Press Enter to close'",
    ])
    return "\n".join(lines) + "\n"


def build_attach_usb_ps1(busid: str) -> str:
    safe_busid = validate_busid(busid)
    lines = [
        "$ErrorActionPreference = 'Continue'",
        "$cmd = Get-Command usbipd -ErrorAction SilentlyContinue",
        "$exe = if ($cmd) { $cmd.Source } else { Join-Path $env:ProgramFiles 'usbipd-win\\usbipd.exe' }",
        "if (-not (Test-Path $exe)) {",
        "  Write-Host 'usbipd-win not found. Run Step 1 first.' -ForegroundColor Red",
        "  Read-Host 'Press Enter to close'",
        "  exit 1",
        "}",
        f"Write-Host 'Binding BUSID {safe_busid}...' -ForegroundColor Cyan",
        f"& $exe bind --busid {safe_busid}",
        f"Write-Host 'Attaching BUSID {safe_busid} to WSL (auto-attach)... Keep this window open while flashing!' -ForegroundColor Green",
        f"& $exe attach --wsl --auto-attach --busid {safe_busid}",
        "Write-Host ''",
        "Read-Host 'Press Enter to close'",
    ]
    return "\n".join(lines) + "\n"


def _run_elevated_ps1(script_content: str, prefix: str) -> Path:
    fd, tmp_path = tempfile.mkstemp(prefix=prefix, suffix=".ps1")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write(script_content)
    ps_arg = tmp_path.replace("'", "''")
    subprocess.Popen(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File','{ps_arg}')",
        ],
        creationflags=_NO_WINDOW,
    )
    return Path(tmp_path)


def _open_wsl_script(script_body: str, prefix: str) -> Path:
    """Launch a new visible WSL console running a generated temp .sh file (no PowerShell quote mangling)."""
    fd, tmp_path = tempfile.mkstemp(prefix=prefix, suffix=".sh")
    with os.fdopen(fd, "wb") as fh:
        fh.write(script_body.replace("\r\n", "\n").encode("utf-8"))
    wsl_path = windows_to_wsl_path(Path(tmp_path))
    subprocess.Popen(["wsl.exe", "--", "bash", wsl_path], creationflags=_NEW_CONSOLE)
    return Path(tmp_path)


def validate_installer_payload(data: bytes) -> None:
    if not data or not data.strip():
        raise ValueError("Downloaded install.sh is empty.")
    if not data.lstrip().startswith(b"#!"):
        raise ValueError("Downloaded install.sh does not look like a shell script (missing #!).")


def download_and_verify_installer(repo: str, tag: str) -> tuple[Path, str, bool]:
    """Download install.sh into a temp file and verify .sha256 if published."""
    r = validate_repo(repo)
    t = validate_tag(tag)
    url = f"https://github.com/{r}/releases/download/{t}/install.sh"
    req = urllib.request.Request(url, headers={"User-Agent": "AOS-Lite-Easy-Installer/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = resp.read(2 * 1024 * 1024)
    validate_installer_payload(data)
    actual = hashlib.sha256(data).hexdigest()

    verified = False
    try:
        sreq = urllib.request.Request(url + ".sha256", headers={"User-Agent": "AOS-Lite-Easy-Installer/1.0"})
        with urllib.request.urlopen(sreq, timeout=10) as sresp:
            stext = sresp.read(4096).decode("utf-8", errors="replace").strip()
        expected = stext.split()[0].lower() if stext else ""
        if not _SHA256_RE.fullmatch(expected):
            raise ValueError("Published install.sh.sha256 has an invalid format.")
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch! Expected {expected[:12]}..., got {actual[:12]}...")
        verified = True
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise ValueError(f"Could not fetch install.sh.sha256 (HTTP {exc.code}).") from exc

    fd, tmp_name = tempfile.mkstemp(prefix="aos-lite-install-", suffix=".sh")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data.replace(b"\r\n", b"\n"))
    return Path(tmp_name), actual, verified


class AOSLiteInstallerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("AOS Lite — Easy Installer for iPad 6")
        self.root.geometry("900x790")
        self.root.minsize(780, 680)
        self.root.configure(bg=BG)

        self._closing = False
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.log_queue: queue.Queue[str] = queue.Queue()
        self.devices: list[dict[str, str]] = []

        self.repo_var = tk.StringVar(value=DEFAULT_REPO)
        self.tag_var = tk.StringVar(value=DEFAULT_TAG)
        self.device_var = tk.StringVar(value="j71b (iPad 6 Wi-Fi)")
        self.usb_choice_var = tk.StringVar(value="")

        self.chk_backup = tk.BooleanVar(value=False)
        self.chk_findmy = tk.BooleanVar(value=False)
        self.chk_space = tk.BooleanVar(value=False)
        self.chk_cable = tk.BooleanVar(value=False)

        self._configure_ttk_styles()
        self._build_ui()
        self._poll_log()
        self.refresh_status()

    def _on_close(self) -> None:
        self._closing = True
        self.root.destroy()

    def _safe_ui(self, fn) -> None:
        if self._closing:
            return
        try:
            self.root.after(0, fn)
        except tk.TclError:
            pass

    def _configure_ttk_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Dark.TCombobox",
            fieldbackground=FIELD_BG,
            background=CARD_ALT,
            foreground=TEXT,
            arrowcolor=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            selectbackground=CARD_ALT,
            selectforeground=TEXT,
            padding=5,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", FIELD_BG), ("disabled", CARD)],
            foreground=[("readonly", TEXT), ("disabled", MUTED)],
            selectbackground=[("readonly", FIELD_BG)],
            selectforeground=[("readonly", TEXT)],
        )
        self.root.option_add("*TCombobox*Listbox.background", FIELD_BG)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", CARD_ALT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.font", ("Consolas", 10))

    def _build_ui(self) -> None:
        # Header
        hdr = tk.Frame(self.root, bg=BG)
        hdr.pack(fill="x", padx=20, pady=(16, 8))

        logo = tk.Canvas(hdr, width=46, height=46, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        logo.pack(side="left", padx=(0, 14))
        logo.create_polygon(23, 6, 40, 39, 33, 39, 28, 28, 18, 28, 13, 39, 6, 39, fill=ACCENT, outline="")
        logo.create_polygon(23, 14, 19, 24, 27, 24, fill=CARD, outline="")
        logo.create_rectangle(13, 36, 33, 39, fill=ACCENT, outline="")

        title_box = tk.Frame(hdr, bg=BG)
        title_box.pack(side="left", fill="x", expand=True)
        tk.Label(title_box, text="AOS Lite · Easy Installer for iPad 6", fg=TEXT, bg=BG, font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(title_box, text="Guided 4-step Windows installer — pre-filled for your GitHub build", fg=MUTED, bg=BG, font=("Segoe UI", 10)).pack(anchor="w")

        self._btn(hdr, "Refresh Status", self.refresh_status, bg=CARD_ALT, fg=TEXT).pack(side="right")

        # Status pills row
        pills = tk.Frame(self.root, bg=BG)
        pills.pack(fill="x", padx=20, pady=(2, 10))
        self.pill_wsl = self._status_pill(pills, "WSL2: checking…")
        self.pill_usbipd = self._status_pill(pills, "usbipd: checking…")
        self.pill_ipad = self._status_pill(pills, "iPad 6 USB: checking…")

        # Release settings card
        cfg = tk.Frame(self.root, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        cfg.pack(fill="x", padx=20, pady=(0, 10))
        inner = tk.Frame(cfg, bg=CARD)
        inner.pack(fill="x", padx=14, pady=10)

        tk.Label(inner, text="GitHub Repo", fg=MUTED, bg=CARD, font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w", padx=(0, 10), pady=(0, 3))
        tk.Entry(
            inner, textvariable=self.repo_var, bg=FIELD_BG, fg=TEXT, insertbackground=TEXT,
            relief="flat", highlightthickness=1, highlightbackground=BORDER, width=28, font=("Consolas", 10),
        ).grid(row=1, column=0, sticky="we", padx=(0, 12), ipady=6)

        tk.Label(inner, text="Release Tag", fg=MUTED, bg=CARD, font=("Segoe UI", 10, "bold")).grid(row=0, column=1, sticky="w", padx=(0, 10), pady=(0, 3))
        tag_box = ttk.Combobox(inner, textvariable=self.tag_var, values=("dev", "nightly", "v0.6.2"), width=12, style="Dark.TCombobox", font=("Consolas", 10))
        tag_box.grid(row=1, column=1, sticky="w", padx=(0, 12))

        tk.Label(inner, text="iPad 6 Model", fg=MUTED, bg=CARD, font=("Segoe UI", 10, "bold")).grid(row=0, column=2, sticky="w", pady=(0, 3))
        dev_box = ttk.Combobox(inner, textvariable=self.device_var, values=("j71b (iPad 6 Wi-Fi)", "j72b (iPad 6 Cellular)"), state="readonly", width=22, style="Dark.TCombobox", font=("Segoe UI", 10))
        dev_box.grid(row=1, column=2, sticky="w")
        dev_box.bind("<<ComboboxSelected>>", self._save_device_target)
        inner.columnconfigure(0, weight=1)

        # Checklist card
        chk = tk.Frame(self.root, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        chk.pack(fill="x", padx=20, pady=(0, 10))
        tk.Label(chk, text="Before Flashing Checklist  (tick all 4 before Step 3)", fg=WARN, bg=CARD, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(8, 4))
        cgrid = tk.Frame(chk, bg=CARD)
        cgrid.pack(fill="x", padx=10, pady=(0, 8))
        for i, (label, var) in enumerate([
            ("Backed up important iPad data", self.chk_backup),
            ("Find My / Activation Lock is OFF", self.chk_findmy),
            ("9+ GiB free space (Resize APFS on iPadOS)", self.chk_space),
            ("USB-A or 3rd-party USB-C to Lightning cable", self.chk_cable),
        ]):
            cb = tk.Checkbutton(
                cgrid, text=label, variable=var, bg=CARD, fg=TEXT, selectcolor=FIELD_BG,
                activebackground=CARD, activeforeground=TEXT, font=("Segoe UI", 10),
            )
            cb.grid(row=i // 2, column=i % 2, sticky="w", padx=8, pady=3)

        # 4 Guided Steps
        steps_frame = tk.Frame(self.root, bg=BG)
        steps_frame.pack(fill="x", padx=20, pady=(0, 8))

        self._step_card(
            steps_frame, "1", "Install USB Driver (usbipd-win)",
            "Installs usbipd-win via winget and applies Apple DFU/Recovery auto-bind rules (Admin prompt).",
            "Setup USB", self.step_setup_usb, btn_bg=BLUE, btn_fg="#0d121a",
        )

        # Step 2 includes live USB dropdown
        s2 = tk.Frame(steps_frame, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        s2.pack(fill="x", pady=5)
        left2 = tk.Frame(s2, bg=CARD)
        left2.pack(side="left", fill="x", expand=True, padx=14, pady=10)
        tk.Label(left2, text="Step 2  ·  Attach iPad 6 to WSL", fg=TEXT, bg=CARD, font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(left2, text="Select your connected iPad (05ac:*) and pass it through to WSL2 automatically.", fg=MUTED, bg=CARD, font=("Segoe UI", 9)).pack(anchor="w", pady=(1, 4))
        self.usb_combo = ttk.Combobox(left2, textvariable=self.usb_choice_var, state="readonly", style="Dark.TCombobox", font=("Consolas", 9))
        self.usb_combo.pack(fill="x")
        self._btn(s2, "Attach to WSL", self.step_attach_usb, bg=BLUE, fg="#0d121a").pack(side="right", padx=14, pady=12)

        self.install_btn = self._step_card(
            steps_frame, "3", "Install AOS Lite onto iPad 6",
            "Downloads install.sh from your GitHub release, checks SHA-256, and opens the WSL installer.",
            "Install AOS Lite", self.step_install, btn_bg=ACCENT, btn_fg=ACCENT_DARK,
        )
        self._step_card(
            steps_frame, "4", "Boot / Wake Installed AOS Lite",
            "Put iPad 6 in DFU mode, then run 'orchard launch' in WSL to boot into AOS Lite.",
            "Boot from DFU", self.step_launch, btn_bg=CARD_ALT, btn_fg=TEXT,
        )

        # Quick links row
        links = tk.Frame(self.root, bg=BG)
        links.pack(fill="x", padx=20, pady=(4, 6))
        self._btn(links, "DFU Mode Guide", self.show_dfu_guide, bg=CARD_ALT, fg=TEXT).pack(side="left", padx=(0, 8))
        self._btn(links, "Open GitHub Release", self.open_release, bg=CARD_ALT, fg=TEXT).pack(side="left", padx=(0, 8))
        self._btn(links, "Open CLI Menu", self.open_cli_fallback, bg=CARD_ALT, fg=MUTED).pack(side="right")

        # Live Log
        log_frame = tk.Frame(self.root, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        log_frame.pack(fill="both", expand=True, padx=20, pady=(2, 16))
        tk.Label(log_frame, text="Activity Log", fg=MUTED, bg=CARD, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=12, pady=(6, 2))
        self.log_box = scrolledtext.ScrolledText(
            log_frame, height=7, bg=FIELD_BG, fg=TEXT, insertbackground=TEXT,
            relief="flat", font=("Consolas", 10), state="disabled", wrap="word",
        )
        self.log_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _status_pill(self, parent: tk.Widget, text: str) -> tk.Label:
        lbl = tk.Label(
            parent, text=text, bg=CARD, fg=MUTED, padx=12, pady=5,
            font=("Segoe UI", 9, "bold"), highlightthickness=1, highlightbackground=BORDER,
        )
        lbl.pack(side="left", padx=(0, 8))
        return lbl

    def _btn(self, parent: tk.Widget, text: str, cmd, bg: str = ACCENT, fg: str = ACCENT_DARK) -> tk.Button:
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
            relief="flat", padx=16, pady=7, cursor="hand2", font=("Segoe UI", 10, "bold"),
        )

    def _step_card(self, parent: tk.Widget, num: str, title: str, desc: str, btn_text: str, cmd, btn_bg: str, btn_fg: str) -> tk.Button:
        card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        card.pack(fill="x", pady=5)
        left = tk.Frame(card, bg=CARD)
        left.pack(side="left", fill="x", expand=True, padx=14, pady=10)
        tk.Label(left, text=f"Step {num}  ·  {title}", fg=TEXT, bg=CARD, font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(left, text=desc, fg=MUTED, bg=CARD, font=("Segoe UI", 9)).pack(anchor="w", pady=(1, 0))
        btn = self._btn(card, btn_text, cmd, bg=btn_bg, fg=btn_fg)
        btn.pack(side="right", padx=14, pady=10)
        return btn

    def log(self, msg: str) -> None:
        self.log_queue.put(msg)

    def _poll_log(self) -> None:
        if self._closing:
            return
        try:
            while True:
                msg = self.log_queue.get_nowait()
                self.log_box.configure(state="normal")
                self.log_box.insert("end", msg + "\n")
                self.log_box.see("end")
                self.log_box.configure(state="disabled")
        except queue.Empty:
            pass
        try:
            self.root.after(150, self._poll_log)
        except tk.TclError:
            pass

    def _save_device_target(self, _event=None) -> None:
        code = "j72b" if "j72b" in self.device_var.get() else "j71b"
        target = REPO_ROOT / "orchard.local.toml"
        target.write_text(f'device = "{code}"\n', encoding="utf-8")
        self.log(f'[config] Set orchard.local.toml -> device = "{code}"')

    def refresh_status(self) -> None:
        def _worker() -> None:
            distros = detect_wsl_distros()
            usbipd_exe = find_usbipd_exe()
            usb_devices: list[dict[str, str]] = []
            if usbipd_exe:
                try:
                    proc = subprocess.run([usbipd_exe, "list"], capture_output=True, text=True, timeout=6, creationflags=_NO_WINDOW)
                    usb_devices = parse_usbipd_list(proc.stdout)
                except Exception as exc:
                    self.log(f"[usb] Could not query usbipd list: {exc}")
            pnp_apple = detect_apple_pnp()

            def _apply() -> None:
                if distros:
                    self.pill_wsl.configure(text=f"WSL2: {distros[0]} (OK)", fg=ACCENT)
                else:
                    self.pill_wsl.configure(text="WSL2: Missing", fg=ERR)

                if usbipd_exe:
                    self.pill_usbipd.configure(text="usbipd: Installed (OK)", fg=ACCENT)
                else:
                    self.pill_usbipd.configure(text="usbipd: Click Step 1", fg=WARN)

                apple_usb = [d for d in usb_devices if d["is_apple"] == "1"]
                if apple_usb or pnp_apple:
                    label = apple_usb[0]["desc"] if apple_usb else pnp_apple[0]
                    self.pill_ipad.configure(text=f"iPad USB: {label[:28]}", fg=ACCENT)
                else:
                    self.pill_ipad.configure(text="iPad USB: Not plugged in", fg=WARN)

                self.devices = usb_devices
                labels = [
                    f"{'[APPLE] ' if d['is_apple'] == '1' else ''}{d['busid']}  {d['vidpid']}  {d['desc']}  ({d['state']})"
                    for d in usb_devices
                ]
                self.usb_combo["values"] = labels
                if labels:
                    apple_idx = next((i for i, d in enumerate(usb_devices) if d["is_apple"] == "1"), 0)
                    self.usb_combo.current(apple_idx)
                else:
                    self.usb_choice_var.set("No USB devices listed yet — run Step 1 first" if not usbipd_exe else "No connected USB devices found")

            self._safe_ui(_apply)

        self.log("[status] Checking WSL2, usbipd-win, and connected Apple USB devices…")
        threading.Thread(target=_worker, daemon=True).start()

    def step_setup_usb(self) -> None:
        if not shutil.which("winget") and not find_usbipd_exe():
            messagebox.showerror("winget Not Found", "Install usbipd-win manually from:\nhttps://github.com/dorssel/usbipd-win/releases")
            return
        self.log("[step 1] Opening Admin PowerShell to install usbipd-win & Apple DFU/Recovery auto-bind policies…")
        try:
            _run_elevated_ps1(build_setup_usb_ps1(), "aos-lite-usb-setup-")
        except Exception as exc:
            self.log(f"[error] Could not launch elevated setup: {exc}")
            messagebox.showerror("Setup Error", str(exc))

    def step_attach_usb(self) -> None:
        if not find_usbipd_exe():
            messagebox.showinfo("usbipd Needed", "Please run Step 1 (Setup USB) first.")
            return
        raw_full = self.usb_choice_var.get().strip()
        is_apple = raw_full.startswith("[APPLE] ")
        raw = raw_full.replace("[APPLE] ", "").strip()
        m = re.match(r"^([0-9]+-[0-9]+(?:\.[0-9]+)*)\s+", raw)
        if not m:
            messagebox.showwarning("Select Device", "Plug in your iPad 6, click Refresh Status, and pick it from the dropdown.")
            return
        try:
            busid = validate_busid(m.group(1))
        except ValueError as exc:
            messagebox.showerror("Invalid BUSID", str(exc))
            return
        if not is_apple:
            ok = messagebox.askyesno(
                "Non-Apple Device Selected",
                f"BUSID {busid} does not look like an Apple / DFU device:\n{raw}\n\n"
                "Attaching a mouse, keyboard, or Wi-Fi adapter will disconnect it from Windows!\n\nContinue anyway?",
                icon="warning",
            )
            if not ok:
                return
        self.log(f"[step 2] Binding and attaching BUSID {busid} to WSL (auto-attach)…")
        try:
            _run_elevated_ps1(build_attach_usb_ps1(busid), "aos-lite-usb-attach-")
        except Exception as exc:
            self.log(f"[error] Could not launch USB attach: {exc}")
            messagebox.showerror("Attach Error", str(exc))

    def step_install(self) -> None:
        if not detect_wsl_distros():
            messagebox.showerror("WSL2 Missing", "WSL2 is not installed. Run 'wsl --install' in Admin PowerShell and reboot.")
            return
        if not all((self.chk_backup.get(), self.chk_findmy.get(), self.chk_space.get(), self.chk_cable.get())):
            ok = messagebox.askyesno(
                "Checklist Incomplete",
                "Some safety checkboxes aren't ticked yet.\n\n"
                "Make sure you backed up your iPad, turned Find My OFF, freed 9+ GiB (Resize APFS), "
                "and are using a USB-A or 3rd-party USB-C to Lightning cable.\n\nContinue anyway?",
            )
            if not ok:
                return
        try:
            repo = validate_repo(self.repo_var.get())
            tag = validate_tag(self.tag_var.get())
        except ValueError as exc:
            messagebox.showerror("Invalid Release", str(exc))
            return

        self.install_btn.configure(state="disabled", text="Downloading…")
        self.log(f"[step 3] Downloading install.sh from {repo} ({tag}) and checking SHA-256…")

        def _worker() -> None:
            try:
                tmp_path, digest, verified = download_and_verify_installer(repo, tag)
            except Exception as exc:
                self.log(f"[error] Download/verification failed: {exc}")
                self._safe_ui(lambda: self.install_btn.configure(state="normal", text="Install AOS Lite"))
                self._safe_ui(lambda: messagebox.showerror("Download Failed", str(exc)))
                return

            def _confirm_and_run() -> None:
                self.install_btn.configure(state="normal", text="Install AOS Lite")
                if verified:
                    msg = f"Downloaded install.sh from {repo} ({tag}).\n\nSHA-256 VERIFIED:\n{digest}\n\nLaunch the interactive installer in WSL now?"
                    proceed = messagebox.askyesno("Ready to Install", msg)
                else:
                    msg = (
                        f"Downloaded install.sh from {repo} ({tag}).\n\n"
                        f"No .sha256 sidecar is published for tag '{tag}'.\n"
                        f"Downloaded SHA-256:\n{digest}\n\nRun this installer script in WSL now?"
                    )
                    proceed = messagebox.askyesno("Verify Installer Script", msg, icon="warning")
                if not proceed:
                    tmp_path.unlink(missing_ok=True)
                    self.log("[step 3] Cancelled by user.")
                    return
                wsl_script = windows_to_wsl_path(tmp_path)
                self.log(f"[step 3] Opening WSL installer ({wsl_script})…")
                launcher = (
                    "#!/usr/bin/env bash\n"
                    f"sh '{wsl_script}'\n"
                    "rc=$?\n"
                    f"rm -f -- '{wsl_script}'\n"
                    "echo\n"
                    "echo \"Finished (exit $rc). Press Enter to close.\"\n"
                    "read -r _\n"
                )
                _open_wsl_script(launcher, "aos-lite-run-")

            self._safe_ui(_confirm_and_run)

        threading.Thread(target=_worker, daemon=True).start()

    def step_launch(self) -> None:
        if not detect_wsl_distros():
            messagebox.showerror("WSL2 Missing", "WSL2 is not installed.")
            return
        self.show_dfu_guide(prompt_boot=True)

    def show_dfu_guide(self, prompt_boot: bool = False) -> None:
        text = (
            "iPad 6 (Home button) DFU Mode Steps:\n\n"
            "1. Connect iPad 6 to your PC with a USB-A to Lightning cable (or 3rd-party USB-C to Lightning).\n"
            "2. Hold BOTH the Top (Power) button and Home button for 8 seconds.\n"
            "3. Release the Top button, keep holding Home for ~8 more seconds.\n"
            "4. Screen must stay completely BLACK (no Apple logo or cable icon).\n"
            "   If you see a logo, unplug and try again."
        )
        if prompt_boot:
            if messagebox.askyesno("Put iPad 6 in DFU Mode", text + "\n\nStart 'orchard launch' in WSL now?"):
                self.log("[step 4] Launching 'orchard launch' inside WSL…")
                launcher = (
                    "#!/usr/bin/env bash\n"
                    'export PATH="$HOME/.local/bin:$PATH"\n'
                    "orchard launch\n"
                    "echo\n"
                    "echo 'Press Enter to close.'\n"
                    "read -r _\n"
                )
                _open_wsl_script(launcher, "aos-lite-boot-")
        else:
            messagebox.showinfo("iPad 6 DFU Mode Guide", text)

    def open_release(self) -> None:
        try:
            repo = validate_repo(self.repo_var.get())
            tag = validate_tag(self.tag_var.get())
            webbrowser.open(f"https://github.com/{repo}/releases/tag/{tag}")
        except ValueError as exc:
            messagebox.showerror("Invalid Release", str(exc))

    def open_cli_fallback(self) -> None:
        ps = str(REPO_ROOT / "install-ipad6-windows.ps1").replace("'", "''")
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                f"Start-Process powershell.exe -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File','{ps}')",
            ],
            creationflags=_NO_WINDOW,
        )


def main() -> int:
    enable_windows_dpi_awareness()
    root = tk.Tk()
    AOSLiteInstallerApp(root)
    root.deiconify()
    root.lift()
    root.attributes("-topmost", True)
    root.after(400, lambda: root.attributes("-topmost", False))
    root.focus_force()
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
