import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: picker
    required property bool compact
    required property string value
    readonly property int grain: grainControl.reading
    readonly property int transmission: transmissionControl.reading
    signal picked(string style)
    Theme { id: ui }

    readonly property int inset: compact ? 6 : 12
    radius: ui.panelRadius
    color: ui.card
    border.color: ui.panelLine
    implicitHeight: choices.height + 2*inset + (controls.visible ? controls.height + (compact ? 6 : 12) : 0)

    RowLayout {
        id: choices
        x: picker.inset; y: x
        width: parent.width - 2*x
        height: picker.compact ? 34 : 88
        spacing: picker.compact ? 4 : 12
        uniformCellSizes: true
        Repeater {
            model: [
                {key:"glass", label:ui.t("磨砂玻璃"), top:"#a9cffd", bottom:"#c8c3fa", paper:"#d4ffffff", ink:"#405fd4"},
                {key:"minimal", label:ui.t("清新极简"), top:"#e1eae6", bottom:"#d5e4dd", paper:"#ffffff", ink:"#46766a"},
                {key:"studio", label:ui.t("专业深色"), top:"#304353", bottom:"#263545", paper:"#182430", ink:"#6ad8c7"}
            ]
            AbstractButton {
                id: option
                required property var modelData
                objectName: "panelStyle_" + modelData.key
                readonly property bool chosen: picker.value === modelData.key
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 0
                padding: 0
                focusPolicy: Qt.StrongFocus
                hoverEnabled: true
                Accessible.name: modelData.label
                Accessible.role: Accessible.RadioButton
                Accessible.checked: chosen
                onClicked: if (!chosen) picker.picked(modelData.key)
                PressFeedback { id: optionPress; targetButton: option }
                background: Rectangle {
                    scale: optionPress.factor
                    radius: ui.controlRadius
                    color: option.chosen ? ui.selection : option.hovered ? ui.hover : "transparent"
                    border.width: option.visualFocus ? 2 : 1
                    border.color: option.visualFocus ? ui.accent : option.chosen ? ui.selectedLine : "transparent"
                    Behavior on color { enabled: option.visible && ui.motionAllowed; ColorAnimation { duration: 130 } }
                }
                contentItem: Item {
                    scale: optionPress.factor
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: picker.compact ? 6 : 12
                        anchors.rightMargin: picker.compact ? 6 : 16
                        spacing: picker.compact ? 4 : 12
                        Loader {
                            visible: !picker.compact
                            active: visible
                            Layout.preferredWidth: option.width < 252 ? 76 : 94
                            Layout.preferredHeight: 64
                            sourceComponent: Rectangle {
                                radius:8
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0; color: option.modelData.top }
                                    GradientStop { position: 1; color: option.modelData.bottom }
                                }
                                Rectangle {
                                    anchors.fill:parent;anchors.margins:7;radius:5
                                    color:option.modelData.paper
                                    Rectangle {
                                        x:4;y:5;width:13;height:parent.height-10;radius:3
                                        color:ui.wash(option.modelData.ink,.1)
                                        Column {
                                            x:3;y:5;spacing:4
                                            Repeater {
                                                model:4
                                                Rectangle {required property int index; width:7;height:3;radius:1.5;color:option.modelData.ink;opacity:index===0?1:.34}
                                            }
                                        }
                                    }
                                    Rectangle {x:22;y:7;width:16;height:3;radius:1.5;color:option.modelData.ink}
                                    Rectangle {x:22;y:14;width:parent.width-28;height:2;radius:1;color:option.modelData.ink;opacity:.25}
                                    ReadingSpark {
                                        x:19;y:18;width:parent.width-22;height:28
                                        samples:[6,8,4,10,8,15,12,14];spanFloor:14;filled:false;tone:option.modelData.ink
                                    }
                                }
                            }
                        }
                        Text {
                            id: title
                            Layout.fillWidth: true; Layout.minimumWidth: 0
                            text: option.modelData.label
                            font.family: ui.fontFamily; font.pixelSize: picker.compact ? 12 : 14
                            font.weight: option.chosen ? Font.DemiBold : Font.Medium
                            color: option.chosen ? ui.accent : ui.ink
                            horizontalAlignment: picker.compact ? Text.AlignHCenter : Text.AlignLeft
                            elide: Text.ElideRight
                            ToolTip.visible:truncated && option.hovered;ToolTip.text:text
                        }
                        Icon { visible: !picker.compact; opacity: option.chosen ? 1 : 0; name:"check"; width:16; height:16; ink:ui.accent }
                    }
                }
            }
        }
    }

    component FrostSlider: Item {
        id: field
        required property string key
        required property string label
        required property string controlName
        readonly property int current: stats.draft[key] ?? 0
        // Keep the preview local during the drag. Only commit a single change
        // to the draft when the pointer is released.
        readonly property int reading: slider.pressed ? Math.round(slider.value) : current
        Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumWidth: 0
        Text {
            anchors.left: parent.left; anchors.right: percent.left
            text: field.label; elide: Text.ElideRight
            font.family: ui.fontFamily; font.pixelSize: picker.compact ? 12 : 13; color: ui.ink
        }
        Text {
            id: percent
            anchors.right: parent.right
            text: field.reading + "%"
            font.family: ui.numberFont; font.pixelSize: 13; font.weight: Font.DemiBold
            font.features: ({"tnum":1}); color: ui.accent
        }
        ValueSlider {
            id: slider
            objectName: field.controlName
            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
            height: picker.compact ? 26 : 32
            from: 0; to: 100; stepSize: 1
            leftPadding: 0; rightPadding: 0
            value: field.current
            Accessible.name: field.label
            property bool adjusting: false
            function updateDraft() {
                if (Math.round(value) !== field.current) stats.change(field.key, Math.round(value))
            }
            onMoved: {
                if (pressed) adjusting = true
                else updateDraft()
            }
            onPressedChanged: {
                if (!pressed && adjusting) { adjusting = false; updateDraft() }
            }
            ToolTip.visible: hovered && field.key==="panel_transmission" && !ui.translucentBackdrop
            ToolTip.delay: 600
            ToolTip.text: ui.t("系统透明效果不可用，面板使用实色背景")
        }
    }
    RowLayout {
        id: controls
        visible: picker.value === "glass"
        x: picker.compact ? 14 : 20
        width: parent.width - 2*x
        height: picker.compact ? 44 : 54
        y: choices.y + choices.height + (picker.compact ? 6 : 12)
        spacing: picker.compact ? 14 : 28
        FrostSlider { id: grainControl; key: "panel_grain"; label:ui.t("磨砂颗粒度"); controlName:"panelGrainSlider" }
        Rectangle { Layout.preferredWidth: 1; Layout.preferredHeight: parent.height - 12; color: ui.line }
        FrostSlider { id: transmissionControl; key: "panel_transmission"; label:ui.t("透光度"); controlName:"panelTransmissionSlider" }
    }
}
