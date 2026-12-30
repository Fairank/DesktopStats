import QtQuick

// Shared by the settings dialogs. Draw only simple shapes, so software rendering
// and battery-saving mode need neither a blurred texture nor an extra render pass.
Item {
    id: surface
    Theme { id: ui }
    property int radius: ui.dialogRadius
    Repeater {
        model: surface.visible ? 5 : 0
        Rectangle {
            required property int index
            readonly property int spread: 1 + index * 2
            x: -spread
            y: 1 - Math.floor(spread / 3)
            width: surface.width + 2 * spread
            height: surface.height + 2 * spread
            radius: surface.radius + spread
            color: ui.dark ? "#000000" : "#192845"
            opacity: (ui.dark ? .15 : .058) / (1 + index*.55)
        }
    }
    Rectangle {
        anchors.fill: parent
        radius: surface.radius
        color: ui.popupTop
        border.color: ui.panelLine
    }
}
