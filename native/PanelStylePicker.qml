import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: picker
    required property bool compact
    required property string value
    signal picked(string style)
    spacing: compact ? 6 : 16
    Theme { id: ui }
    Repeater {
        model: [
            {key:"minimal", label:ui.t("清新极简"), paper:"#ffffff", rail:"#f2f4f3", ink:"#273533", accent:"#138976"},
            {key:"studio", label:ui.t("专业深色"), paper:"#14212b", rail:"#0e1720", ink:"#e3eff8", accent:"#59cfbf"},
            {key:"glass", label:ui.t("轻透玻璃"), paper:"#aaffffff", rail:"#7ceaf0ff", ink:"#354968", accent:"#406cd8"}
        ]
        AbstractButton {
            id: option
            required property var modelData
            objectName: "panelStyle_" + modelData.key
            readonly property bool chosen: picker.value === modelData.key
            readonly property bool frosted: modelData.key === "glass"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.preferredWidth: 1
            implicitHeight: picker.compact ? 36 : 139
            padding: 0
            focusPolicy: Qt.StrongFocus
            hoverEnabled: true
            Accessible.name: modelData.label
            Accessible.role: Accessible.RadioButton
            Accessible.checked: chosen
            onClicked: picker.picked(modelData.key)
            PressFeedback { id: press; targetButton: option }
            background: Rectangle {
                scale: press.factor
                radius: picker.compact ? ui.controlRadius : ui.panelRadius
                color: picker.compact && option.chosen ? ui.selection : option.hovered ? ui.cardHover : ui.card
                border.width: option.visualFocus || option.chosen ? 2 : 1
                border.color: option.visualFocus ? ui.ink : option.chosen ? ui.accent : option.hovered ? ui.selectedLine : ui.panelLine
                Behavior on border.color { enabled: option.visible && ui.motionAllowed; ColorAnimation { duration: 120 } }
            }
            contentItem: Item {
                scale: press.factor
                Rectangle {
                    visible: !picker.compact
                    x: 8; y: 8; width: parent.width-16; height: 90; radius: 8
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: option.frosted ? "#b0d8ec" : option.modelData.key==="minimal"?"#e6eeeb":"#243744" }
                        GradientStop { position: 1; color: option.frosted ? "#c6baf1" : option.modelData.key==="minimal"?"#eceeea":"#283342" }
                    }
                    Rectangle {
                        width: Math.min(214, parent.width*.79); height: 68; anchors.centerIn: parent
                        radius: 7; color: option.modelData.paper
                        Rectangle {
                            width: parent.width*.25; height: parent.height; radius: 7; color: option.modelData.rail
                            Repeater {
                                model: 4
                                Rectangle {
                                    required property int index
                                    x: 8; y: 12+index*11; width: parent.width-(index===2?25:16); height: 4; radius: 2
                                    color: index===1 ? option.modelData.accent : option.modelData.ink
                                    opacity: index===1 ? .9 : .24
                                }
                            }
                        }
                        Rectangle { x: parent.width*.31; y: 11; width: parent.width*.22; height: 5; radius: 2; color: option.modelData.ink; opacity:.92 }
                        Row {
                            x: parent.width*.31; y: 25; width: parent.width*.63; spacing: 7
                            Repeater {
                                model: 3
                                Column {
                                    id: metric
                                    required property int index
                                    width: (parent.width - 14)/3; spacing: 6
                                    Rectangle { width: parent.width*.69; height: 4; radius: 2; color: option.modelData.ink; opacity:.45 }
                                    Canvas {
                                        width: parent.width; height: 20
                                        onWidthChanged: requestPaint()
                                        onVisibleChanged: if(visible)requestPaint()
                                        onPaint: {
                                            const p = getContext("2d")
                                            p.reset()
                                            p.lineWidth = 1.5
                                            p.strokeStyle = option.modelData.accent
                                            p.beginPath()
                                            const values = [[12,10,4,10,15,9,7,3],[7,11,14,5,8,4,11,6],[14,9,11,9,6,11,7,8]][metric.index]
                                            for(let i=0;i<values.length;i++)p.lineTo(width*i/7,values[i])
                                            p.stroke()
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.verticalCenterOffset: picker.compact ? 0 : 48
                    spacing: 7
                    Icon { visible: option.chosen; name:"check"; width:15; height:15; anchors.verticalCenter:parent.verticalCenter; ink:ui.accent }
                    Text {
                        text: option.modelData.label; font.family:ui.fontFamily; font.pixelSize:13
                        font.weight: option.chosen ? Font.DemiBold : Font.Normal; color:ui.ink
                    }
                }
            }
        }
    }
}
