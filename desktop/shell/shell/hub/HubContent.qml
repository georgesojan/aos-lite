import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// AOS Hub main view:
//   1. Overview  — live RAM/zram, Battery health & cycles, Storage, Security & 12-Point Self-Test
//   2. Tools     — 1-tap AOS Drop, Private Vault, Clean & Optimize, Backup, Wi-Fi QR, DNS, Updates
//   3. App Hub   — curated lightweight ARM64 packages & 0-MB Home-screen Web Apps
Item {
  id: hub

  property string initialTab: "overview"
  property string activeTab: initialTab || "overview"

  readonly property string omarchyPath: Quickshell.env("OMARCHY_PATH") || "/usr/share/omarchy"
  readonly property string dataScript: omarchyPath + "/shell/hub/hub-data.py"

  readonly property bool wide: width >= Style.space(640)
  readonly property bool twoCols: contentWidth >= Style.space(600)
  readonly property int pad: Style.space(18)
  readonly property int sidebarWidth: width >= Style.space(900) ? Style.space(224) : Style.space(188)
  readonly property real contentWidth: wide ? Math.max(0, width - sidebarWidth - 1) : width

  readonly property color bg: Commons.Color.background
  readonly property color text: Commons.Color.foreground
  readonly property color dim: Util.alpha(Commons.Color.foreground, 0.65)
  readonly property color faint: Util.alpha(Commons.Color.foreground, 0.42)
  readonly property color fill: Util.alpha(Commons.Color.foreground, 0.045)
  readonly property color fillStrong: Util.alpha(Commons.Color.foreground, 0.09)
  readonly property color line: Util.alpha(Commons.Color.foreground, 0.14)
  readonly property color accent: Commons.Color.accent
  readonly property color urgent: Commons.Color.urgent
  readonly property color okColor: Commons.Color.cyan
  readonly property color warnColor: Commons.Color.yellow

  property var overviewData: null
  property var doctorData: null
  property var catalogData: null
  property var repoSearchData: null
  property var recoveryData: null
  property var carveResult: null
  property bool loadingOverview: false
  property bool runningDoctor: false
  property bool loadingCatalog: false
  property bool searchingRepo: false
  property bool restoringTrash: false
  property bool loadingRecovery: false
  property bool carvingImage: false
  property string statusBanner: ""
  property string selectedCategory: "All"
  property string trashCategory: "All"
  property string appQuery: ""
  property string carveSourcePath: ""
  property string carveTypes: "jpeg,png,pdf,zip,sqlite"

  readonly property var filteredTrash: {
    var list = (recoveryData && recoveryData.trash_items) ? recoveryData.trash_items : []
    if (trashCategory === "All") return list
    var out = []
    for (var i = 0; i < list.length; i++) {
      if (list[i].category === trashCategory) out.push(list[i])
    }
    return out
  }

  readonly property var displayedApps: {
    if (repoSearchData && repoSearchData.items) return repoSearchData.items
    var list = (catalogData && catalogData.items) ? catalogData.items : []
    var q = appQuery.trim().toLowerCase()
    var cat = selectedCategory
    var out = []
    for (var i = 0; i < list.length; i++) {
      var item = list[i]
      if (cat !== "All") {
        if (cat === "Web Apps") {
          if (item.kind !== "webapp") continue
        } else if (item.category !== cat) {
          continue
        }
      }
      if (q !== "") {
        var hay = (item.name + " " + item.summary + " " + item.category + " " + item.badge).toLowerCase()
        if (hay.indexOf(q) === -1) continue
      }
      out.push(item)
    }
    return out
  }

  function t(key) { return Commons.I18n.t(key) }

  function selectTab(tab) {
    if (tab !== "overview" && tab !== "tools" && tab !== "apps" && tab !== "recover") return
    activeTab = tab
    if (tab === "apps" && !catalogData) refreshCatalog()
    if (tab === "recover") refreshRecovery()
  }

  function flashStatus(msg) {
    statusBanner = msg
    bannerTimer.restart()
  }

  function refreshOverview() {
    if (overviewProc.running) return
    loadingOverview = true
    overviewProc.running = true
  }

  function runDoctor() {
    if (doctorProc.running) return
    runningDoctor = true
    doctorProc.running = true
  }

  function refreshCatalog() {
    if (catalogProc.running) return
    loadingCatalog = true
    catalogProc.running = true
  }

  function refreshRecovery() {
    if (recoveryProc.running) return
    loadingRecovery = true
    recoveryProc.running = true
  }

  function restoreSingleTrash(name) {
    if (trashRestoreProc.running || !name) return
    restoringTrash = true
    trashRestoreProc.command = ["python3", dataScript, "restore-trash", String(name)]
    trashRestoreProc.running = true
  }

  function runBuiltInCarve() {
    var src = carveSourcePath.trim()
    if (!src) {
      flashStatus(t("hub.carveNeedPath"))
      return
    }
    if (carveProc.running) return
    carvingImage = true
    carveResult = null
    carveProc.command = ["python3", dataScript, "carve", src, "--types", carveTypes]
    carveProc.running = true
  }

  function safeDevPath(dev) {
    var s = String(dev || "")
    if (!/^\/dev\/[a-zA-Z0-9._\/-]+$/.test(s) || s.indexOf("..") !== -1) return ""
    return s
  }

  function scanDrive(action, devPath) {
    var dev = safeDevPath(devPath)
    if (!dev) return
    runTerminal("aos-recover " + action + " " + dev)
  }

  function restoreBackupFile(backupPath) {
    var p = String(backupPath || "")
    if (!p || /['"`$\r\n]/.test(p) || p.indexOf("..") !== -1) return
    runTerminal("aos-backup restore '" + p + "'")
  }

  function runTerminal(cmd) {
    Quickshell.execDetached(["omarchy-launch-floating-terminal-with-presentation", cmd])
  }

  function runDetached(argv) {
    Quickshell.execDetached(argv)
  }

  function safePkgList(packages) {
    if (!packages || !packages.length) return ""
    var clean = []
    for (var i = 0; i < packages.length; i++) {
      var pkg = String(packages[i] || "")
      if (!/^[a-z0-9@._+-]+$/i.test(pkg)) return ""
      clean.push(pkg)
    }
    return clean.join(" ")
  }

  function setDns(provider) {
    if (dnsProc.running) return
    dnsProc.targetProvider = provider
    dnsProc.command = ["omarchy-dns", provider]
    dnsProc.running = true
  }

  function toggleWebApp(item) {
    if (webappProc.running) return
    var action = item.installed ? "unpin-webapp" : "pin-webapp"
    webappProc.targetName = item.name
    webappProc.pinning = !item.installed
    webappProc.command = ["python3", dataScript, action, item.id]
    webappProc.running = true
  }

  function installApp(item) {
    if (item.install_cmd) {
      runTerminal(item.install_cmd)
      flashStatus(t("hub.installingApp").replace("%1", item.name))
      return
    }
    var pkgs = safePkgList(item.packages)
    if (!pkgs) return
    runTerminal("aos-app-install pkg " + pkgs)
    flashStatus(t("hub.installingApp").replace("%1", item.name))
  }

  function installPack(pack) {
    var id = String((pack && pack.id) || "")
    if (!/^[a-z]+$/.test(id)) return
    runTerminal("aos-app-install pack " + id)
    flashStatus(t("hub.installingApp").replace("%1", pack.name))
  }

  function removeApp(item) {
    var pkgs = safePkgList(item.packages)
    if (!pkgs) return
    runTerminal("aos-app-install remove " + pkgs)
    flashStatus(t("hub.removingApp").replace("%1", item.name))
  }

  function searchArchRepo() {
    var q = appQuery.trim()
    if (!q) {
      repoSearchData = null
      return
    }
    if (repoSearchProc.running) return
    searchingRepo = true
    repoSearchProc.command = ["python3", dataScript, "search", q]
    repoSearchProc.running = true
  }

  function clearRepoSearch() {
    repoSearchData = null
  }

  function restoreTrashNow() {
    if (trashRestoreProc.running) return
    var cnt = recoveryData && recoveryData.trash_count !== undefined
      ? recoveryData.trash_count
      : (overviewData && overviewData.recovery ? overviewData.recovery.trash_count : 0)
    if (cnt <= 0) {
      runTerminal("aos-recover")
      return
    }
    restoringTrash = true
    trashRestoreProc.command = ["python3", dataScript, "restore-trash", "--all"]
    trashRestoreProc.running = true
  }

  function launchApp(item) {
    if (item.kind === "webapp" && item.url) {
      runDetached(["omarchy-launch-webapp", item.url])
    } else if (item.launch) {
      runDetached(["sh", "-c", item.launch])
    }
  }

  Component.onCompleted: {
    refreshOverview()
    refreshCatalog()
    if (activeTab === "recover") refreshRecovery()
  }

  Timer {
    id: bannerTimer
    interval: 4000
    onTriggered: hub.statusBanner = ""
  }

  Process {
    id: overviewProc
    command: ["python3", hub.dataScript, "overview"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        hub.loadingOverview = false
        var raw = text.trim()
        if (!raw) return
        try { hub.overviewData = JSON.parse(raw) } catch (e) {}
      }
    }
    onExited: hub.loadingOverview = false
  }

  Process {
    id: doctorProc
    command: ["python3", hub.dataScript, "doctor"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        hub.runningDoctor = false
        var raw = text.trim()
        if (!raw) return
        try { hub.doctorData = JSON.parse(raw) } catch (e) {}
      }
    }
    onExited: hub.runningDoctor = false
  }

  Process {
    id: catalogProc
    command: ["python3", hub.dataScript, "catalog"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        hub.loadingCatalog = false
        var raw = text.trim()
        if (!raw) return
        try { hub.catalogData = JSON.parse(raw) } catch (e) {}
      }
    }
    onExited: hub.loadingCatalog = false
  }

  Process {
    id: dnsProc
    property string targetProvider: ""
    onExited: function(code) {
      if (code === 0) {
        hub.flashStatus(hub.t("hub.dnsSwitched").replace("%1", targetProvider))
        hub.refreshOverview()
      } else {
        hub.flashStatus(hub.t("hub.dnsFailed"))
      }
    }
  }

  Process {
    id: webappProc
    property string targetName: ""
    property bool pinning: true
    onExited: function(code) {
      if (code === 0) {
        hub.flashStatus((pinning ? hub.t("hub.webappPinned") : hub.t("hub.webappRemoved")).replace("%1", targetName))
        hub.refreshCatalog()
      }
    }
  }

  Process {
    id: repoSearchProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        hub.searchingRepo = false
        var raw = text.trim()
        if (!raw) return
        try { hub.repoSearchData = JSON.parse(raw) } catch (e) {}
      }
    }
    onExited: hub.searchingRepo = false
  }

  Process {
    id: trashRestoreProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        hub.restoringTrash = false
        var raw = text.trim()
        if (!raw) return
        try {
          var res = JSON.parse(raw)
          hub.flashStatus(hub.t("hub.trashRestored").replace("%1", String(res.count || 0)))
          hub.refreshOverview()
          hub.refreshRecovery()
        } catch (e) {}
      }
    }
    onExited: hub.restoringTrash = false
  }

  Process {
    id: recoveryProc
    command: ["python3", hub.dataScript, "recover-pro"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        hub.loadingRecovery = false
        var raw = text.trim()
        if (!raw) return
        try { hub.recoveryData = JSON.parse(raw) } catch (e) {}
      }
    }
    onExited: hub.loadingRecovery = false
  }

  Process {
    id: carveProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        hub.carvingImage = false
        var raw = text.trim()
        if (!raw) return
        try {
          var parsed = JSON.parse(raw)
          if (parsed.error) {
            hub.flashStatus(parsed.error)
          } else {
            hub.carveResult = parsed
            hub.flashStatus(hub.t("hub.carveDone").replace("%1", String(parsed.count || 0)))
            hub.refreshRecovery()
          }
        } catch (e) {}
      }
    }
    onExited: hub.carvingImage = false
  }

  // Reusable progress bar for memory, battery, and storage cards.
  component MeterBar: Rectangle {
    property real percent: 0
    property color barColor: hub.accent
    height: Style.space(6)
    radius: height / 2
    color: Util.alpha(hub.text, 0.12)
    Rectangle {
      width: Math.max(0, Math.min(parent.width, parent.width * Math.max(0, Math.min(100, parent.percent)) / 100))
      height: parent.height
      radius: parent.radius
      color: parent.barColor
    }
  }

  // Navigation tab item used in both sidebar (wide) and top strip (narrow).
  component NavTab: Rectangle {
    id: navBtn
    required property string tabId
    required property string label
    required property string glyph
    readonly property bool isActive: hub.activeTab === tabId
    height: Style.space(40)
    radius: Style.space(8)
    color: isActive ? Util.alpha(hub.accent, 0.18) : (navMouse.containsMouse ? hub.fillStrong : "transparent")
    border.width: isActive ? 1 : 0
    border.color: Util.alpha(hub.accent, 0.45)

    Row {
      anchors.verticalCenter: parent.verticalCenter
      anchors.left: parent.left
      anchors.leftMargin: Style.space(12)
      spacing: Style.space(10)
      Text {
        text: navBtn.glyph
        color: navBtn.isActive ? hub.accent : hub.dim
        font.family: Style.font.family
        font.pixelSize: Style.font.icon
        anchors.verticalCenter: parent.verticalCenter
      }
      Text {
        text: navBtn.label
        color: navBtn.isActive ? hub.text : hub.dim
        font.family: Style.font.family
        font.pixelSize: Style.font.subtitle
        font.bold: navBtn.isActive
        anchors.verticalCenter: parent.verticalCenter
      }
    }

    MouseArea {
      id: navMouse
      anchors.fill: parent
      hoverEnabled: true
      cursorShape: Qt.PointingHandCursor
      onClicked: hub.selectTab(navBtn.tabId)
    }
  }

  // Metric card for the Overview dashboard.
  component MetricCard: Rectangle {
    id: mCard
    property string title: ""
    property string headline: ""
    property string detail: ""
    property string subdetail: ""
    property real meterPercent: -1
    property color meterColor: hub.accent
    radius: Style.space(10)
    color: hub.fill
    border.width: 1
    border.color: hub.line
    implicitHeight: cardCol.implicitHeight + Style.space(28)

    Column {
      id: cardCol
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.top: parent.top
      anchors.margins: Style.space(14)
      spacing: Style.space(6)

      Text {
        text: mCard.title
        color: hub.dim
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
        font.bold: true
      }
      Text {
        width: parent.width
        text: mCard.headline
        color: hub.text
        font.family: Style.font.family
        font.pixelSize: Style.font.heading
        font.bold: true
        elide: Text.ElideRight
      }
      MeterBar {
        visible: mCard.meterPercent >= 0
        width: parent.width
        percent: mCard.meterPercent
        barColor: mCard.meterColor
      }
      Text {
        visible: text !== ""
        width: parent.width
        text: mCard.detail
        color: hub.dim
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
        wrapMode: Text.WordWrap
      }
      Text {
        visible: text !== ""
        width: parent.width
        text: mCard.subdetail
        color: hub.faint
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
        wrapMode: Text.WordWrap
      }
    }
  }

  // Action card for the Quick Tools tab.
  component ToolCard: Rectangle {
    id: tCard
    property string glyph: ""
    property string title: ""
    property string desc: ""
    property string badge: ""
    property string actionLabel: ""
    property string secondaryLabel: ""
    signal triggered()
    signal secondaryTriggered()

    radius: Style.space(10)
    color: hub.fill
    border.width: 1
    border.color: hub.line
    implicitHeight: tCol.implicitHeight + Style.space(28)

    Column {
      id: tCol
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.top: parent.top
      anchors.margins: Style.space(14)
      spacing: Style.space(8)

      Row {
        width: parent.width
        spacing: Style.space(8)
        Text {
          text: tCard.glyph
          color: hub.accent
          font.family: Style.font.family
          font.pixelSize: Style.font.iconLarge
          anchors.verticalCenter: parent.verticalCenter
        }
        Text {
          text: tCard.title
          color: hub.text
          font.family: Style.font.family
          font.pixelSize: Style.font.title
          font.bold: true
          anchors.verticalCenter: parent.verticalCenter
        }
        Rectangle {
          visible: tCard.badge !== ""
          radius: Style.space(5)
          color: Util.alpha(hub.accent, 0.16)
          width: badgeTxt.implicitWidth + Style.space(12)
          height: badgeTxt.implicitHeight + Style.space(4)
          anchors.verticalCenter: parent.verticalCenter
          Text {
            id: badgeTxt
            anchors.centerIn: parent
            text: tCard.badge
            color: hub.accent
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            font.bold: true
          }
        }
      }

      Text {
        width: parent.width
        text: tCard.desc
        color: hub.dim
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
        wrapMode: Text.WordWrap
      }

      Row {
        spacing: Style.space(8)
        Button {
          text: tCard.actionLabel
          bordered: true
          selected: true
          onClicked: tCard.triggered()
        }
        Button {
          visible: tCard.secondaryLabel !== ""
          text: tCard.secondaryLabel
          bordered: true
          onClicked: tCard.secondaryTriggered()
        }
      }
    }
  }

  // ------------------------------------------------------------- main layout

  Rectangle {
    anchors.fill: parent
    color: hub.bg
  }

  // Wide sidebar (iPad / desktop)
  Rectangle {
    id: sidebar
    visible: hub.wide
    anchors.left: parent.left
    anchors.top: parent.top
    anchors.bottom: parent.bottom
    width: hub.sidebarWidth
    color: Util.alpha(hub.text, 0.025)

    Column {
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.top: parent.top
      anchors.margins: Style.space(14)
      spacing: Style.space(6)

      Column {
        width: parent.width
        spacing: Style.space(2)
        bottomPadding: Style.space(10)
        Text {
          text: hub.t("hub.title")
          color: hub.text
          font.family: Style.font.family
          font.pixelSize: Style.font.heading
          font.bold: true
        }
        Text {
          text: hub.overviewData && hub.overviewData.device ? hub.overviewData.device.os : "AOS Lite"
          color: hub.accent
          font.family: Style.font.family
          font.pixelSize: Style.font.caption
          font.bold: true
        }
      }

      NavTab { width: parent.width; tabId: "overview"; glyph: "󰍛"; label: hub.t("hub.tabOverview") }
      NavTab { width: parent.width; tabId: "tools";    glyph: "󱓞"; label: hub.t("hub.tabTools") }
      NavTab { width: parent.width; tabId: "apps";     glyph: "󰀻"; label: hub.t("hub.tabApps") }
      NavTab { width: parent.width; tabId: "recover";  glyph: "󰦛"; label: hub.t("hub.tabRecoverPro") }
    }

    // Bottom live pill + refresh
    Column {
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.bottom: parent.bottom
      anchors.margins: Style.space(14)
      spacing: Style.space(8)

      Rectangle {
        width: parent.width
        radius: Style.space(8)
        color: hub.fill
        border.width: 1
        border.color: hub.line
        height: miniCol.implicitHeight + Style.space(16)
        Column {
          id: miniCol
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          anchors.margins: Style.space(10)
          spacing: Style.space(3)
          Text {
            width: parent.width
            text: hub.overviewData && hub.overviewData.memory && hub.overviewData.memory.ram_total_mib > 0
              ? ("RAM " + Math.round(hub.overviewData.memory.ram_used_mib) + " / " + Math.round(hub.overviewData.memory.ram_total_mib) + " MiB")
              : "RAM —"
            color: hub.text
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            elide: Text.ElideRight
          }
          Text {
            width: parent.width
            text: hub.overviewData && hub.overviewData.battery && hub.overviewData.battery.percent !== undefined
              ? ("Battery " + hub.overviewData.battery.percent + "% · " + hub.overviewData.battery.status)
              : (hub.overviewData && hub.overviewData.security ? ("Firewall: " + hub.overviewData.security.firewall) : "AOS Lite")
            color: hub.dim
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
            elide: Text.ElideRight
          }
        }
      }

      Button {
        width: parent.width
        text: hub.loadingOverview ? hub.t("common.loading") : hub.t("hub.refresh")
        bordered: true
        onClicked: { hub.refreshOverview(); hub.refreshCatalog(); if (hub.activeTab === "recover") hub.refreshRecovery() }
      }
    }
  }

  // Sidebar vertical divider
  Rectangle {
    visible: hub.wide
    anchors.left: sidebar.right
    anchors.top: parent.top
    anchors.bottom: parent.bottom
    width: 1
    color: hub.line
  }

  // Narrow top bar (phones)
  Rectangle {
    id: narrowBar
    visible: !hub.wide
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.top: parent.top
    height: Style.space(52)
    color: Util.alpha(hub.text, 0.03)
    Row {
      anchors.centerIn: parent
      spacing: Style.space(5)
      NavTab { width: Math.floor((hub.width - Style.space(34)) / 4); tabId: "overview"; glyph: "󰍛"; label: hub.t("hub.tabOverview") }
      NavTab { width: Math.floor((hub.width - Style.space(34)) / 4); tabId: "tools";    glyph: "󱓞"; label: hub.t("hub.tabTools") }
      NavTab { width: Math.floor((hub.width - Style.space(34)) / 4); tabId: "apps";     glyph: "󰀻"; label: hub.t("hub.tabApps") }
      NavTab { width: Math.floor((hub.width - Style.space(34)) / 4); tabId: "recover";  glyph: "󰦛"; label: hub.t("hub.tabRecoverShort") }
    }
    Rectangle {
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.bottom: parent.bottom
      height: 1
      color: hub.line
    }
  }

  // Main scrollable content pane
  Flickable {
    id: scroller
    anchors.left: hub.wide ? sidebar.right : parent.left
    anchors.leftMargin: hub.wide ? 1 : 0
    anchors.right: parent.right
    anchors.top: hub.wide ? parent.top : narrowBar.bottom
    anchors.bottom: parent.bottom
    clip: true
    contentWidth: width
    contentHeight: mainColumn.implicitHeight + hub.pad * 2
    boundsBehavior: Flickable.StopAtBounds

    Column {
      id: mainColumn
      x: hub.pad
      y: hub.pad
      width: Math.max(0, scroller.width - hub.pad * 2)
      spacing: Style.space(14)

      // Status toast banner
      Rectangle {
        visible: hub.statusBanner !== ""
        width: parent.width
        height: bannerText.implicitHeight + Style.space(16)
        radius: Style.space(8)
        color: Util.alpha(hub.accent, 0.16)
        border.width: 1
        border.color: Util.alpha(hub.accent, 0.45)
        Text {
          id: bannerText
          anchors.verticalCenter: parent.verticalCenter
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.margins: Style.space(12)
          text: hub.statusBanner
          color: hub.text
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          wrapMode: Text.WordWrap
        }
      }

      // ============================================================ OVERVIEW
      Column {
        visible: hub.activeTab === "overview"
        width: parent.width
        spacing: Style.space(14)

        // Hero header card
        Rectangle {
          width: parent.width
          radius: Style.space(12)
          color: hub.fill
          border.width: 1
          border.color: hub.line
          implicitHeight: heroCol.implicitHeight + Style.space(28)

          Column {
            id: heroCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(16)
            spacing: Style.space(8)

            Text {
              width: parent.width
              text: hub.overviewData && hub.overviewData.device
                ? (hub.overviewData.device.model + " · " + hub.overviewData.device.os)
                : hub.t("hub.title")
              color: hub.text
              font.family: Style.font.family
              font.pixelSize: Style.font.heading
              font.bold: true
              elide: Text.ElideRight
            }

            Text {
              width: parent.width
              text: {
                var d = hub.overviewData ? hub.overviewData.device : null
                if (!d) return hub.t("common.loading")
                var parts = [d.version, "Kernel " + d.kernel]
                if (d.uptime) parts.push("Uptime " + d.uptime)
                if (hub.overviewData.thermal && hub.overviewData.thermal.max_temp_c !== undefined)
                  parts.push("Temp " + hub.overviewData.thermal.max_temp_c + "°C")
                return parts.join("  ·  ")
              }
              color: hub.dim
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
              wrapMode: Text.WordWrap
            }

            Flow {
              width: parent.width
              spacing: Style.space(8)
              Button {
                text: hub.runningDoctor ? hub.t("hub.runningDoctor") : hub.t("hub.runDoctor")
                bordered: true
                selected: true
                onClicked: hub.runDoctor()
              }
              Button {
                text: hub.t("hub.cleanNow")
                bordered: true
                onClicked: hub.runTerminal("aos-boost --trim")
              }
              Button {
                text: hub.t("hub.refresh")
                bordered: true
                onClicked: hub.refreshOverview()
              }
            }
          }
        }

        // 4 Live Metric Cards
        Grid {
          width: parent.width
          columns: hub.twoCols ? 2 : 1
          columnSpacing: Style.space(12)
          rowSpacing: Style.space(12)
          readonly property real cardWidth: hub.twoCols ? Math.floor((width - columnSpacing) / 2) : width

          // Memory & zram
          MetricCard {
            width: parent.cardWidth
            title: hub.t("hub.cardMemory")
            headline: {
              var m = hub.overviewData ? hub.overviewData.memory : null
              if (!m || m.ram_total_mib <= 0) return "—"
              return Math.round(m.ram_used_mib) + " / " + Math.round(m.ram_total_mib) + " MiB (" + Math.round(m.ram_used_percent) + "%)"
            }
            meterPercent: hub.overviewData && hub.overviewData.memory ? hub.overviewData.memory.ram_used_percent : 0
            meterColor: meterPercent > 85 ? hub.urgent : hub.accent
            detail: {
              var m = hub.overviewData ? hub.overviewData.memory : null
              if (!m || m.zram_size_mib <= 0) return "zram swap inactive"
              var s = "zram: " + Math.round(m.zram_size_mib) + " MiB"
              if (m.zram_algorithm) s += " (" + m.zram_algorithm + ")"
              if (m.zram_ratio > 0) s += " · " + m.zram_ratio + ":1"
              return s
            }
            subdetail: "Shell protected with MemoryLow=192M + MGLRU on 2 GB devices"
          }

          // Battery & Health
          MetricCard {
            width: parent.cardWidth
            title: hub.t("hub.cardBattery")
            headline: {
              var b = hub.overviewData ? hub.overviewData.battery : null
              if (!b) return "No battery reported"
              var pct = b.percent !== undefined ? (b.percent + "% · ") : ""
              return pct + b.status
            }
            meterPercent: hub.overviewData && hub.overviewData.battery && hub.overviewData.battery.percent !== undefined
              ? hub.overviewData.battery.percent : -1
            meterColor: meterPercent >= 0 && meterPercent <= 20 ? hub.urgent : hub.okColor
            detail: {
              var b = hub.overviewData ? hub.overviewData.battery : null
              if (!b) return "Running on AC or virtual power supply"
              var parts = []
              if (b.health_percent !== undefined) parts.push("Health: " + b.health_percent + "%")
              if (b.cycles !== undefined) parts.push(b.cycles + " cycles")
              if (b.temp_c !== undefined) parts.push(b.temp_c + "°C")
              return parts.length ? parts.join("  ·  ") : "Battery telemetry active"
            }
            subdetail: "Low-battery alert active + IPS brightness saving tips"
          }

          // Storage
          MetricCard {
            width: parent.cardWidth
            title: hub.t("hub.cardStorage")
            headline: {
              var s = hub.overviewData ? hub.overviewData.storage : null
              if (!s) return "—"
              return s.used_gb + " / " + s.total_gb + " GB (" + Math.round(s.used_percent) + "%)"
            }
            meterPercent: hub.overviewData && hub.overviewData.storage ? hub.overviewData.storage.used_percent : 0
            meterColor: meterPercent > 88 ? hub.urgent : hub.accent
            detail: {
              var s = hub.overviewData ? hub.overviewData.storage : null
              return s ? (s.free_gb + " GB free on /") : "—"
            }
            subdetail: {
              var bk = hub.overviewData ? hub.overviewData.backups : null
              if (!bk || bk.count === 0) return "No AOS Lite backups yet"
              return bk.count + " backup(s) · latest " + bk.latest
            }
          }

          // Security & Privacy
          MetricCard {
            width: parent.cardWidth
            title: hub.t("hub.cardSecurity")
            headline: {
              var sec = hub.overviewData ? hub.overviewData.security : null
              return sec ? ("Firewall " + sec.firewall + " · " + sec.channel) : "—"
            }
            detail: {
              var sec = hub.overviewData ? hub.overviewData.security : null
              if (!sec) return "—"
              return "SSH: " + sec.ssh_scope + "  ·  DNS: " + sec.dns
            }
            subdetail: {
              var v = hub.overviewData ? hub.overviewData.vault : null
              return v ? ("Private Vault: " + v.state) : "Private Vault: Not initialized"
            }
          }
        }

        // Inline 12-Point Self-Test Results Card
        Rectangle {
          visible: hub.runningDoctor || hub.doctorData !== null
          width: parent.width
          radius: Style.space(12)
          color: hub.fill
          border.width: 1
          border.color: hub.line
          implicitHeight: docCol.implicitHeight + Style.space(28)

          Column {
            id: docCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(16)
            spacing: Style.space(10)

            Row {
              width: parent.width
              spacing: Style.space(10)
              Text {
                text: hub.t("hub.doctorTitle")
                color: hub.text
                font.family: Style.font.family
                font.pixelSize: Style.font.title
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
              }
              Text {
                visible: !hub.runningDoctor && hub.doctorData !== null
                text: hub.doctorData
                  ? (hub.doctorData.score + "/100  (" + hub.doctorData.passed + "/" + hub.doctorData.total + " passed)")
                  : ""
                color: hub.doctorData && hub.doctorData.failed > 0 ? hub.urgent : hub.accent
                font.family: Style.font.family
                font.pixelSize: Style.font.body
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
              }
            }

            Row {
              visible: hub.runningDoctor
              spacing: Style.space(10)
              DotMatrixSpinner {
                running: hub.runningDoctor
                size: Style.space(28)
                color: hub.accent
              }
              Text {
                text: hub.t("hub.runningDoctor")
                color: hub.dim
                font.family: Style.font.family
                font.pixelSize: Style.font.body
                anchors.verticalCenter: parent.verticalCenter
              }
            }

            Column {
              visible: !hub.runningDoctor && hub.doctorData !== null
              width: parent.width
              spacing: Style.space(6)
              Repeater {
                model: hub.doctorData ? hub.doctorData.checks : []
                Rectangle {
                  id: checkItem
                  required property var modelData
                  width: parent.width
                  radius: Style.space(7)
                  color: Util.alpha(hub.text, 0.03)
                  height: checkRow.implicitHeight + Style.space(14)

                  Row {
                    id: checkRow
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: Style.space(10)
                    spacing: Style.space(10)

                    Rectangle {
                      width: Style.space(48)
                      height: Style.space(22)
                      radius: Style.space(4)
                      anchors.verticalCenter: parent.verticalCenter
                      color: checkItem.modelData.status === "pass"
                        ? Util.alpha(hub.okColor, 0.2)
                        : (checkItem.modelData.status === "fail" ? Util.alpha(hub.urgent, 0.22) : Util.alpha(hub.warnColor, 0.22))
                      Text {
                        anchors.centerIn: parent
                        text: String(checkItem.modelData.status || "").toUpperCase()
                        color: checkItem.modelData.status === "pass"
                          ? hub.okColor
                          : (checkItem.modelData.status === "fail" ? hub.urgent : hub.warnColor)
                        font.family: Style.font.family
                        font.pixelSize: Style.font.caption
                        font.bold: true
                      }
                    }

                    Column {
                      width: Math.max(0, parent.width - Style.space(58))
                      spacing: Style.space(2)
                      Text {
                        width: parent.width
                        text: checkItem.modelData.name + " — " + checkItem.modelData.detail
                        color: hub.text
                        font.family: Style.font.family
                        font.pixelSize: Style.font.bodySmall
                        wrapMode: Text.WordWrap
                      }
                      Text {
                        visible: !!checkItem.modelData.fix
                        width: parent.width
                        text: "Tip: " + (checkItem.modelData.fix || "")
                        color: hub.faint
                        font.family: Style.font.family
                        font.pixelSize: Style.font.caption
                        wrapMode: Text.WordWrap
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }

      // ============================================================ QUICK TOOLS
      Column {
        visible: hub.activeTab === "tools"
        width: parent.width
        spacing: Style.space(14)

        // Quick DNS Privacy Bar
        Rectangle {
          width: parent.width
          radius: Style.space(10)
          color: hub.fill
          border.width: 1
          border.color: hub.line
          implicitHeight: dnsCol.implicitHeight + Style.space(24)

          Column {
            id: dnsCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(14)
            spacing: Style.space(8)

            Row {
              width: parent.width
              spacing: Style.space(8)
              Text {
                text: hub.t("hub.dnsTitle")
                color: hub.text
                font.family: Style.font.family
                font.pixelSize: Style.font.title
                font.bold: true
              }
              Text {
                text: hub.overviewData && hub.overviewData.security ? ("(" + hub.overviewData.security.dns + ")") : ""
                color: hub.accent
                font.family: Style.font.family
                font.pixelSize: Style.font.bodySmall
                anchors.verticalCenter: parent.verticalCenter
              }
            }

            Flow {
              width: parent.width
              spacing: Style.space(8)
              Repeater {
                model: [
                  { id: "AdGuard",    label: "AdGuard (Ad-Block)" },
                  { id: "Quad9",      label: "Quad9 (Security)" },
                  { id: "Cloudflare", label: "Cloudflare" },
                  { id: "DHCP",       label: "DHCP (Auto)" }
                ]
                Button {
                  required property var modelData
                  text: modelData.label
                  bordered: true
                  selected: hub.overviewData && hub.overviewData.security
                    && hub.overviewData.security.dns === modelData.id
                  onClicked: hub.setDns(modelData.id)
                }
              }
            }
          }
        }

        Grid {
          width: parent.width
          columns: hub.twoCols ? 2 : 1
          columnSpacing: Style.space(12)
          rowSpacing: Style.space(12)
          readonly property real cardWidth: hub.twoCols ? Math.floor((width - columnSpacing) / 2) : width

          ToolCard {
            width: parent.cardWidth
            glyph: "󰇚"
            title: "AOS Drop"
            badge: "Wi-Fi"
            desc: "Send and receive files between your iPad and any phone or PC on Wi-Fi with a QR code."
            actionLabel: "Start AOS Drop"
            onTriggered: hub.runTerminal("aos-drop")
          }

          ToolCard {
            width: parent.cardWidth
            glyph: "󰌾"
            title: "Private Vault"
            badge: hub.overviewData && hub.overviewData.vault ? hub.overviewData.vault.state : "Encrypted"
            desc: "Lock or unlock ~/Private with AES-256 / gocryptfs encryption on your ext4 root."
            actionLabel: "Open Vault"
            onTriggered: hub.runTerminal("aos-vault")
          }

          ToolCard {
            width: parent.cardWidth
            glyph: "󱓞"
            title: "Clean & Optimize"
            badge: "Storage"
            desc: "Clear stale thumbnails, keep 1 pacman cache version, vacuum logs, and TRIM flash."
            actionLabel: "Clean & TRIM"
            secondaryLabel: "Dry Run"
            onTriggered: hub.runTerminal("aos-boost --trim")
            onSecondaryTriggered: hub.runTerminal("aos-boost --dry-run")
          }

          ToolCard {
            width: parent.cardWidth
            glyph: "󰁯"
            title: "Verified Backup"
            badge: hub.overviewData && hub.overviewData.backups
              ? (hub.overviewData.backups.count + " saved") : "SHA-256"
            desc: "Create SHA-256 verified snapshots of your configs, notes, and user files."
            actionLabel: "Create Backup"
            secondaryLabel: "List Backups"
            onTriggered: hub.runTerminal("aos-backup create")
            onSecondaryTriggered: hub.runTerminal("aos-backup list")
          }

          ToolCard {
            width: parent.cardWidth
            glyph: "󰦛"
            title: hub.t("hub.omniRecoverTitle")
            badge: hub.overviewData && hub.overviewData.recovery
              ? (hub.overviewData.recovery.trash_count + " in Trash") : "Pro Suite"
            desc: hub.t("hub.recoveryDesc")
            actionLabel: hub.t("hub.openOmniRecover")
            secondaryLabel: hub.t("hub.deepScan")
            onTriggered: hub.selectTab("recover")
            onSecondaryTriggered: hub.runTerminal("aos-recover deep-scan")
          }

          ToolCard {
            width: parent.cardWidth
            glyph: "🩺"
            title: "12-Point Self-Test"
            badge: "iPad 6"
            desc: "Audit GPU acceleration, Apple NVMe tuning, zram, firewall, DNS, and battery policy."
            actionLabel: "Run Here"
            secondaryLabel: "Terminal"
            onTriggered: { hub.selectTab("overview"); hub.runDoctor() }
            onSecondaryTriggered: hub.runTerminal("aos-doctor")
          }

          ToolCard {
            width: parent.cardWidth
            glyph: "󰐲"
            title: "Wi-Fi QR Code"
            badge: "Share"
            desc: "Generate a scannable QR code so friends or your phone can join this Wi-Fi network."
            actionLabel: "Show QR"
            onTriggered: hub.runTerminal("omarchy-network-qr")
          }

          ToolCard {
            width: parent.cardWidth
            glyph: "󰚰"
            title: "System Update"
            badge: hub.overviewData && hub.overviewData.security ? hub.overviewData.security.channel : "stable"
            desc: "Install signed AOS Lite desktop updates and Arch Linux ARM security fixes."
            actionLabel: "Update Now"
            onTriggered: hub.runTerminal("omarchy-update")
          }

          ToolCard {
            width: parent.cardWidth
            glyph: "󰒓"
            title: "Privacy & Settings"
            badge: hub.overviewData && hub.overviewData.security ? hub.overviewData.security.ssh_scope : "USB-only"
            desc: "Manage firewall, SSH over Wi-Fi toggle, themes, display scale, and battery limits."
            actionLabel: "Privacy & Security"
            secondaryLabel: "All Settings"
            onTriggered: hub.runDetached(["omarchy-settings", "setup.security"])
            onSecondaryTriggered: hub.runDetached(["omarchy-settings"])
          }
        }
      }

      // ============================================================ APP HUB
      Column {
        visible: hub.activeTab === "apps"
        width: parent.width
        spacing: Style.space(12)

        // Search + Arch package browser header
        Rectangle {
          width: parent.width
          radius: Style.space(10)
          color: hub.fill
          border.width: 1
          border.color: hub.line
          implicitHeight: appHdrCol.implicitHeight + Style.space(24)

          Column {
            id: appHdrCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(14)
            spacing: Style.space(10)

            Row {
              width: parent.width
              spacing: Style.space(8)

              Rectangle {
                width: Math.max(Style.space(120), parent.width - repoBtn.implicitWidth - browseBtn.implicitWidth - Style.space(16))
                height: Style.space(36)
                radius: Style.space(8)
                color: Util.alpha(hub.text, 0.05)
                border.width: 1
                border.color: searchField.activeFocus ? hub.accent : hub.line

                TextInput {
                  id: searchField
                  anchors.fill: parent
                  anchors.leftMargin: Style.space(12)
                  anchors.rightMargin: Style.space(12)
                  verticalAlignment: TextInput.AlignVCenter
                  color: hub.text
                  selectionColor: Util.alpha(hub.accent, 0.35)
                  font.family: Style.font.family
                  font.pixelSize: Style.font.body
                  clip: true
                  onTextChanged: {
                    hub.appQuery = text
                    if (text.trim() === "") hub.clearRepoSearch()
                  }
                  onAccepted: hub.searchArchRepo()
                }

                Text {
                  visible: searchField.text === ""
                  anchors.verticalCenter: parent.verticalCenter
                  anchors.left: parent.left
                  anchors.leftMargin: Style.space(12)
                  text: hub.t("hub.searchApps")
                  color: hub.faint
                  font.family: Style.font.family
                  font.pixelSize: Style.font.body
                }
              }

              Button {
                id: repoBtn
                height: Style.space(36)
                text: hub.searchingRepo ? hub.t("common.loading") : hub.t("hub.searchArchRepo")
                bordered: true
                selected: hub.repoSearchData !== null
                onClicked: hub.searchArchRepo()
              }

              Button {
                id: browseBtn
                height: Style.space(36)
                text: hub.t("hub.browseAllPkgs")
                bordered: true
                onClicked: hub.runTerminal("aos-app-install")
              }
            }

            Flow {
              visible: hub.repoSearchData === null
              width: parent.width
              spacing: Style.space(6)
              Repeater {
                model: hub.catalogData ? hub.catalogData.categories : ["All", "Essential", "Recovery", "Touch & Notes", "Media", "Dev", "Web Apps"]
                Button {
                  required property string modelData
                  text: modelData
                  bordered: true
                  selected: hub.selectedCategory === modelData
                  onClicked: hub.selectedCategory = modelData
                }
              }
            }

            Row {
              visible: hub.repoSearchData !== null
              width: parent.width
              spacing: Style.space(8)
              Text {
                text: hub.repoSearchData
                  ? (hub.t("hub.repoResults").replace("%1", String(hub.repoSearchData.items.length)).replace("%2", hub.repoSearchData.query))
                  : ""
                color: hub.accent
                font.family: Style.font.family
                font.pixelSize: Style.font.bodySmall
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
              }
              Button {
                text: hub.t("hub.backToCurated")
                bordered: true
                onClicked: hub.clearRepoSearch()
              }
            }
          }
        }

        // One-tap Easy Linux App Packs + Flathub setup strip
        Rectangle {
          visible: hub.repoSearchData === null && hub.appQuery.trim() === ""
          width: parent.width
          radius: Style.space(10)
          color: hub.fill
          border.width: 1
          border.color: hub.line
          implicitHeight: packCol.implicitHeight + Style.space(22)

          Column {
            id: packCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(12)
            spacing: Style.space(8)

            Text {
              text: hub.t("hub.easyPacksTitle")
              color: hub.text
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
              font.bold: true
            }

            Flow {
              width: parent.width
              spacing: Style.space(8)
              Repeater {
                model: hub.catalogData && hub.catalogData.packs ? hub.catalogData.packs : []
                Button {
                  id: packBtn
                  required property var modelData
                  text: packBtn.modelData.name
                  tooltipText: packBtn.modelData.summary
                  bordered: true
                  onClicked: hub.installPack(packBtn.modelData)
                }
              }
              Button {
                text: hub.t("hub.enableFlathub")
                bordered: true
                selected: true
                onClicked: hub.runTerminal("aos-app-install flatpak-setup")
              }
            }
          }
        }

        Row {
          visible: hub.loadingCatalog || hub.searchingRepo
          spacing: Style.space(10)
          DotMatrixSpinner {
            running: hub.loadingCatalog || hub.searchingRepo
            size: Style.space(26)
            color: hub.accent
          }
          Text {
            text: hub.t("common.loading")
            color: hub.dim
            font.family: Style.font.family
            font.pixelSize: Style.font.body
            anchors.verticalCenter: parent.verticalCenter
          }
        }

        Text {
          visible: !hub.loadingCatalog && !hub.searchingRepo && hub.displayedApps.length === 0
          text: hub.t("hub.noAppsMatch")
          color: hub.dim
          font.family: Style.font.family
          font.pixelSize: Style.font.body
        }

        Grid {
          visible: !hub.loadingCatalog && !hub.searchingRepo && hub.displayedApps.length > 0
          width: parent.width
          columns: hub.twoCols ? 2 : 1
          columnSpacing: Style.space(12)
          rowSpacing: Style.space(12)
          readonly property real cardWidth: hub.twoCols ? Math.floor((width - columnSpacing) / 2) : width

          Repeater {
            model: hub.displayedApps
            Rectangle {
              id: appCard
              required property var modelData
              width: parent.cardWidth
              radius: Style.space(10)
              color: hub.fill
              border.width: 1
              border.color: appCard.modelData.installed ? Util.alpha(hub.okColor, 0.35) : hub.line
              implicitHeight: appCardCol.implicitHeight + Style.space(28)

              Column {
                id: appCardCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: Style.space(14)
                spacing: Style.space(8)

                Row {
                  width: parent.width
                  spacing: Style.space(8)
                  Text {
                    text: appCard.modelData.name
                    color: hub.text
                    font.family: Style.font.family
                    font.pixelSize: Style.font.title
                    font.bold: true
                    anchors.verticalCenter: parent.verticalCenter
                  }
                  Rectangle {
                    radius: Style.space(5)
                    color: Util.alpha(hub.accent, 0.16)
                    width: appBadge.implicitWidth + Style.space(10)
                    height: appBadge.implicitHeight + Style.space(4)
                    anchors.verticalCenter: parent.verticalCenter
                    Text {
                      id: appBadge
                      anchors.centerIn: parent
                      text: appCard.modelData.badge + " · " + appCard.modelData.size
                      color: hub.accent
                      font.family: Style.font.family
                      font.pixelSize: Style.font.caption
                      font.bold: true
                    }
                  }
                  Rectangle {
                    visible: !!appCard.modelData.installed
                    radius: Style.space(5)
                    color: Util.alpha(hub.okColor, 0.2)
                    width: instBadge.implicitWidth + Style.space(10)
                    height: instBadge.implicitHeight + Style.space(4)
                    anchors.verticalCenter: parent.verticalCenter
                    Text {
                      id: instBadge
                      anchors.centerIn: parent
                      text: hub.t("hub.installed")
                      color: hub.okColor
                      font.family: Style.font.family
                      font.pixelSize: Style.font.caption
                      font.bold: true
                    }
                  }
                }

                Text {
                  width: parent.width
                  text: appCard.modelData.summary
                  color: hub.dim
                  font.family: Style.font.family
                  font.pixelSize: Style.font.bodySmall
                  wrapMode: Text.WordWrap
                }

                Row {
                  spacing: Style.space(8)
                  Button {
                    visible: appCard.modelData.kind === "webapp" || !!appCard.modelData.installed
                    text: hub.t("hub.open")
                    bordered: true
                    selected: appCard.modelData.kind !== "webapp" && !!appCard.modelData.installed
                    onClicked: hub.launchApp(appCard.modelData)
                  }
                  Button {
                    visible: appCard.modelData.kind === "webapp"
                    text: appCard.modelData.installed ? hub.t("hub.unpinHome") : hub.t("hub.pinHome")
                    bordered: true
                    selected: !appCard.modelData.installed
                    onClicked: hub.toggleWebApp(appCard.modelData)
                  }
                  Button {
                    visible: appCard.modelData.kind === "package" && !appCard.modelData.installed
                    text: hub.t("hub.install")
                    bordered: true
                    selected: true
                    onClicked: hub.installApp(appCard.modelData)
                  }
                  Button {
                    visible: appCard.modelData.kind === "package" && !!appCard.modelData.installed
                    text: hub.t("hub.remove")
                    bordered: true
                    onClicked: hub.removeApp(appCard.modelData)
                  }
                }
              }
            }
          }
        }
      }

      // ==================================================== OMNI RECOVER PRO
      Column {
        visible: hub.activeTab === "recover"
        width: parent.width
        spacing: Style.space(14)

        // Hero Banner
        Rectangle {
          width: parent.width
          radius: Style.space(12)
          color: hub.fill
          border.width: 1
          border.color: Util.alpha(hub.accent, 0.35)
          implicitHeight: recHeroCol.implicitHeight + Style.space(28)

          Column {
            id: recHeroCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(16)
            spacing: Style.space(8)

            Row {
              width: parent.width
              spacing: Style.space(8)
              Text {
                text: hub.t("hub.omniRecoverTitle")
                color: hub.text
                font.family: Style.font.family
                font.pixelSize: Style.font.heading
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
              }
              Rectangle {
                radius: Style.space(5)
                color: Util.alpha(hub.okColor, 0.18)
                width: proBadgeTxt.implicitWidth + Style.space(12)
                height: proBadgeTxt.implicitHeight + Style.space(4)
                anchors.verticalCenter: parent.verticalCenter
                Text {
                  id: proBadgeTxt
                  anchors.centerIn: parent
                  text: "AOS Lite ARM64"
                  color: hub.okColor
                  font.family: Style.font.family
                  font.pixelSize: Style.font.caption
                  font.bold: true
                }
              }
            }

            Text {
              width: parent.width
              text: {
                var r = hub.recoveryData
                if (!r) return hub.t("hub.omniRecoverSubtitle")
                var eng = (r.has_photorec ? "PhotoRec ✓" : "PhotoRec (installable)")
                  + " · " + (r.has_testdisk ? "TestDisk ✓" : "TestDisk")
                  + " · " + (r.has_ddrescue ? "ddrescue ✓" : "ddrescue")
                  + " · Signature Carver ✓"
                return r.trash_count + " Trash item(s)  ·  " + r.backup_count + " SHA-256 backup(s)  ·  " + (r.drives ? r.drives.length : 0) + " drive(s)\n" + eng
              }
              color: hub.dim
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
              wrapMode: Text.WordWrap
            }

            Flow {
              width: parent.width
              spacing: Style.space(8)
              Button {
                text: hub.loadingRecovery ? hub.t("common.loading") : hub.t("hub.rescanRecovery")
                bordered: true
                selected: true
                onClicked: hub.refreshRecovery()
              }
              Button {
                visible: !hub.recoveryData || !hub.recoveryData.has_photorec || !hub.recoveryData.has_ddrescue
                text: hub.t("hub.installProEngines")
                bordered: true
                onClicked: hub.runTerminal("aos-app-install pack recovery")
              }
              Button {
                text: hub.t("hub.openRecoveredFolder")
                bordered: true
                onClicked: hub.runDetached(["sh", "-c", "mkdir -p \"$HOME/Recovered\" && uwsm-app -- folio \"$HOME/Recovered\""])
              }
            }
          }
        }

        // Pro Deep Recovery Engines (PhotoRec, TestDisk, GNU ddrescue)
        Grid {
          width: parent.width
          columns: hub.twoCols ? 2 : 1
          columnSpacing: Style.space(12)
          rowSpacing: Style.space(12)
          readonly property real cardWidth: hub.twoCols ? Math.floor((width - columnSpacing) / 2) : width

          ToolCard {
            width: parent.cardWidth
            glyph: "󰉏"
            title: "PhotoRec File Carver"
            badge: hub.recoveryData && hub.recoveryData.has_photorec ? "Installed" : "1-Tap Install"
            desc: "Deep-scan USB drives, SD cards, or disk images for 400+ deleted photo, video, and document formats into ~/Recovered."
            actionLabel: hub.t("hub.deepScan")
            onTriggered: hub.runTerminal("aos-recover deep-scan")
          }

          ToolCard {
            width: parent.cardWidth
            glyph: "󰋊"
            title: "TestDisk Partition Repair"
            badge: hub.recoveryData && hub.recoveryData.has_testdisk ? "Installed" : "1-Tap Install"
            desc: "Recover deleted or lost partitions, rebuild FAT/exFAT/NTFS/ext4 tables, and copy files from damaged drives."
            actionLabel: hub.t("hub.partitionRepair")
            secondaryLabel: "Clone (ddrescue)"
            onTriggered: hub.runTerminal("aos-recover partition-scan")
            onSecondaryTriggered: hub.runTerminal("aos-app-install pkg ddrescue")
          }
        }

        // Selective FreeDesktop Trash Explorer
        Rectangle {
          width: parent.width
          radius: Style.space(10)
          color: hub.fill
          border.width: 1
          border.color: hub.line
          implicitHeight: trashCol.implicitHeight + Style.space(26)

          Column {
            id: trashCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(14)
            spacing: Style.space(10)

            Row {
              width: parent.width
              spacing: Style.space(10)
              Text {
                text: hub.t("hub.selectiveTrashTitle")
                color: hub.text
                font.family: Style.font.family
                font.pixelSize: Style.font.title
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
              }
              Button {
                visible: hub.recoveryData && hub.recoveryData.trash_count > 0
                text: hub.restoringTrash ? hub.t("common.loading") : hub.t("hub.restoreAllTrash")
                bordered: true
                selected: true
                onClicked: hub.restoreTrashNow()
              }
            }

            Flow {
              width: parent.width
              spacing: Style.space(6)
              Repeater {
                model: ["All", "Photos", "Documents", "Videos", "Archives", "Other"]
                Button {
                  required property string modelData
                  text: modelData
                  bordered: true
                  selected: hub.trashCategory === modelData
                  onClicked: hub.trashCategory = modelData
                }
              }
            }

            Text {
              visible: hub.filteredTrash.length === 0
              text: hub.t("hub.trashEmptyHint")
              color: hub.dim
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
              wrapMode: Text.WordWrap
              width: parent.width
            }

            Column {
              visible: hub.filteredTrash.length > 0
              width: parent.width
              spacing: Style.space(6)
              Repeater {
                model: hub.filteredTrash
                Rectangle {
                  id: trashRowCard
                  required property var modelData
                  width: parent.width
                  radius: Style.space(7)
                  color: Util.alpha(hub.text, 0.03)
                  height: trRow.implicitHeight + Style.space(14)

                  Row {
                    id: trRow
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: Style.space(10)
                    spacing: Style.space(10)

                    Column {
                      width: Math.max(0, parent.width - trRestoreBtn.implicitWidth - Style.space(10))
                      spacing: Style.space(2)
                      Text {
                        width: parent.width
                        text: "[" + trashRowCard.modelData.category + "] " + trashRowCard.modelData.name + "  ·  " + trashRowCard.modelData.size_label
                        color: hub.text
                        font.family: Style.font.family
                        font.pixelSize: Style.font.bodySmall
                        font.bold: true
                        elide: Text.ElideRight
                      }
                      Text {
                        width: parent.width
                        text: trashRowCard.modelData.original_path || "~/Recovered"
                        color: hub.faint
                        font.family: Style.font.family
                        font.pixelSize: Style.font.caption
                        elide: Text.ElideMiddle
                      }
                    }

                    Button {
                      id: trRestoreBtn
                      text: hub.t("hub.restoreOne")
                      bordered: true
                      selected: true
                      anchors.verticalCenter: parent.verticalCenter
                      onClicked: hub.restoreSingleTrash(trashRowCard.modelData.name)
                    }
                  }
                }
              }
            }
          }
        }

        // Built-In Forensic Signature Carver (for .img / .dd disk images, 0 extra packages)
        Rectangle {
          width: parent.width
          radius: Style.space(10)
          color: hub.fill
          border.width: 1
          border.color: hub.line
          implicitHeight: carveCol.implicitHeight + Style.space(26)

          Column {
            id: carveCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(14)
            spacing: Style.space(8)

            Text {
              text: hub.t("hub.carverTitle")
              color: hub.text
              font.family: Style.font.family
              font.pixelSize: Style.font.title
              font.bold: true
            }
            Text {
              width: parent.width
              text: hub.t("hub.carverDesc")
              color: hub.dim
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
              wrapMode: Text.WordWrap
            }

            Row {
              width: parent.width
              spacing: Style.space(8)
              Rectangle {
                width: Math.max(Style.space(140), parent.width - carveBtn.implicitWidth - Style.space(8))
                height: Style.space(36)
                radius: Style.space(8)
                color: Util.alpha(hub.text, 0.05)
                border.width: 1
                border.color: carveInput.activeFocus ? hub.accent : hub.line

                TextInput {
                  id: carveInput
                  anchors.fill: parent
                  anchors.leftMargin: Style.space(12)
                  anchors.rightMargin: Style.space(12)
                  verticalAlignment: TextInput.AlignVCenter
                  color: hub.text
                  selectionColor: Util.alpha(hub.accent, 0.35)
                  font.family: Style.font.family
                  font.pixelSize: Style.font.body
                  clip: true
                  onTextChanged: hub.carveSourcePath = text
                  onAccepted: hub.runBuiltInCarve()
                }
                Text {
                  visible: carveInput.text === ""
                  anchors.verticalCenter: parent.verticalCenter
                  anchors.left: parent.left
                  anchors.leftMargin: Style.space(12)
                  text: hub.t("hub.carvePlaceholder")
                  color: hub.faint
                  font.family: Style.font.family
                  font.pixelSize: Style.font.bodySmall
                }
              }

              Button {
                id: carveBtn
                height: Style.space(36)
                text: hub.carvingImage ? hub.t("common.loading") : hub.t("hub.carveNow")
                bordered: true
                selected: true
                onClicked: hub.runBuiltInCarve()
              }
            }

            Flow {
              width: parent.width
              spacing: Style.space(6)
              Repeater {
                model: [
                  { id: "jpeg,png,pdf,zip,sqlite", label: "All Types (JPEG/PNG/PDF/ZIP/SQLite)" },
                  { id: "jpeg,png", label: "Photos Only" },
                  { id: "pdf,zip", label: "Docs & Archives" }
                ]
                Button {
                  id: sigPresetBtn
                  required property var modelData
                  text: sigPresetBtn.modelData.label
                  bordered: true
                  selected: hub.carveTypes === sigPresetBtn.modelData.id
                  onClicked: hub.carveTypes = sigPresetBtn.modelData.id
                }
              }
            }

            Row {
              visible: hub.carvingImage
              spacing: Style.space(10)
              DotMatrixSpinner {
                running: hub.carvingImage
                size: Style.space(24)
                color: hub.accent
              }
              Text {
                text: hub.t("hub.carvingStatus")
                color: hub.dim
                font.family: Style.font.family
                font.pixelSize: Style.font.bodySmall
                anchors.verticalCenter: parent.verticalCenter
              }
            }

            Text {
              visible: !hub.carvingImage && hub.carveResult !== null
              width: parent.width
              text: hub.carveResult
                ? ("Recovered " + hub.carveResult.count + " file(s) with SHA-256 manifest -> " + hub.carveResult.output_dir)
                : ""
              color: hub.okColor
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
              wrapMode: Text.WordWrap
            }
          }
        }

        // Connected Storage & Drives (lsblk)
        Rectangle {
          width: parent.width
          radius: Style.space(10)
          color: hub.fill
          border.width: 1
          border.color: hub.line
          implicitHeight: drvCol.implicitHeight + Style.space(26)

          Column {
            id: drvCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(14)
            spacing: Style.space(8)

            Text {
              text: hub.t("hub.drivesTitle")
              color: hub.text
              font.family: Style.font.family
              font.pixelSize: Style.font.title
              font.bold: true
            }
            Text {
              visible: !hub.recoveryData || !hub.recoveryData.drives || hub.recoveryData.drives.length === 0
              text: hub.t("hub.noDrivesHint")
              color: hub.dim
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
              wrapMode: Text.WordWrap
              width: parent.width
            }
            Column {
              visible: hub.recoveryData && hub.recoveryData.drives && hub.recoveryData.drives.length > 0
              width: parent.width
              spacing: Style.space(6)
              Repeater {
                model: hub.recoveryData ? hub.recoveryData.drives : []
                Rectangle {
                  id: drvCard
                  required property var modelData
                  width: parent.width
                  radius: Style.space(7)
                  color: Util.alpha(hub.text, 0.03)
                  height: drvRow.implicitHeight + Style.space(14)

                  Row {
                    id: drvRow
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: Style.space(10)
                    spacing: Style.space(8)

                    Column {
                      width: Math.max(0, parent.width - drvActions.implicitWidth - Style.space(10))
                      spacing: Style.space(2)
                      Text {
                        width: parent.width
                        text: drvCard.modelData.path + " · " + drvCard.modelData.size_label + " (" + drvCard.modelData.fstype + ")"
                        color: hub.text
                        font.family: Style.font.family
                        font.pixelSize: Style.font.bodySmall
                        font.bold: true
                        elide: Text.ElideRight
                      }
                      Text {
                        width: parent.width
                        text: drvCard.modelData.model + (drvCard.modelData.mountpoint ? (" · mounted " + drvCard.modelData.mountpoint) : "")
                          + (drvCard.modelData.protected ? " · System Protected" : (drvCard.modelData.removable ? " · Removable" : ""))
                        color: drvCard.modelData.protected ? hub.warnColor : hub.dim
                        font.family: Style.font.family
                        font.pixelSize: Style.font.caption
                        elide: Text.ElideRight
                      }
                    }

                    Row {
                      id: drvActions
                      spacing: Style.space(6)
                      anchors.verticalCenter: parent.verticalCenter
                      Button {
                        visible: !drvCard.modelData.protected
                        text: "Carve"
                        bordered: true
                        onClicked: hub.scanDrive("deep-scan", drvCard.modelData.path)
                      }
                      Button {
                        visible: !drvCard.modelData.protected
                        text: "Clone"
                        bordered: true
                        onClicked: hub.scanDrive("clone-drive", drvCard.modelData.path)
                      }
                    }
                  }
                }
              }
            }
          }
        }

        // SHA-256 Verified Backups Recovery Card
        Rectangle {
          width: parent.width
          radius: Style.space(10)
          color: hub.fill
          border.width: 1
          border.color: hub.line
          implicitHeight: bkCol.implicitHeight + Style.space(26)

          Column {
            id: bkCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(14)
            spacing: Style.space(8)

            Row {
              width: parent.width
              spacing: Style.space(10)
              Text {
                text: hub.t("hub.backupsTitle")
                color: hub.text
                font.family: Style.font.family
                font.pixelSize: Style.font.title
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
              }
              Button {
                text: hub.t("hub.createBackupNow")
                bordered: true
                onClicked: hub.runTerminal("aos-backup create")
              }
            }

            Text {
              visible: !hub.recoveryData || !hub.recoveryData.backups || hub.recoveryData.backups.length === 0
              text: hub.t("hub.noBackupsHint")
              color: hub.dim
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
              wrapMode: Text.WordWrap
              width: parent.width
            }

            Column {
              visible: hub.recoveryData && hub.recoveryData.backups && hub.recoveryData.backups.length > 0
              width: parent.width
              spacing: Style.space(6)
              Repeater {
                model: hub.recoveryData ? hub.recoveryData.backups : []
                Rectangle {
                  id: bkCard
                  required property var modelData
                  width: parent.width
                  radius: Style.space(7)
                  color: Util.alpha(hub.text, 0.03)
                  height: bkRow.implicitHeight + Style.space(14)

                  Row {
                    id: bkRow
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: Style.space(10)
                    spacing: Style.space(8)

                    Column {
                      width: Math.max(0, parent.width - bkRestoreBtn.implicitWidth - Style.space(10))
                      spacing: Style.space(2)
                      Text {
                        width: parent.width
                        text: bkCard.modelData.name + "  ·  " + bkCard.modelData.size_label
                        color: hub.text
                        font.family: Style.font.family
                        font.pixelSize: Style.font.bodySmall
                        font.bold: true
                        elide: Text.ElideRight
                      }
                      Text {
                        width: parent.width
                        text: bkCard.modelData.created_at + (bkCard.modelData.verified_sidecar ? "  ·  SHA-256 verified sidecar" : "")
                        color: bkCard.modelData.verified_sidecar ? hub.okColor : hub.dim
                        font.family: Style.font.family
                        font.pixelSize: Style.font.caption
                      }
                    }

                    Button {
                      id: bkRestoreBtn
                      text: hub.t("hub.restoreOne")
                      bordered: true
                      selected: true
                      anchors.verticalCenter: parent.verticalCenter
                      onClicked: hub.restoreBackupFile(bkCard.modelData.path)
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}
