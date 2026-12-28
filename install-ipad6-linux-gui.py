#!/usr/bin/env python3
"""Universal graphical installer for AOS Lite on iPad 6 (j71b / j72b) for any Linux distro.

Works across Ubuntu, Debian, Linux Mint, Pop!_OS, Fedora, Arch, Manjaro, EndeavourOS,
openSUSE, Alpine, and headless Linux:
  1. GTK 3 GUI (pre-installed on most Linux desktops via python3-gi)
  2. Tkinter GUI fallback (if python3-tk is installed and GTK 3 is unavailable)
  3. Interactive terminal CLI fallback (if no GUI display/toolkit is available)

Run: ./Install-AOS-Lite-iPad6-Linux.sh   (or `python3 install-ipad6-linux-gui.py`)
Flags:
  --cli           Force interactive terminal mode
  --install-menu  Create ~/.local/share/applications/aos-lite-installer.desktop
  --self-check    Print detected Linux distro, USB status, and orchard path as JSON
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import queue
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import webbrowser

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_REPO = "georgesojan/aos-lite"
DEFAULT_TAG = "dev"
ORCHARD_INSTALL_URL = "https://github.com/OrchardLinux/tools/releases/latest/download/install.sh"
UDEV_RULE_PATH = "/etc/udev/rules.d/60-aos-lite-ipad.rules"

_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
_TAG_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_USER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9._-]{0,31}$")

_APPLE_PIDS = {
    "1227": "DFU Mode",
    "1281": "Recovery Mode",
    "1014": "Recovery/DFU",
    "4141": "Pongo/Checkm8",
    "4142": "Checkm8",
    "4144": "Checkm8",
    "4145": "Checkm8",
    "4146": "Checkm8",
}

_PKG_DEPS = {
    "apt": ["apt-get update", "apt-get install -y curl ca-certificates usbutils"],
    "dnf": ["dnf install -y curl ca-certificates usbutils"],
    "pacman": ["pacman -Sy --needed --noconfirm curl ca-certificates usbutils"],
    "zypper": ["zypper --non-interactive install curl ca-certificates usbutils"],
    "apk": ["apk add --no-cache curl ca-certificates usbutils eudev"],
}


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


def validate_installer_payload(data: bytes) -> None:
    if not data or not data.strip():
        raise ValueError("Downloaded install.sh is empty.")
    if not data.lstrip().startswith(b"#!"):
        raise ValueError("Downloaded install.sh does not look like a shell script (missing #!).")


def parse_os_release(text: str, available_bins: set[str] | None = None) -> dict[str, str]:
    """Parse /etc/os-release content and map it to a Linux package manager."""
    fields: dict[str, str] = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        fields[k.strip()] = v.strip().strip('"').strip("'")

    distro_id = fields.get("ID", "linux").lower()
    id_like = fields.get("ID_LIKE", "").lower()
    pretty = fields.get("PRETTY_NAME") or fields.get("NAME") or "Linux"
    tokens = set(distro_id.split()) | set(id_like.split())

    def _has(cmd: str) -> bool:
        if available_bins is not None:
            return cmd in available_bins
        return shutil.which(cmd) is not None

    pkg_mgr = "unknown"
    if tokens & {"debian", "ubuntu", "linuxmint", "pop", "elementary", "zorin", "kali", "raspbian"} or _has("apt-get"):
        pkg_mgr = "apt"
    elif tokens & {"fedora", "rhel", "centos", "rocky", "almalinux", "nobara"} or _has("dnf"):
        pkg_mgr = "dnf"
    elif tokens & {"arch", "manjaro", "endeavouros", "cachyos", "garuda", "artix"} or _has("pacman"):
        pkg_mgr = "pacman"
    elif tokens & {"opensuse", "opensuse-tumbleweed", "opensuse-leap", "suse", "sles"} or _has("zypper"):
        pkg_mgr = "zypper"
    elif tokens & {"alpine"} or _has("apk"):
        pkg_mgr = "apk"

    return {"id": distro_id, "id_like": id_like, "name": pretty, "pkg_manager": pkg_mgr}


def detect_linux_distro() -> dict[str, str]:
    os_release = Path("/etc/os-release")
    text = os_release.read_text(encoding="utf-8", errors="replace") if os_release.is_file() else ""
    return parse_os_release(text)


def build_deps_command(pkg_manager: str) -> list[str]:
    return list(_PKG_DEPS.get(pkg_manager, []))


def build_udev_rule(include_plugdev: bool = False) -> str:
    """Return a cross-distro udev rule granting active desktop user USB access to iPad DFU/Recovery/Pongo."""
    extra = ', GROUP="plugdev"' if include_plugdev else ""
    lines = [
        "# AOS Lite — non-root USB access for Apple DFU, Recovery, PongoOS, and iOS devices",
        'SUBSYSTEM=="usb", ATTR{idVendor}=="05ac", ATTR{idProduct}=="1227", MODE="0660"' + extra + ', TAG+="uaccess"',
        'SUBSYSTEM=="usb", ATTR{idVendor}=="05ac", ATTR{idProduct}=="1281", MODE="0660"' + extra + ', TAG+="uaccess"',
        'SUBSYSTEM=="usb", ATTR{idVendor}=="05ac", ATTR{idProduct}=="1014", MODE="0660"' + extra + ', TAG+="uaccess"',
        'SUBSYSTEM=="usb", ATTR{idVendor}=="05ac", ATTR{idProduct}=="414[12456]", MODE="0660"' + extra + ', TAG+="uaccess"',
        'SUBSYSTEM=="usb", ATTR{idVendor}=="05ac", ATTR{idProduct}=="12[9a][0-9a-f]", MODE="0660"' + extra + ', TAG+="uaccess"',
        'SUBSYSTEM=="usb", ATTR{idVendor}=="1209", ATTR{idProduct}=="316d", MODE="0660"' + extra + ', TAG+="uaccess"',
    ]
    return "\n".join(lines) + "\n"


def build_udev_setup_script(pkg_manager: str, username: str = "") -> str:
    """Generate a safe root script that installs base USB tools and writes the Apple udev rule."""
    if pkg_manager not in (*_PKG_DEPS.keys(), "unknown"):
        raise ValueError(f"Unsupported package manager: {pkg_manager}")
    safe_user = username if username and _USER_RE.fullmatch(username) else ""
    rule_base = build_udev_rule(include_plugdev=False)
    rule_plugdev = build_udev_rule(include_plugdev=True)

    lines = [
        "#!/bin/sh",
        "set -eu",
        "echo '==> Installing curl, CA certificates, and usbutils (if missing)...'",
    ]
    deps_cmds = build_deps_command(pkg_manager)
    if deps_cmds:
        for cmd in deps_cmds:
            lines.append(cmd)
    else:
        lines.append("echo 'Unknown package manager — please install curl, ca-certificates, and usbutils manually.'")

    lines.extend([
        f"echo '==> Writing {UDEV_RULE_PATH}...'",
        "mkdir -p /etc/udev/rules.d",
        "if getent group plugdev >/dev/null 2>&1; then",
        f"  cat <<'EOF' > {UDEV_RULE_PATH}",
        rule_plugdev.rstrip("\n"),
        "EOF",
    ])
    if safe_user:
        q_user = shlex.quote(safe_user)
        lines.extend([
            f"  if command -v usermod >/dev/null 2>&1; then",
            f"    usermod -aG plugdev {q_user} || true",
            f"    echo 'Added {safe_user} to plugdev group (log out & back in if needed).'",
            "  fi",
        ])
    lines.extend([
        "else",
        f"  cat <<'EOF' > {UDEV_RULE_PATH}",
        rule_base.rstrip("\n"),
        "EOF",
        "fi",
        f"chmod 0644 {UDEV_RULE_PATH}",
        "if command -v udevadm >/dev/null 2>&1; then",
        "  udevadm control --reload-rules && udevadm trigger --subsystem-match=usb || true",
        "fi",
        "echo '==> Done! Unplug and replug your iPad 6 if it is already connected.'",
    ])
    return "\n".join(lines) + "\n"


def check_udev_configured(rules_dir: Path = Path("/etc/udev/rules.d")) -> bool:
    if not rules_dir.is_dir():
        return False
    try:
        for entry in rules_dir.glob("*.rules"):
            text = entry.read_text(encoding="utf-8", errors="ignore").lower()
            if "05ac" in text and ("1227" in text or "uaccess" in text or "plugdev" in text):
                return True
    except OSError:
        return False
    return False


def parse_lsusb_apple(text: str) -> list[dict[str, str]]:
    """Extract Apple / DFU / Recovery / PongoOS USB devices from `lsusb` output."""
    found: list[dict[str, str]] = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        m = re.search(r"ID\s+([0-9a-fA-F]{4}):([0-9a-fA-F]{4})\s*(.*)", line)
        if not m:
            continue
        vid, pid, desc = m.group(1).lower(), m.group(2).lower(), m.group(3).strip()
        if vid == "05ac":
            mode = _APPLE_PIDS.get(pid, "Normal/iPadOS" if pid.startswith(("129", "12a")) else "Apple USB")
        elif vid == "1209" and pid == "316d":
            mode = "PongoOS"
        else:
            continue
        found.append({"vidpid": f"{vid}:{pid}", "mode": mode, "desc": desc or mode, "raw": line})
    return found


def detect_apple_usb() -> list[dict[str, str]]:
    if not shutil.which("lsusb"):
        return []
    try:
        proc = subprocess.run(["lsusb"], capture_output=True, text=True, timeout=6, check=False)
        return parse_lsusb_apple(proc.stdout)
    except Exception:
        return []


def detect_orchard_cli() -> str | None:
    found = shutil.which("orchard")
    if found:
        return found
    local_bin = Path.home() / ".local" / "bin" / "orchard"
    return str(local_bin) if local_bin.is_file() else None


def save_device_target(code: str, root: Path = REPO_ROOT) -> Path:
    if code not in ("j71b", "j72b"):
        raise ValueError("Device target must be 'j71b' or 'j72b'.")
    target = root / "orchard.local.toml"
    target.write_text(f'device = "{code}"\n', encoding="utf-8")
    return target


def _desktop_exec_quote(arg: str) -> str:
    """Quote a path/argument per the freedesktop Desktop Entry Exec spec."""
    escaped = arg.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")
    return f'"{escaped}"'


def build_desktop_entry(repo_root: Path = REPO_ROOT) -> str:
    launcher = (repo_root / "Install-AOS-Lite-iPad6-Linux.sh").resolve()
    quoted = _desktop_exec_quote(str(launcher))
    icon = repo_root / "boot" / "artwork" / "aos-lite-logo.svg"
    icon_line = str(icon.resolve()) if icon.is_file() else "tablet"
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.0",
        "Name=AOS Lite iPad 6 Installer",
        "Comment=Install, flash, and boot AOS Lite on iPad 6 (j71b / j72b)",
        f"Exec=bash {quoted}",
        f"Icon={icon_line}",
        "Terminal=false",
        "Categories=Utility;System;",
        "Keywords=ipad;aos;flash;orchard;dfu;",
    ]) + "\n"


def install_desktop_menu_entry(repo_root: Path = REPO_ROOT) -> Path:
    apps_dir = Path.home() / ".local" / "share" / "applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    out = apps_dir / "aos-lite-installer.desktop"
    out.write_text(build_desktop_entry(repo_root), encoding="utf-8")
    os.chmod(out, 0o644)
    return out


def download_and_verify_script(url: str) -> tuple[Path, str, bool]:
    """Download a shell script to a temp file and verify .sha256 if published."""
    req = urllib.request.Request(url, headers={"User-Agent": "AOS-Lite-Linux-Installer/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = resp.read(2 * 1024 * 1024)
    validate_installer_payload(data)
    actual = hashlib.sha256(data).hexdigest()

    verified = False
    try:
        sreq = urllib.request.Request(url + ".sha256", headers={"User-Agent": "AOS-Lite-Linux-Installer/1.0"})
        with urllib.request.urlopen(sreq, timeout=10) as sresp:
            stext = sresp.read(4096).decode("utf-8", errors="replace").strip()
        expected = stext.split()[0].lower() if stext else ""
        if not _SHA256_RE.fullmatch(expected):
            raise ValueError("Published .sha256 sidecar has an invalid format.")
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch! Expected {expected[:12]}..., got {actual[:12]}...")
        verified = True
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise ValueError(f"Could not fetch .sha256 sidecar (HTTP {exc.code}).") from exc

    fd, tmp_name = tempfile.mkstemp(prefix="aos-lite-linux-", suffix=".sh")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data.replace(b"\r\n", b"\n"))
    os.chmod(tmp_name, 0o700)
    return Path(tmp_name), actual, verified


def build_terminal_argv(title: str, wrapped_cmd: str, available_bins: set[str] | None = None) -> list[str] | None:
    """Return argv for the first supported Linux terminal emulator."""
    def _has(name: str) -> bool:
        if available_bins is not None:
            return name in available_bins
        return shutil.which(name) is not None

    candidates = [
        ("gnome-terminal", ["gnome-terminal", f"--title={title}", "--", "bash", "-c", wrapped_cmd]),
        ("kgx", ["kgx", "--title", title, "--", "bash", "-c", wrapped_cmd]),
        ("ptyxis", ["ptyxis", "--title", title, "--", "bash", "-c", wrapped_cmd]),
        ("konsole", ["konsole", "-p", f"tabtitle={title}", "-e", "bash", "-c", wrapped_cmd]),
        ("xfce4-terminal", ["xfce4-terminal", f"--title={title}", "-e", f"bash -c {shlex.quote(wrapped_cmd)}"]),
        ("mate-terminal", ["mate-terminal", f"--title={title}", "--", "bash", "-c", wrapped_cmd]),
        ("tilix", ["tilix", f"--title={title}", "-e", "bash", "-c", wrapped_cmd]),
        ("kitty", ["kitty", "--title", title, "bash", "-c", wrapped_cmd]),
        ("alacritty", ["alacritty", "--title", title, "-e", "bash", "-c", wrapped_cmd]),
        ("foot", ["foot", "--title", title, "bash", "-c", wrapped_cmd]),
        ("xterm", ["xterm", "-title", title, "-e", "bash", "-c", wrapped_cmd]),
        ("x-terminal-emulator", ["x-terminal-emulator", "-e", "bash", "-c", wrapped_cmd]),
    ]
    for name, argv in candidates:
        if _has(name):
            return argv
    return None


def launch_in_terminal(title: str, shell_cmd: str) -> bool:
    wrapped = (
        f"{shell_cmd}; rc=$?; echo ''; "
        "if [ \"$rc\" -eq 0 ]; then echo 'DONE!'; else echo \"Exited with code $rc.\"; fi; "
        "read -rp 'Press Enter to close...' _"
    )
    argv = build_terminal_argv(title, wrapped)
    if argv:
        subprocess.Popen(argv, start_new_session=True)
        return True
    subprocess.run(["bash", "-c", wrapped], check=False)
    return False


def _write_temp_script(content: str, prefix: str) -> Path:
    fd, tmp_name = tempfile.mkstemp(prefix=prefix, suffix=".sh")
    with os.fdopen(fd, "wb") as fh:
        fh.write(content.replace("\r\n", "\n").encode("utf-8"))
    os.chmod(tmp_name, 0o700)
    return Path(tmp_name)


def collect_status() -> dict[str, object]:
    distro = detect_linux_distro()
    apple = detect_apple_usb()
    orchard = detect_orchard_cli()
    udev_ok = check_udev_configured()
    return {
        "distro": distro,
        "apple_usb": apple,
        "orchard": orchard,
        "udev_ok": udev_ok,
        "has_lsusb": shutil.which("lsusb") is not None,
        "has_pkexec": shutil.which("pkexec") is not None,
    }


def _run_udev_setup_cmd(pkg_manager: str) -> tuple[str, Path]:
    username = os.environ.get("USER") or os.environ.get("LOGNAME") or ""
    script_path = _write_temp_script(build_udev_setup_script(pkg_manager, username), "aos-lite-udev-")
    q = shlex.quote(str(script_path))
    if os.geteuid() == 0:
        cmd = f"sh {q}; rm -f -- {q}"
    elif shutil.which("pkexec"):
        cmd = f"pkexec sh {q}; rc=$?; rm -f -- {q}; exit $rc"
    else:
        cmd = f"sudo sh {q}; rc=$?; rm -f -- {q}; exit $rc"
    return cmd, script_path


def run_cli() -> int:
    status = collect_status()
    distro = status["distro"]
    apple = status["apple_usb"]
    orchard = status["orchard"]
    print("=====================================================")
    print("  AOS Lite — Universal Linux Installer for iPad 6")
    print("=====================================================")
    print(f"Linux distro : {distro['name']} ({distro['pkg_manager']})")
    print(f"USB rules    : {'OK' if status['udev_ok'] else 'Not configured (run Option 1)'}")
    print(f"orchard CLI  : {orchard or 'Not installed (run Option 2)'}")
    print(f"Apple USB    : {len(apple)} device(s) detected")
    for dev in apple:
        print(f"  - {dev['vidpid']} [{dev['mode']}] {dev['desc']}")
    print()
    print("  1) Setup USB udev rules & tools (curl, usbutils)")
    print("  2) Install / Update Orchard CLI")
    print(f"  3) Download & Install AOS Lite ({DEFAULT_REPO} @ {DEFAULT_TAG})")
    print("  4) Boot Installed AOS Lite from DFU (orchard launch)")
    print("  5) Add AOS Lite Installer to desktop App Menu")
    print("  q) Quit")
    print()
    choice = input("Choose [1-5/q]: ").strip().lower()
    if choice == "1":
        cmd, _tmp = _run_udev_setup_cmd(distro["pkg_manager"])
        return subprocess.call(["sh", "-c", cmd])
    if choice == "2":
        path, digest, ok = download_and_verify_script(ORCHARD_INSTALL_URL)
        print(f"SHA-256 ({'verified' if ok else 'no .sha256 sidecar'}): {digest}")
        try:
            if ok or input("Run downloaded Orchard installer? [y/N]: ").strip().lower() in ("y", "yes"):
                return subprocess.call(["sh", str(path)])
            return 1
        finally:
            path.unlink(missing_ok=True)
    if choice == "3":
        repo_in = input(f"GitHub repo [{DEFAULT_REPO}]: ").strip() or DEFAULT_REPO
        tag_in = input(f"Release tag [{DEFAULT_TAG}]: ").strip() or DEFAULT_TAG
        repo = validate_repo(repo_in)
        tag = validate_tag(tag_in)
        url = f"https://github.com/{repo}/releases/download/{tag}/install.sh"
        path, digest, ok = download_and_verify_script(url)
        print(f"SHA-256 ({'verified' if ok else 'no .sha256 sidecar'}): {digest}")
        try:
            if ok or input("Run downloaded AOS Lite installer? [y/N]: ").strip().lower() in ("y", "yes"):
                return subprocess.call(["sh", str(path)])
            return 1
        finally:
            path.unlink(missing_ok=True)
    if choice == "4":
        return subprocess.call(["bash", "-lc", 'export PATH="$HOME/.local/bin:$PATH"; orchard launch'])
    if choice == "5":
        out = install_desktop_menu_entry()
        print(f"Created menu launcher: {out}")
        return 0
    return 0


# ---------------------------------------------------------------------------
# Backend 1: GTK 3 (pre-installed on Ubuntu, Debian, Mint, Fedora, Arch, etc.)
# ---------------------------------------------------------------------------

_GTK_CSS = b"""
window { background: #11161f; color: #f1f5f9; }
label { color: #f1f5f9; }
.muted { color: #b8c7db; font-size: 12px; }
.warn { color: #ffcb6b; font-weight: 700; }
.ok { color: #a6d870; font-weight: 700; }
.err { color: #ff7b93; font-weight: 700; }
.card {
  background: #1a2230;
  border: 1px solid #384862;
  border-radius: 12px;
  padding: 12px;
}
.pill {
  background: #1a2230;
  border: 1px solid #384862;
  border-radius: 99px;
  padding: 4px 12px;
  font-weight: 700;
  font-size: 12px;
}
.pill-ok { color: #a6d870; border-color: #4f7736; }
.pill-warn { color: #ffcb6b; border-color: #806732; }
.pill-err { color: #ff7b93; border-color: #7d3849; }
entry, combobox button {
  background: #0d121a;
  color: #f1f5f9;
  border: 1px solid #384862;
  border-radius: 8px;
}
button.primary {
  background: #a6d870;
  color: #0f170c;
  font-weight: 700;
  border-radius: 8px;
  padding: 8px 16px;
}
button.blue {
  background: #82aaff;
  color: #0d121a;
  font-weight: 700;
  border-radius: 8px;
  padding: 8px 16px;
}
button.ghost {
  background: #263144;
  color: #f1f5f9;
  font-weight: 600;
  border: 1px solid #384862;
  border-radius: 8px;
  padding: 7px 14px;
}
textview, textview text {
  background: #0d121a;
  color: #e6edf5;
  font-family: monospace;
  font-size: 12px;
}
"""


def run_gtk_gui() -> int:
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    provider = Gtk.CssProvider()
    provider.load_from_data(_GTK_CSS)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )

    class InstallerWindow(Gtk.Window):
        def __init__(self) -> None:
            super().__init__(title="AOS Lite — Linux Installer for iPad 6")
            self.set_default_size(840, 740)
            self.set_border_width(16)
            self.connect("destroy", self._on_destroy)
            self._closing = False
            self._distro = detect_linux_distro()

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            self.add(root)

            hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            title = Gtk.Label(xalign=0)
            title.set_markup("<span size='x-large' weight='bold'>AOS Lite · Linux Installer for iPad 6</span>")
            sub = Gtk.Label(
                label=f"Works on any Linux distro — detected {self._distro['name']}",
                xalign=0,
            )
            sub.get_style_context().add_class("muted")
            tbox.pack_start(title, False, False, 0)
            tbox.pack_start(sub, False, False, 0)
            hdr.pack_start(tbox, True, True, 0)

            b_ref = Gtk.Button(label="Refresh Status")
            b_ref.get_style_context().add_class("ghost")
            b_ref.connect("clicked", lambda *_: self.refresh_status())
            hdr.pack_end(b_ref, False, False, 0)
            root.pack_start(hdr, False, False, 0)

            pills = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.pill_distro = self._make_pill(pills, f"Distro: {self._distro['pkg_manager']}")
            self.pill_udev = self._make_pill(pills, "USB rules: checking…")
            self.pill_orchard = self._make_pill(pills, "Orchard CLI: checking…")
            self.pill_usb = self._make_pill(pills, "iPad 6 USB: checking…")
            root.pack_start(pills, False, False, 0)

            cfg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            cfg.get_style_context().add_class("card")
            rbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            rlbl = Gtk.Label(label="GitHub Repo", xalign=0)
            rlbl.get_style_context().add_class("muted")
            self.repo_entry = Gtk.Entry()
            self.repo_entry.set_text(DEFAULT_REPO)
            rbox.pack_start(rlbl, False, False, 0)
            rbox.pack_start(self.repo_entry, False, False, 0)
            cfg.pack_start(rbox, True, True, 0)

            tbox2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            tlbl = Gtk.Label(label="Tag", xalign=0)
            tlbl.get_style_context().add_class("muted")
            self.tag_combo = Gtk.ComboBoxText.new_with_entry()
            for t in ("dev", "nightly", "v0.6.2"):
                self.tag_combo.append_text(t)
            self.tag_combo.get_child().set_text(DEFAULT_TAG)
            tbox2.pack_start(tlbl, False, False, 0)
            tbox2.pack_start(self.tag_combo, False, False, 0)
            cfg.pack_start(tbox2, False, False, 0)

            dbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            dlbl = Gtk.Label(label="iPad 6 Model", xalign=0)
            dlbl.get_style_context().add_class("muted")
            self.dev_combo = Gtk.ComboBoxText()
            self.dev_combo.append_text("j71b (iPad 6 Wi-Fi)")
            self.dev_combo.append_text("j72b (iPad 6 Cellular)")
            self.dev_combo.set_active(0)
            self.dev_combo.connect("changed", self._on_device_changed)
            dbox.pack_start(dlbl, False, False, 0)
            dbox.pack_start(self.dev_combo, False, False, 0)
            cfg.pack_start(dbox, False, False, 0)
            root.pack_start(cfg, False, False, 0)

            chk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            chk.get_style_context().add_class("card")
            clbl = Gtk.Label(label="Before Flashing Checklist  (tick all 4 before Step 3)", xalign=0)
            clbl.get_style_context().add_class("warn")
            chk.pack_start(clbl, False, False, 0)
            grid = Gtk.Grid(column_spacing=18, row_spacing=4)
            self.chk_backup = Gtk.CheckButton(label="Backed up important iPad data")
            self.chk_findmy = Gtk.CheckButton(label="Find My / Activation Lock is OFF")
            self.chk_space = Gtk.CheckButton(label="9+ GiB free (Resize APFS on iPadOS)")
            self.chk_cable = Gtk.CheckButton(label="USB-A or 3rd-party USB-C to Lightning")
            grid.attach(self.chk_backup, 0, 0, 1, 1)
            grid.attach(self.chk_findmy, 1, 0, 1, 1)
            grid.attach(self.chk_space, 0, 1, 1, 1)
            grid.attach(self.chk_cable, 1, 1, 1, 1)
            chk.pack_start(grid, False, False, 0)
            root.pack_start(chk, False, False, 0)

            card1, self.btn_udev = self._make_step(
                "Step 1 · Setup USB Rules & Tools",
                f"Installs curl/usbutils via {self._distro['pkg_manager']} and adds udev rule for non-root iPad DFU flashing.",
                "Setup USB Rules", "blue", self.on_setup_udev,
            )
            card2, self.btn_orchard = self._make_step(
                "Step 2 · Install / Update Orchard CLI",
                "Downloads OrchardLinux/tools installer (verifies SHA-256 or asks before running).",
                "Setup Orchard", "blue", self.on_install_orchard,
            )
            card3, self.btn_flash = self._make_step(
                "Step 3 · Install AOS Lite onto iPad 6",
                "Downloads install.sh from your GitHub release, checks SHA-256, and opens terminal.",
                "Install AOS Lite", "primary", self.on_flash_ipad,
            )
            card4, _btn_boot = self._make_step(
                "Step 4 · Boot / Wake Installed AOS Lite",
                "Put iPad 6 into DFU mode (black screen), then run 'orchard launch'.",
                "Boot from DFU", "ghost", self.on_boot_dfu,
            )
            for c in (card1, card2, card3, card4):
                root.pack_start(c, False, False, 0)

            links = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            for label, cb in (
                ("DFU Mode Guide", lambda *_: self.show_dfu_guide()),
                ("Open GitHub Release", lambda *_: self.on_open_release()),
                ("Add to App Menu", lambda *_: self.on_add_menu()),
            ):
                b = Gtk.Button(label=label)
                b.get_style_context().add_class("ghost")
                b.connect("clicked", cb)
                links.pack_start(b, False, False, 0)
            root.pack_start(links, False, False, 0)

            log_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            log_card.get_style_context().add_class("card")
            llbl = Gtk.Label(label="Activity Log", xalign=0)
            llbl.get_style_context().add_class("muted")
            log_card.pack_start(llbl, False, False, 0)
            sw = Gtk.ScrolledWindow()
            sw.set_min_content_height(120)
            self.log_view = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
            self.log_buf = self.log_view.get_buffer()
            sw.add(self.log_view)
            log_card.pack_start(sw, True, True, 0)
            root.pack_start(log_card, True, True, 0)

            self.refresh_status()

        def _on_destroy(self, *_args) -> None:
            self._closing = True
            Gtk.main_quit()

        def _make_pill(self, parent, text: str):
            lbl = Gtk.Label(label=text)
            lbl.get_style_context().add_class("pill")
            parent.pack_start(lbl, False, False, 0)
            return lbl

        def _set_pill(self, lbl, text: str, state: str) -> None:
            ctx = lbl.get_style_context()
            for cls in ("pill-ok", "pill-warn", "pill-err"):
                ctx.remove_class(cls)
            if state in ("ok", "warn", "err"):
                ctx.add_class(f"pill-{state}")
            lbl.set_text(text)

        def _make_step(self, title: str, desc: str, btn_label: str, btn_class: str, handler):
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            card.get_style_context().add_class("card")
            left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            t = Gtk.Label(xalign=0)
            t.set_markup(f"<b>{GLib.markup_escape_text(title)}</b>")
            d = Gtk.Label(label=desc, xalign=0)
            d.get_style_context().add_class("muted")
            d.set_line_wrap(True)
            left.pack_start(t, False, False, 0)
            left.pack_start(d, False, False, 0)
            btn = Gtk.Button(label=btn_label)
            btn.get_style_context().add_class(btn_class)
            btn.connect("clicked", handler)
            card.pack_start(left, True, True, 0)
            card.pack_end(btn, False, False, 0)
            return card, btn

        def log(self, msg: str) -> None:
            def _append():
                if self._closing:
                    return False
                end = self.log_buf.get_end_iter()
                self.log_buf.insert(end, msg + "\n")
                self.log_view.scroll_mark_onscreen(self.log_buf.get_insert())
                return False
            GLib.idle_add(_append)

        def _on_device_changed(self, _combo) -> None:
            code = "j72b" if "j72b" in (self.dev_combo.get_active_text() or "") else "j71b"
            try:
                save_device_target(code)
                self.log(f'[config] Set orchard.local.toml -> device = "{code}"')
            except Exception as exc:
                self.log(f"[error] Could not write orchard.local.toml: {exc}")

        def refresh_status(self) -> None:
            def _worker():
                st = collect_status()
                def _apply():
                    if self._closing:
                        return False
                    self._distro = st["distro"]
                    self._set_pill(self.pill_distro, f"Distro: {self._distro['pkg_manager']}", "ok" if self._distro["pkg_manager"] != "unknown" else "warn")
                    self._set_pill(self.pill_udev, "USB rules: OK" if st["udev_ok"] else "USB rules: Step 1", "ok" if st["udev_ok"] else "warn")
                    self._set_pill(self.pill_orchard, "Orchard: OK" if st["orchard"] else "Orchard: Step 2", "ok" if st["orchard"] else "warn")
                    apple = st["apple_usb"]
                    if not st["has_lsusb"]:
                        self._set_pill(self.pill_usb, "iPad USB: install usbutils", "warn")
                    elif apple:
                        self._set_pill(self.pill_usb, f"iPad USB: {apple[0]['mode']}", "ok")
                    else:
                        self._set_pill(self.pill_usb, "iPad USB: Not plugged in", "warn")
                    self.log(f"[status] {self._distro['name']} | udev={'ok' if st['udev_ok'] else 'missing'} | orchard={'ok' if st['orchard'] else 'missing'} | apple_usb={len(apple)}")
                    return False
                GLib.idle_add(_apply)
            threading.Thread(target=_worker, daemon=True).start()

        def _confirm(self, title: str, message: str, warning: bool = False) -> bool:
            dlg = Gtk.MessageDialog(
                transient_for=self, flags=0,
                message_type=Gtk.MessageType.WARNING if warning else Gtk.MessageType.QUESTION,
                buttons=Gtk.ButtonsType.YES_NO, text=title,
            )
            dlg.format_secondary_text(message)
            resp = dlg.run()
            dlg.destroy()
            return resp == Gtk.ResponseType.YES

        def _error(self, title: str, message: str) -> None:
            dlg = Gtk.MessageDialog(transient_for=self, flags=0, message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.OK, text=title)
            dlg.format_secondary_text(message)
            dlg.run()
            dlg.destroy()

        def _download_and_run(self, label: str, url: str, btn, idle_text: str) -> None:
            btn.set_sensitive(False)
            btn.set_label("Downloading…")
            self.log(f"[download] Fetching {url}…")

            def _worker():
                try:
                    tmp_path, digest, verified = download_and_verify_script(url)
                except Exception as exc:
                    self.log(f"[error] {exc}")
                    def _err():
                        if not self._closing:
                            btn.set_sensitive(True)
                            btn.set_label(idle_text)
                            self._error("Download Failed", str(exc))
                        return False
                    GLib.idle_add(_err)
                    return

                def _prompt():
                    if self._closing:
                        tmp_path.unlink(missing_ok=True)
                        return False
                    btn.set_sensitive(True)
                    btn.set_label(idle_text)
                    msg = (
                        f"SHA-256 VERIFIED:\n{digest}\n\nLaunch {label} in terminal now?"
                        if verified
                        else f"No .sha256 sidecar published.\nDownloaded SHA-256:\n{digest}\n\nRun {label} in terminal now?"
                    )
                    if not self._confirm(label, msg, warning=not verified):
                        tmp_path.unlink(missing_ok=True)
                        self.log(f"[cancelled] {label}")
                        return False
                    q = shlex.quote(str(tmp_path))
                    launch_in_terminal(label, f"sh {q}; rc=$?; rm -f -- {q}; exit $rc")
                    return False

                GLib.idle_add(_prompt)

            threading.Thread(target=_worker, daemon=True).start()

        def on_setup_udev(self, _btn) -> None:
            if not self._confirm(
                "Setup USB Rules & Tools",
                f"This will ask for your password ({'pkexec' if shutil.which('pkexec') else 'sudo'}) to:\n"
                f"• Install curl, ca-certificates, usbutils (via {self._distro['pkg_manager']})\n"
                f"• Write {UDEV_RULE_PATH} so iPad DFU flashing works without running Orchard as root\n\nContinue?",
            ):
                return
            cmd, _tmp = _run_udev_setup_cmd(self._distro["pkg_manager"])
            self.log("[step 1] Launching USB rules & tools setup in terminal…")
            launch_in_terminal("AOS Lite USB Setup", cmd)

        def on_install_orchard(self, _btn) -> None:
            self._download_and_run("Install Orchard CLI", ORCHARD_INSTALL_URL, self.btn_orchard, "Setup Orchard")

        def on_flash_ipad(self, _btn) -> None:
            if not all(c.get_active() for c in (self.chk_backup, self.chk_findmy, self.chk_space, self.chk_cable)):
                if not self._confirm(
                    "Checklist Incomplete",
                    "Some safety boxes are unchecked. Make sure you backed up your iPad, turned Find My OFF, "
                    "freed 9+ GiB (Resize APFS), and are using a USB-A or 3rd-party USB-C to Lightning cable.\n\nContinue anyway?",
                    warning=True,
                ):
                    return
            try:
                repo = validate_repo(self.repo_entry.get_text())
                tag = validate_tag(self.tag_combo.get_child().get_text())
            except ValueError as exc:
                self._error("Invalid Release", str(exc))
                return
            url = f"https://github.com/{repo}/releases/download/{tag}/install.sh"
            self._download_and_run(f"Install AOS Lite ({tag})", url, self.btn_flash, "Install AOS Lite")

        def show_dfu_guide(self) -> None:
            dlg = Gtk.MessageDialog(transient_for=self, flags=0, message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.OK, text="iPad 6 DFU Mode Guide")
            dlg.format_secondary_text(
                "1. Connect iPad 6 using a USB-A or 3rd-party USB-C to Lightning cable.\n"
                "2. Hold Top (Power) + Home for 8 seconds.\n"
                "3. Release Top, keep holding Home for ~8 more seconds.\n"
                "4. Screen must stay completely BLACK (no Apple logo or cable icon)."
            )
            dlg.run()
            dlg.destroy()

        def on_boot_dfu(self, _btn) -> None:
            if self._confirm("Boot AOS Lite from DFU", "Put your iPad 6 into DFU mode (black screen) first.\n\nRun 'orchard launch' now?"):
                launch_in_terminal("Boot AOS Lite", 'export PATH="$HOME/.local/bin:$PATH"; orchard launch')

        def on_open_release(self) -> None:
            try:
                repo = validate_repo(self.repo_entry.get_text())
                tag = validate_tag(self.tag_combo.get_child().get_text())
                webbrowser.open(f"https://github.com/{repo}/releases/tag/{tag}")
            except ValueError as exc:
                self._error("Invalid Release", str(exc))

        def on_add_menu(self) -> None:
            try:
                out = install_desktop_menu_entry()
                self.log(f"[menu] Installed app menu entry: {out}")
            except Exception as exc:
                self._error("Menu Shortcut Error", str(exc))

    win = InstallerWindow()
    win.show_all()
    Gtk.main()
    return 0


# ---------------------------------------------------------------------------
# Backend 2: Tkinter fallback (when python3-gi / GTK 3 is not installed)
# ---------------------------------------------------------------------------

def run_tk_gui() -> int:
    import tkinter as tk
    from tkinter import messagebox, scrolledtext, ttk

    BG, CARD, CARD_ALT, BORDER = "#11161f", "#1a2230", "#263144", "#384862"
    TEXT, MUTED, FIELD_BG, ACCENT, ACCENT_DARK = "#f1f5f9", "#b8c7db", "#0d121a", "#a6d870", "#0f170c"
    BLUE, WARN = "#82aaff", "#ffcb6b"

    class TkInstaller:
        def __init__(self, root: tk.Tk) -> None:
            self.root = root
            self.root.title("AOS Lite — Linux Installer for iPad 6")
            self.root.geometry("860x740")
            self.root.configure(bg=BG)
            self._closing = False
            self._distro = detect_linux_distro()
            self.log_q: queue.Queue[str] = queue.Queue()
            self.root.protocol("WM_DELETE_WINDOW", self._close)

            self.repo_var = tk.StringVar(value=DEFAULT_REPO)
            self.tag_var = tk.StringVar(value=DEFAULT_TAG)
            self.dev_var = tk.StringVar(value="j71b (iPad 6 Wi-Fi)")
            self.chk = [tk.BooleanVar(value=False) for _ in range(4)]

            style = ttk.Style(root)
            try:
                style.theme_use("clam")
            except tk.TclError:
                pass
            style.configure("Dark.TCombobox", fieldbackground=FIELD_BG, background=CARD_ALT, foreground=TEXT, arrowcolor=TEXT)

            hdr = tk.Frame(root, bg=BG)
            hdr.pack(fill="x", padx=18, pady=(14, 8))
            tb = tk.Frame(hdr, bg=BG)
            tb.pack(side="left", fill="x", expand=True)
            tk.Label(tb, text="AOS Lite · Linux Installer for iPad 6", fg=TEXT, bg=BG, font=("Sans", 15, "bold")).pack(anchor="w")
            tk.Label(tb, text=f"Universal Linux installer — detected {self._distro['name']}", fg=MUTED, bg=BG, font=("Sans", 9)).pack(anchor="w")
            tk.Button(hdr, text="Refresh Status", command=self.refresh, bg=CARD_ALT, fg=TEXT, relief="flat", padx=12, pady=6).pack(side="right")

            pills = tk.Frame(root, bg=BG)
            pills.pack(fill="x", padx=18, pady=(0, 8))
            self.p_udev = self._pill(pills, "USB rules: …")
            self.p_orch = self._pill(pills, "Orchard: …")
            self.p_usb = self._pill(pills, "iPad USB: …")

            cfg = tk.Frame(root, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
            cfg.pack(fill="x", padx=18, pady=(0, 8))
            inner = tk.Frame(cfg, bg=CARD)
            inner.pack(fill="x", padx=12, pady=8)
            tk.Label(inner, text="GitHub Repo", fg=MUTED, bg=CARD).grid(row=0, column=0, sticky="w")
            tk.Entry(inner, textvariable=self.repo_var, bg=FIELD_BG, fg=TEXT, insertbackground=TEXT, relief="flat", width=28).grid(row=1, column=0, sticky="we", padx=(0, 10), ipady=4)
            tk.Label(inner, text="Tag", fg=MUTED, bg=CARD).grid(row=0, column=1, sticky="w")
            ttk.Combobox(inner, textvariable=self.tag_var, values=("dev", "nightly", "v0.6.2"), width=12, style="Dark.TCombobox").grid(row=1, column=1, padx=(0, 10))
            tk.Label(inner, text="iPad 6 Model", fg=MUTED, bg=CARD).grid(row=0, column=2, sticky="w")
            db = ttk.Combobox(inner, textvariable=self.dev_var, values=("j71b (iPad 6 Wi-Fi)", "j72b (iPad 6 Cellular)"), state="readonly", width=20, style="Dark.TCombobox")
            db.grid(row=1, column=2)
            db.bind("<<ComboboxSelected>>", self._on_dev)
            inner.columnconfigure(0, weight=1)

            cbox = tk.Frame(root, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
            cbox.pack(fill="x", padx=18, pady=(0, 8))
            tk.Label(cbox, text="Before Flashing Checklist", fg=WARN, bg=CARD, font=("Sans", 10, "bold")).pack(anchor="w", padx=12, pady=(6, 2))
            cg = tk.Frame(cbox, bg=CARD)
            cg.pack(fill="x", padx=8, pady=(0, 6))
            for i, text in enumerate((
                "Backed up important iPad data",
                "Find My / Activation Lock is OFF",
                "9+ GiB free (Resize APFS)",
                "USB-A or 3rd-party USB-C to Lightning",
            )):
                tk.Checkbutton(cg, text=text, variable=self.chk[i], bg=CARD, fg=TEXT, selectcolor=FIELD_BG, activebackground=CARD, activeforeground=TEXT).grid(row=i // 2, column=i % 2, sticky="w", padx=8, pady=2)

            self._step(root, "Step 1 · Setup USB Rules & Tools", f"Installs curl/usbutils via {self._distro['pkg_manager']} and writes Apple DFU udev rule.", "Setup USB Rules", BLUE, "#0d121a", self.on_udev)
            self.btn_orch = self._step(root, "Step 2 · Install / Update Orchard CLI", "Downloads OrchardLinux/tools installer with SHA-256 check.", "Setup Orchard", BLUE, "#0d121a", self.on_orchard)
            self.btn_flash = self._step(root, "Step 3 · Install AOS Lite onto iPad 6", "Downloads install.sh from GitHub release with SHA-256 check.", "Install AOS Lite", ACCENT, ACCENT_DARK, self.on_flash)
            self._step(root, "Step 4 · Boot / Wake Installed AOS Lite", "Put iPad 6 in DFU mode, then run 'orchard launch'.", "Boot from DFU", CARD_ALT, TEXT, self.on_boot)

            lk = tk.Frame(root, bg=BG)
            lk.pack(fill="x", padx=18, pady=(4, 4))
            tk.Button(lk, text="DFU Mode Guide", command=self.dfu_guide, bg=CARD_ALT, fg=TEXT, relief="flat", padx=12, pady=5).pack(side="left", padx=(0, 8))
            tk.Button(lk, text="Open GitHub Release", command=self.open_rel, bg=CARD_ALT, fg=TEXT, relief="flat", padx=12, pady=5).pack(side="left", padx=(0, 8))
            def _add_menu_tk() -> None:
                try:
                    out = install_desktop_menu_entry()
                    self.log_q.put(f"[menu] {out}")
                except Exception as exc:
                    messagebox.showerror("Menu Shortcut Error", str(exc))

            tk.Button(lk, text="Add to App Menu", command=_add_menu_tk, bg=CARD_ALT, fg=TEXT, relief="flat", padx=12, pady=5).pack(side="left")

            lf = tk.Frame(root, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
            lf.pack(fill="both", expand=True, padx=18, pady=(2, 14))
            self.log_box = scrolledtext.ScrolledText(lf, height=7, bg=FIELD_BG, fg=TEXT, relief="flat", state="disabled")
            self.log_box.pack(fill="both", expand=True, padx=8, pady=8)

            self._poll()
            self.refresh()

        def _close(self) -> None:
            self._closing = True
            self.root.destroy()

        def _safe(self, fn) -> None:
            if not self._closing:
                try:
                    self.root.after(0, fn)
                except tk.TclError:
                    pass

        def _pill(self, parent, text: str):
            lbl = tk.Label(parent, text=text, bg=CARD, fg=MUTED, padx=10, pady=4, highlightthickness=1, highlightbackground=BORDER)
            lbl.pack(side="left", padx=(0, 8))
            return lbl

        def _step(self, parent, title: str, desc: str, btn_text: str, bg: str, fg: str, cmd):
            card = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
            card.pack(fill="x", padx=18, pady=4)
            left = tk.Frame(card, bg=CARD)
            left.pack(side="left", fill="x", expand=True, padx=12, pady=8)
            tk.Label(left, text=title, fg=TEXT, bg=CARD, font=("Sans", 10, "bold")).pack(anchor="w")
            tk.Label(left, text=desc, fg=MUTED, bg=CARD, font=("Sans", 9)).pack(anchor="w")
            btn = tk.Button(card, text=btn_text, command=cmd, bg=bg, fg=fg, relief="flat", padx=14, pady=6, font=("Sans", 9, "bold"))
            btn.pack(side="right", padx=12, pady=8)
            return btn

        def _poll(self) -> None:
            if self._closing:
                return
            try:
                while True:
                    msg = self.log_q.get_nowait()
                    self.log_box.configure(state="normal")
                    self.log_box.insert("end", msg + "\n")
                    self.log_box.see("end")
                    self.log_box.configure(state="disabled")
            except queue.Empty:
                pass
            self.root.after(150, self._poll)

        def _on_dev(self, _evt=None) -> None:
            code = "j72b" if "j72b" in self.dev_var.get() else "j71b"
            save_device_target(code)
            self.log_q.put(f'[config] Set orchard.local.toml -> device = "{code}"')

        def refresh(self) -> None:
            def _work():
                st = collect_status()
                self._safe(lambda: (
                    self.p_udev.configure(text="USB rules: OK" if st["udev_ok"] else "USB rules: Step 1", fg=ACCENT if st["udev_ok"] else WARN),
                    self.p_orch.configure(text="Orchard: OK" if st["orchard"] else "Orchard: Step 2", fg=ACCENT if st["orchard"] else WARN),
                    self.p_usb.configure(
                        text=f"iPad USB: {st['apple_usb'][0]['mode']}" if st["apple_usb"] else "iPad USB: Not plugged in",
                        fg=ACCENT if st["apple_usb"] else WARN,
                    ),
                ))
            threading.Thread(target=_work, daemon=True).start()

        def _dl_run(self, label: str, url: str, btn, idle: str) -> None:
            btn.configure(state="disabled", text="Downloading…")
            def _work():
                try:
                    tmp, digest, ok = download_and_verify_script(url)
                except Exception as exc:
                    self._safe(lambda: (btn.configure(state="normal", text=idle), messagebox.showerror("Download Failed", str(exc))))
                    return
                def _ask():
                    btn.configure(state="normal", text=idle)
                    msg = f"SHA-256 VERIFIED:\n{digest}\n\nLaunch {label}?" if ok else f"No .sha256 sidecar.\nSHA-256:\n{digest}\n\nRun {label}?"
                    if messagebox.askyesno(label, msg, icon="info" if ok else "warning"):
                        q = shlex.quote(str(tmp))
                        launch_in_terminal(label, f"sh {q}; rc=$?; rm -f -- {q}; exit $rc")
                    else:
                        tmp.unlink(missing_ok=True)
                self._safe(_ask)
            threading.Thread(target=_work, daemon=True).start()

        def on_udev(self) -> None:
            if messagebox.askyesno("Setup USB Rules", f"Install curl/usbutils via {self._distro['pkg_manager']} and write {UDEV_RULE_PATH}?"):
                cmd, _tmp = _run_udev_setup_cmd(self._distro["pkg_manager"])
                launch_in_terminal("AOS Lite USB Setup", cmd)

        def on_orchard(self) -> None:
            self._dl_run("Install Orchard CLI", ORCHARD_INSTALL_URL, self.btn_orch, "Setup Orchard")

        def on_flash(self) -> None:
            if not all(v.get() for v in self.chk):
                if not messagebox.askyesno("Checklist Incomplete", "Tick all safety items before flashing. Continue anyway?", icon="warning"):
                    return
            try:
                repo = validate_repo(self.repo_var.get())
                tag = validate_tag(self.tag_var.get())
            except ValueError as exc:
                messagebox.showerror("Invalid Release", str(exc))
                return
            self._dl_run(f"Install AOS Lite ({tag})", f"https://github.com/{repo}/releases/download/{tag}/install.sh", self.btn_flash, "Install AOS Lite")

        def on_boot(self) -> None:
            if messagebox.askyesno("Boot from DFU", "Put iPad 6 in DFU mode (black screen) first.\n\nRun 'orchard launch' now?"):
                launch_in_terminal("Boot AOS Lite", 'export PATH="$HOME/.local/bin:$PATH"; orchard launch')

        def dfu_guide(self) -> None:
            messagebox.showinfo("iPad 6 DFU Mode Guide", "1. USB-A or 3rd-party USB-C to Lightning cable.\n2. Hold Top + Home for 8s.\n3. Release Top, hold Home ~8s.\n4. Screen stays BLACK.")

        def open_rel(self) -> None:
            try:
                webbrowser.open(f"https://github.com/{validate_repo(self.repo_var.get())}/releases/tag/{validate_tag(self.tag_var.get())}")
            except ValueError as exc:
                messagebox.showerror("Invalid Release", str(exc))

    root = tk.Tk()
    TkInstaller(root)
    root.mainloop()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if "--self-check" in args:
        print(json.dumps(collect_status(), indent=2))
        return 0
    if "--install-menu" in args:
        out = install_desktop_menu_entry()
        print(f"Created desktop menu entry: {out}")
        return 0
    if "--cli" in args or not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return run_cli()

    try:
        return run_gtk_gui()
    except Exception as gtk_exc:
        try:
            return run_tk_gui()
        except Exception as tk_exc:
            print(f"GUI unavailable (GTK: {gtk_exc}; Tk: {tk_exc}) — switching to CLI mode.", file=sys.stderr)
            return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
