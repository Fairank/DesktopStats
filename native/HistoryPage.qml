import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

Item {
    id:root
    objectName:"historyPage"
    property var controller:stats
    signal showSources()
    property bool active:visible
    readonly property bool uiActive:active && root.Window.window !== null
        && root.Window.window.visible && root.Window.window.visibility !== Window.Minimized
    property string selectedId:""
    property string period:"10m"
    property string calendarDay:"live"
    property string todayKey:Qt.formatDate(new Date(),"yyyy-MM-dd")
    property var compareIds:[]
    property var comparisons:[]
    // Keep a metric's line colour when it becomes the primary series.
    property var colorOrder:[0,1,2,3]
    property bool openingSeries:false
    readonly property bool en:stats.language==="en"
    readonly property bool mixedUnits:comparisons.some(entry=>entry.unit && entry.unit!==root.result.unit)
    readonly property bool calendarOpen:calendarDay!=="live"
    readonly property bool staticDay:calendarOpen && calendarDay!==todayKey
    readonly property var dateChoices:{
        const d = new Date(todayKey+"T12:00:00")
        const dates=[{id:"live",label:ui.t("最近记录")}]
        for(let i=0;i<=retentionDays;i++) {
            const date=Qt.formatDate(d,"yyyy-MM-dd")
            dates.push({id:date,label:date})
            d.setDate(d.getDate()-1)
        }
        return dates
    }
    readonly property var addChoices:[{id:"",label:ui.t("＋ 对比指标")}].concat(
        choices.filter(row=>row.id!==selectedId && !compareIds.includes(row.id)))
    readonly property var plotSeries:[result].concat(comparisons).map((entry,i)=>{
        const key=i===0?selectedId:compareIds[i-1]
        const meta=i===0?selectedMetadata:entry
        const row={id:key,color:chart.colorAt(colorOrder[i]),label:(entry.label || meta.label || "")+(meta.device_label?" · "+meta.device_label:""),
                   unit:entry.unit || meta.unit || "",points:entry.points || []}
        if(!mixedUnits)return row
        const lo=entry.minimum,hi=entry.peak
        function scaled(v) {
            if(!Number.isFinite(v) || !Number.isFinite(lo) || !Number.isFinite(hi))return NaN
            return hi>lo ? (v-lo)*100/(hi-lo) : 50
        }
        row.sourceUnit=row.unit
        row.unit="%"
        row.points=row.points.map(pt=>!pt || pt.available===false || !Number.isFinite(pt.value)?null:({timestamp:pt.timestamp,value:scaled(pt.value),
            minimum:scaled(pt.minimum),peak:scaled(pt.peak),raw:pt}))
        return row
    })
    property var result:({state:"empty",points:[]})
    property var selectedMetadata:({})
    property bool clearArmed:false
    property bool componentReady:false
    readonly property var options:controller?controller.historyMetricChoices:[]
    readonly property var status:controller && uiActive?controller.historyStatus:({})
    readonly property bool recording:controller && controller.historyRecording===true
    readonly property int retentionDays:controller && controller.historyRetentionDays!==undefined?controller.historyRetentionDays:7
    readonly property var choices:options.map(row=>({id:row.id,label:row.label+(row.device_label?" · "+row.device_label:"")}))
    readonly property var lastPoint:(result.points || []).filter(point=>point && typeof point.timestamp==="number" && Number.isFinite(point.timestamp) && typeof point.value==="number" && Number.isFinite(point.value)).slice(-1)[0]
    readonly property real latestTime:typeof result.latest_time==="number" && Number.isFinite(result.latest_time)?result.latest_time:lastPoint?lastPoint.timestamp:NaN
    readonly property bool loading:result.state==="loading" || status.state==="loading"
    readonly property bool failed:result.state==="error" || result.state==="failed"
    readonly property bool readable:!failed && !loading && typeof result.latest==="number" && Number.isFinite(result.latest)
    readonly property bool narrow:width<650
    readonly property bool singleRow:width>=890
    implicitWidth:760;implicitHeight:620
    Theme {id:ui}

    function number(value) {
        if(typeof value!=="number" || !Number.isFinite(value))return "—"
        if(value===0)return "0"
        return Math.abs(value)>=100000 || Math.abs(value)<.01?value.toExponential(2):Number(value.toPrecision(4)).toString()
    }
    function openSeries(ids) {
        const keys=Array.from(new Set(ids.filter(key=>!!key))).slice(0,4)
        if(!keys.length)return
        openingSeries=true
        calendarDay="live"
        period="10m"
        colorOrder=[0,1,2,3]
        compareIds=keys.slice(1)
        chart.hoverTimestamp=NaN
        scroll.contentItem.contentY=0
        openingSeries=false
        choose(keys[0])
    }
    function choose(identifier) {
        const peer=compareIds.indexOf(identifier)
        if(peer>=0) {
            const colors=colorOrder.slice()
            colors[peer+1]=colorOrder[0]
            colors[0]=colorOrder[peer+1]
            colorOrder=colors
            compareIds=compareIds.map((key,i)=>i===peer?selectedId:key)
        }
        selectedId=identifier
        const choice=options.find(row=>row.id===identifier)
        if(choice)selectedMetadata=Object.assign({},choice)
        else if(selectedMetadata.id!==identifier)selectedMetadata={}
        clearArmed=false
        refresh()
    }
    function ensureSelection() {
        if(!selectedId && options.length)choose(options[0].id)
        else if(selectedId) {
            const choice=options.find(row=>row.id===selectedId)
            if(choice)selectedMetadata=Object.assign({},choice)
        }
    }
    function refresh() {
        if(!componentReady || !uiActive || !controller || !selectedId)return
        const span=calendarOpen?"day:"+calendarDay:period
        const rows=compareIds.length && typeof controller.historyCompare==="function"
            ?controller.historyCompare([selectedId].concat(compareIds),span)
            :[controller.historyQuery(selectedId,span)]
        result=rows[0] || {state:"error",detail:ui.t("无法读取历史记录"),points:[]}
        comparisons=rows.slice(1).map((entry,i)=>{
            const meta=options.find(row=>row.id===compareIds[i]) || {}
            return Object.assign({},entry,{device_label:meta.device_label || ""})
        })
    }
    function selectDay(key) {
        if(!dateChoices.some(row=>row.id===key))key="live"
        calendarDay=key
        chart.hoverTimestamp=NaN
        refresh()
    }
    function toggleCompare(key) {
        if(!key || key===selectedId)return
        if(compareIds.includes(key)) {
            const slot=1+compareIds.indexOf(key)
            compareIds=compareIds.filter(id=>id!==key)
            colorOrder=compareIds.length?colorOrder.filter((_,i)=>i!==slot).concat(colorOrder[slot]):[0,1,2,3]
        }
        else if(compareIds.length<3)compareIds=compareIds.concat([key])
        else return
        chart.hoverTimestamp=NaN
        refresh()
    }
    function extremeTime(field) {
        const value=result[field]
        if(!Number.isFinite(value))return NaN
        // Extrema belong to a bucket. Do not invent a raw sample time.
        const bucket=(result.points || []).find(point=>chart.validRange(point) && point[field]===value)
        return bucket?bucket.timestamp:NaN
    }
    function timeText(timestamp) {
        return Number.isFinite(timestamp)?new Date(timestamp*1000).toLocaleString(Qt.locale(),"MM/dd hh:mm:ss"):""
    }
    function cancelInspection() {
        if (!Number.isFinite(chart.hoverTimestamp)) return false
        chart.hoverTimestamp = NaN
        return true
    }
    onOptionsChanged:ensureSelection()
    onUiActiveChanged:if(uiActive){todayKey=Qt.formatDate(new Date(),"yyyy-MM-dd");ensureSelection();refresh()}else clearArmed=false
    onDateChoicesChanged:if(componentReady && calendarOpen && !dateChoices.some(row=>row.id===calendarDay))selectDay("live")
    onPeriodChanged:if(!openingSeries)refresh()
    Component.onCompleted:{componentReady=true;ensureSelection();refresh()}
    Connections {
        target:root.controller
        function onHistoryChanged(){if(root.uiActive && root.staticDay && root.status.state==="cleared")root.refresh()}
        function onHistoryRecordingChanged(){if(root.uiActive)root.refresh()}
    }
    Timer {id:poll;objectName:"historyRefreshTimer";interval:2000;repeat:true;running:root.uiActive && !root.staticDay;onTriggered:root.refresh()}
    Timer {interval:30000;repeat:true;running:root.uiActive;onTriggered:root.todayKey=Qt.formatDate(new Date(),"yyyy-MM-dd")}

    ScrollView {
        id:scroll
        objectName:"historyPageScroll"
        anchors.fill:parent;anchors.margins:root.narrow?20:40;anchors.topMargin:root.narrow?18:24;anchors.bottomMargin:0
        contentWidth:availableWidth;contentHeight:content.implicitHeight+24;clip:true
        ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
        ColumnLayout {
            id:content
            width:Math.min(1000,scroll.availableWidth);x:Math.round((scroll.availableWidth-width)/2)
            spacing:root.narrow?12:16
            RowLayout {
                Layout.fillWidth:true;spacing:12
                ColumnLayout {
                    Layout.fillWidth:true;spacing:2
                    Text {Layout.fillWidth:true;text:ui.t("历史记录");color:ui.ink;font.family:ui.fontFamily;font.pixelSize:ui.pageTitle;font.weight:Font.DemiBold}
                }
                ActionButton {objectName:"historySourcesButton";flat:true;text:ui.t("传感器与来源")+"  ›";quiet:true;onClicked:root.showSources()}
                Rectangle {Layout.preferredWidth:1;Layout.preferredHeight:18;color:ui.panelLine}
                Text {text:root.recording?ui.t("正在记录"):ui.t("已暂停记录");color:root.recording?ui.positive:ui.muted;font.family:ui.fontFamily;font.pixelSize:ui.captionSize}
                Toggle {objectName:"historyRecordingToggle";checked:root.recording;Accessible.name:ui.t("记录历史");onToggled:{root.controller.setHistoryRecording(checked);checked=Qt.binding(()=>root.recording)}}
            }
            ColumnLayout {
                Layout.fillWidth:true;spacing:10
                GridLayout {
                    Layout.fillWidth:true;columns:root.singleRow?4:root.width<440?1:2;rowSpacing:10;columnSpacing:10
                    Choice {id:metricChoice;objectName:"historyMetricChoice";Layout.fillWidth:true;Layout.preferredWidth:280;Layout.minimumWidth:0;model:root.choices;value:root.selectedId;enabled:root.choices.length>0;onPicked:identifier=>root.choose(identifier);Accessible.name:ui.t("选择历史指标与设备")}
                    Choice {
                        id:addChoice;objectName:"historyAddCompare";Layout.fillWidth:true;Layout.preferredWidth:190;Layout.minimumWidth:0
                        model:root.addChoices;value:"";enabled:root.compareIds.length<3 && root.addChoices.length>1
                        Accessible.name:ui.t("＋ 对比指标")
                        onPicked:key=>{root.toggleCompare(key);currentIndex=0}
                    }
                    OptionTabs {
                        Layout.fillWidth:true;Layout.minimumWidth:0;Layout.preferredWidth:root.singleRow?245:285
                        options:[{id:"10m",label:ui.t("10 分钟"),objectName:"historyRange_10m"},
                                 {id:"1h",label:ui.t("1 小时"),objectName:"historyRange_1h"},
                                 {id:"24h",label:ui.t("24 小时"),objectName:"historyRange_24h"}]
                        value:root.calendarOpen?"":root.period
                        onPicked:span=>{
                            root.calendarDay="live"
                            if(root.period===span)root.refresh()
                            else root.period=span
                        }
                    }
                    RowLayout {
                        Layout.fillWidth:true;Layout.preferredWidth:228;Layout.minimumWidth:0;spacing:4
                        ActionButton {
                            text:"‹";quiet:true;Layout.preferredWidth:34;Accessible.name:ui.t("前一天")
                            enabled:dayChoice.currentIndex<root.dateChoices.length-1
                            onClicked:root.selectDay(root.dateChoices[Math.min(root.dateChoices.length-1,Math.max(2,dayChoice.currentIndex+1))].id)
                        }
                        Choice {
                            id:dayChoice;objectName:"historyDay";Layout.fillWidth:true;Layout.minimumWidth:0
                            model:root.dateChoices;value:root.calendarDay;onPicked:key=>root.selectDay(key)
                            Accessible.name:ui.t("选择日期")
                        }
                        ActionButton {
                            text:"›";quiet:true;Layout.preferredWidth:34;Accessible.name:ui.t("后一天")
                            enabled:dayChoice.currentIndex>0
                            onClicked:root.selectDay(root.dateChoices[dayChoice.currentIndex-1].id)
                        }
                    }
                }
                GridLayout {
                    Layout.fillWidth:true;visible:root.compareIds.length>0
                    columns:width<600?2:4;columnSpacing:8;rowSpacing:6;uniformCellWidths:true
                    Repeater {
                        model:root.compareIds.length?root.compareIds.length+1:0
                        Rectangle {
                            id:chip
                            required property int index
                            readonly property bool primary:index===0
                            readonly property var row:root.plotSeries[index] || ({})
                            readonly property var latest:primary?root.result.latest:(root.comparisons[index-1] || {}).latest
                            readonly property string label:row.label || "—"
                            readonly property string action:primary?(root.en?"Primary metric":"主指标"):(root.en?"Make primary":"设为主指标")
                            Layout.fillWidth:true;Layout.minimumWidth:0
                            implicitHeight:34;radius:ui.controlRadius
                            color:primary?ui.selection:selectSeries.hovered?ui.cardHover:ui.card
                            border.color:selectSeries.visualFocus?ui.accent:primary?ui.selectedLine:ui.controlBorder
                            RowLayout {
                                anchors.fill:parent;anchors.rightMargin:2;spacing:0
                                AbstractButton {
                                    id:selectSeries
                                    objectName:"historyPrimary_"+chip.index
                                    Layout.fillWidth:true;Layout.fillHeight:true;Layout.minimumWidth:0
                                    hoverEnabled:true;focusPolicy:Qt.StrongFocus;leftPadding:11;rightPadding:4
                                    Accessible.name:chip.action+" · "+chip.label;Accessible.selected:chip.primary
                                    ToolTip.visible:hovered;ToolTip.delay:400;ToolTip.text:Accessible.name
                                    onClicked:if(!chip.primary)root.choose(chip.row.id)
                                    contentItem:RowLayout {
                                        spacing:7
                                        Rectangle {width:8;height:8;radius:4;color:chip.row.color || ui.accent}
                                        Text {
                                            Layout.fillWidth:true;Layout.minimumWidth:0;text:chip.label;textFormat:Text.PlainText
                                            color:ui.ink;font.family:ui.fontFamily;font.pixelSize:12
                                            font.weight:chip.primary?Font.DemiBold:Font.Medium;elide:Text.ElideRight
                                        }
                                        Text {
                                            visible:chip.width>=208
                                            text:root.number(chip.latest)+(Number.isFinite(chip.latest)?" "+(chip.row.sourceUnit || chip.row.unit || ""):"")
                                            font.family:ui.numberFont;font.pixelSize:13;font.weight:Font.DemiBold;color:ui.ink
                                        }
                                    }
                                }
                                Icon {visible:chip.primary;Layout.leftMargin:5;Layout.rightMargin:8;width:16;height:16;name:"check";ink:ui.accent}
                                IconButton {
                                    objectName:"historyRemove_"+chip.index;visible:!chip.primary
                                    symbol:"close";label:ui.t("移除")+" · "+chip.label
                                    onClicked:root.toggleCompare(chip.row.id)
                                }
                            }
                        }
                    }
                }
                Text {
                    Layout.fillWidth:true;visible:root.compareIds.length>0
                    text:root.mixedUnits?ui.t("各曲线按自身范围显示相对位置，悬停查看原值。统计值对应主指标。"):ui.t("曲线共用量程，统计值对应主指标。")
                    color:ui.muted;font.family:ui.fontFamily;font.pixelSize:11;wrapMode:Text.WordWrap
                }
            }
            Rectangle {
                objectName:"historyPlotFrame";Layout.fillWidth:true
                radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
                implicitHeight:historyPlot.implicitHeight+(root.narrow?28:40)
                ColumnLayout {
                    id:historyPlot;anchors.centerIn:parent;width:parent.width-(root.narrow?28:44);spacing:12
                    RowLayout {
                        Layout.fillWidth:true;spacing:12
                        Rectangle {
                            visible:root.width>=444;Layout.preferredWidth:36;Layout.preferredHeight:36;radius:10
                            readonly property color tone:chart.colorAt(root.colorOrder[0])
                            color:Qt.rgba(tone.r,tone.g,tone.b,ui.dark?.16:.10)
                            Icon {anchors.centerIn:parent;width:18;height:18;name:root.selectedMetadata.icon || "sensors";ink:parent.tone}
                        }
                        ColumnLayout {
                            Layout.fillWidth:true;Layout.minimumWidth:0;spacing:4
                            Text {objectName:"historyMetricLabel";Layout.fillWidth:true;text:root.result.label || root.selectedMetadata.label || ui.t("选择一个指标");textFormat:Text.PlainText;color:ui.ink;font.family:ui.fontFamily;font.pixelSize:16;font.weight:Font.DemiBold;elide:Text.ElideRight}
                            Text {objectName:"historyDeviceLabel";Layout.fillWidth:true;text:root.selectedMetadata.device_label || ui.t("本机");textFormat:Text.PlainText;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;elide:Text.ElideRight;HoverHandler {id:deviceHover}ToolTip.visible:deviceHover.hovered && truncated;ToolTip.text:text;ToolTip.delay:500}
                        }
                        ActionButton {objectName:"historyRetryButton";visible:root.failed;text:ui.t("重试");quiet:true;onClicked:root.refresh()}
                        Text {objectName:"historyLatestValue";text:root.readable?root.number(root.result.latest):"—";color:ui.ink;font.family:ui.numberFont;font.features:({"tnum":1});font.pixelSize:root.narrow?28:36;font.weight:Font.DemiBold}
                        Text {objectName:"historyLatestUnit";text:root.result.unit || root.selectedMetadata.unit || "";color:ui.muted;font.family:ui.fontFamily;font.pixelSize:13;Layout.alignment:Qt.AlignBottom;Layout.bottomMargin:5}
                        Rectangle {Layout.preferredWidth:1;Layout.preferredHeight:28;color:ui.panelLine}
                        ColumnLayout {
                            Layout.minimumWidth:0;spacing:4;Layout.alignment:Qt.AlignRight
                            Text {Layout.alignment:Qt.AlignRight;text:ui.t("最近记录");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12}
                            Text {objectName:"historyLastSampleTime";Layout.alignment:Qt.AlignRight;text:Number.isFinite(root.latestTime)?(root.narrow?new Date(root.latestTime*1000).toLocaleTimeString(Qt.locale(),"hh:mm:ss"):root.timeText(root.latestTime)):"—";color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12}
                        }
                    }
                    TrendChart {
                        id:chart
                        objectName:"historyTrendChart"
                        Layout.fillWidth:true
                        Layout.preferredHeight:root.failed || root.loading || !root.result.count?156:
                            Math.max(158,Math.min(305,Math.round(root.height*(root.singleRow?.38:root.narrow?.27:.31))-(root.compareIds.length?42:0)))
                        series:root.plotSeries
                        unit:root.mixedUnits?"%":root.result.unit || root.selectedMetadata.unit || ""
                        rangeStart:typeof root.result.start==="number"?root.result.start:NaN
                        rangeEnd:typeof root.result.end==="number"?root.result.end:NaN
                        minimum:unit==="%"?0:NaN
                        maximum:unit==="%" && !series.some(s=>s.points.some(pt=>pt && pt.peak>100.000001))?100:NaN
                        loading:root.loading
                        errorText:root.failed?root.result.detail || ui.t("无法读取历史记录"):""
                        emptyText:root.options.length?ui.t("这段时间还没有记录"):ui.t("开启记录后，可在这里查看设备的变化")
                    }
                    Rectangle {Layout.fillWidth:true;implicitHeight:1;color:ui.panelLine;visible:!root.failed && !root.loading && root.result.count>0}
                    GridLayout {
                        objectName:"historySummaryStats";Layout.fillWidth:true;columns:3;uniformCellWidths:true;columnSpacing:root.narrow?6:14;rowSpacing:4;visible:!root.failed && !root.loading && root.result.count>0
                        Repeater {
                            model:[{label:"平均值",field:"mean"},{label:"峰值",field:"peak"},{label:"最低值",field:"minimum"}]
                            AbstractButton {
                                id:summaryCell
                                required property var modelData
                                required property int index
                                objectName:"historyStat_"+modelData.field
                                readonly property var reading:root.result[modelData.field]
                                readonly property real stamp:index?root.extremeTime(modelData.field):NaN
                                readonly property string tip:root.en?"Locate interval":"定位所在区间"
                                readonly property string valueText:Number.isFinite(reading)?root.number(reading)+" "+(root.result.unit || ""):"—"
                                Layout.fillWidth:true;Layout.minimumWidth:0;implicitHeight:root.narrow?63:70
                                enabled:Number.isFinite(stamp);hoverEnabled:true;focusPolicy:Qt.StrongFocus
                                Accessible.name:ui.t(modelData.label)+" "+valueText
                                Accessible.description:enabled?tip+" · "+root.timeText(stamp):""
                                ToolTip.visible:hovered && enabled;ToolTip.delay:400;ToolTip.text:Accessible.description
                                onClicked:{
                                    chart.forceActiveFocus()
                                    chart.hoverTimestamp=stamp
                                }
                                background:Rectangle {
                                    radius:10;color:summaryCell.hovered && summaryCell.enabled?ui.selection:ui.soft
                                    border.color:summaryCell.visualFocus?ui.accent:"transparent"
                                }
                                leftPadding:root.narrow?9:16;rightPadding:leftPadding
                                contentItem:ColumnLayout {
                                    spacing:4
                                    Item {Layout.fillHeight:true}
                                    RowLayout {
                                        Layout.fillWidth:true
                                        spacing:7
                                        Rectangle {visible:!root.compareIds.length;width:7;height:7;radius:4;color:[ui.chartBlue,ui.chartViolet,ui.chartMint][summaryCell.index]}
                                        Text {Layout.fillWidth:true;Layout.minimumWidth:0;text:ui.t(summaryCell.modelData.label);color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;elide:Text.ElideRight}
                                        Icon {visible:summaryCell.enabled;width:14;height:14;name:"time";ink:ui.accent}
                                        Text {
                                            visible:summaryCell.enabled && summaryCell.width>=178
                                            text:summaryCell.enabled?Qt.formatTime(new Date(summaryCell.stamp*1000),"HH:mm:ss"):""
                                            font.family:ui.numberFont;font.pixelSize:12;color:ui.accent
                                        }
                                    }
                                    Text {
                                        Layout.fillWidth:true;elide:Text.ElideRight;text:summaryCell.valueText
                                        color:ui.ink;font.family:ui.numberFont;font.pixelSize:root.narrow?16:20;font.weight:Font.DemiBold
                                    }
                                    Item {Layout.fillHeight:true}
                                }
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth:true;spacing:8;visible:!root.failed && !root.loading
                        Text {objectName:"historySampleCount";Layout.fillWidth:true;text:(Number.isInteger(root.result.count)?root.result.count:0)+" "+ui.t("个采样点")+(root.result.missing_count?" · "+root.result.missing_count+" "+ui.t("次缺失"):"");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;wrapMode:Text.WordWrap}
                        Text {visible:typeof root.result.coverage==="number" && Number.isFinite(root.result.coverage);text:ui.t("覆盖率")+" "+Math.round(Math.max(0,Math.min(1,root.result.coverage || 0))*100)+"%";color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12}
                    }
                    Text {objectName:"historyAggregationNote";Layout.fillWidth:true;visible:chart.hasRanges && !root.failed && !root.loading;text:ui.t("折线表示区间均值，细线保留最低值与峰值。");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;wrapMode:Text.WordWrap}
                }
            }
            Rectangle {
                Layout.fillWidth:true;implicitHeight:storage.implicitHeight+32
                radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
                ColumnLayout {
                id:storage;width:parent.width-36;anchors.centerIn:parent;spacing:12
                Text {objectName:"historyStorageStatus";Layout.fillWidth:true;text:root.status.detail || ui.t("记录仅保存在这台电脑上。暂停后会保留已有记录。");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;wrapMode:Text.WordWrap}
                RowLayout {
                    Layout.fillWidth:true;spacing:6
                    Text {text:ui.t("分钟历史保留");color:ui.ink;font.family:ui.fontFamily;font.pixelSize:12;Layout.rightMargin:6}
                    Repeater {
                        model:[1,3,7,14,30]
                        ActionButton {
                            required property var modelData
                            objectName:"historyRetention_"+modelData
                            Layout.fillWidth:true;Layout.minimumWidth:0;implicitHeight:30;leftPadding:7;rightPadding:7
                            text:modelData+ui.t(" 天");quiet:true;checked:root.retentionDays===modelData
                            Accessible.name:ui.t("保留 ")+modelData+ui.t(" 天")
                            onClicked:root.controller.setHistoryRetentionDays(modelData)
                        }
                    }
                }
                Text {objectName:"historyRetentionNote";Layout.fillWidth:true;text:ui.t("秒级细节保留 1 小时；分钟历史默认保留 7 天。缩短保留期后，后续维护会清理更早的历史。");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:11;wrapMode:Text.WordWrap}
                RowLayout {
                    Layout.fillWidth:true;spacing:8
                    Icon {name:"time";ink:ui.muted;Layout.preferredWidth:14;Layout.preferredHeight:14}
                    Text {Layout.fillWidth:true;Layout.minimumWidth:0;text:ui.t("曲线空白处代表缺失，不会补成 0。");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:11;wrapMode:Text.WordWrap}
                    ActionButton {objectName:"historyClearButton";text:ui.t("清空记录");quiet:true;onClicked:root.clearArmed=true;enabled:!root.loading}
                }
                Rectangle {
                    objectName:"historyClearConfirmation"
                    Layout.fillWidth:true;implicitHeight:confirmColumn.implicitHeight+24;visible:root.clearArmed
                    color:ui.card;radius:9;border.color:ui.line
                    ColumnLayout {
                        id:confirmColumn;anchors.fill:parent;anchors.margins:12;spacing:10
                        Text {Layout.fillWidth:true;text:ui.t("清空这台电脑上的全部历史记录？此操作无法撤销。");color:ui.ink;font.family:ui.fontFamily;font.pixelSize:12;wrapMode:Text.WordWrap}
                        RowLayout {
                            Layout.alignment:Qt.AlignRight;spacing:8
                            ActionButton {objectName:"historyCancelClear";text:ui.t("取消");quiet:true;onClicked:root.clearArmed=false}
                            ActionButton {objectName:"historyConfirmClear";text:ui.t("确认清空");onClicked:{root.controller.clearHistory();root.clearArmed=false;root.refresh()}}
                        }
                    }
                }
                }
            }
        }
    }
}
