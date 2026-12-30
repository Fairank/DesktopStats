import QtQuick
import QtQuick.Controls
Switch {
    id: control
    Theme { id: ui }
    implicitWidth: 40
    implicitHeight: 30
    hoverEnabled: true
    opacity: enabled ? 1 : .5
    padding: 0
    indicator: Rectangle {
        width: 36; height: 20; x: control.width-width; y: Math.round((control.height-height)/2); radius: 10
        color: control.checked ? (control.hovered ? ui.accentHover : ui.accentFill) : ui.dark ? "#626e83" : "#9aa6bb"
        Behavior on color { enabled: control.visible && ui.motionAllowed; ColorAnimation { duration: 140 } }
        Rectangle {
            width: control.down && ui.motionAllowed ? 19 : 16; height: 16; radius: 8; y: 2
            x: 2 + travel * (parent.width - width - 4)
            property real travel: control.checked ? 1 : 0
            color: "#fcfdff"
            Behavior on width { enabled: control.visible && ui.motionAllowed; NumberAnimation { duration: 85; easing.type: Easing.OutCubic } }
            Behavior on travel { enabled: control.visible && ui.motionAllowed; NumberAnimation { duration: 175; easing.type: Easing.OutCubic } }
        }
        Rectangle { anchors.fill: parent; anchors.margins: -3; radius: 14; color: "transparent"; border.width: 1.5; border.color: ui.accent; visible: control.visualFocus }
    }
}
