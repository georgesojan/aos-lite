#!/usr/bin/env bash
# AOS Lite — Universal Linux launcher for iPad 6 (j71b / j72b).
# Works on Ubuntu, Debian, Linux Mint, Pop!_OS, Fedora, Arch, Manjaro, openSUSE, Alpine, etc.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")" && pwd)

usage() {
  cat <<'EOF'
AOS Lite — Universal Linux Installer for iPad 6 (j71b / j72b)

Usage:
  ./Install-AOS-Lite-iPad6-Linux.sh                 Open GUI (GTK 3 -> Tkinter -> CLI fallback)
  ./Install-AOS-Lite-iPad6-Linux.sh --cli           Run interactive terminal mode
  ./Install-AOS-Lite-iPad6-Linux.sh --install-menu  Add launcher to your desktop app menu
  ./Install-AOS-Lite-iPad6-Linux.sh --self-check    Print distro, udev, orchard & USB JSON status
EOF
}

case "${1:-}" in
  -h|--help)
    usage
    exit 0
    ;;
esac

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required to launch the AOS Lite Linux installer." >&2
  if command -v apt-get >/dev/null 2>&1; then
    echo "Install it with: sudo apt-get update && sudo apt-get install -y python3 python3-gi gir1.2-gtk-3.0 usbutils curl" >&2
  elif command -v dnf >/dev/null 2>&1; then
    echo "Install it with: sudo dnf install -y python3 python3-gobject gtk3 usbutils curl" >&2
  elif command -v pacman >/dev/null 2>&1; then
    echo "Install it with: sudo pacman -S python python-gobject gtk3 usbutils curl" >&2
  elif command -v zypper >/dev/null 2>&1; then
    echo "Install it with: sudo zypper install python3 python3-gobject typelib-1_0-Gtk-3_0 usbutils curl" >&2
  elif command -v apk >/dev/null 2>&1; then
    echo "Install it with: sudo apk add python3 py3-gobject3 gtk+3.0 usbutils curl" >&2
  fi
  exit 1
fi

exec python3 "$ROOT/install-ipad6-linux-gui.py" "$@"
