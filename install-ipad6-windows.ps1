# AOS Lite - Guided Installer & Cloud Build Helper for iPad 6 (j71b) on Windows
# Double-click Install-AOS-Lite-iPad6.bat or run:
#   powershell -ExecutionPolicy Bypass -File .\install-ipad6-windows.ps1

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RepoRoot

function Test-Tool($name) {
    return [bool](Get-Command $name -ErrorAction SilentlyContinue)
}

function Show-Header {
    Clear-Host
    Write-Host "=====================================================" -ForegroundColor Cyan
    Write-Host "   AOS Lite - Easy Installer for iPad 6 (j71b)       " -ForegroundColor Green
    Write-Host "=====================================================" -ForegroundColor Cyan
    Write-Host ""
    $gitOk = if (Test-Tool 'git') { '[OK]' } else { '[MISSING - install Git for Windows]' }
    $wslOk = if (Test-Tool 'wsl') { '[OK]' } else { '[MISSING - run: wsl --install]' }
    $usbOk = if (Test-Tool 'usbipd') { '[OK]' } else { '[NOT INSTALLED - Option 2 installs it]' }
    Write-Host ("  Git    : " + $gitOk)
    Write-Host ("  WSL    : " + $wslOk)
    Write-Host ("  usbipd : " + $usbOk)
    Write-Host ""
    Write-Host "  Checklist before flashing your iPad 6:" -ForegroundColor Yellow
    Write-Host "   - Find My / Activation Lock OFF (clean unlocked iPad)"
    Write-Host "   - At least 9 GiB free space (Resize APFS on iPadOS)"
    Write-Host "   - USB-A to Lightning or third-party USB-C to Lightning cable"
    Write-Host ""
}

function Push-CloudBuild {
    if (-not (Test-Tool 'git')) {
        Write-Host "Git is required. Install it from https://git-scm.com/download/win" -ForegroundColor Red
        return
    }
    $remote = Read-Host "Enter your empty GitHub repo URL (e.g. https://github.com/YOURNAME/aos-lite.git)"
    if ([string]::IsNullOrWhiteSpace($remote)) { Write-Host "Cancelled." -ForegroundColor Yellow; return }
    $tag = Read-Host "Release tag [v0.6.2]"
    if ([string]::IsNullOrWhiteSpace($tag)) { $tag = 'v0.6.2' }

    if (-not (Test-Path (Join-Path $RepoRoot '.git'))) {
        git init -b main
    }
    if (-not (git config user.name)) {
        git config user.name "AOS Lite Builder"
    }
    if (-not (git config user.email)) {
        git config user.email "builder@aos-lite.local"
    }
    git add -A
    $status = git status --porcelain
    if ($status) {
        git commit -m "AOS Lite for iPad 6 ($tag)"
    }
    $existingTag = git tag -l $tag
    if (-not $existingTag) {
        git tag $tag
    }
    $hasOrigin = git remote
    if ($hasOrigin -contains 'origin') {
        git remote set-url origin $remote
    } else {
        git remote add origin $remote
    }
    Write-Host "Pushing branch main and tag $tag to GitHub..." -ForegroundColor Cyan
    git push -u origin main --tags
    Write-Host ""
    Write-Host "Done! Open your GitHub repository -> Actions tab -> wait ~12 min for 'Build AOS Lite'." -ForegroundColor Green
    Write-Host "Once green, return here and pick Option 2 (USB) then Option 3 (Install in WSL)." -ForegroundColor Green
}

function Setup-UsbPassthrough {
    if (-not (Test-Tool 'usbipd')) {
        Write-Host "Installing usbipd-win via winget..." -ForegroundColor Cyan
        if (Test-Tool 'winget') {
            winget install --exact --id dorssel.usbipd-win
            Write-Host "Restart this window after usbipd-win finishes installing, then run Option 2 again." -ForegroundColor Yellow
            return
        } else {
            Write-Host "Install usbipd-win from https://github.com/dorssel/usbipd-win/releases" -ForegroundColor Red
            return
        }
    }

    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($isAdmin) {
        Write-Host "Applying Apple DFU/Recovery/Pongo auto-bind policies..." -ForegroundColor Cyan
        $ids = @(0x1227,0x1281,0x1014,0x4141,0x4142,0x4144,0x4145,0x4146) + (0x1290..0x12af)
        foreach ($id in $ids) {
            $hwid = ('05ac:{0:x4}' -f $id)
            usbipd policy add --effect Allow --operation AutoBind --hardware-id $hwid 2>$null | Out-Null
        }
        usbipd policy add --effect Allow --operation AutoBind --hardware-id 1209:316d 2>$null | Out-Null
        Write-Host "USB auto-bind policies configured." -ForegroundColor Green
    } else {
        Write-Host "Note: Run as Administrator once if Windows prompts for USB policy setup." -ForegroundColor Yellow
    }

    Write-Host ""
    Write-Host "Connected USB devices:" -ForegroundColor Cyan
    usbipd list
    Write-Host ""
    $busid = Read-Host "Enter your iPad BUSID to attach to WSL (e.g. 1-4, or press Enter to skip)"
    if (-not [string]::IsNullOrWhiteSpace($busid)) {
        usbipd bind --busid $busid 2>$null | Out-Null
        usbipd attach --wsl --auto-attach --busid $busid
        Write-Host "Attached BUSID $busid to WSL (auto-attach enabled)." -ForegroundColor Green
    }
}

function Run-WslInstall {
    if (-not (Test-Tool 'wsl')) {
        Write-Host "WSL is not installed. Run 'wsl --install' in Administrator PowerShell and reboot." -ForegroundColor Red
        return
    }
    $slug = Read-Host "Enter your GitHub repo (YOURNAME/aos-lite)"
    if ($slug -notmatch '^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$' -or $slug -like '*..*' -or $slug -match '^(\./|.*/\.$)') {
        Write-Host "Invalid repo format. Expected: username/reponame" -ForegroundColor Red
        return
    }
    $tag = Read-Host "Release tag [v0.6.2] (or type 'dev' for latest main build)"
    if ([string]::IsNullOrWhiteSpace($tag)) { $tag = 'v0.6.2' }
    if ($tag -notmatch '^[A-Za-z0-9._-]+$' -or $tag -eq '.' -or $tag -like '*..*') {
        Write-Host "Invalid tag name." -ForegroundColor Red
        return
    }
    $url = "https://github.com/$slug/releases/download/$tag/install.sh"
    Write-Host "Downloading AOS Lite installer inside WSL from: $url" -ForegroundColor Cyan
    $wslScript = @'
#!/usr/bin/env bash
set -u
tmp=$(mktemp -t aos-lite-install.XXXXXX.sh)
cleanup() { rm -f -- "$tmp"; }
trap cleanup EXIT
url="$1"
curl -fsSL "$url" -o "$tmp" || exit 1
if [ ! -s "$tmp" ] || ! head -n1 "$tmp" | grep -q '^#!'; then
  echo "ERROR: Downloaded install.sh is empty or not a shell script." >&2
  exit 1
fi
actual=$(sha256sum "$tmp" | awk '{print $1}')
if exp=$(curl -fsSL "$url.sha256" 2>/dev/null | awk '{print tolower($1)}') && [ -n "$exp" ]; then
  if ! echo "$exp" | grep -Eq '^[0-9a-f]{64}$'; then
    echo "ERROR: Invalid install.sh.sha256 format." >&2
    exit 1
  fi
  if [ "$actual" != "$exp" ]; then
    echo "ERROR: SHA-256 mismatch! Expected $exp, got $actual." >&2
    exit 1
  fi
  echo "SHA-256 verified: $actual"
else
  echo "WARNING: No install.sh.sha256 published. Downloaded SHA-256: $actual" >&2
  read -r -p "Run downloaded installer script? [y/N]: " ans
  case "$ans" in [yY]|[yY][eE][sS]) ;; *) echo "Cancelled."; exit 1 ;; esac
fi
sh "$tmp"
'@
    $tmpWin = [IO.Path]::Combine([IO.Path]::GetTempPath(), "aos-lite-wsl-" + [guid]::NewGuid().ToString("N") + ".sh")
    [IO.File]::WriteAllText($tmpWin, ($wslScript -replace "`r`n", "`n") + "`n", (New-Object System.Text.UTF8Encoding($false)))
    try {
        $drive = $tmpWin.Substring(0, 1).ToLower()
        $rest = ($tmpWin.Substring(3) -replace '\\', '/')
        $wslPath = "/mnt/$drive/$rest"
        wsl -- bash "$wslPath" "$url"
    } finally {
        Remove-Item -LiteralPath $tmpWin -Force -ErrorAction SilentlyContinue
    }
}

function Launch-InstalledAosLite {
    if (-not (Test-Tool 'wsl')) {
        Write-Host "WSL is not installed." -ForegroundColor Red
        return
    }
    Write-Host "Put your iPad 6 into DFU mode, then press Enter to run 'orchard launch' in WSL..." -ForegroundColor Yellow
    [void](Read-Host)
    wsl -- bash -lc 'export PATH="$HOME/.local/bin:$PATH"; orchard launch'
}

function Run-PreflightCheck {
    Write-Host "Running AOS Lite pre-flight verification..." -ForegroundColor Cyan
    $cfgPath = Join-Path $RepoRoot 'orchard.local.toml'
    if (-not (Test-Path $cfgPath)) {
        Write-Host "[WARN] orchard.local.toml missing - creating default for iPad 6 (j71b)" -ForegroundColor Yellow
        [IO.File]::WriteAllText($cfgPath, "device = `"j71b`"`n", (New-Object System.Text.UTF8Encoding($false)))
    } else {
        Write-Host "[OK] orchard.local.toml found (iPad 6 target)" -ForegroundColor Green
    }
    if (Test-Tool 'python') {
        python -m unittest tests.test_aos_lite
        if ($LASTEXITCODE -eq 0) {
            Write-Host "[OK] All AOS Lite tests passed - ready to build!" -ForegroundColor Green
        } else {
            Write-Host "[FAIL] AOS Lite tests reported an error." -ForegroundColor Red
        }
    } else {
        Write-Host "[INFO] Python not installed on Windows (GitHub Actions runs the full test suite automatically)." -ForegroundColor Yellow
    }
}

$running = $true
while ($running) {
    Show-Header
    Write-Host "  [1] Build AOS Lite for iPad 6 in GitHub Cloud (Free, ~12 min)"
    Write-Host "  [2] Setup Windows USB Passthrough (usbipd-win) for iPad 6"
    Write-Host "  [3] Flash AOS Lite onto iPad 6 via WSL"
    Write-Host "  [4] Boot / Wake Installed AOS Lite from DFU (orchard launch)"
    Write-Host "  [5] Run Pre-Flight Self-Check (verify AOS Lite before build)"
    Write-Host "  [Q] Quit"
    Write-Host ""
    $choice = Read-Host "Choose an option"
    switch ($choice.ToUpper()) {
        '1' { Push-CloudBuild; [void](Read-Host "Press Enter to continue") }
        '2' { Setup-UsbPassthrough; [void](Read-Host "Press Enter to continue") }
        '3' { Run-WslInstall; [void](Read-Host "Press Enter to continue") }
        '4' { Launch-InstalledAosLite; [void](Read-Host "Press Enter to continue") }
        '5' { Run-PreflightCheck; [void](Read-Host "Press Enter to continue") }
        'Q' { $running = $false }
        default { Write-Host "Please pick 1-5 or Q." -ForegroundColor Yellow; Start-Sleep -Seconds 1 }
    }
}
