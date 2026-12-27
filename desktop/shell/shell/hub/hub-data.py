#!/usr/bin/env python3
"""Data and safe action backend for AOS Hub (one-shot JSON, zero background RAM)."""

import argparse
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time


CATALOG = [
    {
        "id": "testdisk",
        "name": "TestDisk & PhotoRec",
        "category": "Recovery",
        "kind": "package",
        "badge": "Recovery",
        "size": "~2 MB",
        "summary": "Recover deleted photos, documents, and lost partitions from USB drives, SD cards, and images.",
        "packages": ["testdisk"],
        "binary": "photorec",
        "launch": "omarchy-launch-floating-terminal-with-presentation 'aos-recover deep-scan'",
    },
    {
        "id": "ddrescue",
        "name": "GNU ddrescue",
        "category": "Recovery",
        "kind": "package",
        "badge": "Recovery",
        "size": "~1 MB",
        "summary": "Safe block-level disk cloning and recovery tool for failing USB drives and SD cards.",
        "packages": ["ddrescue"],
        "binary": "ddrescue",
        "launch": "foot -e ddrescue --help",
    },
    {
        "id": "flatpak",
        "name": "Flatpak + Flathub",
        "category": "Essential",
        "kind": "package",
        "badge": "App Store",
        "size": "~25 MB",
        "summary": "Enable Flathub to easily install hundreds of sandboxed ARM64 Linux GUI apps.",
        "packages": ["flatpak"],
        "binary": "flatpak",
        "install_cmd": "aos-app-install flatpak-setup",
        "launch": "omarchy-launch-floating-terminal-with-presentation 'aos-app-install flatpak-setup'",
    },
    {
        "id": "keepassxc",
        "name": "KeePassXC",
        "category": "Essential",
        "kind": "package",
        "badge": "Security",
        "size": "~30 MB",
        "summary": "Offline, encrypted open-source password manager with zero cloud lock-in.",
        "packages": ["keepassxc"],
        "binary": "keepassxc",
        "launch": "uwsm-app -- keepassxc",
    },
    {
        "id": "xournalpp",
        "name": "Xournal++ Notes",
        "category": "Touch & Notes",
        "kind": "package",
        "badge": "Touch",
        "size": "~45 MB",
        "summary": "Handwriting, stylus sketching, and PDF annotation tailored for iPad touchscreens.",
        "packages": ["xournalpp"],
        "binary": "xournalpp",
        "launch": "uwsm-app -- xournalpp",
    },
    {
        "id": "zathura",
        "name": "Zathura Reader",
        "category": "Touch & Notes",
        "kind": "package",
        "badge": "Lite",
        "size": "~15 MB",
        "summary": "Instant, ultra-low-RAM PDF and document reader using MuPDF.",
        "packages": ["zathura", "zathura-pdf-mupdf"],
        "binary": "zathura",
        "launch": "uwsm-app -- zathura",
    },
    {
        "id": "mpv",
        "name": "MPV Media Player",
        "category": "Media",
        "kind": "package",
        "badge": "Lite",
        "size": "~25 MB",
        "summary": "Hardware-friendly video and audio player with minimal RAM usage.",
        "packages": ["mpv"],
        "binary": "mpv",
        "launch": "uwsm-app -- mpv --player-operation-mode=pseudo-gui",
    },
    {
        "id": "imv",
        "name": "imv Image Viewer",
        "category": "Media",
        "kind": "package",
        "badge": "Lite",
        "size": "~8 MB",
        "summary": "Fast native Wayland viewer for photos, screenshots, and WebP images.",
        "packages": ["imv"],
        "binary": "imv",
        "launch": "uwsm-app -- imv",
    },
    {
        "id": "mousepad",
        "name": "Mousepad Editor",
        "category": "Essential",
        "kind": "package",
        "badge": "Lite",
        "size": "~12 MB",
        "summary": "Clean, quick touch-friendly notepad and plain-text editor.",
        "packages": ["mousepad"],
        "binary": "mousepad",
        "launch": "uwsm-app -- mousepad",
    },
    {
        "id": "galculator",
        "name": "Calculator",
        "category": "Essential",
        "kind": "package",
        "badge": "Lite",
        "size": "~6 MB",
        "summary": "Lightweight everyday and scientific calculator.",
        "packages": ["galculator"],
        "binary": "galculator",
        "launch": "uwsm-app -- galculator",
    },
    {
        "id": "gocryptfs",
        "name": "gocryptfs Vault",
        "category": "Essential",
        "kind": "package",
        "badge": "Security",
        "size": "~10 MB",
        "summary": "Upgrades AOS Private Vault to live encrypted ~/Private mounting.",
        "packages": ["gocryptfs"],
        "binary": "gocryptfs",
        "launch": "omarchy-launch-floating-terminal-with-presentation aos-vault",
    },
    {
        "id": "tailscale",
        "name": "Tailscale VPN",
        "category": "Essential",
        "kind": "package",
        "badge": "Security",
        "size": "~35 MB",
        "summary": "Zero-config private WireGuard mesh VPN for remote devices.",
        "packages": ["tailscale"],
        "binary": "tailscale",
        "launch": "omarchy-settings network",
    },
    {
        "id": "btop",
        "name": "btop Monitor",
        "category": "Dev",
        "kind": "package",
        "badge": "Lite",
        "size": "~5 MB",
        "summary": "Real-time terminal monitor for CPU cores, RAM, zram, and disk I/O.",
        "packages": ["btop"],
        "binary": "btop",
        "launch": "omarchy-launch-tui btop",
    },
    {
        "id": "neovim",
        "name": "Neovim",
        "category": "Dev",
        "kind": "package",
        "badge": "Dev",
        "size": "~35 MB",
        "summary": "Fast, extensible keyboard-first code editor for local or SSH work.",
        "packages": ["neovim"],
        "binary": "nvim",
        "launch": "omarchy-launch-tui nvim",
    },
    {
        "id": "git-cli",
        "name": "Git & GitHub CLI",
        "category": "Dev",
        "kind": "package",
        "badge": "Dev",
        "size": "~40 MB",
        "summary": "Git version control plus the official gh command-line tool.",
        "packages": ["git", "github-cli"],
        "binary": "gh",
        "launch": "foot",
    },
    {
        "id": "vlc",
        "name": "VLC Media Player",
        "category": "Media",
        "kind": "package",
        "badge": "Popular",
        "size": "~65 MB",
        "summary": "All-format Linux video, audio, subtitle, and network stream player.",
        "packages": ["vlc"],
        "binary": "vlc",
        "launch": "uwsm-app -- vlc",
    },
    {
        "id": "gimp",
        "name": "GIMP Image Editor",
        "category": "Media",
        "kind": "package",
        "badge": "Creative",
        "size": "~110 MB",
        "summary": "Full-featured Linux image, layer, and photo editor.",
        "packages": ["gimp"],
        "binary": "gimp",
        "launch": "uwsm-app -- gimp",
    },
    {
        "id": "libreoffice",
        "name": "LibreOffice Suite",
        "category": "Touch & Notes",
        "kind": "package",
        "badge": "Office",
        "size": "~280 MB",
        "summary": "Full Linux Writer, Calc, and Impress office suite for docs and spreadsheets.",
        "packages": ["libreoffice-fresh"],
        "binary": "libreoffice",
        "launch": "uwsm-app -- libreoffice",
    },
    {
        "id": "webapp-excalidraw",
        "name": "Excalidraw",
        "category": "Touch & Notes",
        "kind": "webapp",
        "badge": "Web App",
        "size": "0 MB",
        "summary": "Touch whiteboard and hand-drawn diagramming — zero background RAM.",
        "url": "https://excalidraw.com",
        "icon": "firefox",
    },
    {
        "id": "webapp-youtube",
        "name": "YouTube",
        "category": "Media",
        "kind": "webapp",
        "badge": "Web App",
        "size": "0 MB",
        "summary": "Dedicated video window with AOS Lite H.264 1080p hardware decode.",
        "url": "https://www.youtube.com",
        "icon": "firefox",
    },
    {
        "id": "webapp-photopea",
        "name": "Photopea",
        "category": "Media",
        "kind": "webapp",
        "badge": "Web App",
        "size": "0 MB",
        "summary": "Full PSD/PNG/SVG image editor in a focused window without heavy RAM installs.",
        "url": "https://www.photopea.com",
        "icon": "firefox",
    },
    {
        "id": "webapp-wikipedia",
        "name": "Wikipedia",
        "category": "Web Apps",
        "kind": "webapp",
        "badge": "Web App",
        "size": "0 MB",
        "summary": "Fast, ad-free encyclopedia pinned straight to your Home screen.",
        "url": "https://www.wikipedia.org",
        "icon": "firefox",
    },
    {
        "id": "webapp-github",
        "name": "GitHub",
        "category": "Dev",
        "kind": "webapp",
        "badge": "Web App",
        "size": "0 MB",
        "summary": "Browse repositories, issues, and trigger ARM64 cloud builds from iPad.",
        "url": "https://github.com",
        "icon": "firefox",
    },
    {
        "id": "webapp-notion",
        "name": "Notion",
        "category": "Touch & Notes",
        "kind": "webapp",
        "badge": "Web App",
        "size": "0 MB",
        "summary": "Docs, notes, and project boards pinned as a Home screen app.",
        "url": "https://www.notion.so",
        "icon": "firefox",
    },
]

CATALOG_BY_ID = {item["id"]: item for item in CATALOG}

APP_PACKS = [
    {
        "id": "student",
        "name": "Student & Notes Pack",
        "summary": "Xournal++, Zathura PDF, Mousepad, Calculator",
        "packages": ["xournalpp", "zathura", "zathura-pdf-mupdf", "mousepad", "galculator"],
    },
    {
        "id": "media",
        "name": "Media & Creative Pack",
        "summary": "MPV, imv, VLC, GIMP",
        "packages": ["mpv", "imv", "vlc", "gimp"],
    },
    {
        "id": "recovery",
        "name": "Recovery & Safety Pack",
        "summary": "TestDisk/PhotoRec, ddrescue, gocryptfs",
        "packages": ["testdisk", "ddrescue", "gocryptfs"],
    },
    {
        "id": "dev",
        "name": "Developer Pack",
        "summary": "Neovim, Git, GitHub CLI, btop, tmux",
        "packages": ["neovim", "git", "github-cli", "btop", "tmux"],
    },
]


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip("\0\n ")
    except OSError:
        return ""


def run_out(*argv, timeout=3):
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
        return proc.returncode, proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def format_uptime(seconds):
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def collect_device(root):
    model = (
        read_text(root / "proc/device-tree/model")
        or read_text(root / "sys/devices/virtual/dmi/id/product_name")
        or platform.machine()
        or "Linux Tablet"
    )
    os_name = "AOS Lite"
    for line in read_text(root / "etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            os_name = line.split("=", 1)[1].strip().strip('"')
            break
    _, version = run_out("omarchy-version")
    uptime_raw = read_text(root / "proc/uptime").split()
    uptime = ""
    if uptime_raw:
        try:
            uptime = format_uptime(float(uptime_raw[0]))
        except ValueError:
            uptime = ""
    return {
        "model": model,
        "os": os_name,
        "version": version or "AOS Lite",
        "kernel": platform.release(),
        "arch": platform.machine(),
        "uptime": uptime,
    }


def collect_memory(root):
    mem = {}
    for line in read_text(root / "proc/meminfo").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].isdigit():
            mem[parts[0].rstrip(":")] = int(parts[1])
    total_kb = mem.get("MemTotal", 0)
    avail_kb = mem.get("MemAvailable", 0)
    out = {
        "ram_total_mib": 0.0,
        "ram_used_mib": 0.0,
        "ram_used_percent": 0.0,
        "zram_size_mib": 0.0,
        "zram_orig_mib": 0.0,
        "zram_compressed_mib": 0.0,
        "zram_ratio": 0.0,
        "zram_algorithm": "",
    }
    if total_kb > 0:
        used_kb = max(0, total_kb - avail_kb)
        out["ram_total_mib"] = round(total_kb / 1024, 1)
        out["ram_used_mib"] = round(used_kb / 1024, 1)
        out["ram_used_percent"] = round(used_kb * 100 / total_kb, 1)
    zram_root = root / "sys/block/zram0"
    disksize = read_text(zram_root / "disksize")
    if disksize.isdigit() and int(disksize) > 0:
        out["zram_size_mib"] = round(int(disksize) / 1048576, 1)
        alg_raw = read_text(zram_root / "comp_algorithm")
        m = re.search(r"\[([^\]]+)\]", alg_raw)
        if m:
            out["zram_algorithm"] = m.group(1)
        elif alg_raw:
            out["zram_algorithm"] = alg_raw.split()[0]
        mm_stat = read_text(zram_root / "mm_stat").split()
        if len(mm_stat) >= 2 and mm_stat[0].isdigit() and mm_stat[1].isdigit():
            orig, compr = int(mm_stat[0]), int(mm_stat[1])
            out["zram_orig_mib"] = round(orig / 1048576, 1)
            out["zram_compressed_mib"] = round(compr / 1048576, 1)
            if compr > 0:
                out["zram_ratio"] = round(orig / compr, 2)
    return out


def collect_battery(root):
    power_root = root / "sys/class/power_supply"
    if not power_root.is_dir():
        return None
    for supply in sorted(power_root.iterdir()):
        if read_text(supply / "type") != "Battery":
            continue
        info = {"status": read_text(supply / "status") or "Unknown"}
        cap = read_text(supply / "capacity")
        if cap.isdigit():
            info["percent"] = int(cap)
        full = read_text(supply / "charge_full") or read_text(supply / "energy_full")
        design = read_text(supply / "charge_full_design") or read_text(supply / "energy_full_design")
        if full.isdigit() and design.isdigit() and int(design) > 0:
            info["health_percent"] = max(1, min(100, round(int(full) * 100 / int(design))))
        cycles = read_text(supply / "cycle_count")
        if cycles.isdigit():
            info["cycles"] = int(cycles)
        temp_raw = read_text(supply / "temp")
        if temp_raw.lstrip("-").isdigit():
            info["temp_c"] = round(int(temp_raw) / 10.0, 1)
        return info
    return None


def collect_thermal(root):
    thermal_root = root / "sys/class/thermal"
    if not thermal_root.is_dir():
        return None
    temps = []
    for zone in sorted(thermal_root.glob("thermal_zone*")):
        raw = read_text(zone / "temp")
        if raw.lstrip("-").isdigit():
            val = int(raw)
            if val > 1000:
                temps.append(round(val / 1000.0, 1))
            elif 0 < val < 150:
                temps.append(float(val))
    return {"max_temp_c": max(temps)} if temps else None


def collect_storage(storage_path):
    try:
        usage = shutil.disk_usage(storage_path)
    except OSError:
        return None
    if usage.total <= 0:
        return None
    return {
        "total_gb": round(usage.total / 1e9, 1),
        "used_gb": round(usage.used / 1e9, 1),
        "free_gb": round(usage.free / 1e9, 1),
        "used_percent": round(usage.used * 100 / usage.total, 1),
    }


def collect_vault(home):
    plain = home / "Private"
    store = home / ".local/share/aos-vault"
    if not store.exists() and (home / ".local/share/omarchy/vault").exists():
        store = home / ".local/share/omarchy/vault"
    cipher = store / "cipher"
    archive = store / "private.tar.enc"
    if (cipher / "gocryptfs.conf").is_file():
        mounted = plain.is_dir() and any(plain.iterdir())
        return {"state": "Unlocked" if mounted else "Locked", "backend": "gocryptfs"}
    if archive.is_file():
        has_plain = plain.is_dir() and any(plain.iterdir())
        return {"state": "Unlocked" if has_plain else "Locked", "backend": "openssl"}
    if plain.is_dir() and any(plain.iterdir()):
        return {"state": "Unencrypted", "backend": "none"}
    return {"state": "Not initialized", "backend": "none"}


def collect_backups(home):
    archives = []
    seen = set()
    for backup_dir in (home / "Backups", home / "Backups/aos-lite"):
        if not backup_dir.is_dir():
            continue
        for p in backup_dir.glob("aos-lite-*.tar.gz"):
            rp = p.resolve()
            if rp not in seen and p.is_file():
                seen.add(rp)
                archives.append(p)
    archives.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    if not archives:
        return {"count": 0, "latest": ""}
    st = archives[0].stat()
    latest = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))
    return {"count": len(archives), "latest": latest}


def collect_security(root):
    fw_rc, fw_state = run_out("systemctl", "is-active", "aos-firewall.service")
    if fw_rc == 0 and fw_state == "active":
        firewall = "Active"
    elif (root / "etc/aos-lite/firewall.nft").is_file():
        firewall = "Ready"
    else:
        firewall = "Inactive"
    wifi_ssh = (root / "etc/aos-lite/wifi-ssh-enabled").exists()
    ssh_scope = "USB + Wi-Fi" if wifi_ssh else "USB-only"
    dns_rc, dns_val = run_out("omarchy-dns")
    ch_rc, ch_val = run_out("omarchy-channel-current")
    return {
        "firewall": firewall,
        "ssh_scope": ssh_scope,
        "dns": dns_val if dns_rc == 0 and dns_val else "DHCP",
        "channel": ch_val if ch_rc == 0 and ch_val else "stable",
    }


def _load_bin_module(script_name, module_name):
    candidates = []
    omarchy_path = os.environ.get("OMARCHY_PATH")
    if omarchy_path:
        candidates.append(Path(omarchy_path) / "bin" / script_name)
    candidates.append(Path(__file__).resolve().parents[2] / "bin" / script_name)
    candidates.append(Path("/usr/share/omarchy/bin") / script_name)
    for candidate in candidates:
        if candidate.is_file():
            loader = importlib.machinery.SourceFileLoader(module_name, str(candidate))
            spec = importlib.util.spec_from_loader(module_name, loader)
            mod = importlib.util.module_from_spec(spec)
            loader.exec_module(mod)
            return mod
    return None


def collect_recovery(home):
    mod = _load_bin_module("aos-recover", "aos_hub_recover")
    if mod is not None:
        return mod.collect_status(home)
    return {
        "trash_count": 0,
        "trash_items": [],
        "backup_count": 0,
        "latest_backup": "",
        "recovered_dir": str(Path(home) / "Recovered"),
        "recovered_count": 0,
        "has_photorec": bool(shutil.which("photorec")),
        "has_testdisk": bool(shutil.which("testdisk")),
        "has_ddrescue": bool(shutil.which("ddrescue")),
    }


def cmd_overview(root=Path("/"), home=None, storage_path=None):
    home = Path(home) if home else Path.home()
    storage_target = Path(storage_path) if storage_path else root
    return {
        "device": collect_device(root),
        "memory": collect_memory(root),
        "battery": collect_battery(root),
        "thermal": collect_thermal(root),
        "storage": collect_storage(storage_target),
        "security": collect_security(root),
        "vault": collect_vault(home),
        "backups": collect_backups(home),
        "recovery": collect_recovery(home),
    }


def cmd_doctor(root=Path("/"), env=None):
    mod = _load_bin_module("aos-doctor", "aos_hub_doctor")
    if mod is not None:
        return mod.run_checks(root=root, env=env)
    rc, out = run_out("aos-doctor", "--json", timeout=8)
    if out:
        try:
            return json.loads(out)
        except json.JSONDecodeError:
            pass
    return {"score": 0, "passed": 0, "warned": 0, "failed": 1, "total": 1, "checks": [
        {"name": "Self-Test", "status": "fail", "detail": "aos-doctor not found", "fix": ""}
    ]}


def cmd_recovery(home=None):
    home = Path(home) if home else Path.home()
    return collect_recovery(home)


def cmd_carve(source_path, types_csv="", home=None):
    home = Path(home) if home else Path.home()
    mod = _load_bin_module("aos-recover", "aos_hub_recover")
    if mod is None:
        raise ValueError("aos-recover helper not found")
    src = Path(os.path.expanduser(str(source_path or "").strip())).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Image file not found: {source_path}")
    out_dir = Path(home) / "Recovered" / f"omni-carve-{time.strftime('%Y%m%d-%H%M%S')}"
    types = [t.strip().lower() for t in str(types_csv or "").split(",") if t.strip()]
    return mod.carve_file(src, out_dir, types=types or None)


def cmd_restore_trash(target="", home=None):
    home = Path(home) if home else Path.home()
    mod = _load_bin_module("aos-recover", "aos_hub_recover")
    if mod is None:
        raise ValueError("aos-recover helper not found")
    if not target or target in ("--all", "all"):
        restored = mod.restore_all_trash(home)
        return {"restored": restored, "count": len(restored)}
    dest = mod.restore_trash_item(target, home=home)
    return {"restored": [{"name": target, "restored_to": str(dest)}], "count": 1}


def parse_pacman_search(output, limit=30):
    """Parse `pacman -Ss <query>` two-line entries into structured dicts."""
    lines = output.splitlines()
    results = []
    idx = 0
    while idx < len(lines) and len(results) < limit:
        header = lines[idx]
        if header and not header[0].isspace() and "/" in header:
            parts = header.split()
            repo_pkg = parts[0]
            repo, _, pkg = repo_pkg.partition("/")
            version = parts[1] if len(parts) > 1 else ""
            installed = "[installed" in header
            summary = ""
            if idx + 1 < len(lines) and lines[idx + 1].startswith(" "):
                summary = lines[idx + 1].strip()
                idx += 1
            if pkg and re.fullmatch(r"[a-zA-Z0-9@._+-]+", pkg):
                results.append({
                    "id": pkg,
                    "name": pkg,
                    "repo": repo,
                    "version": version,
                    "category": repo,
                    "kind": "package",
                    "badge": f"{repo} · {version}" if version else repo,
                    "size": repo,
                    "summary": summary or f"Arch Linux ARM package from [{repo}]",
                    "packages": [pkg],
                    "installed": installed,
                    "launch": f"uwsm-app -- {pkg}",
                })
        idx += 1
    return results


def cmd_search(query, home=None, limit=30):
    clean = re.sub(r"[^a-zA-Z0-9._+\s-]", "", str(query or "")).strip()
    if not clean:
        return {"query": "", "source": "none", "items": []}
    terms = [t for t in clean.split() if t and not t.startswith("-")]
    if not terms:
        return {"query": clean, "source": "none", "items": []}
    if shutil.which("pacman"):
        rc, out = run_out("pacman", "-Ss", "--", *terms, timeout=8)
        if rc in (0, 1):
            return {"query": clean, "source": "pacman", "items": parse_pacman_search(out, limit=limit)}
    # Fallback on non-Arch hosts: search the curated catalog locally.
    cat = cmd_catalog(home=home)
    q_low = clean.lower()
    matches = [
        item for item in cat["items"]
        if q_low in f"{item['name']} {item['summary']} {item['category']} {item['id']}".lower()
    ]
    return {"query": clean, "source": "catalog", "items": matches[:limit]}


def webapp_desktop_path(home, item_id):
    slug = re.sub(r"[^a-z0-9-]", "", item_id.lower())
    return Path(home) / ".local/share/applications" / f"aos-{slug}.desktop"


def installed_pacman_packages():
    rc, out = run_out("pacman", "-Qq", timeout=4)
    if rc != 0 or not out:
        return set()
    return set(out.splitlines())


def cmd_catalog(home=None, installed_pkgs=None):
    home = Path(home) if home else Path.home()
    pkgs = installed_pacman_packages() if installed_pkgs is None else set(installed_pkgs)
    items = []
    for entry in CATALOG:
        item = dict(entry)
        if item["kind"] == "webapp":
            desktop = webapp_desktop_path(home, item["id"])
            item["installed"] = desktop.is_file()
            item["desktop_file"] = str(desktop)
            item["launch"] = f"omarchy-launch-webapp {item['url']}"
        else:
            req = item.get("packages", [])
            if pkgs:
                item["installed"] = all(p in pkgs for p in req)
            else:
                binary = item.get("binary", "")
                item["installed"] = bool(binary and shutil.which(binary))
        items.append(item)
    return {
        "categories": ["All", "Essential", "Recovery", "Touch & Notes", "Media", "Dev", "Web Apps"],
        "packs": APP_PACKS,
        "items": items,
    }


def cmd_pin_webapp(item_id, home=None):
    home = Path(home) if home else Path.home()
    item = CATALOG_BY_ID.get(item_id)
    if not item or item.get("kind") != "webapp":
        raise ValueError(f"Unknown web app id: {item_id}")
    desktop = webapp_desktop_path(home, item["id"])
    desktop.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        f"Name={item['name']}",
        f"Comment={item['summary']}",
        f"Exec=omarchy-launch-webapp {item['url']}",
        f"Icon={item.get('icon', 'firefox')}",
        "Categories=Network;WebBrowser;",
        "StartupNotify=false",
        "",
    ])
    desktop.write_text(content, encoding="utf-8", newline="\n")
    return {"id": item["id"], "installed": True, "path": str(desktop)}


def cmd_unpin_webapp(item_id, home=None):
    home = Path(home) if home else Path.home()
    item = CATALOG_BY_ID.get(item_id)
    if not item or item.get("kind") != "webapp":
        raise ValueError(f"Unknown web app id: {item_id}")
    desktop = webapp_desktop_path(home, item["id"])
    if desktop.is_file():
        desktop.unlink()
    return {"id": item["id"], "installed": False, "path": str(desktop)}


def main(argv=None):
    parser = argparse.ArgumentParser(description="AOS Hub data provider")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("overview")
    sub.add_parser("doctor")
    sub.add_parser("catalog")
    sub.add_parser("recovery")
    sub.add_parser("recover-pro")
    p_search = sub.add_parser("search")
    p_search.add_argument("query")
    p_restore = sub.add_parser("restore-trash")
    p_restore.add_argument("target", nargs="?", default="--all")
    p_carve = sub.add_parser("carve")
    p_carve.add_argument("source")
    p_carve.add_argument("--types", default="")
    p_pin = sub.add_parser("pin-webapp")
    p_pin.add_argument("id")
    p_unpin = sub.add_parser("unpin-webapp")
    p_unpin.add_argument("id")
    args = parser.parse_args(argv)

    try:
        if args.command == "overview":
            result = cmd_overview()
        elif args.command == "doctor":
            result = cmd_doctor()
        elif args.command == "catalog":
            result = cmd_catalog()
        elif args.command in ("recovery", "recover-pro"):
            result = cmd_recovery()
        elif args.command == "search":
            result = cmd_search(args.query)
        elif args.command == "restore-trash":
            result = cmd_restore_trash(args.target)
        elif args.command == "carve":
            result = cmd_carve(args.source, args.types)
        elif args.command == "pin-webapp":
            result = cmd_pin_webapp(args.id)
        elif args.command == "unpin-webapp":
            result = cmd_unpin_webapp(args.id)
        else:
            return 2
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2

    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
