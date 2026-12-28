#!/usr/bin/env bash
# AOS Lite — Guided one-command builder & installer for iPad 6 (j71b) on macOS, Linux, or WSL.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")" && pwd)
cd "$ROOT"

export PATH="$HOME/.local/bin:$PATH"
DEFAULT_VERSION="${OMARCHY_A_VERSION:-0.6.2}"

download_and_run_script() {
  local url=$1 label=${2:-installer}
  local tmp expected actual ans rc=0
  tmp=$(mktemp -t aos-lite-install.XXXXXX.sh)
  echo "Downloading $label from $url..."
  if ! curl -fsSL "$url" -o "$tmp"; then
    rm -f -- "$tmp"
    return 1
  fi
  if [[ ! -s $tmp ]] || ! head -n1 "$tmp" | grep -q '^#!'; then
    echo "ERROR: Downloaded $label is empty or not a shell script." >&2
    rm -f -- "$tmp"
    exit 1
  fi
  actual=$(sha256sum "$tmp" | awk '{print $1}')
  if expected=$(curl -fsSL "$url.sha256" 2>/dev/null | awk '{print tolower($1)}') && [[ -n $expected ]]; then
    if [[ ! $expected =~ ^[0-9a-f]{64}$ ]]; then
      echo "ERROR: Invalid install.sh.sha256 format." >&2
      rm -f -- "$tmp"
      exit 1
    fi
    if [[ $actual != "$expected" ]]; then
      echo "ERROR: SHA-256 mismatch for $label! Expected $expected, got $actual." >&2
      rm -f -- "$tmp"
      exit 1
    fi
    echo "SHA-256 verified: $actual"
  else
    echo "WARNING: No install.sh.sha256 published for $label. Downloaded SHA-256: $actual" >&2
    read -r -p "Run downloaded $label script? [y/N]: " ans
    if [[ ${ans,,} != y && ${ans,,} != yes ]]; then
      echo "Cancelled."
      rm -f -- "$tmp"
      exit 1
    fi
  fi
  sh "$tmp" || rc=$?
  rm -f -- "$tmp"
  return "$rc"
}

ensure_orchard() {
  if ! command -v orchard >/dev/null 2>&1; then
    echo "Installing Orchard CLI..."
    download_and_run_script "https://github.com/OrchardLinux/tools/releases/latest/download/install.sh" "Orchard CLI installer"
    export PATH="$HOME/.local/bin:$PATH"
  fi
}

ensure_ipad6_config() {
  if [[ ! -f "$ROOT/orchard.local.toml" ]]; then
    printf 'device = "j71b"\n' >"$ROOT/orchard.local.toml"
    echo "Configured orchard.local.toml for iPad 6 Wi-Fi (j71b)."
  fi
}

resolve_version_env() {
  if [[ -n ${OMARCHY_A_VERSION:-} ]]; then
    return 0
  fi
  if ! git -C "$ROOT" describe --tags --long --match 'v[0-9]*' HEAD >/dev/null 2>&1; then
    export OMARCHY_A_VERSION="$DEFAULT_VERSION"
    echo "No git release tag found — using OMARCHY_A_VERSION=$OMARCHY_A_VERSION"
  fi
}

do_build() {
  ensure_orchard
  ensure_ipad6_config
  resolve_version_env
  echo "Building AOS Lite for iPad 6 (aarch64)..."
  orchard build
}

do_test_ram() {
  ensure_orchard
  ensure_ipad6_config
  resolve_version_env
  echo "Put iPad 6 into DFU mode (USB-A or third-party USB-C to Lightning cable)."
  echo "Booting AOS Lite from RAM (non-destructive test)..."
  orchard run
}

do_install() {
  ensure_orchard
  ensure_ipad6_config
  resolve_version_env
  echo "Ensure at least 9 GiB free space on iPad 6 (Resize APFS) and Find My is OFF."
  orchard install
}

do_launch() {
  ensure_orchard
  ensure_ipad6_config
  echo "Put iPad 6 into DFU mode to boot installed AOS Lite..."
  orchard launch
}

do_from_github() {
  local repo=${1:-} tag=${2:-v0.6.2}
  [[ $repo =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ && $repo != *..* ]] || {
    echo "Usage: $0 --from-github <username/repo> [tag]" >&2
    exit 2
  }
  local owner=${repo%%/*} name=${repo##*/}
  [[ $owner != "." && $name != "." ]] || {
    echo "Invalid repo name: $repo" >&2
    exit 2
  }
  [[ $tag =~ ^[A-Za-z0-9._-]+$ && $tag != "." && $tag != *..* ]] || {
    echo "Invalid release tag: $tag" >&2
    exit 2
  }
  local url="https://github.com/$repo/releases/download/$tag/install.sh"
  download_and_run_script "$url" "AOS Lite installer ($tag)"
}

do_check() {
  ensure_ipad6_config
  echo "Running AOS Lite pre-flight checks..."
  python3 -m unittest tests.test_aos_lite -v
  echo "Pre-flight checks passed — ready for iPad 6 (j71b)."
}

usage() {
  cat <<'EOF'
AOS Lite — Easy iPad 6 (j71b) Installer

Usage:
  ./install-ipad6.sh                          Interactive menu
  ./install-ipad6.sh --gui                    Open graphical Linux installer (GTK 3 / Tk)
  ./install-ipad6.sh --check                  Run AOS Lite pre-flight self-checks
  ./install-ipad6.sh --build                  Build local AOS Lite release for iPad 6
  ./install-ipad6.sh --test                   Safe RAM-only boot test on iPad 6 (orchard run)
  ./install-ipad6.sh --install                Flash local AOS Lite build to iPad 6
  ./install-ipad6.sh --launch                 Boot installed AOS Lite from DFU
  ./install-ipad6.sh --from-github USER/REPO [TAG]
                                              Install a GitHub Actions AOS Lite release
EOF
}

case "${1:-}" in
  --gui) exec bash "$ROOT/Install-AOS-Lite-iPad6-Linux.sh" ;;
  --check) do_check ;;
  --build) do_build ;;
  --test) do_test_ram ;;
  --install) do_install ;;
  --launch) do_launch ;;
  --from-github) do_from_github "${2:-}" "${3:-v0.6.2}" ;;
  -h|--help) usage ;;
  "")
    echo "=============================================="
    echo "  AOS Lite — Easy Installer for iPad 6 (j71b)"
    echo "=============================================="
    echo "  1) Build local AOS Lite image (Mac/ARM64 Linux)"
    echo "  2) Safe RAM-only test boot on iPad 6 (orchard run)"
    echo "  3) Install AOS Lite to iPad 6 (orchard install)"
    echo "  4) Boot installed AOS Lite from DFU (orchard launch)"
    echo "  5) Install from your GitHub Actions release"
    echo "  6) Run pre-flight self-checks"
    echo "  q) Quit"
    echo
    read -r -p "Choose [1-6/q]: " choice
    case "$choice" in
      1) do_build ;;
      2) do_test_ram ;;
      3) do_install ;;
      4) do_launch ;;
      5)
        read -r -p "GitHub repo (username/repo): " slug
        read -r -p "Release tag [v0.6.2]: " tag
        do_from_github "$slug" "${tag:-v0.6.2}"
        ;;
      6) do_check ;;
      q|Q) exit 0 ;;
      *) echo "Invalid option." >&2; exit 2 ;;
    esac
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
