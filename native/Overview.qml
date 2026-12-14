import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

ScrollView {
    id:root
    objectName:"systemDashboard"
    signal explore(var identifiers)
    signal showCodex()
    signal showSensors()
    signal showBar()
    readonly property var ai:stats.codexService ? (stats.codexService.content.ai || {}) : ({})
    readonly property bool en:stats.language==="en"
    readonly property bool live:visible && !!root.Window.window && root.Window.window.visible
                                && root.Window.window.visibility!==Window.Minimized
    property var snapshot:({})
    readonly property var cards:snapshot.cards || []
    readonly property bool compact:availableWidth<730
    readonly property var hosts:(stats.topBarStatus || {}).hosts || []
    readonly property string timeLabel:snapshot.sample_time?Qt.formatTime(new Date(snapshot.sample_time*1000),"HH:mm:ss"):"—"
    function number(value, places) {return Number.isFinite(value)?value.toFixed(places):"—"}
    function duration(seconds) {
        if(!Number.isFinite(seconds))return "—"
        const n=Math.floor(seconds)
        return [Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(v=>String(v).padStart(2,"0")).join(":")
    }
    function refresh() {
        if (!live) return
        const value=stats.dashboardSnapshot()
        if (snapshot.sample_time!==value.sample_time || !cards.length) snapshot=value
    }
    contentWidth:availableWidth
    contentHeight:body.implicitHeight+48
    clip:true
    ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
    Theme {id:ui}
    Timer {objectName:"dashboardTick";running:root.live;interval:1000;repeat:true;triggeredOnStart:true;onTriggered:root.refresh()}
    Connections {target:stats;function onLanguageChanged(){if(root.live)root.snapshot=stats.dashboardSnapshot()}}

    component Caption: Text {
        font.family:ui.fontFamily;font.pixelSize:12;color:ui.secondary
        textFormat:Text.PlainText;elide:Text.ElideRight;verticalAlignment:Text.AlignVCenter
    }
    component Digits: Caption {
        color:ui.ink;font.family:ui.numberFont;font.weight:Font.DemiBold
        font.features:({"tnum":1})
    }
    component Panel: Rectangle {
        radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
    }
    // One draw per new sample. A small range never fills a whole card.
    component Spark: Canvas {
        id:spark
        required property var samples
        required property color tone
        required property real spanFloor
        property bool filled:true
        onVisibleChanged:if(visible)requestPaint()
        onSamplesChanged:if(visible)requestPaint()
        onToneChanged:requestPaint()
        onWidthChanged:requestPaint()
        onHeightChanged:requestPaint()
        onPaint:{
            const c=getContext("2d")
            c.clearRect(0,0,width,height)
            if(width<=10 || height<=8)return
            const points=samples || []
            const values=points.filter(n=>Number.isFinite(n))
            if(!values.length)return
            const low=Math.min(...values),high=Math.max(...values)
            const span=Math.max(spanFloor,high-low)
            const floor=Math.max(Math.min(0,low),low-(span-high+low)/2)
            const px=i=>4+(width-10)*(points.length<2?1:i/(points.length-1))
            const py=v=>height-5-(height-11)*(v-floor)/span
            const fade=c.createLinearGradient(0,0,0,height)
            fade.addColorStop(0,Qt.rgba(tone.r,tone.g,tone.b,ui.dark?.31:.20))
            fade.addColorStop(1,Qt.rgba(tone.r,tone.g,tone.b,.012))
            c.lineCap="round";c.lineJoin="round"
            for(let i=0;i<points.length;i++){
                if(!Number.isFinite(points[i]))continue
                const first=i
                c.beginPath();c.moveTo(px(i),py(points[i]))
                while(i+1<points.length && Number.isFinite(points[i+1])){
                    ++i
                    c.lineTo(px(i),py(points[i]))
                }
                if(first===i) c.lineTo(px(i)+.2,py(points[i]))
                c.lineWidth=filled?1.8:1.6
                c.strokeStyle=tone;c.stroke()
                if(filled && i!==first){
                    c.lineTo(px(i),height);c.lineTo(px(first),height)
                    c.closePath();c.fillStyle=fade;c.fill()
                }
                if(i===points.length-1){
                    c.beginPath();c.arc(px(i),py(points[i]),filled?3.6:2.6,0,Math.PI*2)
                    c.fillStyle=tone;c.fill()
                    c.strokeStyle=ui.card;c.lineWidth=1;c.stroke()
                }
            }
        }
    }

    component Readout: AbstractButton {
        id:control
        required property int slot
        readonly property var entry:root.cards[slot] || ({})
        readonly property bool cooling:slot>=3
        readonly property string main:root.number(entry.value,slot===5?0:1)
        readonly property string unit:Number.isFinite(entry.value)?entry.unit || "":""
        readonly property string peak:root.number(entry.peak,slot===5?0:1)
        readonly property var values:(entry.points || []).filter(v=>Number.isFinite(v))
        readonly property string mean:values.length?root.number(values.reduce((a,b)=>a+b,0)/values.length,slot===5?0:1):"—"
        objectName:"overviewMetric_"+slot
        focusPolicy:Qt.StrongFocus;hoverEnabled:true;padding:0
        Accessible.name:[entry.label,main,unit,root.en?"History":"历史记录"].join(" ")
        onClicked:if(entry.history)root.explore([entry.history])
        ToolTip.visible:hovered && entry.label!==undefined
        ToolTip.delay:600
        ToolTip.text:(entry.label || "")+"   "+(root.en?"Average ":"均值 ")+mean+"   "+(root.en?"Peak ":"峰值 ")+peak
        background:Rectangle {
            radius:10;color:control.down?ui.selection:control.hovered?ui.cardHover:"transparent"
            border.width:control.visualFocus?2:0;border.color:ui.accent
        }
        contentItem:Item {
            readonly property int inset:root.compact?10:22
            Caption {
                id:metricTitle
                x:parent.inset;y:control.cooling?8:root.compact?9:18;width:parent.width-2*x
                text:control.entry.label || "—";font.pixelSize:root.compact?12:14
                color:control.hovered?ui.accent:ui.secondary
            }
            Row {
                id:reading
                x:parent.inset;y:metricTitle.y+metricTitle.height+(control.cooling?4:8);spacing:5
                Digits {id:num;text:control.main;font.pixelSize:control.cooling?(root.compact?22:26):(root.compact?30:40)}
                Caption {text:control.unit;anchors.baseline:num.baseline;font.pixelSize:root.compact?12:15}
            }
            Spark {
                objectName:"overviewSpark_"+control.slot
                visible:!control.cooling || root.thermalTrend
                x:parent.inset-3;width:Math.max(1,parent.width-2*x)
                y:reading.y+reading.height+(control.cooling?3:12)
                height:Math.max(12,parent.height-y-(root.compact?9:16))
                samples:visible?control.entry.points || []:[]
                tone:control.cooling?ui.secondary:ui.chartBlue;filled:!control.cooling
                spanFloor:control.cooling?(control.slot===5?900:15):28
            }
        }
    }
    component TextAction: AbstractButton {
        id:link
        property string symbol:""
        padding:6;focusPolicy:Qt.StrongFocus;hoverEnabled:true
        Accessible.name:text
        background:Rectangle {
            radius:7;color:link.hovered?ui.hover:"transparent";border.color:link.visualFocus?ui.accent:"transparent"
        }
        contentItem:Row {
            spacing:5
            Caption {text:link.text;font.pixelSize:13;color:link.hovered?ui.accent:ui.muted;anchors.verticalCenter:parent.verticalCenter}
            Icon {visible:!!link.symbol;name:link.symbol || "down";width:14;height:14;ink:ui.muted;anchors.verticalCenter:parent.verticalCenter}
        }
    }

    property bool thermalTrend:false
    property bool runtimeDetails:false
    ColumnLayout {
        id:body
        width:Math.min(976,root.availableWidth-(root.compact?40:80))
        x:Math.round((root.availableWidth-width)/2);y:root.compact?22:34;spacing:root.compact?16:23
        RowLayout {
            Layout.fillWidth:true;spacing:10
            Caption {Layout.fillWidth:true;text:root.en?"Overview":"运行概览";font.pixelSize:ui.pageTitle;color:ui.ink;font.weight:Font.DemiBold}
            Rectangle {width:7;height:7;radius:4;color:root.snapshot.sample_time?ui.positive:ui.muted}
            Caption {
                color:ui.muted;text:root.snapshot.sample_time?(root.en?"Live   ":"实时   ")+root.timeLabel:(root.en?"Waiting":"等待读数")
                HoverHandler {id:liveHelp}
                ToolTip.visible:liveHelp.hovered;ToolTip.text:ui.t("采样间隔")+"  "+(Number.isFinite(stats.saved.refresh)?stats.saved.refresh.toFixed(2)+" s":"—")
            }
            TextAction {
                id:options;objectName:"overviewOptions";text:"•••";Accessible.name:ui.t("更多")
                onClicked:optionsMenu.open()
                Menu {
                    id:optionsMenu;x:options.width-width;y:options.height+3
                    MenuItem {objectName:"overviewSensors";text:ui.t("传感器与来源");onTriggered:root.showSensors()}
                    MenuItem {objectName:"overviewBar";text:ui.t("栏设置");onTriggered:root.showBar()}
                }
            }
        }
        Panel {
            Layout.fillWidth:true;implicitHeight:readings.implicitHeight+2*readings.y
            ColumnLayout {
                id:readings
                x:root.compact?7:10;y:root.compact?8:13;width:parent.width-2*x;spacing:root.compact?5:10
                RowLayout {
                    Layout.fillWidth:true;spacing:0
                    Repeater {
                        model:3
                        Readout {
                            required property int index
                            slot:index;Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0
                            Layout.preferredHeight:root.compact?145:Math.max(176,Math.min(220,root.height*.26))
                            Rectangle {visible:parent.index>0;width:1;y:20;height:parent.height-40;color:ui.line}
                        }
                    }
                }
                Rectangle {Layout.fillWidth:true;Layout.leftMargin:root.compact?10:22;Layout.rightMargin:Layout.leftMargin;implicitHeight:1;color:ui.line}
                RowLayout {
                    Layout.fillWidth:true;Layout.leftMargin:root.compact?4:16;Layout.rightMargin:Layout.leftMargin;spacing:10
                    TextAction {
                        objectName:"toggleThermalTrend";text:root.en?"Cooling trends":"散热趋势";symbol:root.thermalTrend?"up":"down"
                        onClicked:root.thermalTrend=!root.thermalTrend
                    }
                    Item {Layout.fillWidth:true}
                    TextAction {
                        objectName:"compareCooling";text:root.en?"Compare in history":"对比温度与转速";symbol:"chevron"
                        enabled:root.cards.length===6
                        onClicked:root.explore([root.cards[5].history,root.cards[3].history,root.cards[4].history])
                    }
                }
                RowLayout {
                    Layout.fillWidth:true;spacing:0
                    Repeater {
                        model:3
                        Readout {
                            required property int index
                            slot:index+3;Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0
                            Layout.preferredHeight:(root.compact?68:82)+(root.thermalTrend?54:0)
                        }
                    }
                }
            }
        }
        Panel {
            Layout.fillWidth:true;implicitHeight:links.implicitHeight+10
            ColumnLayout {
                id:links;x:root.compact?6:10;y:5;width:parent.width-2*x;spacing:0
                AbstractButton {
                    id:codexSummary
                    objectName:"overviewCodex";hoverEnabled:true;focusPolicy:Qt.StrongFocus;Accessible.name:"Codex"
                    Layout.fillWidth:true;implicitHeight:root.compact?58:70;leftPadding:root.compact?11:22;rightPadding:leftPadding
                    onClicked:root.showCodex()
                    background:Rectangle {radius:9;color:codexSummary.hovered?ui.cardHover:"transparent";border.color:codexSummary.visualFocus?ui.accent:"transparent"}
                    contentItem:RowLayout {
                        spacing:12
                        Caption {text:"Codex";font.pixelSize:15;font.weight:Font.DemiBold;color:ui.ink}
                        Item {Layout.fillWidth:true}
                        Caption {
                            color:ui.secondary;font.pixelSize:13
                            text:!root.ai.enabled?(root.en?"View accounts":"查看账号"):(root.ai.total || 0)>0?
                                 root.ai.total+(root.en?" tasks running":" 个任务运行中"):(root.en?"Idle":"空闲")
                        }
                        Icon {name:"chevron";width:16;height:16;ink:ui.secondary}
                    }
                }
                Rectangle {Layout.fillWidth:true;Layout.leftMargin:root.compact?11:22;Layout.rightMargin:Layout.leftMargin;implicitHeight:1;color:ui.line}
                AbstractButton {
                    id:runtimeSummary
                    objectName:"overviewRuntime";hoverEnabled:true;focusPolicy:Qt.StrongFocus;Accessible.name:"Desktop Stats"
                    Layout.fillWidth:true;implicitHeight:root.compact?58:70;leftPadding:root.compact?11:22;rightPadding:leftPadding
                    onClicked:root.runtimeDetails=!root.runtimeDetails
                    background:Rectangle {radius:9;color:runtimeSummary.hovered?ui.cardHover:"transparent";border.color:runtimeSummary.visualFocus?ui.accent:"transparent"}
                    contentItem:RowLayout {
                        spacing:12
                        Caption {text:"Desktop Stats";font.pixelSize:15;font.weight:Font.DemiBold;color:ui.ink}
                        Item {Layout.fillWidth:true}
                        Caption {text:"CPU  "+root.number(root.snapshot.process_cpu,2)+"%     ·     "+root.number(root.snapshot.memory,1)+" MiB";font.pixelSize:13}
                        Icon {name:root.runtimeDetails?"up":"down";width:16;height:16;ink:ui.secondary}
                    }
                }
                RowLayout {
                    visible:root.runtimeDetails;Layout.fillWidth:true;Layout.bottomMargin:16;Layout.leftMargin:root.compact?11:22;Layout.rightMargin:Layout.leftMargin
                    Caption {Layout.fillWidth:true;text:(root.en?"Uptime  ":"已运行  ")+root.duration(root.snapshot.uptime)}
                    Caption {Layout.fillWidth:true;text:(root.en?"Sampling  ":"采样耗时  ")+root.number(root.snapshot.sample_ms,1)+" ms"}
                    Caption {text:(root.en?"Visible bars  ":"可见顶栏  ")+root.hosts.filter(row=>row.visible).length+" / "+root.hosts.length}
                }
            }
        }
    }
}
