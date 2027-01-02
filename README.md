# AOS Lite

A lightweight, touch-polished Linux desktop for Apple A-series iPads, iPhones and iPods. Built on Arch Linux ARM and Orchard Linux, tuned for low-RAM efficiency, responsive touch interaction, **AOS Hub** (`aos-hub`) with **Omni Recover Pro** (`aos-recover`) & **Easy Linux App Installer** (`aos-app-install`), true touch split-screen multitasking on every A5–A13 board (`aos-tile`), cross-platform local Wi-Fi file drop (`aos-drop`), system-wide AdGuard/Quad9 ad-blocking DNS (`omarchy-dns`), USB-only SSH firewall defaults (`aos-firewall`), encrypted Private Vault (`aos-vault`), SHA-256 backups (`aos-backup`), 12-point hardware self-test (`aos-doctor`), and real battery health/cycle transparency (`aos-health`).

## UI Preview *(concept mockups)*

| Home Screen & Control Center | AOS Hub · Overview |
|---|---|
| ![AOS Lite Home Screen & Control Center concept mockup on iPad 6](docs/screenshots/aos-lite-home-mockup.jpg) | ![AOS Hub Overview concept mockup on iPad 6](docs/screenshots/aos-lite-hub-mockup.jpg) |

*Note: Images above are concept UI mockups styled after AOS Lite on iPad 6 (`j71b`), not photos captured from live hardware.*

<!-- supported:start -->

**For the whole Apple A-series platform, A5 to MT8127.** Installs confirmed on A5, A5X, A6, A7, A8, A8X, A9, A9X, A10, A10X, A11, A12, MSM8974 Pro and MT8127.

**Installed and running on** the iPad mini 1, iPhone 4s, iPad 3, iPhone 5, iPad Air, iPad mini 2, iPad mini 3, iPhone 5s, iPad mini 4, iPhone 6, iPhone 6 Plus, iPod touch 6, iPad Air 2, iPad 5, iPhone 6s, iPhone 6s Plus, iPhone SE, iPad Pro 12.9-inch, iPad Pro 9.7-inch, iPad 6, iPad 7, iPhone 7, iPhone 7 Plus, Apple TV 4K (1st generation), iPad Pro (10.5-inch), iPad Pro 2 (12.9-inch), iPhone 8, iPhone 8 Plus, iPhone X, iPad 8, iPad mini 5, iPhone XR, iPhone XS, iPhone XS Max, Galaxy S5 (SM-G900F) and Fire TV Stick (2nd generation).

**Fully GPU-accelerated desktop on** the iPad mini 1, iPhone 4s, iPad 3, iPhone 5, iPad mini 2, iPad mini 4, iPhone 6, iPhone 6 Plus, iPod touch 6, iPad 5, iPhone 6s, iPhone 6s Plus, iPhone SE, iPad Pro 9.7-inch, iPad 6, iPad 7, iPhone 7, iPhone 7 Plus, iPad Pro (10.5-inch), iPad Pro 2 (12.9-inch), iPhone 8, iPhone 8 Plus, iPhone X, iPad 8, iPhone XR, iPhone XS Max, Galaxy S5 (SM-G900F) and Fire TV Stick (2nd generation).

<!-- supported:end -->

Every device and feature: [Does my device work?](https://github.com/OrchardLinux/orchard/blob/main/docs/compatibility.md#does-my-device-work)

## Easy Install (AOS Lite — iPad 6 & All Supported Devices)

As with installing any system, back up anything on the device you want to keep and make sure **Find My / Activation Lock is OFF**. Apple's official USB-C to Lightning cable isn't supported; use a **USB-A to Lightning** cable or a **third-party USB-C to Lightning** cable.

- **On Windows (easiest for iPad 6):** Double-click **`Install-AOS-Lite-iPad6.bat`** (opens the graphical installer [`install-ipad6-gui.py`](install-ipad6-gui.py); pass `--cli` for [`install-ipad6-windows.ps1`](install-ipad6-windows.ps1)) to set up WSL USB passthrough (`usbipd-win`), flash your iPad 6, or boot AOS Lite from DFU. Full walkthrough: [docs/ipad-6-install.md](docs/ipad-6-install.md).
- **On Linux (any distro — Ubuntu, Debian, Mint, Pop!_OS, Fedora, Arch, Manjaro, openSUSE, Alpine):** Run **`./Install-AOS-Lite-iPad6-Linux.sh`** (GUI with **GTK 3 → Tkinter → CLI** fallback) to auto-detect your distro, install `curl`/`usbutils` + Apple DFU `udev` rules for non-root flashing, set up Orchard CLI, flash AOS Lite, and boot from DFU. Add `--install-menu` to pin it to your desktop app menu.
- **On Mac, Linux, or WSL (CLI):** Run **`./install-ipad6.sh`** (supports `--gui`, `--build`, `--test` RAM boot, `--install`, `--launch`, and `--from-github USER/REPO [TAG]`).
- **Stock upstream Omarchy A (without your local AOS Lite customizations):** On Mac or Linux, run:

```sh
curl -fsSL https://github.com/OrchardLinux/omarchy-a/releases/latest/download/install.sh | sh
```

**Orchard** opens and guides you through the rest (add `-s -- --cli` for terminal mode). It works with these [devices](https://github.com/OrchardLinux/orchard/blob/main/docs/compatibility.md).

Update from the device with **Update > AOS Lite** in the menu (or **Settings > Software Update**). Fresh AOS Lite images default to the signed **stable** channel (`[orchard]`) with a default-deny inbound firewall (`aos-firewall.service`) that restricts key-only SSH to USB (`172.16.42.1`) unless **SSH over Wi-Fi** is explicitly turned on in **Settings > Privacy & Security > Remote Access** (`aos-firewall wifi-ssh on`). To track every merged change and Orchard's dev kernel instead, choose **Update > Channel > Edge** (`omarchy-channel-set edge`), and **Stable** (`omarchy-channel-set stable`) returns at any time. The Linux storage is not encrypted (use `aos-vault` for an encrypted `~/Private` folder). For problems, see [Troubleshooting](docs/troubleshooting.md).

## How it works

An iPad cannot boot a Linux installer like a PC boots an ISO. [How AOS Lite gets from DFU to desktop](docs/how-it-works.md) explains the boot path, release format, device runtime, and installation lifecycle.

## Contribute or bring up a device

- **Desktop:** improve touch interaction, the shell, AOS Hub, applications, and desktop integration here.
- **Hardware and host tooling:** contribute kernel patches, device trees, firmware recipes, runtime support, device adapters, boot transports and installation workflows to [orchard](https://github.com/OrchardLinux/orchard).
- **Create your own remix:** customize the desktop, root filesystem, and image policy using the same release format; [Minimal Alpine](https://github.com/OrchardLinux/alpine) provides a smaller, Alpine-based example.

See [CONTRIBUTING.md](CONTRIBUTING.md) for bring-up guidance and [BUILD.md](BUILD.md) for image assembly and validation.

## Development

This repository is the distribution: desktop, root filesystem and release. The
hardware support lives in [orchard](https://github.com/OrchardLinux/orchard) and
the `orchard` command in [tools](https://github.com/OrchardLinux/tools); install
the command once:

```sh
curl -fsSL https://github.com/OrchardLinux/tools/releases/latest/download/install.sh | sh
```

Here, `orchard` builds from orchard's newest dev build, whose static tools
(BusyBox, dropbear) the root takes as they are. The release is the root alone:
kernels, m1n1, Pongo and install tools come at install time from the Orchard
build the user chooses. To work against your own orchard
checkout, e.g. a branch with a driver you need, run that checkout's launcher
instead (`../orchard-installer/bin/orchard build`): it is the same command on
that checkout. To test package changes (Labwc,
wlroots, Mesa, …) before they are published, keep a checkout of
[OrchardLinux/packages](https://github.com/OrchardLinux/packages) beside this one
(`../packages`): `orchard build` then builds every package of the image whose
recipe there differs from the published one, caches it by recipe, installs it in
place of `[orchard]`'s, and prints which packages it built. A checkout elsewhere
is `--packages DIR`. A gitignored `orchard.local.toml` may hold your board and
that choice:

```toml
device = "j71b"
# packages = "../somewhere/packages"   # another checkout; false: published packages only
```

`orchard.toml` (its `[release]` table) makes this checkout an orchard distribution:

```sh
orchard build        # every component that changed, then a release in out/releases/dev-DATE-TIME
orchard run          # build, then start that release's recovery on the attached iPad, from RAM
orchard install      # install the last build
../orchard/bin/orchard python -m unittest discover -s tests   # in an orchard checkout's Python environment
```

`orchard build` runs `tools/build.py`, which keeps each component (desktop,
base, artwork, …) in `out/components/` and rebuilds it only when its files
change; orchard brings the static tools the root carries.
[BUILD.md](BUILD.md) describes the steps one by one.

RAM experiments and device bring-up happen in orchard itself, with its
[examples](https://github.com/OrchardLinux/orchard/tree/main/examples) and
[bring-up guide](https://github.com/OrchardLinux/orchard/blob/main/docs/device-bring-up.md).

## More than an installer

Hardware work before and after installation (recovery boot, device-tree capture, firmware preparation, RAM experiments, bringing up a new device) happens with [orchard](https://github.com/OrchardLinux/orchard) from a checkout; see its [device bring-up guide](https://github.com/OrchardLinux/orchard/blob/main/docs/device-bring-up.md).

## Troubleshooting

See [Troubleshooting](docs/troubleshooting.md) for USB connectivity, diagnostics, and failed installations.
