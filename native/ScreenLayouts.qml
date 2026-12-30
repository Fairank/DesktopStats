import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    required property var editor
    readonly property var config: editor.config
    readonly property var screens:editor.screenOptions
    property string picked: ""
    readonly property var current:screens.find(s=>s.id===picked) || screens.find(s=>s.primary) || screens[0] || ({})
    readonly property string screen:current.id || ""
    readonly property var profile: (config.screen_layouts || {})[screen] || null
    readonly property bool compact: width<520
    spacing: 10
    Theme { id: ui }

    function edit(field,value,id) {
        return stats.editScreenLayout(screen,id || "",field,value)
    }
    GridLayout {
        Layout.fillWidth:true;columns:root.compact?1:2;columnSpacing:16;rowSpacing:8
        ColumnLayout {
            Layout.fillWidth:true;spacing:3
            Text {
                Layout.fillWidth:true;wrapMode:Text.WordWrap
                text:ui.t("单独设置此屏幕");font.family:ui.fontFamily;font.pixelSize:ui.bodySize
                font.weight:Font.Medium;color:ui.ink
            }
            Text {
                text:root.profile?ui.t("此屏幕单独保存顺序、显示项目和尺寸。关闭开关后跟随通用布局。"):ui.t("跟随通用布局。开启后可单独调整这块屏幕。")
                Layout.fillWidth:true;wrapMode:Text.WordWrap;font.family:ui.fontFamily;font.pixelSize:ui.captionSize;color:ui.muted
            }
        }
        RowLayout {
            Layout.fillWidth:root.compact;Layout.preferredWidth:root.compact?-1:Math.min(304,root.width*.44);spacing:12
            Choice {
                Layout.fillWidth:true;Layout.minimumWidth:65;objectName:"screenLayoutChoice"
                model:root.screens;value:root.screen;onPicked:key=>root.picked=key
                Accessible.name:ui.t("显示器");Accessible.description:root.current.detail || ""
                ToolTip.visible:hovered;ToolTip.text:Accessible.description
                delegate:ItemDelegate {
                    required property var modelData
                    required property int index
                    width:ListView.view.width;implicitHeight:50
                    highlighted:ListView.isCurrentItem
                    Accessible.name:modelData.label;Accessible.description:modelData.detail
                    contentItem:Column {
                        spacing:2
                        Text {width:parent.width;text:modelData.label;textFormat:Text.PlainText;elide:Text.ElideRight;color:ui.ink;font.family:ui.fontFamily;font.pixelSize:ui.bodySize}
                        Text {objectName:"screenModel_"+index;width:parent.width;text:modelData.detail;textFormat:Text.PlainText;elide:Text.ElideRight;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:ui.captionSize}
                    }
                    background:Rectangle {color:parent.highlighted || parent.hovered?ui.hover:"transparent";radius:ui.controlRadius}
                }
            }
            Toggle {
                objectName:"screenLayoutEnabled";checked:!!root.profile;enabled:!!root.screen
                Accessible.name:ui.t("单独设置此屏幕")
                onToggled:{root.edit("enabled",checked);checked=Qt.binding(()=>!!root.profile)}
            }
        }
    }
    GridLayout {
        visible:!!root.profile;Layout.fillWidth:true;columns:root.width<660?1:3;uniformCellWidths:true
        columnSpacing:16;rowSpacing:8
        RowLayout {
            Layout.fillWidth:true
            Text {text:ui.t("高度");font.family:ui.fontFamily;font.pixelSize:12;color:ui.ink}
            Choice {
                objectName:"screenLayoutHeight";Layout.fillWidth:true;Layout.minimumWidth:0
                model:[28,32,40].map(h=>({id:String(h),label:h+" px"}));value:root.profile?String(root.profile.height):"32"
                onPicked:h=>root.edit("height",Number(h))
            }
        }
        RowLayout {
            Layout.fillWidth:true
            Text {text:ui.t("项目间距");font.family:ui.fontFamily;font.pixelSize:12;color:ui.ink}
            ValueSlider {
                Layout.fillWidth:true;from:4;to:24;stepSize:1;value:root.profile?root.profile.spacing:12
                Accessible.name:ui.t("项目间距");onMoved:root.edit("spacing",Math.round(value))
            }
            Text {text:(root.profile?root.profile.spacing:12)+" px";font.family:ui.fontFamily;font.pixelSize:11;color:ui.muted}
        }
        RowLayout {
            Layout.fillWidth:true
            Text {text:ui.t("透明度");font.family:ui.fontFamily;font.pixelSize:12;color:ui.ink}
            ValueSlider {
                Layout.fillWidth:true;from:0;to:100;stepSize:1;value:root.profile?root.profile.glass_transparency:50
                Accessible.name:ui.t("透明度");onMoved:root.edit("glass_transparency",Math.round(value))
            }
            Text {text:Math.round(root.profile?root.profile.glass_transparency:50)+"%";font.family:ui.fontFamily;font.pixelSize:11;color:ui.muted}
        }
    }
    Repeater {
        model:root.profile?root.profile.entries:[]
        RowLayout {
            id:row
            required property var modelData
            required property int index
            readonly property var reading:root.editor.rowFor(modelData.id)
            Layout.fillWidth:true;spacing:6
            Check {
                objectName:"screenMetric_"+row.modelData.id
                Layout.fillWidth:true;Layout.minimumWidth:0
                text:(row.reading.grouped && row.reading.group_label) || row.reading.label || row.modelData.id
                checked:row.modelData.visible
                onToggled:root.edit("visible",checked,row.modelData.id)
            }
            Choice {
                Layout.preferredWidth:root.compact?94:116;enabled:row.modelData.visible
                Accessible.name:ui.t("位置")
                value:row.modelData.placement
                model:[{id:"left",label:ui.t("左侧")},{id:"right",label:ui.t("右侧")}]
                onPicked:key=>root.edit("placement",key,row.modelData.id)
            }
            IconButton {
                objectName:"screenWidthReset_"+row.modelData.id
                visible:row.modelData.width_dip!==undefined
                symbol:"undo";label:ui.t("恢复全局宽度")
                onClicked:root.edit("width_dip","inherit",row.modelData.id)
            }
            IconButton {
                symbol:"up";label:ui.t("上移");enabled:row.index>0
                onClicked:root.edit("move",-1,row.modelData.id)
            }
            IconButton {
                symbol:"down";label:ui.t("下移")
                enabled:!!root.profile && row.index<root.profile.entries.length-1
                onClicked:root.edit("move",1,row.modelData.id)
            }
        }
    }
}
