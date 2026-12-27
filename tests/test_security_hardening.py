"""Security hardening regression tests for AOS Lite (iPad 6)."""

import importlib.machinery
import importlib.util
from pathlib import Path
import tarfile
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

PROJECT = Path(__file__).resolve().parents[1]
BIN = PROJECT / "desktop/shell/bin"
OVERLAY = PROJECT / "system/overlay"


def _load_script(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class AosLiteSecurityHardening(unittest.TestCase):
    def test_firewall_and_sysctl_hardening(self):
        nft = (OVERLAY / "etc/aos-lite/firewall.nft").read_text(encoding="utf-8")
        self.assertNotIn("nd-redirect", nft)

        apply_fw = (OVERLAY / "usr/lib/omarchy-a/apply-firewall").read_text(encoding="utf-8")
        self.assertIn("CRITICAL: nftables failed", apply_fw)
        self.assertIn("for tool in iptables ip6tables", apply_fw)

        sysctl = (OVERLAY / "etc/sysctl.d/90-aos-lite-security.conf").read_text(encoding="utf-8")
        for line in (
            "kernel.unprivileged_bpf_disabled = 1",
            "fs.protected_symlinks = 1",
            "fs.protected_hardlinks = 1",
            "fs.protected_fifos = 2",
            "fs.protected_regular = 2",
            "fs.suid_dumpable = 0",
            "net.ipv4.icmp_echo_ignore_broadcasts = 1",
            "net.ipv4.conf.all.accept_source_route = 0",
            "net.ipv6.conf.all.accept_source_route = 0",
        ):
            self.assertIn(line, sysctl)

    def test_vault_encrypt_then_mac_and_fd_passphrase(self):
        vault = (BIN / "aos-vault").read_text(encoding="utf-8")
        self.assertIn("HMAC_FILE=", vault)
        self.assertIn("compute_file_hmac", vault)
        self.assertIn("-pass fd:3", vault)
        self.assertNotIn("env:VAULT_PASS", vault)
        self.assertIn("--no-same-owner --no-same-permissions", vault)
        self.assertIn("verify_tar_safe", vault)

    def test_2gb_ram_budget_500m_os_and_1536m_apps(self):
        gen = (OVERLAY / "usr/lib/systemd/system-generators/omarchy-a-small-ram").read_text(encoding="utf-8")
        self.assertIn('[ "$mem" -lt 2560 ]', gen)
        self.assertIn('[ "$mem" -ge 1536 ]', gen)
        self.assertIn("MemoryHigh=160M", gen)
        self.assertIn("MemoryMax=224M", gen)
        self.assertIn("MemorySwapMax=128M", gen)
        self.assertIn("MemoryHigh=276M", gen)
        # 224 + 276 = 500 MiB combined OS userspace budget.
        self.assertEqual(224 + 276, 500)
        self.assertIn("MemoryHigh=1408M", gen)
        self.assertIn("MemoryMax=1536M", gen)
        # Never put a hard MemoryMax on user.slice or session-.scope (would throttle apps / crash UI).
        self.assertNotIn('user.slice.d', gen)
        self.assertNotIn('MemoryMax=276M', gen)

    def test_antifreeze_protections(self):
        oomd = (OVERLAY / "etc/systemd/oomd.conf.d/90-aos-lite-antifreeze.conf").read_text(encoding="utf-8")
        self.assertIn("SwapUsedLimit=85%", oomd)
        self.assertIn("DefaultMemoryPressureLimit=60%", oomd)
        self.assertIn("DefaultMemoryPressureDurationSec=15s", oomd)
        # Preserve test_oomd invariant: no systemd-oomd.service.d override.
        self.assertFalse((OVERLAY / "usr/lib/systemd/system/systemd-oomd.service.d").exists())

        sysctl = (OVERLAY / "etc/sysctl.d/95-aos-lite-antifreeze.conf").read_text(encoding="utf-8")
        for line in (
            "vm.min_free_kbytes = 32768",
            "vm.oom_kill_allocating_task = 0",
            "vm.dirty_background_bytes = 16777216",
            "vm.dirty_bytes = 67108864",
            "kernel.hung_task_timeout_secs = 60",
            "kernel.panic = 10",
            "kernel.sysrq = 176",
        ):
            self.assertIn(line, sysctl)

        seatd = (OVERLAY / "usr/lib/systemd/system/seatd.service.d/20-aos-lite-antifreeze.conf").read_text(encoding="utf-8")
        self.assertIn("OOMScoreAdjust=-500", seatd)
        self.assertIn("Restart=always", seatd)

    def test_appimage_desktop_escaping_and_installer_hash_verification(self):
        app_inst = (BIN / "aos-app-install").read_text(encoding="utf-8")
        self.assertIn("desktop_exec_quote()", app_inst)
        self.assertIn("tr -d '\\000-\\037\\177'", app_inst)
        self.assertIn("Exec=$exec_val", app_inst)

        sh_inst = (PROJECT / "install-ipad6.sh").read_text(encoding="utf-8")
        self.assertNotIn('curl -fsSL "$url" | sh', sh_inst)
        self.assertIn("SHA-256 verified", sh_inst)
        self.assertIn("Invalid install.sh.sha256 format", sh_inst)

        ps_inst = (PROJECT / "install-ipad6-windows.ps1").read_text(encoding="utf-8")
        self.assertNotIn("curl -fsSL '$url' | sh", ps_inst)
        self.assertIn("SHA-256 verified", ps_inst)
        self.assertIn("Invalid install.sh.sha256 format", ps_inst)

    def test_aos_backup_require_checksum_and_max_bytes(self):
        mod = _load_script("aos_backup_sec", BIN / "aos-backup")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            (home / "Documents").mkdir(parents=True)
            (home / "Documents/data.txt").write_text("0123456789" * 100, encoding="utf-8")
            archive, _meta = mod.create_backup(home, root / "backups")

            # Removing sidecar fails when require_checksum=True.
            sidecar = archive.with_suffix(archive.suffix + ".sha256.json")
            saved_meta = sidecar.read_bytes()
            sidecar.unlink()
            with self.assertRaisesRegex(ValueError, "Missing required SHA-256"):
                mod.verify_and_restore(archive, root / "r1", require_checksum=True)

            # Restoring sidecar works, but tiny max_bytes cap aborts tar-bomb style expansion.
            sidecar.write_bytes(saved_meta)
            with self.assertRaisesRegex(ValueError, "safety limit"):
                mod.verify_and_restore(archive, root / "r2", require_checksum=True, max_bytes=100)

            # Special symlink entry inside archive is rejected.
            sym_tar = root / "sym.tar.gz"
            with tarfile.open(sym_tar, "w:gz") as tf:
                ti = tarfile.TarInfo("evil-link")
                ti.type = tarfile.SYMTYPE
                ti.linkname = "/etc/passwd"
                tf.addfile(ti)
            with self.assertRaisesRegex(ValueError, "special member"):
                mod.verify_and_restore(sym_tar, root / "r3")

    def test_aos_drop_token_entropy_headers_size_cap_and_rate_limit(self):
        mod = _load_script("aos_drop_sec", BIN / "aos-drop")
        with tempfile.TemporaryDirectory() as tmp:
            server, token = mod.create_server(tmp, bind="127.0.0.1", port=0, max_upload_bytes=64)
            # 128-bit urlsafe token is 22 chars long (vs old 8-char 48-bit token).
            self.assertGreaterEqual(len(token), 22)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                # Security headers present on HTML response.
                with urllib.request.urlopen(f"{base}/?token={token}") as resp:
                    self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                    self.assertEqual(resp.headers.get("Referrer-Policy"), "no-referrer")
                    self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
                    self.assertIn("default-src 'self'", resp.headers.get("Content-Security-Policy", ""))

                # Oversized upload rejected with 413.
                req_big = urllib.request.Request(
                    f"{base}/upload?token={token}",
                    data=b"A" * 128,
                    headers={"X-Filename": "big.bin", "Content-Type": "application/octet-stream"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req_big)
                self.assertEqual(ctx.exception.code, 413)

                # Repeated invalid tokens trigger 429 rate limit.
                codes = []
                for _ in range(12):
                    try:
                        urllib.request.urlopen(f"{base}/?token=wrong")
                    except urllib.error.HTTPError as err:
                        codes.append(err.code)
                self.assertIn(403, codes)
                self.assertIn(429, codes)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
