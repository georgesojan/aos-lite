import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons

// AOS Lite: concentric dotted spiral loading indicator. Three staggered dot
// rings pulse in size and opacity as an angular wave sweeps around the circle.
// Stops all timers when hidden, stopped, or under reduced motion (0% idle CPU).
Item {
  id: root

  property bool running: true
  property real size: Style.space(56)
  property color color: Commons.Color.foreground

  readonly property bool software: Quickshell.env("QT_QUICK_BACKEND") === "software"
  readonly property bool active: root.visible && root.running && !Style.reduceMotion
  property real phase: 0

  implicitWidth: size
  implicitHeight: size
  width: implicitWidth
  height: implicitHeight

  // 36 dots across three staggered rings (6 inner, 12 middle, 18 outer),
  // matching the concentric spiral dot constellation.
  readonly property var dots: {
    var rings = [
      { count: 6, radius: 0.175, lag: 0.35, baseScale: 0.92 },
      { count: 12, radius: 0.315, lag: 0.0, baseScale: 0.96 },
      { count: 18, radius: 0.445, lag: -0.35, baseScale: 1.0 }
    ]
    var out = []
    for (var r = 0; r < rings.length; r++) {
      var ring = rings[r]
      for (var i = 0; i < ring.count; i++) {
        var angle = (i / ring.count) * Math.PI * 2 + (r * Math.PI / ring.count)
        out.push({
          angle: angle,
          nx: Math.cos(angle) * ring.radius,
          ny: Math.sin(angle) * ring.radius,
          lag: ring.lag,
          baseScale: ring.baseScale
        })
      }
    }
    return out
  }

  FrameAnimation {
    running: root.active && !root.software
    onTriggered: root.phase = (root.phase + Math.min(frameTime, 0.1) * 3.2) % (Math.PI * 2)
  }

  // Software-rendered boards step at ~20 fps to keep CPU use low.
  Timer {
    interval: 50
    repeat: true
    running: root.active && root.software
    onTriggered: root.phase = (root.phase + 0.16) % (Math.PI * 2)
  }

  Repeater {
    model: root.dots.length

    Rectangle {
      required property int index
      readonly property var dot: root.dots[index]
      // Smooth directional wave sweeping around the rings: crest dots swell
      // bright and full, opposite dots settle smaller and softer.
      readonly property real wave: 0.5 + 0.5 * Math.cos(dot.angle - root.phase - dot.lag)
      readonly property real emphasis: wave * wave
      readonly property real maxDiameter: Math.max(2, root.size * 0.125 * dot.baseScale)
      readonly property real diameter: maxDiameter * (0.36 + 0.64 * emphasis)

      width: diameter
      height: diameter
      radius: diameter / 2
      x: root.width / 2 + dot.nx * root.size - diameter / 2
      y: root.height / 2 + dot.ny * root.size - diameter / 2
      color: root.color
      opacity: 0.22 + 0.78 * emphasis
    }
  }
}
