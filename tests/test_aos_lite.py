"""AOS Lite branding, Lite performance/RAM tuning, live Control Center Media, and touch overlays."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

PROJECT = Path(__file__).resolve().parents[1]
SHELL = PROJECT / 'desktop/shell/shell'
BIN = PROJECT / 'desktop/shell/bin'
OVERLAY = PROJECT / 'system/overlay'


class AosLiteBranding(unittest.TestCase):
    def test_os_release_and_orchard_compatibility(self):
        fields = dict(line.split('=', 1)
                      for line in (OVERLAY / 'etc/os-release').read_text(encoding='utf-8').splitlines()
                      if '=' in line)
        self.assertEqual(fields['NAME'], '"AOS Lite"')
        self.assertEqual(fields['PRETTY_NAME'], '"AOS Lite"')
        self.assertEqual(fields['ID'], 'aos-lite')
        self.assertIn('arch', fields['ID_LIKE'])
        self.assertIn('omarchy', fields['ID_LIKE'])
        # Keep internal orchard distribution identity intact for full Orchard compatibility.
        self.assertIn('name = "omarchy-a"', (PROJECT / 'orchard.toml').read_text(encoding='utf-8'))

    def test_fastfetch_reports_aos_lite_accurate_gpu_and_update_status(self):
        cfg = (PROJECT / 'desktop/shell/fastfetch/config.jsonc').read_text(encoding='utf-8')
        self.assertIn('AOS Lite $version', cfg)
        self.assertIn('PowerVR (Zink on Vulkan)', cfg)
        self.assertIn('PowerVR SGX543 (OpenGL ES 2)', cfg)
        self.assertIn('Asahi (OpenGL / Vulkan)', cfg)
        self.assertNotIn("printf 'Not configured'", cfg)

    def test_ascii_artwork_and_boot_svg_are_valid(self):
        compact_lines = (PROJECT / 'desktop/shell/fastfetch/about-compact.txt').read_text(encoding='utf-8').splitlines()
        self.assertTrue(compact_lines)
        self.assertLessEqual(max(len(line) for line in compact_lines), 28)
        self.assertIn('A O S', '\n'.join(compact_lines))
        svg_root = ET.fromstring((PROJECT / 'boot/artwork/aos-lite-logo.svg').read_text(encoding='utf-8'))
        self.assertEqual(svg_root.attrib.get('viewBox'), '0 0 1200 1200')

    def test_shell_i18n_and_hostname_use_aos_lite(self):
        strings = json.loads((PROJECT / 'desktop/shell/default/i18n/en/shell.json').read_text(encoding='utf-8'))
        self.assertEqual(strings['power.menu'], 'AOS Lite Menu')
        self.assertEqual(strings['power.screenshot'], 'Screenshot')
        self.assertEqual(strings['controlCenter.mediaPlaying'], 'Playing')
        self.assertEqual(strings['controlCenter.mediaPaused'], 'Paused')
        self.assertIn("printf 'aos-lite\\n' > \"$root/etc/hostname\"",
                      (PROJECT / 'system/assemble-rootfs').read_text(encoding='utf-8'))


class LitePerformanceTuning(unittest.TestCase):
    def test_coredump_storage_disabled(self):
        text = (OVERLAY / 'etc/systemd/coredump.conf.d/90-aos-lite.conf').read_text(encoding='utf-8')
        self.assertIn('Storage=none', text)
        self.assertIn('ProcessSizeMax=0', text)

    def test_sysctl_and_journald_reduce_wakeups_and_flash_wear(self):
        sysctl = (OVERLAY / 'etc/sysctl.d/90-omarchy-a-memory.conf').read_text(encoding='utf-8')
        self.assertIn('vm.stat_interval = 10', sysctl)
        self.assertIn('vm.dirty_writeback_centisecs = 1500', sysctl)
        journald = (OVERLAY / 'etc/systemd/journald.conf.d/90-omarchy-a-memory.conf').read_text(encoding='utf-8')
        self.assertIn('Compress=yes', journald)
        self.assertIn('MaxRetentionSec=7day', journald)
        self.assertIn('SyncIntervalSec=15m', journald)

    def test_firefox_lite_prefs_bound_caches_and_background_work(self):
        cfg = (PROJECT / 'desktop/configuration/firefox.cfg').read_text(encoding='utf-8')
        prefs = {name: json.loads(value) for name, value in
                 re.findall(r'^defaultPref\("([^"]+)", ([^)]+)\);$', cfg, re.M)}
        self.assertIs(prefs['browser.cache.disk.smart_size.enabled'], False)
        self.assertLessEqual(prefs['browser.cache.disk.capacity'], 65536)
        self.assertLessEqual(prefs['media.memory_cache_max_size'], 16384)
        self.assertLessEqual(prefs['browser.sessionstore.max_tabs_undo'], 5)
        self.assertEqual(prefs['network.http.speculative-parallel-limit'], 0)
        self.assertIs(prefs['browser.urlbar.speculativeConnect.enabled'], False)
        self.assertLessEqual(prefs['dom.ipc.processCount.webIsolated'], 2)

    def test_shell_launcher_skips_gpu_loss_poll_on_pixman(self):
        launcher = (BIN / 'omarchy-launch-shell').read_text(encoding='utf-8')
        self.assertIn('[[ ${WLR_RENDERER:-} == pixman ]] && return 0', launcher)

    def test_emojis_plugin_is_on_demand_and_enabled(self):
        manifest = json.loads((SHELL / 'plugins/emojis/manifest.json').read_text(encoding='utf-8'))
        self.assertIs(manifest['keepLoaded'], False)
        config = json.loads((PROJECT / 'desktop/shell/config/omarchy/shell.json').read_text(encoding='utf-8'))
        self.assertNotIn('omarchy.emojis', config['disabledPlugins'])


class TouchAndControlCenterPolish(unittest.TestCase):
    def test_control_center_media_is_live_and_on_demand(self):
        cc = (SHELL / 'controlcenter/ControlCenter.qml').read_text(encoding='utf-8')
        modules = (SHELL / 'controlcenter/ControlCenterModules.qml').read_text(encoding='utf-8')
        page = (SHELL / 'controlcenter/MediaPage.qml').read_text(encoding='utf-8')
        self.assertIn('import Quickshell.Services.Mpris', cc)
        self.assertIn('root.mapped && Mpris.players', cc)
        self.assertIn('page: "omarchy.media", act: root.toggleMedia', cc)
        self.assertIn('"omarchy.media": media', modules)
        self.assertIn('requested: !!item && !!root.center && root.center.page === item', modules)
        self.assertIn('MediaPage {', modules)
        self.assertIn('Mpris.players ? Mpris.players.values : []', page)
        self.assertIn('onClicked: root.togglePlayPause()', page)

    def test_labwc_emoji_and_clipboard_helpers_ship_and_are_unheld(self):
        held = {line.split('\t')[0]
                for line in (PROJECT / 'desktop/upstream-commands-held').read_text(encoding='utf-8').splitlines()
                if line and not line.startswith('#')}
        for cmd in ('omarchy-menu-emoji-insert', 'omarchy-clipboard-paste-text',
                    'omarchy-clipboard-paste-file', 'omarchy-clipboard-open'):
            self.assertNotIn(cmd, held)
            script = BIN / cmd
            self.assertTrue(script.is_file(), cmd)
            text = script.read_text(encoding='utf-8')
            self.assertTrue(text.startswith('#!/bin/bash\n'), cmd)
            self.assertIn('# omarchy:summary=', text)

    def test_emoji_and_clipboard_overlays_have_touch_search_and_responsive_layout(self):
        emojis = (SHELL / 'plugins/emojis/Emojis.qml').read_text(encoding='utf-8')
        clipboard = (SHELL / 'plugins/clipboard/Clipboard.qml').read_text(encoding='utf-8')
        self.assertIn('TextInput {', emojis)
        self.assertIn('onFilterTextChanged()', emojis)
        self.assertIn('verticalAlignment: TextInput.AlignVCenter', emojis)
        self.assertIn('TextInput {', clipboard)
        self.assertIn('onFilterTextChanged()', clipboard)
        self.assertIn('verticalAlignment: TextInput.AlignVCenter', clipboard)
        self.assertIn('readonly property bool narrow:', clipboard)
        self.assertIn('root.requestClearHistory()', clipboard)

    def test_power_menu_offers_deferred_screenshot(self):
        power_menu = (SHELL / 'plugins/home/PowerMenu.qml').read_text(encoding='utf-8')
        self.assertIn('power.screenshot', power_menu)
        self.assertIn('omarchy-capture-screenshot', power_menu)
        self.assertIn('deferredRun.restart()', power_menu)

    def test_dot_matrix_loading_spinner_is_registered_and_used(self):
        spinner = (SHELL / 'Ui/DotMatrixSpinner.qml').read_text(encoding='utf-8')
        qmldir = (SHELL / 'Ui/qmldir').read_text(encoding='utf-8')
        self.assertIn('DotMatrixSpinner 1.0 DotMatrixSpinner.qml', qmldir)
        self.assertIn('root.visible && root.running && !Style.reduceMotion', spinner)
        for rel in (
            'settings/SettingsWindow.qml',
            'plugins/lock/LockView.qml',
            'settings/BluetoothPage.qml',
            'settings/WifiPage.qml',
            'plugins/panels/wifiqr/Panel.qml',
            'plugins/panels/network/Panel.qml',
            'plugins/panels/bluetooth/Panel.qml',
        ):
            self.assertIn('DotMatrixSpinner {', (SHELL / rel).read_text(encoding='utf-8'), rel)

    def test_control_center_quick_row_and_shortcuts_are_wired(self):
        cc = (SHELL / 'controlcenter/ControlCenter.qml').read_text(encoding='utf-8')
        shell_qml = (SHELL / 'shell.qml').read_text(encoding='utf-8')
        rc = (PROJECT / 'desktop/shell/labwc-rc.xml').read_text(encoding='utf-8')
        shortcuts = (SHELL / 'settings/ShortcutsModel.js').read_text(encoding='utf-8')
        i18n = json.loads((PROJECT / 'desktop/shell/default/i18n/en/shell.json').read_text(encoding='utf-8'))

        for token in ('aos-airplane', 'toggleAirplane', 'openEmojis', 'openClipboard', 'takeScreenshot', 'pendingAction'):
            self.assertIn(token, cc)
        self.assertIn('item.pendingAction', shell_qml)
        self.assertIn('key="W-period"', rc)
        self.assertIn('key="W-S-v"', rc)
        self.assertIn('shortcuts.emoji', shortcuts)
        self.assertIn('shortcuts.clipboard', shortcuts)
        for key in ('controlCenter.airplane', 'controlCenter.emoji', 'controlCenter.clipboard',
                    'controlCenter.screenshot', 'settings.wifiSsh', 'shortcuts.emoji', 'shortcuts.clipboard'):
            self.assertIn(key, i18n)

        # Clock click opens the Calendar popup instead of hijacking to Notification Center.
        clock_bar = (SHELL / 'plugins/panels/clock/BarWidget.qml').read_text(encoding='utf-8')
        self.assertIn('else root.togglePanel()', clock_bar)
        self.assertNotIn('notificationCenter.togglePopup()', clock_bar)

        # Control Center hero block puts Rotation Lock directly below Wi-Fi beside vertical sliders.
        self.assertIn('id: heroRow', cc)
        self.assertLess(cc.index('focusKey: "wifi"'), cc.index('focusKey: "rotation"'))
        self.assertIn('vertical: true', cc)

        # AOS Tablet and AOS HUD themes ship intact with matching keys and dynamic shell accents.
        theme_dir = PROJECT / 'desktop/shell/themes/aos-tablet'
        hud_dir = PROJECT / 'desktop/shell/themes/aos-hud'
        install_tree = (PROJECT / 'desktop/install-tree').read_text(encoding='utf-8')
        for td, name in ((theme_dir, 'aos-tablet'), (hud_dir, 'aos-hud')):
            self.assertTrue((td / 'colors.toml').is_file())
            self.assertTrue((td / 'shell.toml').is_file())
            self.assertIn(f'themes/{name}', install_tree)
        self.assertTrue((hud_dir / 'backgrounds/0-aos-hud.png').is_file())
        def keys_of(path):
            return sorted(line.split('=', 1)[0].strip() for line in path.read_text(encoding='utf-8').splitlines()
                          if '=' in line and not line.lstrip().startswith('#'))
        self.assertEqual(keys_of(hud_dir / 'colors.toml'), keys_of(theme_dir / 'colors.toml'))
        self.assertEqual(keys_of(hud_dir / 'shell.toml'), keys_of(theme_dir / 'shell.toml'))
        self.assertIn('tabletGreen: Commons.Color.accent', cc)
        nc = (SHELL / 'notificationcenter/NotificationCenter.qml').read_text(encoding='utf-8')
        self.assertIn('tabletGreen: Commons.Color.accent', nc)
        self.assertIn('tabletInk: Commons.Color.background', nc)
        for token in ('component WeekStrip:', 'component SecurityDigestCard:', 'component MediaMiniCard:',
                      'activeFilter', 'toggleFocus()', 'root.openCalendar()'):
            self.assertIn(token, nc)

        # Frosted tablet glass extends to Lock Screen PIN pad, Home dock, and top bar.
        lock_view = (SHELL / 'plugins/lock/LockView.qml').read_text(encoding='utf-8')
        self.assertIn('AOS Tablet frosted circular glass keypad button', lock_view)
        self.assertIn('color: filled ? Commons.Color.accent', lock_view)
        self.assertIn('Commons.Color.lock.border', lock_view)
        home_qml = (SHELL / 'plugins/home/Home.qml').read_text(encoding='utf-8')
        self.assertIn('Frosted dark-glass floating dock pill backdrop', home_qml)
        self.assertIn('border.color: Commons.Color.popups.border', home_qml)
        shell_json = json.loads((PROJECT / 'desktop/shell/config/omarchy/shell.json').read_text(encoding='utf-8'))
        self.assertEqual(shell_json['bar']['background'], 'glassy')


class SecurityAndUtilities(unittest.TestCase):
    def test_firewall_defaults_restrict_ssh_to_usb_and_enable_on_boot(self):
        nft = (OVERLAY / 'etc/aos-lite/firewall.nft').read_text(encoding='utf-8')
        unit = (OVERLAY / 'usr/lib/systemd/system/aos-firewall.service').read_text(encoding='utf-8')
        ssh_unit = (OVERLAY / 'usr/lib/systemd/system/orchard-ssh.service').read_text(encoding='utf-8')
        apply_fw = (OVERLAY / 'usr/lib/omarchy-a/apply-firewall').read_text(encoding='utf-8')
        sysctl = (OVERLAY / 'etc/sysctl.d/90-aos-lite-security.conf').read_text(encoding='utf-8')
        menu = (PROJECT / 'desktop/shell/default/omarchy/omarchy-menu.jsonc').read_text(encoding='utf-8')
        layout = (SHELL / 'settings/SettingsLayout.js').read_text(encoding='utf-8')

        self.assertIn('policy drop;', nft)
        self.assertIn('iifname "usb*" tcp dport 22 accept', nft)
        self.assertIn('iifname "usb*" udp dport { 67, 68 } accept', nft)
        self.assertIn('Type=oneshot', unit)
        self.assertIn('Before=network-pre.target orchard-ssh.service', unit)
        self.assertIn('After=local-fs.target aos-firewall.service', ssh_unit)
        self.assertIn('wifi-ssh-enabled', apply_fw)
        self.assertIn('net.ipv4.tcp_syncookies = 1', sysctl)
        self.assertIn('kernel.kptr_restrict = 1', sysctl)
        self.assertIn('setup.security.wifi-ssh-on', menu)
        self.assertIn('setup.security.wifi-ssh-off', menu)
        self.assertIn('setup.security.wifi-ssh-on', layout)
        self.assertIn("'aos-firewall.service'", (PROJECT / 'release/public_root.py').read_text(encoding='utf-8'))
        self.assertIn('usr/lib/omarchy-a/apply-firewall', (PROJECT / 'desktop/install-tree').read_text(encoding='utf-8'))

    def test_battery_low_wifi_qr_and_airplane_commands_ship_and_are_unheld(self):
        held = {line.split('\t')[0]
                for line in (PROJECT / 'desktop/upstream-commands-held').read_text(encoding='utf-8').splitlines()
                if line and not line.startswith('#')}
        for cmd in ('omarchy-battery-low', 'omarchy-network-qr', 'omarchy-network-password',
                    'omarchy-network-wifi-connected', 'aos-airplane', 'aos-firewall'):
            self.assertNotIn(cmd, held)
            script = BIN / cmd
            self.assertTrue(script.is_file(), cmd)
            text = script.read_text(encoding='utf-8')
            self.assertTrue(text.startswith('#!/'), cmd)
            self.assertIn('# omarchy:summary=', text)

    def test_network_qr_generates_spec_valid_square_matrix_for_wifiqr_model(self):
        proc = subprocess.run(
            [sys.executable, str(BIN / 'omarchy-network-qr'), '--meta', '--payload',
             'WIFI:T:WPA;S:Orchard-5G;P:aos-lite-2026;;'],
            capture_output=True, text=True, check=True, timeout=15,
        )
        lines = [line for line in proc.stdout.splitlines() if line]
        self.assertTrue(lines[0].startswith('meta\twlan0\tWPA\t'))
        matrix = lines[1:]
        size = len(matrix)
        self.assertGreaterEqual(size, 29)  # >= Version 1 (21) + 4-module quiet zone on each side
        for row in matrix:
            self.assertEqual(len(row), size)
            self.assertRegex(row, r'^[01]+$')
        # Verify 4-module quiet zone border is all white ('0') and 7x7 finder corners are dark ('1').
        for i in range(4):
            self.assertEqual(matrix[i], '0' * size)
            self.assertEqual(matrix[size - 1 - i], '0' * size)
        self.assertEqual(matrix[4][4:11], '1111111')
        self.assertEqual(matrix[4][size - 11:size - 4], '1111111')
        self.assertEqual(matrix[size - 11][4:11], '1111111')

    def test_touch_split_screen_adblock_dns_and_aos_drop_wiring(self):
        cc = (SHELL / 'controlcenter/ControlCenter.qml').read_text(encoding='utf-8')
        modules = (SHELL / 'controlcenter/ControlCenterModules.qml').read_text(encoding='utf-8')
        win_page = (SHELL / 'controlcenter/WindowPage.qml').read_text(encoding='utf-8')
        net_panel = (SHELL / 'plugins/panels/network/Panel.qml').read_text(encoding='utf-8')
        dns_bin = (BIN / 'omarchy-dns').read_text(encoding='utf-8')
        tile_bin = (BIN / 'aos-tile').read_text(encoding='utf-8')
        menu = (PROJECT / 'desktop/shell/default/omarchy/omarchy-menu.jsonc').read_text(encoding='utf-8')
        apply_fw = (OVERLAY / 'usr/lib/omarchy-a/apply-firewall').read_text(encoding='utf-8')
        i18n = json.loads((PROJECT / 'desktop/shell/default/i18n/en/shell.json').read_text(encoding='utf-8'))

        # Split View & Windows page
        self.assertIn('"omarchy.windows": windows', modules)
        self.assertIn('WindowPage {', modules)
        self.assertIn('root.openPage("omarchy.windows")', cc)
        self.assertIn('ToplevelManager.toplevels', win_page)
        for snap in ('left', 'right', 'top', 'bottom', 'maximize', 'fullscreen', 'overview'):
            self.assertIn(f'{snap})', tile_bin)

        # System-wide AdGuard & Quad9 DNS
        self.assertIn('94.140.14.14', dns_bin)
        self.assertIn('dns.adguard-dns.com', dns_bin)
        self.assertIn('9.9.9.9', dns_bin)
        self.assertIn('["DHCP", "AdGuard", "Cloudflare", "Google", "Custom"]', net_panel)
        self.assertIn('setup.network.dns.adguard', menu)
        self.assertIn('setup.network.dns.quad9', menu)
        self.assertIn('trigger.share.aos-drop', menu)
        self.assertIn('open-port)', apply_fw)
        self.assertIn('close-port)', apply_fw)

        for key in ('controlCenter.windows', 'windows.snapLeft', 'windows.snapRight',
                    'settings.aboutBattery', 'settings.aboutFirewall', 'settings.aboutSwap'):
            self.assertIn(key, i18n)

    def test_aos_drop_end_to_end_http_auth_upload_sanitize_and_download(self):
        loader = importlib.machinery.SourceFileLoader('aos_drop', str(BIN / 'aos-drop'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            server, token = mod.create_server(tmp, bind='127.0.0.1', port=0, token='test-tok-99')
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f'http://127.0.0.1:{port}'
                # Missing/wrong token must be rejected with 403.
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(base + '/')
                self.assertEqual(ctx.exception.code, 403)

                # Authorized HTML page loads.
                with urllib.request.urlopen(f'{base}/?token={token}') as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertIn('AOS Drop', resp.read().decode('utf-8'))

                # Upload with path-traversal filename is safely sanitized into share_dir.
                payload = b'Hello from Windows laptop to AOS Lite!'
                req = urllib.request.Request(
                    f'{base}/upload?token={token}',
                    data=payload,
                    headers={'X-Filename': '../../escape-attempt/note.txt', 'Content-Type': 'application/octet-stream'},
                    method='POST',
                )
                with urllib.request.urlopen(req) as resp:
                    self.assertEqual(resp.status, 201)
                    saved = json.loads(resp.read().decode('utf-8'))
                self.assertEqual(saved['saved'], 'note.txt')
                self.assertEqual(saved['bytes'], len(payload))

                # Duplicate filename upload auto-renames instead of overwriting.
                req2 = urllib.request.Request(
                    f'{base}/upload?token={token}',
                    data=b'second copy',
                    headers={'X-Filename': 'note.txt', 'Content-Type': 'application/octet-stream'},
                    method='POST',
                )
                with urllib.request.urlopen(req2) as resp:
                    saved2 = json.loads(resp.read().decode('utf-8'))
                self.assertEqual(saved2['saved'], 'note (1).txt')

                # File list API & download return exact bytes.
                with urllib.request.urlopen(f'{base}/api/files?token={token}') as resp:
                    listing = json.loads(resp.read().decode('utf-8'))
                names = {f['name'] for f in listing['files']}
                self.assertEqual(names, {'note.txt', 'note (1).txt'})
                with urllib.request.urlopen(f'{base}/download/note.txt?token={token}') as resp:
                    self.assertEqual(resp.read(), payload)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)

        qr_art = mod.render_unicode_qr('http://192.168.1.42:8765/?token=abc123')
        self.assertGreaterEqual(len(qr_art.splitlines()), 12)

    def test_hardware_health_telemetry_parses_battery_cycles_thermal_and_zram(self):
        loader = importlib.machinery.SourceFileLoader('aos_health', str(BIN / 'aos-health'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        health = importlib.util.module_from_spec(spec)
        loader.exec_module(health)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bat = root / 'power_supply/battery'
            bat.mkdir(parents=True)
            (bat / 'type').write_text('Battery\n', encoding='utf-8')
            (bat / 'status').write_text('Discharging\n', encoding='utf-8')
            (bat / 'capacity').write_text('78\n', encoding='utf-8')
            (bat / 'charge_full').write_text('4500000\n', encoding='utf-8')
            (bat / 'charge_full_design').write_text('5000000\n', encoding='utf-8')
            (bat / 'cycle_count').write_text('214\n', encoding='utf-8')
            (bat / 'temp').write_text('315\n', encoding='utf-8')

            tz = root / 'thermal/thermal_zone0'
            tz.mkdir(parents=True)
            (tz / 'temp').write_text('34200\n', encoding='utf-8')

            meminfo = root / 'meminfo'
            meminfo.write_text('MemTotal:        2097152 kB\nMemAvailable:    1048576 kB\n', encoding='utf-8')
            zram = root / 'zram0'
            zram.mkdir()
            (zram / 'disksize').write_text(str(2 * 1024 ** 3) + '\n', encoding='utf-8')
            (zram / 'comp_algorithm').write_text('lzo [lz4] zstd\n', encoding='utf-8')
            (zram / 'mm_stat').write_text('314572800 104857600 110000000 0 110000000 0 0 0 0\n', encoding='utf-8')

            b = health.collect_battery(root / 'power_supply')
            self.assertEqual(b['percent'], 78)
            self.assertEqual(b['health_percent'], 90)
            self.assertEqual(b['cycles'], 214)
            self.assertEqual(b['temp_c'], 31.5)

            m = health.collect_memory(meminfo, zram)
            self.assertEqual(m['ram_total_mib'], 2048.0)
            self.assertEqual(m['zram_algorithm'], 'lz4')
            self.assertEqual(m['zram_ratio'], 3.0)
            self.assertEqual(health.collect_thermal(root / 'thermal'), 34.2)

        # CLI --json executes cleanly end-to-end.
        proc = subprocess.run(
            [sys.executable, str(BIN / 'aos-health'), '--json'],
            capture_output=True, text=True, check=True, timeout=15,
        )
        parsed = json.loads(proc.stdout)
        self.assertEqual(parsed['os'], 'AOS Lite')
        self.assertIn('storage', parsed)
        self.assertIn('firewall', parsed)

    def test_nvme_2gb_ram_fastboot_boost_and_ipad6_installers(self):
        nvme = (OVERLAY / 'usr/lib/udev/rules.d/61-aos-lite-nvme.rules').read_text(encoding='utf-8')
        small_ram = (OVERLAY / 'usr/lib/systemd/system-generators/omarchy-a-small-ram').read_text(encoding='utf-8')
        perf = (OVERLAY / 'etc/sysctl.d/90-aos-lite-perf.conf').read_text(encoding='utf-8')
        fastboot = (OVERLAY / 'usr/lib/systemd/system.conf.d/20-aos-lite-fastboot.conf').read_text(encoding='utf-8')
        ff = (PROJECT / 'desktop/configuration/firefox.cfg').read_text(encoding='utf-8')
        boost = (BIN / 'aos-boost').read_text(encoding='utf-8')
        menu = (PROJECT / 'desktop/shell/default/omarchy/omarchy-menu.jsonc').read_text(encoding='utf-8')
        layout = (SHELL / 'settings/SettingsLayout.js').read_text(encoding='utf-8')

        self.assertIn('KERNEL=="nvme[0-9]*n[0-9]*"', nvme)
        self.assertIn('ATTR{queue/scheduler}="none"', nvme)
        self.assertIn('ATTR{queue/read_ahead_kb}="256"', nvme)
        self.assertIn('[ "$mem" -lt 2560 ]', small_ram)
        self.assertIn('net.ipv4.tcp_fastopen = 3', perf)
        self.assertIn('vm.compaction_proactiveness = 0', perf)
        self.assertIn('DefaultTimeoutStopSec=10s', fastboot)
        self.assertIn('defaultPref("apz.overscroll.enabled", true);', ff)
        self.assertIn('defaultPref("gfx.canvas.accelerated", true);', ff)
        self.assertIn('# omarchy:summary=', boost)
        self.assertIn('"update.boost":', menu)
        self.assertIn('update.boost', layout)

        for rel in ('install-ipad6.sh', 'install-ipad6-windows.ps1', 'Install-AOS-Lite-iPad6.bat', 'docs/ipad-6-install.md'):
            self.assertTrue((PROJECT / rel).is_file(), rel)
        self.assertIn('j71b', (PROJECT / 'install-ipad6.sh').read_text(encoding='utf-8'))
        self.assertIn('usbipd', (PROJECT / 'install-ipad6-windows.ps1').read_text(encoding='utf-8'))

    def test_backup_create_verify_restore_tamper_detection_and_prune(self):
        import tarfile

        loader = importlib.machinery.SourceFileLoader('aos_backup', str(BIN / 'aos-backup'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            backups = root / 'backups'
            (home / '.config/omarchy').mkdir(parents=True)
            (home / '.config/omarchy/theme.conf').write_text('tokyo-night\n', encoding='utf-8')
            (home / 'Documents/cache').mkdir(parents=True)
            (home / 'Documents/notes.txt').write_text('AOS Lite notes\n', encoding='utf-8')
            (home / 'Documents/cache/junk.bin').write_bytes(b'skip-me')

            archive, meta = mod.create_backup(home, backups)
            self.assertTrue(archive.is_file())
            self.assertEqual(meta['files'], 2)  # cache/junk.bin excluded

            restored_home = root / 'restored'
            count = mod.verify_and_restore(archive, restored_home)
            self.assertEqual(count, 2)
            self.assertEqual((restored_home / 'Documents/notes.txt').read_text(encoding='utf-8'), 'AOS Lite notes\n')
            self.assertFalse((restored_home / 'Documents/cache/junk.bin').exists())

            # Tampering with archive triggers SHA-256 verification failure.
            tampered = root / 'tampered.tar.gz'
            tampered.write_bytes(archive.read_bytes() + b'X')
            sidecar = archive.with_suffix(archive.suffix + '.sha256.json')
            tampered.with_suffix(tampered.suffix + '.sha256.json').write_bytes(sidecar.read_bytes())
            with self.assertRaisesRegex(ValueError, 'SHA-256 checksum mismatch'):
                mod.verify_and_restore(tampered, root / 'bad-restore')

            # Path-traversal archive entry is refused before extracting anything.
            evil = root / 'evil.tar.gz'
            sample = root / 'sample.txt'
            sample.write_text('evil', encoding='utf-8')
            with tarfile.open(evil, 'w:gz') as tf:
                tf.add(sample, arcname='../escape.txt')
            with self.assertRaisesRegex(ValueError, 'unsafe archive path'):
                mod.verify_and_restore(evil, root / 'evil-restore')

            # Pruning keeps only the newest N backups.
            mod.create_backup(home, backups)
            mod.create_backup(home, backups)
            self.assertEqual(len(mod.list_backups(backups)), 3)
            removed = mod.prune_backups(backups, keep=2)
            self.assertEqual(len(removed), 1)
            self.assertEqual(len(mod.list_backups(backups)), 2)

    def test_doctor_12_point_self_test_and_vault_wiring(self):
        loader = importlib.machinery.SourceFileLoader('aos_doctor', str(BIN / 'aos-doctor'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        doc = importlib.util.module_from_spec(spec)
        loader.exec_module(doc)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel, content in (
                ('etc/os-release', 'PRETTY_NAME="AOS Lite"\n'),
                ('sys/block/nvme0n1/queue/scheduler', '[none] kyber\n'),
                ('sys/block/zram0/disksize', str(3 * 1024 ** 3) + '\n'),
                ('sys/block/zram0/comp_algorithm', '[lz4] zstd\n'),
                ('sys/kernel/mm/lru_gen/min_ttl_ms', '1000\n'),
                ('etc/aos-lite/firewall.nft', 'table inet aos_lite {}\n'),
                ('etc/UPower/UPower.conf.d/60-omarchy-a.conf', 'CriticalPowerAction=Suspend\n'),
                ('etc/systemd/coredump.conf.d/90-aos-lite.conf', 'Storage=none\n'),
            ):
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content, encoding='utf-8')
            report = doc.run_checks(root=root, env={'WLR_RENDERER': 'gles2', 'WAYLAND_DISPLAY': 'wayland-1'})
            self.assertEqual(report['total'], 12)
            self.assertEqual(report['failed'], 0)
            self.assertGreaterEqual(report['passed'], 8)

        proc = subprocess.run([sys.executable, str(BIN / 'aos-doctor'), '--json'],
                              capture_output=True, text=True, check=False, timeout=15)
        parsed = json.loads(proc.stdout)
        self.assertEqual(parsed['os'], 'AOS Lite')
        self.assertEqual(parsed['total'], 12)

        vault = (BIN / 'aos-vault').read_text(encoding='utf-8')
        menu = (PROJECT / 'desktop/shell/default/omarchy/omarchy-menu.jsonc').read_text(encoding='utf-8')
        layout = (SHELL / 'settings/SettingsLayout.js').read_text(encoding='utf-8')
        self.assertIn('PBKDF2_ITER=600000', vault)
        self.assertIn('-aes-256-cbc -salt -pbkdf2', vault)
        self.assertIn('Verification failed; plaintext left intact', vault)
        for entry in ('setup.security.vault', 'update.backup', 'update.doctor'):
            self.assertIn(f'"{entry}":', menu)
            self.assertIn(entry, layout)

    def test_aos_hub_backend_overview_doctor_catalog_and_webapp_pinning(self):
        hub_data_path = SHELL / 'hub/hub-data.py'
        loader = importlib.machinery.SourceFileLoader('aos_hub_data', str(hub_data_path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        hub = importlib.util.module_from_spec(spec)
        loader.exec_module(hub)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            home = Path(tmp) / 'home'
            for rel, content in (
                ('proc/device-tree/model', 'Apple iPad 6 (j71b)\x00'),
                ('etc/os-release', 'PRETTY_NAME="AOS Lite"\n'),
                ('proc/uptime', '15120.5 0.0\n'),
                ('proc/meminfo', 'MemTotal:        2097152 kB\nMemAvailable:    1572864 kB\n'),
                ('sys/block/zram0/disksize', str(4 * 1024 ** 3) + '\n'),
                ('sys/block/zram0/comp_algorithm', 'lzo [lz4] zstd\n'),
                ('sys/block/zram0/mm_stat', '419430400 104857600 110000000 0 110000000 0 0 0 0\n'),
                ('sys/class/power_supply/battery/type', 'Battery\n'),
                ('sys/class/power_supply/battery/status', 'Discharging\n'),
                ('sys/class/power_supply/battery/capacity', '80\n'),
                ('sys/class/power_supply/battery/charge_full', '4550000\n'),
                ('sys/class/power_supply/battery/charge_full_design', '5000000\n'),
                ('sys/class/power_supply/battery/cycle_count', '214\n'),
                ('sys/class/power_supply/battery/temp', '321\n'),
                ('sys/class/thermal/thermal_zone0/temp', '34000\n'),
                ('etc/aos-lite/firewall.nft', 'table inet aos_lite {}\n'),
                ('sys/block/nvme0n1/queue/scheduler', '[none] kyber\n'),
                ('sys/kernel/mm/lru_gen/min_ttl_ms', '1000\n'),
                ('etc/UPower/UPower.conf.d/60-omarchy-a.conf', 'CriticalPowerAction=Suspend\n'),
                ('etc/systemd/coredump.conf.d/90-aos-lite.conf', 'Storage=none\n'),
            ):
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content, encoding='utf-8')

            vault_file = home / '.local/share/omarchy/vault/private.tar.enc'
            vault_file.parent.mkdir(parents=True, exist_ok=True)
            vault_file.write_bytes(b'Salted__mock')
            backup_file = home / 'Backups/aos-lite/aos-lite-20261227-120000.tar.gz'
            backup_file.parent.mkdir(parents=True, exist_ok=True)
            backup_file.write_bytes(b'mock-tar')

            ov = hub.cmd_overview(root=root, home=home, storage_path=tmp)
            self.assertEqual(ov['device']['model'], 'Apple iPad 6 (j71b)')
            self.assertEqual(ov['device']['os'], 'AOS Lite')
            self.assertEqual(ov['device']['uptime'], '4h 12m')
            self.assertEqual(ov['memory']['ram_total_mib'], 2048.0)
            self.assertEqual(ov['memory']['zram_algorithm'], 'lz4')
            self.assertEqual(ov['memory']['zram_ratio'], 4.0)
            self.assertEqual(ov['battery']['health_percent'], 91)
            self.assertEqual(ov['battery']['cycles'], 214)
            self.assertEqual(ov['thermal']['max_temp_c'], 34.0)
            self.assertEqual(ov['vault']['state'], 'Locked')
            self.assertEqual(ov['backups']['count'], 1)
            self.assertEqual(ov['security']['ssh_scope'], 'USB-only')

            doc = hub.cmd_doctor(root=root, env={'WLR_RENDERER': 'gles2', 'WAYLAND_DISPLAY': 'wayland-1'})
            self.assertEqual(doc['total'], 12)
            self.assertEqual(doc['failed'], 0)

            cat = hub.cmd_catalog(home=home, installed_pkgs={'mpv', 'zathura', 'zathura-pdf-mupdf'})
            by_id = {item['id']: item for item in cat['items']}
            self.assertTrue(by_id['mpv']['installed'])
            self.assertTrue(by_id['zathura']['installed'])
            self.assertFalse(by_id['xournalpp']['installed'])
            self.assertFalse(by_id['webapp-excalidraw']['installed'])

            # Pinning and unpinning allowlisted Web App creates/removes a Home screen .desktop file.
            pinned = hub.cmd_pin_webapp('webapp-excalidraw', home=home)
            self.assertTrue(pinned['installed'])
            desktop_path = Path(pinned['path'])
            self.assertTrue(desktop_path.is_file())
            desktop_text = desktop_path.read_text(encoding='utf-8')
            self.assertIn('Exec=omarchy-launch-webapp https://excalidraw.com', desktop_text)
            self.assertTrue({i['id']: i for i in hub.cmd_catalog(home=home, installed_pkgs=set())['items']}['webapp-excalidraw']['installed'])

            unpinned = hub.cmd_unpin_webapp('webapp-excalidraw', home=home)
            self.assertFalse(unpinned['installed'])
            self.assertFalse(desktop_path.exists())

            # Unknown or traversal web app IDs are strictly rejected.
            with self.assertRaises(ValueError):
                hub.cmd_pin_webapp('../evil', home=home)

        for subcmd in ('overview', 'catalog'):
            proc = subprocess.run([sys.executable, str(hub_data_path), subcmd],
                                  capture_output=True, text=True, check=True, timeout=15)
            parsed = json.loads(proc.stdout)
            self.assertIsInstance(parsed, dict)

    def test_aos_hub_desktop_icons_launcher_qml_and_packaging(self):
        launcher = (BIN / 'aos-hub').read_text(encoding='utf-8')
        desktop_entry = (PROJECT / 'desktop/shell/applications/org.aoslite.hub.desktop').read_text(encoding='utf-8')
        install_tree = (PROJECT / 'desktop/install-tree').read_text(encoding='utf-8')
        shell_cfg = json.loads((PROJECT / 'desktop/shell/config/omarchy/shell.json').read_text(encoding='utf-8'))
        home_model = (SHELL / 'plugins/home/HomeModel.js').read_text(encoding='utf-8')
        hub_qml = (SHELL / 'hub.qml').read_text(encoding='utf-8')
        hub_content = (SHELL / 'hub/HubContent.qml').read_text(encoding='utf-8')
        i18n = json.loads((PROJECT / 'desktop/shell/default/i18n/en/shell.json').read_text(encoding='utf-8'))

        self.assertIn('MALLOC_CONF=', launcher)
        self.assertIn('shell/hub.qml', launcher)
        self.assertIn('org\\.aoslite\\.hub', launcher)
        self.assertIn('Name=AOS Hub', desktop_entry)
        self.assertIn('Exec=aos-hub', desktop_entry)
        self.assertIn('Icon=org.aoslite.hub', desktop_entry)
        self.assertIn('StartupWMClass=org.aoslite.hub', desktop_entry)

        for icon in (
            PROJECT / 'desktop/shell/applications/org.aoslite.hub.svg',
            PROJECT / 'desktop/icons/papercraft/org.aoslite.hub.svg.tpl',
            PROJECT / 'desktop/icons/arcade/org.aoslite.hub.svg.tpl',
        ):
            self.assertTrue(icon.is_file(), icon)
            self.assertIn('<svg ', icon.read_text(encoding='utf-8'))

        self.assertIn('usr/share/applications/org.aoslite.hub.desktop', install_tree)
        self.assertIn('usr/share/icons/hicolor/scalable/apps/org.aoslite.hub.svg', install_tree)
        self.assertIn('org.aoslite.hub', shell_cfg['home']['dock'])
        self.assertLessEqual(len(shell_cfg['home']['dock']), 4)
        self.assertIn('"org.aoslite.hub"', home_model)

        self.assertIn('//@ pragma AppId org.aoslite.hub', hub_qml)
        self.assertIn('DotMatrixSpinner', hub_qml)
        self.assertIn('onClosed: Qt.quit()', hub_qml)
        self.assertIn('target: "hub"', hub_qml)

        for key in re.findall(r'\b(?:Commons\.I18n\.t|hub\.t)\("([^"]+)"\)', hub_qml + '\n' + hub_content):
            self.assertIn(key, i18n, f'Missing i18n key {key}')

    def test_data_recovery_trash_restore_safety_and_easy_linux_app_installer(self):
        rec_loader = importlib.machinery.SourceFileLoader('aos_recover', str(BIN / 'aos-recover'))
        rec_spec = importlib.util.spec_from_loader(rec_loader.name, rec_loader)
        rec = importlib.util.module_from_spec(rec_spec)
        rec_loader.exec_module(rec)

        hub_loader = importlib.machinery.SourceFileLoader('aos_hub_data_rec', str(SHELL / 'hub/hub-data.py'))
        hub_spec = importlib.util.spec_from_loader(hub_loader.name, hub_loader)
        hub = importlib.util.module_from_spec(hub_spec)
        hub_loader.exec_module(hub)

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'home'
            trash_files = home / '.local/share/Trash/files'
            trash_info = home / '.local/share/Trash/info'
            trash_files.mkdir(parents=True)
            trash_info.mkdir(parents=True)

            # 1. Normal deleted file restores to original path inside $HOME.
            (trash_files / 'report.txt').write_text('important data', encoding='utf-8')
            (trash_info / 'report.txt.trashinfo').write_text(
                '[Trash Info]\nPath=Documents/report.txt\nDeletionDate=2026-12-27T12:00:00\n', encoding='utf-8'
            )

            # 2. Collision deduplication: existing file must never be overwritten.
            (home / 'Documents').mkdir(parents=True)
            (home / 'Documents/dup.txt').write_text('newer copy', encoding='utf-8')
            (trash_files / 'dup.txt').write_text('older deleted copy', encoding='utf-8')
            (trash_info / 'dup.txt.trashinfo').write_text(
                '[Trash Info]\nPath=Documents/dup.txt\nDeletionDate=2026-12-27T12:01:00\n', encoding='utf-8'
            )

            # 3. Path escaping $HOME in .trashinfo is safely redirected into ~/Recovered/.
            (trash_files / 'outside.txt').write_text('contained', encoding='utf-8')
            (trash_info / 'outside.txt.trashinfo').write_text(
                '[Trash Info]\nPath=/etc/escape.txt\nDeletionDate=2026-12-27T12:02:00\n', encoding='utf-8'
            )

            st = rec.collect_status(home)
            self.assertEqual(st['trash_count'], 3)

            with self.assertRaises(ValueError):
                rec.restore_trash_item('../bad', home=home)

            res = hub.cmd_restore_trash('--all', home=home)
            self.assertEqual(res['count'], 3)
            self.assertEqual((home / 'Documents/report.txt').read_text(encoding='utf-8'), 'important data')
            self.assertEqual((home / 'Documents/dup.txt').read_text(encoding='utf-8'), 'newer copy')
            self.assertEqual((home / 'Documents/dup (recovered 1).txt').read_text(encoding='utf-8'), 'older deleted copy')
            self.assertEqual((home / 'Recovered/outside.txt').read_text(encoding='utf-8'), 'contained')
            self.assertEqual(rec.collect_status(home)['trash_count'], 0)

        # Easy Linux App Installer: pacman -Ss parser + curated recovery & packs.
        sample_pacman = (
            'extra/testdisk 7.2-1 [installed]\n'
            '    Checks and undeletes partitions + PhotoRec, signature based recovery tool\n'
            'extra/vlc 3.0.21-1\n'
            '    Multi-platform MPEG, VCD/DVD, and DivX player\n'
        )
        parsed = hub.parse_pacman_search(sample_pacman)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]['id'], 'testdisk')
        self.assertTrue(parsed[0]['installed'])
        self.assertIn('PhotoRec', parsed[0]['summary'])
        self.assertEqual(parsed[1]['id'], 'vlc')
        self.assertFalse(parsed[1]['installed'])

        cat = hub.cmd_catalog(installed_pkgs=set())
        self.assertIn('Recovery', cat['categories'])
        self.assertEqual({p['id'] for p in cat['packs']}, {'student', 'media', 'recovery', 'dev'})
        ids = {i['id'] for i in cat['items']}
        for expected in ('testdisk', 'ddrescue', 'flatpak', 'vlc', 'gimp', 'keepassxc'):
            self.assertIn(expected, ids)

        fallback_search = hub.cmd_search('PhotoRec')
        self.assertTrue(any(i['id'] == 'testdisk' for i in fallback_search['items']))

        installer = (BIN / 'aos-app-install').read_text(encoding='utf-8')
        for token in ('install_pack', 'setup_flatpak', 'install_appimage', 'flathub.flatpakrepo', 'testdisk ddrescue gocryptfs'):
            self.assertIn(token, installer)

    def test_omni_recover_pro_carver_drives_and_selective_trash(self):
        import io
        import zipfile

        rec_loader = importlib.machinery.SourceFileLoader('aos_recover_pro', str(BIN / 'aos-recover'))
        rec_spec = importlib.util.spec_from_loader(rec_loader.name, rec_loader)
        rec = importlib.util.module_from_spec(rec_spec)
        rec_loader.exec_module(rec)

        hub_loader = importlib.machinery.SourceFileLoader('aos_hub_pro', str(SHELL / 'hub/hub-data.py'))
        hub_spec = importlib.util.spec_from_loader(hub_loader.name, hub_loader)
        hub = importlib.util.module_from_spec(hub_spec)
        hub_loader.exec_module(hub)

        # 1. Built-in signature carver extracts real embedded JPEG, PNG, PDF, and ZIP from a raw disk image.
        jpeg_bytes = b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01payload-jpg-12345\xff\xd9'
        png_bytes = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake-png-bodyIEND\xaeB`\x82'
        pdf_bytes = b'%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF'
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, 'w', compression=zipfile.ZIP_STORED) as zf:
            zf.writestr('recovered.txt', 'hello from carved zip')
        zip_bytes = zbuf.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / 'home'
            img_dir = root / 'images'
            img_dir.mkdir()
            img_path = img_dir / 'usb-dump.img'
            img_path.write_bytes(
                b'\x00' * 128 + jpeg_bytes + b'\xaa' * 64 + png_bytes + b'\x55' * 64 + pdf_bytes + b'\x00' * 64 + zip_bytes + b'\xff' * 64
            )

            # Refuses carving into the exact same folder as the source image.
            with self.assertRaisesRegex(ValueError, 'separate'):
                rec.carve_file(img_path, img_dir)

            manifest = hub.cmd_carve(str(img_path), types_csv='jpeg,png,pdf,zip', home=home)
            self.assertEqual(manifest['tool'], 'Omni Recover Pro')
            self.assertEqual(manifest['count'], 4)
            kinds = {f['kind']: Path(f['path']).read_bytes() for f in manifest['files']}
            self.assertEqual(kinds['jpeg'], jpeg_bytes)
            self.assertEqual(kinds['png'], png_bytes)
            self.assertEqual(kinds['pdf'], pdf_bytes)
            self.assertEqual(kinds['zip'], zip_bytes)
            self.assertTrue((Path(manifest['output_dir']) / 'manifest.json').is_file())

            # 2. Selective per-item Trash recovery & categorization.
            tf = home / '.local/share/Trash/files'
            ti = home / '.local/share/Trash/info'
            tf.mkdir(parents=True)
            ti.mkdir(parents=True)
            for fname, sub in (('photo.jpg', 'Pictures/photo.jpg'), ('notes.pdf', 'Documents/notes.pdf')):
                (tf / fname).write_bytes(b'data-' + fname.encode())
                (ti / f'{fname}.trashinfo').write_text(f'[Trash Info]\nPath={sub}\nDeletionDate=2026-12-27T13:00:00\n', encoding='utf-8')

            st = hub.cmd_recovery(home=home)
            self.assertEqual(st['product'], 'Omni Recover Pro')
            cats = {i['name']: i['category'] for i in st['trash_items']}
            self.assertEqual(cats, {'photo.jpg': 'Photos', 'notes.pdf': 'Documents'})

            single = hub.cmd_restore_trash('photo.jpg', home=home)
            self.assertEqual(single['count'], 1)
            self.assertTrue((home / 'Pictures/photo.jpg').is_file())
            self.assertEqual(hub.cmd_recovery(home=home)['trash_count'], 1)

        # 3. lsblk JSON parser separates protected system root from removable USB drives and skips zram.
        lsblk_sample = json.dumps({
            'blockdevices': [
                {'name': 'zram0', 'path': '/dev/zram0', 'size': 4294967296, 'type': 'disk', 'rm': False},
                {
                    'name': 'nvme0n1', 'path': '/dev/nvme0n1', 'size': 32000000000, 'model': 'Apple NVMe',
                    'tran': 'nvme', 'rm': False, 'type': 'disk',
                    'children': [{'name': 'nvme0n1p1', 'path': '/dev/nvme0n1p1', 'size': 30000000000, 'fstype': 'ext4', 'mountpoint': '/', 'type': 'part', 'rm': False}],
                },
                {
                    'name': 'sda', 'path': '/dev/sda', 'size': 32000000000, 'model': 'SanDisk Ultra',
                    'tran': 'usb', 'rm': True, 'type': 'disk',
                    'children': [{'name': 'sda1', 'path': '/dev/sda1', 'size': 31900000000, 'fstype': 'exfat', 'mountpoint': '/run/media/tablet/USB', 'type': 'part', 'rm': True}],
                },
            ]
        })
        drives = rec.parse_lsblk_json(lsblk_sample)
        by_path = {d['path']: d for d in drives}
        self.assertNotIn('/dev/zram0', by_path)
        self.assertTrue(by_path['/dev/nvme0n1']['protected'])
        self.assertTrue(by_path['/dev/nvme0n1p1']['protected'])
        self.assertFalse(by_path['/dev/nvme0n1p1']['removable'])
        self.assertTrue(by_path['/dev/sda1']['removable'])
        self.assertFalse(by_path['/dev/sda1']['protected'])

        # 4. Device path validation rejects traversal/injection, and Hub wires the 4th 'recover' tab.
        self.assertEqual(rec.validate_device_path('/dev/sda1'), '/dev/sda1')
        with self.assertRaises(ValueError):
            rec.validate_device_path('/dev/../etc/passwd')
        self.assertIn('overview|tools|apps|recover', (BIN / 'aos-hub').read_text(encoding='utf-8'))
        self.assertIn('"recover"', (SHELL / 'hub.qml').read_text(encoding='utf-8'))
        self.assertIn('hub.omniRecoverTitle', (SHELL / 'hub/HubContent.qml').read_text(encoding='utf-8'))

    def test_bug_audit_regressions(self):
        # 1. Vault & Backup paths match between CLI tools (aos-vault / aos-backup) and AOS Hub / Omni Recover Pro.
        hub_loader = importlib.machinery.SourceFileLoader('aos_hub_reg', str(SHELL / 'hub/hub-data.py'))
        hub_spec = importlib.util.spec_from_loader(hub_loader.name, hub_loader)
        hub = importlib.util.module_from_spec(hub_spec)
        hub_loader.exec_module(hub)

        bak_loader = importlib.machinery.SourceFileLoader('aos_backup_reg', str(BIN / 'aos-backup'))
        bak_spec = importlib.util.spec_from_loader(bak_loader.name, bak_loader)
        bak = importlib.util.module_from_spec(bak_spec)
        bak_loader.exec_module(bak)

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'home'
            (home / 'Documents').mkdir(parents=True)
            (home / 'Documents/hello.txt').write_text('hello\n', encoding='utf-8')
            # aos-backup default dir is ~/Backups; both Hub overview and Omni Recover Pro must discover it!
            bak.create_backup(home, home / 'Backups')
            # aos-vault default store is ~/.local/share/aos-vault; Hub overview must report Locked!
            vstore = home / '.local/share/aos-vault'
            vstore.mkdir(parents=True)
            (vstore / 'private.tar.enc').write_bytes(b'Salted__vault')

            ov = hub.cmd_overview(root=Path(tmp), home=home, storage_path=tmp)
            self.assertEqual(ov['backups']['count'], 1)
            self.assertEqual(ov['vault']['state'], 'Locked')
            rec = hub.cmd_recovery(home=home)
            self.assertEqual(rec['backup_count'], 1)

        # 2. site.yml workflow trigger matches build.yml's workflow name.
        build_yml = (PROJECT / '.github/workflows/build.yml').read_text(encoding='utf-8')
        site_yml = (PROJECT / '.github/workflows/site.yml').read_text(encoding='utf-8')
        self.assertIn('name: Build AOS Lite', build_yml)
        self.assertIn("'Build AOS Lite'", site_yml)

        # 3. aos-vault uses return (not exit) inside vault_status and verifies passphrase before extracting.
        vault_sh = (BIN / 'aos-vault').read_text(encoding='utf-8')
        self.assertIn('interactive_menu()', vault_sh)
        self.assertIn('Wrong passphrase or corrupted vault archive', vault_sh)
        self.assertNotIn('echo "locked (aes-256-pbkdf2) · $ARCHIVE_FILE"\n    exit 1', vault_sh)

        # 4. aos-airplane uses if/then/fi so turn_off never returns exit code 1 under set -e when BT was off.
        airplane_sh = (BIN / 'aos-airplane').read_text(encoding='utf-8')
        self.assertIn('if [[ $prev_bt == 1 ]]; then set_bt on; fi', airplane_sh)
        self.assertNotIn('[[ $prev_bt == 1 ]] && set_bt on', airplane_sh)

        # 5. aos-drop hides upload box in single-file mode and sanitizes Content-Disposition quotes.
        drop_loader = importlib.machinery.SourceFileLoader('aos_drop_reg', str(BIN / 'aos-drop'))
        drop_spec = importlib.util.spec_from_loader(drop_loader.name, drop_loader)
        drop = importlib.util.module_from_spec(drop_spec)
        drop_loader.exec_module(drop)
        self.assertNotIn('id="drop"', drop.build_page('tok', 'photo.jpg', allow_upload=False))
        self.assertIn('id="drop"', drop.build_page('tok', 'AOS-Drop', allow_upload=True))

        # 6. HubContent.qml default carveTypes matches the All Types pill including sqlite.
        hub_qml_text = (SHELL / 'hub/HubContent.qml').read_text(encoding='utf-8')
        self.assertIn('property string carveTypes: "jpeg,png,pdf,zip,sqlite"', hub_qml_text)


if __name__ == '__main__':
    unittest.main()
