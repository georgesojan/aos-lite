"""Read data for the Settings page being displayed. Paths in JSON can contain newlines."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

home = Path.home()
current = home / ".local/state/omarchy/current"
config = home / ".config/omarchy"
omarchy = Path(os.environ["OMARCHY_PATH"])
pictures = {".jpg", ".jpeg", ".png", ".webp"}
videos = {".mp4", ".webm", ".mov", ".mkv"}


def read(path):
    try:
        return path.read_text(errors="replace").strip("\0\n ")
    except OSError:
        return ""


def output(*argv):
    try:
        return subprocess.check_output(argv, stderr=subprocess.DEVNULL, text=True, timeout=4).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def appearance():
    background = (current / "background").resolve().stem
    return {"font": output("fc-match", "monospace", "-f", "%{family}").partition(",")[0],
            "background": re.sub(r"^\d+-", "", background).replace("-", " ") if (current / "background").exists() else ""}


def entries(kind):
    seen = set()
    for base in (config, omarchy):
        for path in sorted((base / kind).glob("*/")):
            if path.name not in seen and path.is_dir() and (kind != "themes" or (path / "colors.toml").is_file()):
                seen.add(path.name)
                yield path


def theme_images(folder):
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.glob("*") if not p.name.startswith("._")
                  and p.suffix.lower() in pictures and p.is_file())


def themes():
    rows = []
    seen = set()
    for root_dir in (config / "themes", omarchy / "themes"):
        for path in sorted(root_dir.glob("*/")):
            if path.name in seen or not path.is_dir() or not (path / "colors.toml").is_file():
                continue
            seen.add(path.name)
            images = theme_images(path / "backgrounds")
            # A user theme that only replaces colors still starts on the
            # packaged wallpaper, which is what a switch to it applies.
            packaged = omarchy / "themes" / path.name / "backgrounds"
            if not images and path / "backgrounds" != packaged:
                images = theme_images(packaged)
            rows.append({"slug": path.name, "colors": read(path / "colors.toml"),
                         "wallpaper": str(images[0]) if images else ""})
    return {"current": read(current / "theme.name"), "rows": rows}


def icons():
    rows = [{"id": p.name, "preview": str(p / "preview.png") if (p / "preview.png").is_file() else ""}
            for p in entries("icons")]
    if all(row["id"] != "original" for row in rows):
        rows.append({"id": "original", "preview": ""})
    return {"current": read(current / "icons.name") or "papercraft", "rows": rows}


def backgrounds():
    rows = []
    theme = read(current / "theme.name")
    for folder in (current / "theme/backgrounds", config / "backgrounds" / theme):
        for p in sorted(folder.glob("*")):
            ext = p.suffix.lower()
            if ext in pictures | videos | {".gif", ".bmp"} and p.is_file():
                rows.append({"path": str(p), "real": str(p.resolve()), "video": ext in videos})
    return {"current": str((current / "background").resolve()), "rows": rows}


def battery_health(sys_root=Path("/sys/class/power_supply")):
    if not sys_root.is_dir():
        return ""
    for supply in sorted(sys_root.iterdir()):
        if read(supply / "type") != "Battery":
            continue
        parts = []
        full = read(supply / "charge_full") or read(supply / "energy_full")
        design = read(supply / "charge_full_design") or read(supply / "energy_full_design")
        if full.isdigit() and design.isdigit() and int(design) > 0:
            pct = max(1, min(100, round(int(full) * 100 / int(design))))
            parts.append(f"{pct}% health")
        cycles = read(supply / "cycle_count")
        if cycles.isdigit() and int(cycles) > 0:
            parts.append(f"{cycles} cycles")
        if parts:
            return " · ".join(parts)
    return ""


def thermal_reading(sys_root=Path("/sys/class/thermal")):
    if not sys_root.is_dir():
        return ""
    temps = []
    for zone in sorted(sys_root.glob("thermal_zone*")):
        raw = read(zone / "temp")
        try:
            c = int(raw) / 1000.0
            if 5.0 <= c <= 115.0:
                temps.append(c)
        except ValueError:
            pass
    return f"{max(temps):.0f} °C" if temps else ""


def zram_summary(zram_dir=Path("/sys/block/zram0")):
    raw_size = read(zram_dir / "disksize")
    if not raw_size.isdigit() or int(raw_size) <= 0:
        return ""
    gb = int(raw_size) / 1073741824.0
    alg_raw = read(zram_dir / "comp_algorithm")
    m = re.search(r"\[([^\]]+)\]", alg_raw)
    alg = m.group(1) if m else ""
    return f"{gb:.1f} GB zram ({alg})" if alg else f"{gb:.1f} GB zram"


def firewall_summary():
    active = output("systemctl", "is-active", "aos-firewall.service") == "active"
    wifi_ssh = Path("/etc/aos-lite/wifi-ssh-enabled").exists()
    if active:
        return "Active (USB + Wi-Fi SSH)" if wifi_ssh else "Active (USB-only SSH)"
    if Path("/etc/aos-lite/firewall.nft").is_file():
        return "Configured (inactive)"
    return ""


def about():
    import platform
    try:
        os_pretty = platform.freedesktop_os_release().get("PRETTY_NAME", "")
    except OSError:
        os_pretty = ""
    usage = shutil.disk_usage("/")
    memory = next((line.split()[1] for line in read(Path("/proc/meminfo")).splitlines()
                   if line.startswith("MemTotal:")), "")
    channel = output("omarchy-channel-current")
    return {"Device": read(Path("/proc/device-tree/model")) or read(Path("/sys/class/dmi/id/product_name")),
            "Name": platform.node(), "System": os_pretty,
            "Version": output("omarchy-version"), "Channel": channel,
            "Kernel": platform.release(),
            "Memory": f"{int(memory) / 1048576:.1f} GB" if memory else "",
            "Swap": zram_summary(),
            "Storage": f"{usage.free / 1e9:.0f} GB of {usage.total / 1e9:.0f} GB free",
            "Battery": battery_health(),
            "Thermal": thermal_reading(),
            "Firewall": firewall_summary()}


if __name__ == "__main__":
    print(json.dumps({"appearance": appearance, "themes": themes, "icons": icons,
                      "backgrounds": backgrounds, "about": about}[sys.argv[1]]()))
