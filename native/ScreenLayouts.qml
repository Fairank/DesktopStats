import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    required property var editor
    readonly property var config: editor.config
    readonly property var screens: stats.topBarScreenChoices || []
    property string picked: ""
    readonly property string screen: screens.some(s=>s.id===picked)?picked:screens.length?screens[0].id:""
    readonly property var profile: (config.screen_layouts || {})[screen] || null
    readonly property bool compact: width<520
    spacing: 10
    Theme { id: ui }

    function edit(field,value,id) {
        return stats.editScreenLayout(screen,id || "",field,value)
    }
    RowLayout {
        Layout.fillWidth:true;spacing:10
        Text {
            text:ui.t("独立屏幕布局");font.family:ui.fontFamily;font.pixelSize:14
            font.weight:Font.DemiBold;color:ui.ink
        }
        Choice {
            Layout.fillWidth:true;Layout.minimumWidth:65;objectName:"screenLayoutChoice"
            model:root.screens;value:root.screen;onPicked:key=>root.picked=key
            Accessible.name:ui.t("显示器")
        }
        Toggle {
            objectName:"screenLayoutEnabled";checked:!!root.profile;enabled:!!root.screen
            Accessible.name:ui.t("独立屏幕布局")
            onToggled:{root.edit("enabled",checked);checked=Qt.binding(()=>!!root.profile)}
        }
    }
    Text {
        text:root.profile?ui.t("此屏幕单独保存顺序、显示项目和尺寸。关闭开关后跟随通用布局。"):ui.t("跟随通用布局。开启后可单独调整这块屏幕。")
        Layout.fillWidth:true;wrapMode:Text.WordWrap;font.family:ui.fontFamily;font.pixelSize:11;color:ui.muted
    }
    GridLayout {
        visible:!!root.profile;Layout.fillWidth:true;columns:root.compact?1:2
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
            Text {text:ui.t("指标间距");font.family:ui.fontFamily;font.pixelSize:12;color:ui.ink}
            ValueSlider {
                Layout.fillWidth:true;from:4;to:24;stepSize:1;value:root.profile?root.profile.spacing:12
                Accessible.name:ui.t("指标间距");onMoved:root.edit("spacing",Math.round(value))
            }
            Text {text:(root.profile?root.profile.spacing:12)+" px";font.family:ui.fontFamily;font.pixelSize:11;color:ui.muted}
        }
        RowLayout {
            Layout.fillWidth:true;Layout.columnSpan:root.compact?1:2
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
            Layout.fillWidth:true;spacing:6
            Check {
                objectName:"screenMetric_"+row.modelData.id
                Layout.fillWidth:true;Layout.minimumWidth:0
                text:root.editor.rowFor(row.modelData.id).label || row.modelData.id
                checked:row.modelData.visible
                onToggled:root.edit("visible",checked,row.modelData.id)
            }
            Choice {
                Layout.preferredWidth:root.compact?78:116;enabled:row.modelData.visible
                value:row.modelData.placement
                model:[{id:"left",label:ui.t("左侧")},{id:"right",label:ui.t("右侧")}]
                onPicked:key=>root.edit("placement",key,row.modelData.id)
            }
            ActionButton {
                text:"↑";quiet:true;Layout.preferredWidth:32;enabled:row.index>0
                Accessible.name:ui.t("上移");onClicked:root.edit("move",-1,row.modelData.id)
            }
            ActionButton {
                text:"↓";quiet:true;Layout.preferredWidth:32
                enabled:!!root.profile && row.index<root.profile.entries.length-1
                Accessible.name:ui.t("下移");onClicked:root.edit("move",1,row.modelData.id)
            }
        }
    }
}
