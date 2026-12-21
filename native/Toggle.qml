import QtQuick
import QtQuick.Controls
Switch {
    id: control
    Theme { id: ui }
    implicitWidth: 40
    implicitHeight: 30
    padding: 0
    indicator: Rectangle {
        width: 36; height: 22; x: control.width-width; y: Math.round((control.height-height)/2); radius: 11
        color: control.checked ? ui.accentFill : ui.dark ? "#646d7b" : "#a4aebb"
        Behavior on color { enabled: control.visible && ui.motionAllowed; ColorAnimation { duration: 140 } }
        Rectangle {
            width: control.down && ui.motionAllowed ? 21 : 18; height: 18; radius: 9; y: 2
            x: 2 + travel * (parent.width - width - 4)
            property real travel: control.checked ? 1 : 0
            color: "#fcfdff"
            Behavior on width { enabled: control.visible && ui.motionAllowed; NumberAnimation { duration: 85; easing.type: Easing.OutCubic } }
            Behavior on travel { enabled: control.visible && ui.motionAllowed; NumberAnimation { duration: 340; easing.type: Easing.OutBack; easing.overshoot: .9 } }
        }
        Rectangle { anchors.fill: parent; anchors.margins: -3; radius: 14; color: "transparent"; border.width: 1.5; border.color: ui.accent; visible: control.visualFocus }
    }
}
