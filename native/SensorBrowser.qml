import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
ColumnLayout {
    id:root
    property bool active:true
    property string query:""
    property string category:"all"
    property var rows:{const revision=stats.sensorRevision;return active?stats.sensorRows:[]}
    property var entries:[]
    property var externalInfo:active?stats.externalStatus:({})
    property bool restoringFocus:false
    property int modelGeneration:0
    readonly property var byId: {
        const result={}
        for(const row of rows)result[row.id]=row
        return result
    }
    readonly property bool compact:width<630
    readonly property int sourceX:Math.round(width*.36)
    readonly property int valueWidth:132
    spacing:14
    Theme { id:ui }
    function filterRows(preserveViewport) {
        const q=query.trim().toLowerCase()
        const next=rows.filter(row=>(category==="all" || row.category===category) && (!q || [row.search,row.label,row.hardware_name,row.source,row.unit].filter(Boolean).join(" ").toLowerCase().includes(q)))
        if(next.map(row=>row.id).join(",")!==entries.map(row=>row.id).join(",")) {
            const y=list.contentY
            const focused=!!list.currentItem && list.currentItem.activeFocus
            const current=list.currentItem ? list.currentItem.modelData.id : ""
            const generation=++modelGeneration
            entries=next
            const index=entries.findIndex(row=>row.id===current)
            list.currentIndex=index>=0 ? index : Math.min(list.currentIndex,entries.length-1)
            if(preserveViewport)Qt.callLater(()=>{
                if(generation!==root.modelGeneration)return
                root.restoringFocus=true
                if(focused && list.currentItem)list.currentItem.forceActiveFocus()
                root.restoringFocus=false
                list.contentY=Math.max(0,Math.min(y,Math.max(0,list.contentHeight-list.height)))
            })
        }
    }
    function focusIndex(index) {
        if(!entries.length)return
        list.currentIndex=Math.max(0,Math.min(entries.length-1,index))
        list.positionViewAtIndex(list.currentIndex,ListView.Contain)
        Qt.callLater(()=>{if(list.currentItem)list.currentItem.forceActiveFocus()})
    }
    onQueryChanged:filterRows()
    onCategoryChanged:filterRows()
    onRowsChanged:filterRows(true)
    Component.onCompleted:filterRows()
    RowLayout {
        Layout.fillWidth:true; spacing:12
        GridLayout {
            Layout.fillWidth:true;Layout.minimumWidth:0;columns:root.compact?1:2;columnSpacing:12;rowSpacing:3
            Text {
                Layout.fillWidth:root.compact;Layout.minimumWidth:0;text:"LibreHardwareMonitor"+(root.externalInfo.version ? " · "+root.externalInfo.version : "")
                color:ui.ink; font.family:ui.fontFamily; font.pixelSize:13; font.weight:Font.DemiBold; elide:Text.ElideRight
                HoverHandler { id:sourceHover }
                ToolTip.visible:sourceHover.hovered && !!root.externalInfo.updated_at
                ToolTip.text:ui.t("更新时间")+" · "+(typeof root.externalInfo.updated_at==="number"?new Date(root.externalInfo.updated_at*1000).toLocaleTimeString():root.externalInfo.updated_at || "")
            }
            Text {
                objectName:"externalSourceDetail";Layout.fillWidth:true;Layout.minimumWidth:0
                text:ui.t(root.externalInfo.detail || "等待扩展传感器")
                color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;elide:Text.ElideRight
                HoverHandler {id:statusHover}
                ToolTip.visible:statusHover.hovered;ToolTip.text:text+"\n"+ui.t("硬件传感器的实际更新速度可能更慢。")
            }
        }
        ActionButton {objectName:"sourceDiagnosticsButton";text:ui.t("来源诊断");quiet:true;implicitHeight:30;onClicked:diagnostics.open()}
        ActionButton { objectName:"rescanExternalButton"; text:ui.t("重新扫描"); quiet:true; implicitHeight:30; onClicked:stats.rescanExternal() }
    }
    RowLayout {
        Layout.fillWidth:true; spacing:8
        TextField {
            id:search; objectName:"sensorSearch"; Layout.fillWidth:true;Layout.minimumWidth:0; implicitHeight:36
            text:root.query; onTextEdited:root.query=text
            placeholderText:ui.t("搜索传感器或硬件"); placeholderTextColor:ui.muted
            font.family:ui.fontFamily; font.pixelSize:12; color:ui.ink; selectByMouse:true; leftPadding:33
            background:GlassSurface { tone:"field"; focused:search.activeFocus }
            Icon { x:10; anchors.verticalCenter:parent.verticalCenter; width:14; height:14; name:"search"; ink:ui.muted }
            Keys.onDownPressed:event=>{root.focusIndex(0);event.accepted=true}
        }
        Choice {
            objectName:"sensorCategoryChoice"; Layout.preferredWidth:140
            model:stats.catalog.categories; value:root.category
            onPicked:selected=>root.category=selected
        }
    }
    Rectangle {
        objectName:"sensorTable";Layout.fillWidth:true;Layout.fillHeight:true;Layout.minimumHeight:116
        radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
        Item {
            x:1;y:1;width:parent.width-2;height:40
            Text {
                x:17;anchors.verticalCenter:parent.verticalCenter;objectName:"sensorResultCount"
                text:ui.t("传感器")+"   "+root.entries.length+" / "+root.rows.length
                color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12
            }
            Text {
                visible:!root.compact;x:root.sourceX;anchors.verticalCenter:parent.verticalCenter
                text:ui.t("数据来源");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12
            }
            Text {
                anchors.right:parent.right;anchors.rightMargin:22;anchors.verticalCenter:parent.verticalCenter
                text:ui.t("最新");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12
            }
            Rectangle {x:1;y:parent.height-1;width:parent.width-2;height:1;color:ui.panelLine}
        }
        ListView {
            id:list; objectName:"sensorResultsList"
            x:1;y:41;width:parent.width-2;height:parent.height-y-9
            model:root.entries; clip:true;spacing:0; boundsBehavior:Flickable.StopAtBounds
            cacheBuffer:80; reuseItems:true; keyNavigationEnabled:true
            ScrollBar.vertical:ScrollBar { }
            delegate:ItemDelegate {
                id:sensor
                required property var modelData
                required property int index
                readonly property var live:root.byId[modelData.id] || modelData
                objectName:"sensorRow_"+modelData.id
                width:list.width;height:root.compact?56:45
                readonly property string sourceText:live.hardware_name || live.source || ""
                readonly property string reason:live.reason && live.reason.length<=22?live.reason:ui.t("暂无读数")
                padding:0; focusPolicy:Qt.StrongFocus
                onClicked:list.currentIndex=index
                onActiveFocusChanged:if(activeFocus) {list.currentIndex=index;if(!root.restoringFocus)list.positionViewAtIndex(index,ListView.Contain)}
                Keys.onDownPressed:event=>{root.focusIndex(index+1);event.accepted=true}
                Keys.onUpPressed:event=>{root.focusIndex(index-1);event.accepted=true}
                Keys.onPressed:event=>{
                    if(event.key===Qt.Key_Home) {root.focusIndex(0);event.accepted=true}
                    else if(event.key===Qt.Key_End) {root.focusIndex(root.entries.length-1);event.accepted=true}
                }
                background:Rectangle {
                    color:sensor.activeFocus?ui.selection:sensor.hovered?ui.hover:"transparent"
                    border.color:sensor.activeFocus?ui.accent:"transparent"
                    Rectangle {visible:sensor.index>0;x:17;width:parent.width-38;height:1;color:ui.line}
                }
                contentItem:Item {
                    Text {
                        x:17;y:root.compact?8:Math.round((parent.height-height)/2)
                        width:(root.compact?parent.width-root.valueWidth:root.sourceX)-x-14
                        text:sensor.live.label || "";textFormat:Text.PlainText;elide:Text.ElideRight
                        color:ui.ink;font.family:ui.fontFamily;font.pixelSize:13;font.weight:Font.Medium
                    }
                    Text {
                        x:root.compact?17:root.sourceX;y:root.compact?30:Math.round((parent.height-height)/2)
                        width:parent.width-root.valueWidth-x-20
                        text:sensor.live.available?sensor.sourceText:
                            sensor.sourceText?sensor.sourceText+" · "+sensor.reason:sensor.reason
                        textFormat:Text.PlainText;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;elide:Text.ElideRight
                    }
                    Text {
                        anchors.right:parent.right;anchors.rightMargin:22;anchors.verticalCenter:parent.verticalCenter
                        width:root.valueWidth;horizontalAlignment:Text.AlignRight
                        text:sensor.live.available?sensor.live.value:"—";textFormat:Text.PlainText;elide:Text.ElideRight
                        color:sensor.live.available?ui.ink:ui.secondary;font.family:ui.numberFont
                        font.features:({"tnum":1});font.pixelSize:15;font.weight:Font.DemiBold
                    }
                }
                Accessible.name:(live.hardware_name ? live.hardware_name+" · " : "")+live.label
                Accessible.description:live.available ? live.value : live.reason || ""
                ToolTip.visible:hovered || visualFocus
                ToolTip.delay:450
                ToolTip.text:[live.hardware_name,live.label,live.source,live.available?live.value:live.reason,live.note].filter(Boolean).join("\n")
            }
            Text { anchors.centerIn:parent; visible:root.entries.length===0; text:ui.t("没有匹配的结果"); color:ui.muted; font.family:ui.fontFamily; font.pixelSize:12 }
        }
    }
    RowLayout {
        Layout.fillWidth:true;spacing:12
        Text {
            Layout.fillWidth:true;Layout.minimumWidth:0;text:ui.t("未提供的传感器显示为 —，不会估算。")
            color:ui.muted;font.family:ui.fontFamily;font.pixelSize:11;wrapMode:Text.WordWrap
        }
        Text {
            text:(root.externalInfo.sensor_count || 0)+" "+ui.t("扩展指标")+" · "+(root.externalInfo.hardware_count || 0)+" "+ui.t("个硬件")
            color:ui.muted;font.family:ui.fontFamily;font.pixelSize:11
        }
    }
    Popup {
        id:diagnostics;objectName:"sourceDiagnosticsPopup";parent:Overlay.overlay
        width:Math.min(720,parent.width-32);height:Math.min(620,parent.height-32)
        x:(parent.width-width)/2;y:(parent.height-height)/2;padding:20;modal:true;focus:true
        background:GlassSurface {tone:"popup"}
        DiagnosticsPanel {anchors.fill:parent;closable:true;active:diagnostics.opened;onCloseRequested:diagnostics.close()}
    }
}
