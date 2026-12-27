//@ pragma OmarchyLoadPatch
//@ pragma AppId org.aoslite.hub
import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Dedicated short-lived window for AOS Hub. Opened from the Home screen icon
// (`org.aoslite.hub.desktop` -> `aos-hub`), with its own Wayland AppId so
// Labwc and Exposé distinguish it from Settings. Closing the window exits the
// process so it holds zero RAM when not in use.
ShellRoot {
  id: root

  property string requestedTab: Quickshell.env("AOS_HUB_INITIAL_TAB") || "overview"
  property int tabRevision: 0

  function selectTab(tab) {
    var clean = String(tab || "overview")
    if (clean !== "overview" && clean !== "tools" && clean !== "apps" && clean !== "recover") clean = "overview"
    root.requestedTab = clean
    root.tabRevision++
    if (body.item && body.item.selectTab) body.item.selectTab(clean)
  }

  ShellIpc {
    target: "hub"
    function ping(): string { return "ok" }
    function focus(tab: string): void {
      if (tab) root.selectTab(tab)
      window.requestActivate()
    }
    function close(): void { Qt.quit() }
  }

  FloatingWindow {
    id: window
    title: Commons.I18n.t("hub.title")
    color: Commons.Color.background
    implicitWidth: 980
    implicitHeight: 700
    minimumSize: Qt.size(320, 420)
    visible: true
    onClosed: Qt.quit()

    Text {
      x: Style.space(20)
      y: x
      visible: !body.item
      text: window.title
      color: Commons.Color.foreground
      font.family: Style.font.family
      font.pixelSize: Style.font.display
      font.bold: true
    }

    DotMatrixSpinner {
      anchors.centerIn: parent
      visible: !body.item
      running: !body.item
      size: Style.space(64)
      color: Commons.Color.foreground
    }

    Loader {
      id: body
      anchors.fill: parent
      asynchronous: true
      focus: true
    }

    FrameAnimation {
      property bool requested: false
      running: window.visible && !requested
      onTriggered: {
        if (currentFrame < 2) return
        requested = true
        body.setSource(Qt.resolvedUrl("hub/HubContent.qml"), {
          initialTab: root.requestedTab
        })
      }
    }
  }
}
