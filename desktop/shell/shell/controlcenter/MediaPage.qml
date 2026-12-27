import QtQuick
import Quickshell
import Quickshell.Services.Mpris
import qs.Ui
import qs.Commons
import qs.Commons as Commons
import "../plugins/services/media/MediaModel.js" as MediaModel

// AOS Lite: on-demand Control Center page for MPRIS media playback. Reads
// Mpris.players only while opened so idle memory stays zero on low-RAM boards.
Panel {
  id: root
  moduleName: "omarchy.media"
  ipcTarget: "omarchy.media"
  manageIpc: false

  property string preferredPlayerKey: ""

  // Populated immediately while this OnDemandLoader instance exists so the
  // slide-in animation shows current metadata on frame 1 (unloaded 1.5 s after close).
  readonly property var players: Mpris.players ? Mpris.players.values : []
  readonly property var sourcePlayers: {
    var list = []
    for (var i = 0; i < players.length; i++) {
      var p = players[i]
      if (MediaModel.hasMetadata(p) || MediaModel.playerCanControl(p)) list.push(p)
    }
    list.sort(function(a, b) {
      if (!!a.isPlaying !== !!b.isPlaying) return a.isPlaying ? -1 : 1
      if (MediaModel.isProxyPlayer(a) !== MediaModel.isProxyPlayer(b)) return MediaModel.isProxyPlayer(a) ? 1 : -1
      return MediaModel.labelFor(a).localeCompare(MediaModel.labelFor(b))
    })
    return list
  }
  readonly property var activePlayer: {
    var preferred = null
    for (var i = 0; i < sourcePlayers.length; i++) {
      var p = sourcePlayers[i]
      if (root.preferredPlayerKey && MediaModel.playerKey(p) === root.preferredPlayerKey) preferred = p
    }
    if (preferred && preferred.isPlaying) return preferred
    for (var j = 0; j < sourcePlayers.length; j++) {
      if (sourcePlayers[j] && sourcePlayers[j].isPlaying) return sourcePlayers[j]
    }
    if (preferred) return preferred
    return MediaModel.idlePlayer(sourcePlayers, preferred, function() { return false })
      || (sourcePlayers.length > 0 ? sourcePlayers[0] : null)
  }

  readonly property string trackTitle: activePlayer ? (activePlayer.trackTitle || "") : ""
  readonly property string trackArtist: activePlayer ? (activePlayer.trackArtist || "") : ""
  readonly property string trackAlbum: activePlayer && activePlayer.trackAlbum ? activePlayer.trackAlbum : ""
  readonly property string trackArtUrl: activePlayer && activePlayer.trackArtUrl ? activePlayer.trackArtUrl : ""
  readonly property string playerIdentity: activePlayer ? (activePlayer.identity || activePlayer.desktopEntry || "") : ""
  readonly property bool isPlaying: !!activePlayer && !!activePlayer.isPlaying
  readonly property bool canToggle: !!activePlayer && (activePlayer.canTogglePlaying || activePlayer.canPlay || activePlayer.canPause)
  readonly property bool canPrevious: !!activePlayer && !!activePlayer.canGoPrevious
  readonly property bool canNext: !!activePlayer && !!activePlayer.canGoNext

  function togglePlayPause() {
    var p = activePlayer
    if (!p) return
    if (p.isPlaying && p.canPause) p.pause()
    else if (!p.isPlaying && p.canPlay) p.play()
    else if (p.canTogglePlaying) p.togglePlaying()
  }

  function goPrevious() {
    if (activePlayer && activePlayer.canGoPrevious) activePlayer.previous()
  }

  function goNext() {
    if (activePlayer && activePlayer.canGoNext) activePlayer.next()
  }

  function selectPlayer(player) {
    var key = MediaModel.playerKey(player)
    if (key) root.preferredPlayerKey = key
  }

  readonly property Component pageContent: Component {
    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      implicitHeight: column.implicitHeight
      onCloseRequested: root.close()
      onActivateRequested: root.togglePlayPause()
      onMoveRequested: function(dx, dy) {
        if (dx < 0) root.goPrevious()
        else if (dx > 0) root.goNext()
      }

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
          spacing: Style.space(14)

          // Header with back arrow when hosted inside Control Center.
          Item {
            width: parent.width
            implicitHeight: Math.max(backIcon.implicitHeight, headerLabels.implicitHeight)

            Text {
              id: backIcon
              textFormat: Text.PlainText
              text: root.hosted ? "󰁍" : "󰝚"
              color: root.bar ? root.bar.foreground : Commons.Color.popups.text
              font.family: root.bar ? root.bar.fontFamily : Style.font.family
              font.pixelSize: Style.font.display
              anchors.left: parent.left
              anchors.verticalCenter: parent.verticalCenter
              scale: backPress.pressed ? 0.85 : 1
              Behavior on scale { NumberAnimation { duration: Style.duration(120); easing.type: Easing.OutCubic } }
              MouseArea {
                id: backPress
                anchors.fill: parent
                anchors.margins: -Style.space(10)
                enabled: root.hosted
                onClicked: root.close()
              }
            }

            Column {
              id: headerLabels
              anchors.left: backIcon.right
              anchors.leftMargin: Style.space(14)
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              spacing: Style.space(2)

              Text {
                textFormat: Text.PlainText
                text: Commons.I18n.t("controlCenter.media")
                color: root.bar ? root.bar.foreground : Commons.Color.popups.text
                font.family: root.bar ? root.bar.fontFamily : Style.font.family
                font.pixelSize: Style.font.title
                font.bold: true
                elide: Text.ElideRight
                width: parent.width
              }

              Text {
                textFormat: Text.PlainText
                text: root.activePlayer
                  ? ((root.playerIdentity ? root.playerIdentity + " · " : "")
                     + Commons.I18n.t(root.isPlaying ? "controlCenter.mediaPlaying" : "controlCenter.mediaPaused"))
                  : Commons.I18n.t("media.nothingPlaying")
                color: Qt.darker(root.bar ? root.bar.foreground : Commons.Color.popups.text, 1.4)
                font.family: root.bar ? root.bar.fontFamily : Style.font.family
                font.pixelSize: Style.font.caption
                font.bold: true
                elide: Text.ElideRight
                width: parent.width
              }
            }
          }

          // Now playing card: album art + track metadata.
          Row {
            width: parent.width
            spacing: Style.space(12)

            BorderSurface {
              width: Style.space(72)
              height: Style.space(72)
              radius: Style.cornerRadius
              color: Style.normalFillFor(root.bar ? root.bar.foreground : Commons.Color.popups.text, Commons.Color.accent)
              borderSpec: Border.controlSpec("normal", root.bar ? root.bar.foreground : Commons.Color.popups.text, Commons.Color.accent)

              SizedImage {
                anchors.fill: parent
                anchors.margins: Style.space(2)
                crop: true
                url: root.trackArtUrl
                visible: url !== ""
              }

              Text {
                anchors.centerIn: parent
                visible: root.trackArtUrl === ""
                text: "󰝚"
                color: root.bar ? root.bar.foreground : Commons.Color.popups.text
                font.family: root.bar ? root.bar.fontFamily : Style.font.family
                font.pixelSize: Style.font.displayLarge
              }
            }

            Column {
              width: parent.width - Style.space(84)
              anchors.verticalCenter: parent.verticalCenter
              spacing: Style.space(4)

              Text {
                textFormat: Text.PlainText
                text: root.trackTitle || root.playerIdentity || Commons.I18n.t("media.nothingPlaying")
                color: root.bar ? root.bar.foreground : Commons.Color.popups.text
                font.family: root.bar ? root.bar.fontFamily : Style.font.family
                font.pixelSize: Style.font.subtitle
                font.bold: true
                elide: Text.ElideRight
                width: parent.width
              }

              Text {
                textFormat: Text.PlainText
                text: root.trackArtist
                color: Qt.darker(root.bar ? root.bar.foreground : Commons.Color.popups.text, 1.3)
                font.family: root.bar ? root.bar.fontFamily : Style.font.family
                font.pixelSize: Style.font.bodySmall
                elide: Text.ElideRight
                width: parent.width
                visible: text !== ""
              }

              Text {
                textFormat: Text.PlainText
                text: root.trackAlbum
                color: Qt.darker(root.bar ? root.bar.foreground : Commons.Color.popups.text, 1.55)
                font.family: root.bar ? root.bar.fontFamily : Style.font.family
                font.pixelSize: Style.font.caption
                elide: Text.ElideRight
                width: parent.width
                visible: text !== ""
              }
            }
          }

          // Touch-sized transport buttons (>= 44 px tall), left-to-right in all locales.
          Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Style.space(12)
            LayoutMirroring.enabled: false
            LayoutMirroring.childrenInherit: true

            Button {
              iconText: "󰒮"
              foreground: root.bar ? root.bar.foreground : Commons.Color.popups.text
              horizontalPadding: Style.space(18)
              verticalPadding: Style.space(12)
              iconSize: Style.font.iconLarge
              enabled: root.canPrevious
              opacity: enabled ? 1.0 : 0.4
              onClicked: root.goPrevious()
            }

            Button {
              iconText: root.isPlaying ? "󰏤" : "󰐊"
              foreground: root.bar ? root.bar.foreground : Commons.Color.popups.text
              horizontalPadding: Style.space(26)
              verticalPadding: Style.space(12)
              iconSize: Style.font.display
              enabled: root.canToggle
              opacity: enabled ? 1.0 : 0.4
              onClicked: root.togglePlayPause()
            }

            Button {
              iconText: "󰒭"
              foreground: root.bar ? root.bar.foreground : Commons.Color.popups.text
              horizontalPadding: Style.space(18)
              verticalPadding: Style.space(12)
              iconSize: Style.font.iconLarge
              enabled: root.canNext
              opacity: enabled ? 1.0 : 0.4
              onClicked: root.goNext()
            }
          }

          PanelSeparator {
            visible: root.sourcePlayers.length > 1
            foreground: root.bar ? root.bar.foreground : Commons.Color.popups.text
          }

          // Source selector when multiple players are active.
          Column {
            id: sourceList
            visible: root.sourcePlayers.length > 1
            width: parent.width
            spacing: Style.space(6)

            Repeater {
              model: root.sourcePlayers

              BorderSurface {
                id: sourceRow
                required property var modelData

                readonly property var player: modelData
                readonly property bool selected: !!root.activePlayer && !!player
                  && MediaModel.playerKey(root.activePlayer) === MediaModel.playerKey(player)
                readonly property string sourceTitle: player
                  ? (player.trackTitle || player.identity || player.desktopEntry || Commons.I18n.t("media.mediaSource"))
                  : Commons.I18n.t("media.mediaSource")
                readonly property string sourceDetail: player && player.trackArtist
                  ? player.trackArtist : (player && player.identity ? player.identity : "")

                width: sourceList.width
                height: Math.max(Style.space(44), sourceInner.implicitHeight + Style.space(12))
                radius: Style.cornerRadius
                color: selected
                  ? Style.selectedFillFor(root.bar ? root.bar.foreground : Commons.Color.popups.text, Commons.Color.accent)
                  : "transparent"
                borderSpec: selected
                  ? Border.controlSpec("normal", root.bar ? root.bar.foreground : Commons.Color.popups.text, Commons.Color.accent)
                  : Border.none()

                Row {
                  id: sourceInner
                  anchors.left: parent.left
                  anchors.right: parent.right
                  anchors.verticalCenter: parent.verticalCenter
                  anchors.leftMargin: sourceRow.borderLeft + Style.space(10)
                  anchors.rightMargin: sourceRow.borderRight + Style.space(10)
                  spacing: Style.space(10)

                  Text {
                    textFormat: Text.PlainText
                    text: sourceRow.player && sourceRow.player.isPlaying ? "󰏤" : "󰐊"
                    color: root.bar ? root.bar.foreground : Commons.Color.popups.text
                    font.family: root.bar ? root.bar.fontFamily : Style.font.family
                    font.pixelSize: Style.font.body
                    width: Style.space(18)
                    horizontalAlignment: Text.AlignHCenter
                    anchors.verticalCenter: parent.verticalCenter
                  }

                  Column {
                    width: parent.width - Style.space(28)
                    spacing: Style.space(2)
                    anchors.verticalCenter: parent.verticalCenter

                    Text {
                      textFormat: Text.PlainText
                      text: sourceRow.sourceTitle
                      color: root.bar ? root.bar.foreground : Commons.Color.popups.text
                      font.family: root.bar ? root.bar.fontFamily : Style.font.family
                      font.pixelSize: Style.font.bodySmall
                      font.bold: sourceRow.selected
                      elide: Text.ElideRight
                      width: parent.width
                    }

                    Text {
                      textFormat: Text.PlainText
                      text: sourceRow.sourceDetail
                      color: Qt.darker(root.bar ? root.bar.foreground : Commons.Color.popups.text, 1.5)
                      font.family: root.bar ? root.bar.fontFamily : Style.font.family
                      font.pixelSize: Style.font.caption
                      elide: Text.ElideRight
                      width: parent.width
                      visible: text !== ""
                    }
                  }
                }

                MouseArea {
                  anchors.fill: parent
                  onClicked: root.selectPlayer(sourceRow.player)
                }
              }
            }
          }
        }
      }
    }
  }
}
