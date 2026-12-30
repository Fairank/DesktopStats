import QtQuick
import QtQuick.Controls
Button {
    id: control
    property bool accent: false
    property bool quiet: false
    property string sectionIcon: ""
    property bool sectionExpanded: false
    readonly property bool disclosure: sectionIcon.length > 0
    hoverEnabled: true
    Theme { id: ui }
    readonly property PressFeedback press: PressFeedback {
        targetButton: control
        down: control.down
    }
    font.family: ui.fontFamily
    font.pixelSize: ui.bodySize
    font.weight: Font.Medium
    padding: 4
    leftPadding: disclosure ? 44 : 12
    rightPadding: disclosure ? 38 : 12
    implicitHeight: disclosure ? 42 : ui.controlHeight
    Accessible.name: text
    contentItem: Text {
        text: control.text; font: control.font; scale: press.factor
        color: !control.enabled ? ui.disabledText : control.accent ? "white" : control.flat ? ui.accent : ui.ink
        horizontalAlignment: control.disclosure ? Text.AlignLeft : Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    Loader {
        active: control.disclosure
        scale: press.factor
        anchors.fill: parent
        sourceComponent: Item {
            Icon {
                anchors.verticalCenter: parent.verticalCenter; x: 16
                width: 16; height: 16; name: control.sectionIcon
                ink: control.sectionExpanded ? ui.accent : ui.secondary
            }
            Icon {
                anchors.verticalCenter: parent.verticalCenter; x: parent.width-30
                width: 15; height: 15; name: control.sectionExpanded ? "up" : "down"; ink: ui.secondary
            }
        }
    }
    background: Item {
        scale: press.factor
        opacity: control.enabled ? 1 : .45
        GlassSurface {
            id: field
            anchors.fill: parent; tone: "field"; radius: ui.controlRadius
            visible: !control.flat && !control.accent && !control.checked
            opacity: control.quiet && !control.hovered && !control.down ? .82 : 1
            Behavior on opacity { enabled: field.visible && ui.motionAllowed; NumberAnimation { duration: 110 } }
            highlighted: control.hovered || control.down
        }
        Rectangle {
            anchors.fill: parent; radius: ui.controlRadius
            visible: !control.accent && (control.checked || control.quiet && (control.hovered || control.down))
            color: control.checked ? ui.selection : control.down ? ui.pressed : ui.hover
        }
        Rectangle {
            id: primary
            anchors.fill: parent; radius: ui.controlRadius; visible: control.accent
            color: control.down ? ui.accentPressed : control.hovered ? ui.accentHover : ui.accentFill
            Behavior on color { enabled: primary.visible && ui.motionAllowed; ColorAnimation { duration: 105 } }
        }
        Rectangle {
            anchors.fill: parent; anchors.margins: -2; radius: ui.controlRadius + 2; color: "transparent"
            border.color: ui.accent; border.width: 1; visible: control.visualFocus
        }
    }
}
