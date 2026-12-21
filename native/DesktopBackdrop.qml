import QtQuick

// A still backdrop gives transparent previews a range of tones to sit on.
// Both gradients are native scene-graph items. No texture or repaint loop.
Rectangle {
    id: scene
    property bool night: false
    property real corner: 16
    property bool attachedFooter: false
    radius: corner
    bottomLeftRadius: attachedFooter ? 0 : corner
    bottomRightRadius: bottomLeftRadius
    Theme { id: ui }
    gradient: Gradient {
        orientation: Gradient.Horizontal
        GradientStop {
            position: 0
            color: ui.studio ? "#26505a" : ui.glass
                ? (scene.night ? "#334b74" : "#b1c8d8")
                : (scene.night ? "#2c4847" : "#c9e4de")
        }
        GradientStop {
            position: .56
            color: ui.studio ? "#2f4658" : ui.glass
                ? (scene.night ? "#334358" : "#bccedc")
                : (scene.night ? "#394648" : "#dce5e6")
        }
        GradientStop {
            position: 1
            color: ui.studio ? "#28394f" : ui.glass
                ? (scene.night ? "#2b4b50" : "#c8d9d8")
                : (scene.night ? "#444746" : "#e8e5dc")
        }
    }
    Rectangle {
        anchors.fill: parent
        radius: scene.radius
        bottomLeftRadius: scene.bottomLeftRadius
        bottomRightRadius: scene.bottomRightRadius
        gradient: Gradient {
            GradientStop { position: 0; color: scene.night ? "#163bd5bb" : "#63ffffff" }
            GradientStop { position: .58; color: "transparent" }
            GradientStop { position: 1; color: scene.night ? "#51121b22" : "#37466884" }
        }
    }
}
