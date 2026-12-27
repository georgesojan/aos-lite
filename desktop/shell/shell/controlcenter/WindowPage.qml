import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Ui
import qs.Commons
import qs.Commons as Commons

// AOS Lite: on-demand Control Center page for touch Split-Screen & Window Tiling.
// Brings 4-way split-screen, fullscreen, Exposé, and live window switching to
// every Apple A-series tablet and phone with zero idle RAM when closed.
Panel {
  id: root
  moduleName: "omarchy.windows"
  ipcTarget: "omarchy.windows"
  manageIpc: false

  readonly property var openWindows: {
    var list = ToplevelManager.toplevels ? ToplevelManager.toplevels.values : []
    var out = []
    for (var i = 0; i < list.length; i++) {
      var w = list[i]
      if (w) out.push(w)
    }
    return out
  }
  readonly property var activeWindow: {
    for (var i = 0; i < openWindows.length; i++) {
      if (openWindows[i] && openWindows[i].activated) return openWindows[i]
    }
    return openWindows.length > 0 ? openWindows[0] : null
  }
  readonly property string activeLabel: {
    if (!activeWindow) return Commons.I18n.t("windows.noOpenWindows", "No open windows")
    return String(activeWindow.title || activeWindow.appId || Commons.I18n.t("windows.untitled", "Window"))
  }

  function omarchy(name) {
    return (Quickshell.env("OMARCHY_PATH") || "/usr/share/omarchy") + "/bin/" + name
  }

  function tileAction(action) {
    var w = root.activeWindow
    if (action === "overview") {
      if (root.host && typeof root.host.dismiss === "function") root.host.dismiss()
      else root.close()
      Quickshell.execDetached([omarchy("aos-tile"), "--delay", "140", "overview"])
      return
    }
    if (!w) return
    if (action === "maximize") {
      w.activate()
      w.maximized = !w.maximized
      if (root.host && typeof root.host.dismiss === "function") root.host.dismiss()
      return
    }
    if (action === "fullscreen") {
      w.activate()
      w.fullscreen = !w.fullscreen
      if (root.host && typeof root.host.dismiss === "function") root.host.dismiss()
      return
    }
    if (action === "close") {
      w.close()
      return
    }
    // 4-way Split-Screen snap: activate target window, dismiss Control Center, then snap via Labwc.
    w.activate()
    if (root.host && typeof root.host.dismiss === "function") root.host.dismiss()
    else root.close()
    Quickshell.execDetached([omarchy("aos-tile"), "--delay", "160", action])
  }

  function focusWindow(win) {
    if (!win) return
    if (win.minimized) win.minimized = false
    win.activate()
  }

  readonly property Component pageContent: Component {
    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      implicitHeight: column.implicitHeight
      onCloseRequested: root.close()

      Flickable {
        id: scroll
        anchors.fill: parent
        contentWidth: width
        contentHeight: column.implicitHeight
        clip: interactive
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.VerticalFlick
        interactive: contentHeight > height + 1

        Column {
          id: column
          width: scroll.width
          spacing: Style.space(12)

          // Header with back arrow when hosted inside Control Center.
          Item {
            width: parent.width
            implicitHeight: Math.max(backIcon.implicitHeight, headerLabels.implicitHeight)

            Text {
              id: backIcon
              textFormat: Text.PlainText
              text: root.hosted ? "󰁍" : "󰖲"
              color: root.bar ? root.bar.foreground : Commons.Color.popups.text
              font.family: root.bar ? root.bar.fontFamily : Style.font.family
              font.pixelSize: Style.font.display
              anchors.left: parent.left
              anchors.verticalCenter: parent.verticalCenter
            }

            Column {
              id: headerLabels
              anchors.left: backIcon.right
              anchors.leftMargin: Style.space(12)
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              spacing: Style.space(2)

              Text {
                textFormat: Text.PlainText
                width: parent.width
                text: Commons.I18n.t("windows.title", "Split View & Windows")
                color: root.bar ? root.bar.foreground : Commons.Color.popups.text
                font.family: root.bar ? root.bar.fontFamily : Style.font.family
                font.pixelSize: Style.font.title
                font.bold: true
                elide: Text.ElideRight
              }

              Text {
                textFormat: Text.PlainText
                width: parent.width
                text: root.activeLabel
                color: root.activeWindow ? Commons.Color.accent : Qt.darker(root.bar ? root.bar.foreground : Commons.Color.popups.text, 1.45)
                font.family: root.bar ? root.bar.fontFamily : Style.font.family
                font.pixelSize: Style.font.caption
                font.bold: !!root.activeWindow
                elide: Text.ElideRight
              }
            }

            MouseArea {
              anchors.fill: parent
              enabled: root.hosted
              cursorShape: root.hosted ? Qt.PointingHandCursor : Qt.ArrowCursor
              onClicked: root.close()
            }
          }

          // 4-way Split-Screen snap buttons (Left / Right / Top / Bottom)
          Grid {
            width: parent.width
            columns: 2
            spacing: Style.space(8)

            Repeater {
              model: [
                { action: "left", glyph: "󰤼", label: Commons.I18n.t("windows.snapLeft", "Split Left") },
                { action: "right", glyph: "󰤻", label: Commons.I18n.t("windows.snapRight", "Split Right") },
                { action: "top", glyph: "󰤽", label: Commons.I18n.t("windows.snapTop", "Split Top") },
                { action: "bottom", glyph: "󰤺", label: Commons.I18n.t("windows.snapBottom", "Split Bottom") }
              ]

              Rectangle {
                required property var modelData
                width: (parent.width - parent.spacing) / 2
                height: Style.space(48)
                radius: Style.cornerRadius
                color: Style.controlFill(snapMouse.containsMouse && !!root.activeWindow, false,
                  root.bar ? root.bar.foreground : Commons.Color.popups.text, Commons.Color.accent)
                border.width: Math.max(1, Style.space(1))
                border.color: Style.normalBorderColor
                opacity: root.activeWindow ? 1 : 0.45

                Row {
                  anchors.centerIn: parent
                  spacing: Style.space(8)
                  Text {
                    textFormat: Text.PlainText
                    text: modelData.glyph
                    color: Commons.Color.accent
                    font.family: root.bar ? root.bar.fontFamily : Style.font.family
                    font.pixelSize: Style.font.icon
                    anchors.verticalCenter: parent.verticalCenter
                  }
                  Text {
                    textFormat: Text.PlainText
                    text: modelData.label
                    color: root.bar ? root.bar.foreground : Commons.Color.popups.text
                    font.family: root.bar ? root.bar.fontFamily : Style.font.family
                    font.pixelSize: Style.font.bodySmall
                    font.bold: true
                    anchors.verticalCenter: parent.verticalCenter
                  }
                }

                MouseArea {
                  id: snapMouse
                  anchors.fill: parent
                  hoverEnabled: true
                  enabled: !!root.activeWindow
                  cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                  onClicked: root.tileAction(modelData.action)
                }
              }
            }
          }

          // Window actions row: Maximize, Fullscreen, Exposé, Close
          Row {
            width: parent.width
            spacing: Style.space(8)

            Repeater {
              model: [
                { action: "maximize", glyph: "󰊓", label: Commons.I18n.t("windows.maximize", "Max"), needsWindow: true, urgent: false },
                { action: "fullscreen", glyph: "󰍉", label: Commons.I18n.t("windows.fullscreen", "Full"), needsWindow: true, urgent: false },
                { action: "overview", glyph: "󰕰", label: Commons.I18n.t("windows.overview", "Exposé"), needsWindow: false, urgent: false },
                { action: "close", glyph: "󰅖", label: Commons.I18n.t("windows.close", "Close"), needsWindow: true, urgent: true }
              ]

              Rectangle {
                required property var modelData
                readonly property bool usable: !modelData.needsWindow || !!root.activeWindow
                width: (parent.width - parent.spacing * 3) / 4
                height: Style.space(54)
                radius: Style.cornerRadius
                color: Style.controlFill(actMouse.containsMouse && usable, false,
                  root.bar ? root.bar.foreground : Commons.Color.popups.text, Commons.Color.accent)
                border.width: Math.max(1, Style.space(1))
                border.color: modelData.urgent && usable ? Commons.Color.urgent : Style.normalBorderColor
                opacity: usable ? 1 : 0.45

                Column {
                  anchors.centerIn: parent
                  spacing: Style.space(2)
                  Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    textFormat: Text.PlainText
                    text: modelData.glyph
                    color: modelData.urgent ? Commons.Color.urgent : (root.bar ? root.bar.foreground : Commons.Color.popups.text)
                    font.family: root.bar ? root.bar.fontFamily : Style.font.family
                    font.pixelSize: Style.font.icon
                  }
                  Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    textFormat: Text.PlainText
                    text: modelData.label
                    color: modelData.urgent ? Commons.Color.urgent : (root.bar ? root.bar.foreground : Commons.Color.popups.text)
                    font.family: root.bar ? root.bar.fontFamily : Style.font.family
                    font.pixelSize: Style.font.caption
                  }
                }

                MouseArea {
                  id: actMouse
                  anchors.fill: parent
                  hoverEnabled: true
                  enabled: usable
                  cursorShape: usable ? Qt.PointingHandCursor : Qt.ArrowCursor
                  onClicked: root.tileAction(modelData.action)
                }
              }
            }
          }

          PanelSeparator {
            visible: root.openWindows.length > 0
            foreground: root.bar ? root.bar.foreground : Commons.Color.popups.text
          }

          // Live open windows list (tap any window to focus it before snapping)
          Column {
            visible: root.openWindows.length > 0
            width: parent.width
            spacing: Style.space(4)

            PanelSectionHeader {
              text: Commons.I18n.t("windows.openApps", "Open Windows")
              foreground: root.bar ? root.bar.foreground : Commons.Color.popups.text
              fontFamily: root.bar ? root.bar.fontFamily : Style.font.family
            }

            Repeater {
              model: root.openWindows

              Rectangle {
                required property var modelData
                readonly property bool isCurrent: !!modelData && modelData === root.activeWindow
                width: parent.width
                height: Style.space(44)
                radius: Style.cornerRadius
                color: isCurrent
                  ? Util.alpha(Commons.Color.accent, 0.16)
                  : Style.controlFill(winMouse.containsMouse, false,
                      root.bar ? root.bar.foreground : Commons.Color.popups.text, Commons.Color.accent)
                border.width: Math.max(1, Style.space(1))
                border.color: isCurrent ? Commons.Color.accent : "transparent"

                Row {
                  anchors.fill: parent
                  anchors.leftMargin: Style.space(10)
                  anchors.rightMargin: Style.space(10)
                  spacing: Style.space(8)

                  Text {
                    anchors.verticalCenter: parent.verticalCenter
                    textFormat: Text.PlainText
                    text: isCurrent ? "󰄬" : "󰖯"
                    color: isCurrent ? Commons.Color.accent : Qt.darker(root.bar ? root.bar.foreground : Commons.Color.popups.text, 1.4)
                    font.family: root.bar ? root.bar.fontFamily : Style.font.family
                    font.pixelSize: Style.font.body
                  }

                  Text {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - Style.space(56)
                    textFormat: Text.PlainText
                    text: String(modelData ? (modelData.title || modelData.appId || "Window") : "")
                    color: root.bar ? root.bar.foreground : Commons.Color.popups.text
                    font.family: root.bar ? root.bar.fontFamily : Style.font.family
                    font.pixelSize: Style.font.bodySmall
                    font.bold: isCurrent
                    elide: Text.ElideRight
                  }

                  Text {
                    anchors.verticalCenter: parent.verticalCenter
                    textFormat: Text.PlainText
                    text: modelData && modelData.fullscreen ? "FS" : (modelData && modelData.maximized ? "MAX" : "")
                    color: Commons.Color.accent
                    font.family: root.bar ? root.bar.fontFamily : Style.font.family
                    font.pixelSize: Style.font.caption
                  }
                }

                MouseArea {
                  id: winMouse
                  anchors.fill: parent
                  hoverEnabled: true
                  cursorShape: Qt.PointingHandCursor
                  onClicked: root.focusWindow(modelData)
                }
              }
            }
          }
        }
      }
    }
  }
}
