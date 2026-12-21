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
                ? (scene.night ? "#334b74" : "#b6d6f1")
                : (scene.night ? "#2c4847" : "#c9e4de")
        }
        GradientStop {
            position: .56
            color: ui.studio ? "#2f4658" : ui.glass
                ? (scene.night ? "#403e65" : "#d7dbf5")
                : (scene.night ? "#394648" : "#dce5e6")
        }
        GradientStop {
            position: 1
            color: ui.studio ? "#28394f" : ui.glass
                ? (scene.night ? "#524169" : "#ded1ed")
                : (scene.night ? "#444746" : "#e8e5dc")
        }
    }
    Rectangle {
        anchors.fill: parent
        radius: scene.radius
        bottomLeftRadius: scene.bottomLeftRadius
        bottomRightRadius: scene.bottomRightRadius
        gradient: Gradient {
            GradientStop { position: 0; color: scene.night ? "#163bd5bb" : "#4cffffff" }
            GradientStop { position: .58; color: "transparent" }
            GradientStop { position: 1; color: scene.night ? "#51121b22" : "#22819ba6" }
        }
    }
}
