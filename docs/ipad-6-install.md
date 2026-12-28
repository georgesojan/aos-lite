# Installing AOS Lite on iPad 6 (`j71b`)

**AOS Lite** in this workspace is already configured and pre-targeted for the **iPad 6 (6th generation, Apple A10 Fusion, 2 GB RAM, 64-bit `aarch64`)** via `orchard.local.toml` (`device = "j71b"`).

> **Fastest way (guided installer):**
> - **Windows:** Double-click **`Install-AOS-Lite-iPad6.bat`** in the project root.
> - **Linux (any distro — Ubuntu, Debian, Mint, Pop!_OS, Fedora, Arch, openSUSE, Alpine):** Run **`./Install-AOS-Lite-iPad6-Linux.sh`** (GUI with GTK 3 → Tkinter → CLI fallback; installs USB `udev` rules for non-root DFU flashing).
> - **Mac / Linux / WSL (CLI):** Run **`./install-ipad6.sh`** in the project root.
>
> For the **iPad 6 Cellular (`A1954`)**, change `device = "j71b"` in `orchard.local.toml` to `"j72b"` after checking [Orchard's compatibility table](https://github.com/OrchardLinux/orchard/blob/main/docs/compatibility.md#does-my-device-work).

## Why the flashable `.zst` image cannot be compiled directly on Windows

Building the final `root.blocks.zst` rootfs requires compiling ARM64 C helpers (`wvkbd`, `wtype`, `omarchy-powerd`, `omarchy-powerprofilesd`, `omarchy-keyboard`) and assembling Arch Linux ARM packages (`pacman`) inside an **ARM64 Linux container** (`Podman`). You have two clean ways to compile and flash it:

---

## Option 1 — Build in the cloud for free (Best if you only have a Windows laptop)

This repository already includes [.github/workflows/build.yml](../.github/workflows/build.yml), which builds the full audited **ARM64 iPad 6 AOS Lite image** on GitHub's free macOS + ARM64 Linux runners in ~12 minutes.

### 1. Push this folder to your own GitHub repository
Create a new public (or private) GitHub repo (for example `aos-lite`), then run inside this folder:

```sh
git init -b main
git add -A
git commit -m "AOS Lite for iPad 6"
git tag v0.6.2
git remote add origin https://github.com/<YOUR-USERNAME>/aos-lite.git
git push -u origin main --tags
```

Open the **Actions** tab on GitHub and wait for **Build AOS Lite** to finish (~12 min). It publishes a ready-to-install release with `install.sh`, `root.blocks.zst`, `root.map.json`, `release.toml`, and `logo.bin`.

### 2. Prepare your iPad 6
1. Back up your iPad and ensure **Find My / Activation Lock is OFF**.
2. Use [Resize APFS](https://github.com/OrchardLinux/resize-apfs) on iPadOS to free at least **9 GiB** (20–40 GiB recommended on a 128 GB iPad 6).
3. Connect the iPad 6 using a **USB-A to Lightning** cable or a **non-Apple USB-C to Lightning** cable (Apple's official USB-C to Lightning cable does not support checkm8/DFU).

### 3. Install from Windows (via WSL + `usbipd-win`)
In **Windows PowerShell (Administrator)**, install `usbipd-win` once if you don't have it:

```powershell
winget install dorssel.usbipd-win
```

Then open **Ubuntu / WSL** and run your GitHub release's installer:

```sh
curl -fsSL https://github.com/<YOUR-USERNAME>/aos-lite/releases/download/v0.6.2/install.sh | sh
```

*(Or use `/releases/download/dev/install.sh` for your latest `main` build. See [Troubleshooting](troubleshooting.md#installing-from-windows-wsl) if Windows prompts for USB passthrough.)*

---

## Option 2 — Build locally on a Mac or ARM64 Linux computer

1. Install the Orchard CLI once:
   ```sh
   curl -fsSL https://github.com/OrchardLinux/tools/releases/latest/download/install.sh | sh
   ```
2. Copy this workspace folder to your Mac/Linux machine (with `uv`, `zstd`, and ARM64 Podman installed) and run:
   ```sh
   OMARCHY_A_VERSION=0.6.2 orchard build   # builds AOS Lite for iPad 6 (aarch64)
   orchard run                             # safe RAM-only boot test (touches nothing on disk)
   orchard install                         # flashes AOS Lite alongside iPadOS
   ```

---

## Booting & First-Use Commands on iPad 6

- **AOS Hub (Home screen app):** Tap the **AOS Hub** icon on the Home screen dock (or run `aos-hub [overview|tools|apps|recover]`) for live RAM/zram & battery health telemetry, inline 12-point self-test, 1-tap quick tools, the **Easy Linux App Hub** (`aos-app-install` — live Arch ARM package search, 1-tap packs, Flathub setup, `.AppImage` support, and 0-MB Web Apps), and **Omni Recover Pro** (`aos-recover` — selective Trash recovery, built-in offline disk-image signature carver, USB/SD PhotoRec/TestDisk/ddrescue recovery, and SHA-256 backup restore).
- **Cold boot (tethered):** Put the iPad 6 into DFU mode and run `orchard launch` from your computer.
- **Control Center:** Swipe down from the top bar for **Wi-Fi / Bluetooth**, **Brightness / Volume**, **Media**, **Airplane**, **Emoji**, **Clipboard**, **Shot**, and **Split View & Windows** (4-way touch split screen).
- **System-wide Ad-Block:** Open **Control Center → Wi-Fi** and tap **AdGuard**, or run `omarchy-dns AdGuard`.
- **Cross-platform File Transfer (Windows / Android / Mac / Linux):** Run `aos-drop` (or **Menu → Share → AOS Drop (Wi-Fi)**) and scan the QR code from any browser.
- **First-boot hardware self-test:** Run `aos-doctor` (or **Settings → Software Update → System Self-Test**) to verify all 12 hardware, GPU, NVMe, zram, firewall, and safety checks on your iPad 6.
- **Hardware & Security Health:** Open **Settings → About** or run `aos-health`.
- **Encrypted Private Vault (`~/Private`):** Run `aos-vault init` (or **Settings → Privacy & Security → Private Vault**) to keep private files encrypted with AES-256 + PBKDF2-SHA256 (or `gocryptfs`) even though the ext4 root partition is unencrypted.
- **Verified Backups:** Run `aos-backup create` (or **Settings → Software Update → Backup & Restore**) to create SHA-256 verified backups in `~/Backups/` that you can send off-device via **AOS Drop**.
- **SSH over USB (default-safe):** `ssh tablet@172.16.42.1` (inbound Wi-Fi SSH stays blocked by `aos-firewall` unless enabled in **Settings → Privacy & Security → Remote Access**).
