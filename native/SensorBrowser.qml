import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
ColumnLayout {
    id:root
    signal historyRequested(string identifier)
    property bool active:true
    property string query:""
    property string category:"all"
    property string availability:"all"
    property int matchingCount:0
    property int availableCount:0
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
    readonly property int sourceX:Math.round(width*.40)
    readonly property int valueWidth:compact?116:132
    readonly property int actionWidth:Math.max(74,historyHeading.implicitWidth+30)
    spacing:14
    Theme { id:ui }
    function focusSearch() {
        search.forceActiveFocus(Qt.ShortcutFocusReason)
        search.selectAll()
    }
    function cancelSearch() {
        if(!query || diagnostics.visible || categoryPicker.popup.visible)return false
        query=""
        focusSearch()
        return true
    }
    function resetFilters() {
        category="all"
        availability="all"
        query=""
        focusSearch()
    }
    Shortcut {
        sequence:"Ctrl+F"
        enabled:root.active && !diagnostics.visible && !categoryPicker.popup.visible
        onActivated:root.focusSearch()
    }
    function filterRows(preserveViewport) {
        const words=query.toLowerCase().split(/\s+/).filter(Boolean)
        const next=[]
        let total=0, available=0
        for(const row of rows) {
            if(category!=="all" && row.category!==category)continue
            if(words.length) {
                const text=[row.search,row.label,row.hardware_name,row.source,row.unit].join(" ").toLowerCase()
                if(!words.every(word=>text.includes(word)))continue
            }
            total++
            if(row.available)available++
            if(availability==="all" || Boolean(row.available)===(availability==="yes"))next.push(row)
        }
        matchingCount=total
        availableCount=available
        if(next.map(row=>row.id).join(",")!==entries.map(row=>row.id).join(",")) {
            const y=list.contentY
            const focused=!!list.currentItem && list.currentItem.activeFocus
            const current=list.currentItem ? list.currentItem.modelData.id : ""
            const oldIndex=list.currentIndex
            const generation=++modelGeneration
            entries=next
            const index=entries.findIndex(row=>row.id===current)
            const nearest=preserveViewport?Math.max(0,oldIndex):0
            list.currentIndex=preserveViewport && index>=0 ? index : Math.min(nearest,entries.length-1)
            if(!preserveViewport)list.positionViewAtBeginning()
            if(preserveViewport)Qt.callLater(()=>{
                if(generation!==root.modelGeneration)return
                root.restoringFocus=true
                if(focused && root.active && list.activeFocus && list.currentItem)list.currentItem.forceActiveFocus()
                root.restoringFocus=false
                list.contentY=Math.max(0,Math.min(y,Math.max(0,list.contentHeight-list.height)))
            })
        }
    }
    function focusIndex(index) {
        if(!entries.length)return
        list.currentIndex=Math.max(0,Math.min(entries.length-1,index))
        list.positionViewAtIndex(list.currentIndex,ListView.Contain)
        Qt.callLater(()=>{if(root.active && list.currentItem)list.currentItem.forceActiveFocus(Qt.TabFocusReason)})
    }
    onAvailabilityChanged:filterRows()
    onQueryChanged:filterRows()
    onCategoryChanged:filterRows()
    onRowsChanged:filterRows(true)
    Component.onCompleted:filterRows()
    Rectangle {
        Layout.fillWidth:true;implicitHeight:root.compact?61:72
        color:ui.card;radius:ui.panelRadius;border.color:ui.panelLine
        RowLayout {
            anchors.fill:parent;anchors.leftMargin:root.compact?12:18;anchors.rightMargin:16;spacing:root.compact?7:14
            Rectangle {
                visible:!root.compact;Layout.preferredWidth:38;Layout.preferredHeight:38
                radius:11;color:ui.dark?"#193f3e":"#e0f4ef"
                Icon {anchors.centerIn:parent;width:22;height:22;name:"sensors";ink:ui.positive}
            }
            ColumnLayout {
            Layout.fillWidth:true;Layout.minimumWidth:0;spacing:4
            Text {
                Layout.fillWidth:true;Layout.minimumWidth:0;text:"LibreHardwareMonitor"+(root.externalInfo.version ? " · "+root.externalInfo.version : "")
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
        ActionButton {objectName:"sourceDiagnosticsButton";flat:true;text:ui.t("来源诊断");quiet:true;implicitHeight:30;onClicked:diagnostics.open()}
        ActionButton { objectName:"rescanExternalButton"; text:ui.t("重新扫描"); quiet:true; implicitHeight:30; onClicked:stats.rescanExternal() }
        }
    }
    GridLayout {
        Layout.fillWidth:true;columns:root.width>=786?3:2;columnSpacing:10;rowSpacing:10
        TextField {
            id:search; objectName:"sensorSearch"; Layout.fillWidth:true;Layout.minimumWidth:0; implicitHeight:36
            text:root.query; onTextEdited:root.query=text
            placeholderText:ui.t("搜索传感器或硬件"); placeholderTextColor:ui.muted
            font.family:ui.fontFamily; font.pixelSize:12; color:ui.ink; selectByMouse:true; leftPadding:33
            rightPadding:clearSearch.visible?36:shortcutHint.visible?66:10
            Accessible.name:placeholderText;Accessible.description:"Ctrl+F"
            background:GlassSurface { tone:"field"; focused:search.activeFocus }
            Icon { x:10; anchors.verticalCenter:parent.verticalCenter; width:14; height:14; name:"search"; ink:ui.muted }
            Rectangle {
                id:shortcutHint
                visible:!search.activeFocus && !search.text && search.width>=315
                anchors.verticalCenter:parent.verticalCenter;anchors.right:parent.right;anchors.rightMargin:8
                width:45;height:19;radius:5;color:ui.soft
                Text {anchors.centerIn:parent;text:"Ctrl+F";font.family:ui.numberFont;font.pixelSize:11;color:ui.secondary}
            }
            IconButton {
                id:clearSearch;objectName:"clearSensorSearch";visible:!!root.query
                anchors.verticalCenter:parent.verticalCenter;anchors.right:parent.right;anchors.rightMargin:4
                implicitWidth:28;implicitHeight:28;symbol:"close";label:ui.t("清除搜索")+"  Esc"
                onClicked:root.cancelSearch()
            }
            Keys.onDownPressed:event=>{
                event.accepted=!search.inputMethodComposing
                if(event.accepted)root.focusIndex(0)
            }
            onAccepted:{
                const row=root.entries.length===1 ? root.byId[root.entries[0].id] : null
                if(row && row.history)root.historyRequested(row.history)
                else root.focusIndex(0)
            }
        }
        Choice {
            id:categoryPicker; objectName:"sensorCategoryChoice"; Layout.preferredWidth:140
            model:stats.catalog.categories;value:root.category
            displayText:root.category==="all"?ui.t("全部类别"):currentText
            onPicked:selected=>root.category=selected
        }
        OptionTabs {
            objectName:"sensorAvailability";Layout.columnSpan:root.width>=786?1:2
            Layout.fillWidth:root.width<786;Layout.minimumWidth:0
            options:[{id:"all",label:ui.t("全部")+"  "+root.matchingCount,objectName:"allSensors"},
                     {id:"yes",label:ui.t("有读数")+"  "+root.availableCount,objectName:"availableSensors"},
                     {id:"no",label:ui.t("暂无读数")+"  "+(root.matchingCount-root.availableCount),objectName:"unavailableSensors"}]
            value:root.availability;onPicked:value=>root.availability=value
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
                anchors.right:parent.right;anchors.rightMargin:root.actionWidth;anchors.verticalCenter:parent.verticalCenter
                text:ui.t("最新");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12
            }
            Text {
                id:historyHeading
                anchors.right:parent.right;anchors.rightMargin:16;anchors.verticalCenter:parent.verticalCenter
                text:ui.t("历史记录");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12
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
                readonly property bool hasHistory:!!live.history
                padding:0; focusPolicy:Qt.StrongFocus
                onClicked:{
                    list.currentIndex=index
                    if(hasHistory)root.historyRequested(live.history)
                }
                HoverHandler {enabled:sensor.hasHistory;cursorShape:Qt.PointingHandCursor}
                onActiveFocusChanged:if(activeFocus) {list.currentIndex=index;if(!root.restoringFocus)list.positionViewAtIndex(index,ListView.Contain)}
                Keys.onDownPressed:event=>{root.focusIndex(index+1);event.accepted=true}
                Keys.onUpPressed:event=>{if(index)root.focusIndex(index-1);else root.focusSearch();event.accepted=true}
                Keys.onPressed:event=>{
                    if(event.key===Qt.Key_Home) {root.focusIndex(0);event.accepted=true}
                    else if(event.key===Qt.Key_End) {root.focusIndex(root.entries.length-1);event.accepted=true}
                    else if(sensor.hasHistory && (event.key===Qt.Key_Return || event.key===Qt.Key_Enter)) {
                        event.accepted=true
                        if(!event.isAutoRepeat)root.historyRequested(sensor.live.history)
                    }
                }
                background:Rectangle {
                    color:sensor.activeFocus?ui.selection:sensor.hovered?ui.hover:"transparent"
                    border.color:sensor.activeFocus?ui.accent:"transparent"
                    Rectangle {visible:sensor.index>0;x:17;width:parent.width-38;height:1;color:ui.line}
                }
                contentItem:Item {
                    Rectangle {
                        x:18;width:7;height:7;radius:4;anchors.verticalCenter:parent.verticalCenter
                        color:sensor.live.available?ui.positive:"transparent"
                        border.width:sensor.live.available?0:1;border.color:ui.secondary
                    }
                    Text {
                        x:38;y:root.compact?8:Math.round((parent.height-height)/2)
                        width:(root.compact?parent.width-root.valueWidth-root.actionWidth:root.sourceX)-x-14
                        text:sensor.live.label || "";textFormat:Text.PlainText;elide:Text.ElideRight
                        color:ui.ink;font.family:ui.fontFamily;font.pixelSize:13;font.weight:Font.Medium
                    }
                    Text {
                        x:root.compact?38:root.sourceX;y:root.compact?30:Math.round((parent.height-height)/2)
                        width:parent.width-root.valueWidth-root.actionWidth-x-14
                        text:sensor.sourceText || (sensor.live.available?"":sensor.reason)
                        textFormat:Text.PlainText;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;elide:Text.ElideRight
                    }
                    Text {
                        anchors.right:parent.right;anchors.rightMargin:root.actionWidth;anchors.verticalCenter:parent.verticalCenter
                        width:root.valueWidth;horizontalAlignment:Text.AlignRight
                        text:sensor.live.available?sensor.live.value:ui.t("暂无读数");textFormat:Text.PlainText;elide:Text.ElideRight
                        color:sensor.live.available?ui.ink:ui.secondary;font.family:ui.numberFont
                        font.features:({"tnum":1});font.pixelSize:sensor.live.available?15:12;font.weight:sensor.live.available?Font.DemiBold:Font.Normal
                    }
                    Icon {
                        visible:sensor.hasHistory;name:"time";width:16;height:16
                        anchors.verticalCenter:parent.verticalCenter;anchors.right:parent.right
                        anchors.rightMargin:Math.round((root.actionWidth-width)/2)
                        ink:sensor.hovered || sensor.activeFocus?ui.accent:ui.secondary
                    }
                }
                Accessible.name:(live.hardware_name ? live.hardware_name+" · " : "")+live.label
                Accessible.description:(live.available ? live.value : live.reason || "")+(hasHistory?" · "+ui.t("查看历史记录"):"")
                ToolTip.visible:hovered || visualFocus
                ToolTip.delay:450
                ToolTip.text:[live.label,live.technical_label,live.hardware_name,live.source,live.available?live.value:live.reason,live.note,
                              hasHistory?ui.t("查看历史记录")+"  Enter":""].filter(Boolean).join("\n")
            }
        }
        RowLayout {
            anchors.centerIn:list;spacing:12;visible:root.entries.length===0
            Text {text:ui.t("没有匹配的结果");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:13}
            ActionButton {
                objectName:"resetSensorFilters";text:ui.t("重置筛选");flat:true;quiet:true
                visible:!!root.query || root.category!=="all" || root.availability!=="all"
                onClicked:root.resetFilters()
            }
        }
    }
    RowLayout {
        Layout.fillWidth:true;spacing:12
        Text {
            Layout.fillWidth:true;Layout.minimumWidth:0;text:ui.t("硬件传感器的实际更新速度可能更慢。")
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
        background: DialogSurface {}
        Overlay.modal: Rectangle { color:ui.scrim }
        DiagnosticsPanel {anchors.fill:parent;closable:true;active:diagnostics.opened;onCloseRequested:diagnostics.close()}
    }
}
