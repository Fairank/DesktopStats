import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
Item {
    id: root
    property var options: []
    property string value: ""
    property bool underline: false
    property bool layoutSymbols: false
    signal picked(string selected)
    implicitWidth: tabs.implicitWidth + (underline?0:6)
    implicitHeight: underline?40:36
    Theme { id: ui }
    Rectangle { anchors.fill: parent; visible:!root.underline;radius: ui.controlRadius; color: ui.segment }
    Rectangle { anchors.bottom:parent.bottom;width:parent.width;visible:root.underline;height:1;color:ui.panelLine }
    RowLayout {
        id: tabs
        uniformCellSizes: !root.underline
        anchors.left:parent.left; anchors.verticalCenter:parent.verticalCenter
        anchors.leftMargin:root.underline?0:3
        width:root.underline?Math.min(implicitWidth,root.width):root.width-6
        height:root.height-(root.underline?0:6);spacing:root.underline?18:2
        Repeater {
            model: root.options
            ToolButton {
                id: tab
                PressFeedback { id: press; targetButton: tab }
                required property var modelData
                objectName: modelData.objectName || ""
                Layout.fillWidth:true;Layout.minimumWidth:0;Layout.fillHeight:true
                implicitWidth: root.underline?Math.max(60,caption.implicitWidth+14):Math.max(68,caption.implicitWidth+22); implicitHeight: 30
                checked:root.value===modelData.id
                focusPolicy: Qt.StrongFocus
                onClicked: root.picked(modelData.id)
                Accessible.name: modelData.label; Accessible.role:Accessible.PageTab;Accessible.selected:root.value===modelData.id
                contentItem: Item {
                    scale: press.factor
                    readonly property bool decorated: root.layoutSymbols && width >= caption.implicitWidth+28
                    Item {
                        visible:parent.decorated
                        x:Math.round((parent.width-caption.implicitWidth-24)/2);anchors.verticalCenter:parent.verticalCenter
                        width:16;height:14
                        Grid {
                            anchors.centerIn:parent
                            columns: tab.modelData.id==="card"?2:tab.modelData.id==="horizontal"?3:1
                            spacing:2
                            Repeater {
                                model:root.layoutSymbols?(tab.modelData.id==="card"?4:3):0
                                Rectangle {
                                    width:tab.modelData.id==="card"?6:tab.modelData.id==="horizontal"?4:15
                                    height:tab.modelData.id==="card"?6:tab.modelData.id==="horizontal"?12:3
                                    color:tab.checked?ui.accent:ui.secondary;radius:1
                                }
                            }
                        }
                    }
                    Text {
                        id:caption;anchors.fill:parent;anchors.leftMargin:parent.decorated?24:0
                        text:tab.modelData.label;color:tab.checked?ui.accent:ui.muted
                        font.family:ui.fontFamily;font.pixelSize:root.underline?14:ui.captionSize
                        font.weight:tab.checked?Font.DemiBold:Font.Normal
                        horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight
                    }
                }
                ToolTip.visible:hovered && caption.truncated;ToolTip.text:modelData.label;ToolTip.delay:600
                background: Rectangle {
                    scale: press.factor
                    Behavior on color { enabled: root.visible && ui.motionAllowed; ColorAnimation {duration:125} }
                    radius:ui.controlRadius-3;color:!root.underline && root.value===tab.modelData.id?ui.segmentSelected:tab.hovered?ui.hover:"transparent"
                    border.width:1
                    border.color:tab.visualFocus?ui.accent:tab.checked && !root.underline?ui.panelLine:"transparent"
                    Rectangle {
                        visible:root.underline && root.value===tab.modelData.id
                        anchors.bottom:parent.bottom;width:parent.width;height:2;radius:1;color:ui.accent
                    }
                }
            }
        }
    }
}
