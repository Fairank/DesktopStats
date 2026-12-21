import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

ScrollView {
    id:root
    objectName:"systemDashboard"
    signal explore(var identifiers)
    signal showCodex()
    readonly property var ai:stats.codexService ? (stats.codexService.content.ai || {}) : ({})
    readonly property bool en:stats.language==="en"
    readonly property bool live:visible && !!root.Window.window && root.Window.window.visible
                                && root.Window.window.visibility!==Window.Minimized
    property var snapshot:({})
    // Keep the inspected window stable even when the live buffer rolls over.
    property var inspected:null
    property int sampleIndex:-1
    property int ownerSlot:-1
    readonly property bool inspecting:inspected!==null && sampleIndex>=0
    readonly property var cards:(inspecting?inspected:snapshot).cards || []
    readonly property var times:(inspecting?inspected:snapshot).times || []
    readonly property bool compact:availableWidth<730
    readonly property int summaryRowHeight:compact?33:34
    readonly property var hosts:(stats.topBarStatus || {}).hosts || []
    readonly property real displayedTime:inspecting?(times[sampleIndex] || 0):(snapshot.sample_time || 0)
    readonly property string timeLabel:displayedTime?Qt.formatTime(new Date(displayedTime*1000),"HH:mm:ss"):"—"
    function inspect(slot,index) {
        if(!times.length)return
        if(!inspecting)inspected=snapshot
        ownerSlot=slot
        sampleIndex=Math.max(0,Math.min(times.length-1,index))
    }
    function clearInspection() {
        if(!inspecting)return false
        sampleIndex=-1
        inspected=null
        ownerSlot=-1
        return true
    }
    onLiveChanged:if(!live)clearInspection()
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
    Connections {target:stats;function onLanguageChanged(){root.clearInspection();if(root.live)root.snapshot=stats.dashboardSnapshot()}}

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
        required property int slot
        property bool filled:true
        readonly property var valid:samples.filter(n=>Number.isFinite(n))
        readonly property real low:valid.length?Math.min(...valid):0
        readonly property real high:valid.length?Math.max(...valid):0
        readonly property real span:Math.max(spanFloor,high-low)
        readonly property real base:Math.max(Math.min(0,low),low-(span-high+low)/2)
        function px(i){return 4+(width-10)*(samples.length<2?1:i/(samples.length-1))}
        function py(v){return height-5-(height-11)*(v-base)/span}
        HoverHandler {
            id:track
            cursorShape:Qt.CrossCursor
            onPointChanged:if(hovered && spark.samples.length>1)
                root.inspect(spark.slot,Math.round((point.position.x-4)*(spark.samples.length-1)/Math.max(1,spark.width-10)))
            onHoveredChanged:if(!hovered && root.ownerSlot===spark.slot)root.clearInspection()
        }
        // The cursor moves independently of the painted chart.
        Rectangle {
            visible:root.inspecting
            width:1;height:parent.height;x:Math.round(spark.px(root.sampleIndex))
            color:spark.tone;opacity:.55
        }
        Rectangle {
            readonly property var value:spark.samples[root.sampleIndex]
            visible:root.inspecting && Number.isFinite(value)
            width:9;height:9;radius:5;color:spark.tone;border.color:ui.card;border.width:1.5
            x:spark.px(root.sampleIndex)-4.5;y:visible?spark.py(value)-4.5:0
        }
        onSamplesChanged:requestPaint()
        onToneChanged:requestPaint()
        onWidthChanged:requestPaint()
        onHeightChanged:requestPaint()
        onPaint:{
            const c=getContext("2d")
            c.clearRect(0,0,width,height)
            if(width<=10 || height<=8)return
            const points=samples || []
            if(filled && !ui.minimal){
                c.strokeStyle=ui.line;c.lineWidth=1
                for(let k=1;k<4;k++){
                    let y=Math.round(height*k/4)+.5
                    c.beginPath();c.moveTo(1,y);c.lineTo(width-1,y);c.stroke()
                }
            }
            if(!valid.length)return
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
                c.lineWidth=filled?2:1.7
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
        readonly property color tone:[ui.chartBlue,ui.chartViolet,ui.chartMint][slot%3]
        readonly property var reading:root.inspecting?(entry.points || [])[root.sampleIndex]:entry.value
        readonly property string main:root.number(reading,slot===5?0:1)
        readonly property string unit:Number.isFinite(reading)?entry.unit || "":""
        readonly property string peak:root.number(entry.peak,slot===5?0:1)
        readonly property var values:(entry.points || []).filter(v=>Number.isFinite(v))
        readonly property string mean:values.length?root.number(values.reduce((a,b)=>a+b,0)/values.length,slot===5?0:1):"—"
        objectName:"overviewMetric_"+slot
        focusPolicy:Qt.StrongFocus;hoverEnabled:true;padding:0
        Accessible.name:[entry.label,main,unit,root.en?"History":"历史记录"].join(" ")
        onClicked:if(entry.history)root.explore([entry.history])
        onActiveFocusChanged:if(!activeFocus && root.ownerSlot===slot)root.clearInspection()
        Keys.onPressed:event=>{
            if(event.modifiers!==Qt.NoModifier || !root.times.length)return
            const last=root.times.length-1
            const current=root.inspecting?root.sampleIndex:last
            if(event.key===Qt.Key_Left)root.inspect(slot,current-1)
            else if(event.key===Qt.Key_Right)root.inspect(slot,current+1)
            else if(event.key===Qt.Key_Home)root.inspect(slot,0)
            else if(event.key===Qt.Key_End)root.inspect(slot,last)
            else return
            event.accepted=true
        }
        ToolTip.visible:hovered && !root.inspecting && entry.label!==undefined
        ToolTip.delay:600
        ToolTip.text:(entry.label || "")+"   "+(root.en?"Average ":"均值 ")+mean+"   "+(root.en?"Peak ":"峰值 ")+peak
        background:Rectangle {
            radius:control.cooling?9:ui.panelRadius
            color:control.down?ui.selection:control.hovered?ui.cardHover:"transparent"
            border.width:control.visualFocus?2:1
            border.color:control.visualFocus?ui.accent:"transparent"
        }
        contentItem:Item {
            readonly property int inset:root.compact?11:20
            RowLayout {
                id:caption
                x:parent.inset;y:control.cooling?6:root.compact?10:16
                width:parent.width-2*x;spacing:8
                Icon {width:17;height:17;name:control.entry.icon || "sensors";ink:ui.minimal?ui.secondary:control.tone}
                Caption {Layout.fillWidth:true;font.pixelSize:root.compact?12:14;color:ui.ink;font.weight:Font.Medium
                    text:control.entry.label || "—"}
                Icon {width:13;height:13;visible:!root.compact && (control.visualFocus || control.hovered);name:"chevron";ink:control.hovered?ui.accent:ui.secondary}
            }
            Row {
                id:valueRow
                x:parent.inset;y:caption.y+caption.height+(control.cooling?4:7);spacing:4
                Digits {id:num;text:control.main;color:root.inspecting?control.tone:ui.ink;font.pixelSize:control.cooling?(root.compact?21:25):(root.compact?27:38)}
                Caption {text:control.unit;anchors.baseline:num.baseline;font.pixelSize:root.compact?11:13}
            }
            Spark {
                objectName:"overviewSpark_"+control.slot
                slot:control.slot
                anchors.left:parent.left
                anchors.right:parent.right
                anchors.leftMargin:control.cooling && !root.compact?Math.max(129,valueRow.width+36):parent.inset-3
                anchors.rightMargin:parent.inset-2
                y:control.cooling && !root.compact?21:valueRow.y+valueRow.height+3
                height:control.cooling?(root.compact?30:38):Math.max(24,parent.height-y-(root.compact?31:42))
                samples:control.entry.points || [];tone:control.tone;filled:!control.cooling
                spanFloor:control.cooling?(control.slot===5?900:15):28
            }
            RowLayout {
                visible:!control.cooling
                x:parent.inset;width:parent.width-2*x
                anchors.bottom:parent.bottom;anchors.bottomMargin:root.compact?10:17
                spacing:4
                Caption {text:root.en?"Avg":"均值";font.pixelSize:12}
                Digits {text:control.mean;font.pixelSize:12}
                Item {Layout.fillWidth:true}
                Caption {text:root.en?"Max":"峰值";font.pixelSize:12}
                Digits {text:control.peak;font.pixelSize:12}
            }
        }
    }
    ColumnLayout {
        id:body
        width:Math.min(1000,root.availableWidth-(root.compact?40:80))
        x:Math.round((root.availableWidth-width)/2);y:root.compact?18:24
        spacing:root.compact?14:18
        RowLayout {
            Layout.fillWidth:true;Layout.preferredHeight:36;spacing:10
            Caption {text:root.en?"Overview":"运行概览";color:ui.ink;font.pixelSize:ui.pageTitle;font.weight:Font.DemiBold}
            Item {Layout.fillWidth:true}
            Rectangle {
                width:7;height:7;radius:4
                color:root.inspecting?ui.accent:root.snapshot.sample_time?ui.positive:ui.muted
            }
            Caption {
                text:root.inspecting?(root.en?"Sample ":"采样点 ")+(root.sampleIndex+1)+" / "+root.times.length:
                     root.snapshot.sample_time?(root.en?"Live":"实时"):(root.en?"Waiting":"等待读数")
            }
            Digits {text:root.timeLabel;font.pixelSize:13}
            Rectangle {width:1;height:16;color:ui.line;Layout.leftMargin:4}
            ActionButton {
                objectName:"compareUsage";text:ui.t("对比负载");flat:true;quiet:true;implicitHeight:32
                enabled:root.cards.length===6
                ToolTip.visible:hovered;ToolTip.delay:400;ToolTip.text:root.cards.slice(0,3).map(row=>row.label).join(" · ")
                onClicked:root.explore(root.cards.slice(0,3).map(row=>row.history))
            }
        }
        Panel {
            id:metricsPanel
            objectName:"overviewReadings"
            readonly property int loadHeight:root.compact?150:Math.max(182,Math.min(250,root.height*.33))
            readonly property int inner:root.compact?4:8
            Layout.fillWidth:true
            implicitHeight:loadHeight+(root.compact?156:139)+2*inner
            RowLayout {
                objectName:"usageRow";x:metricsPanel.inner;y:x
                width:parent.width-2*x;height:metricsPanel.loadHeight;spacing:0
                Repeater {
                    model:3
                    Readout {
                        required property int index
                        slot:index;Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0;Layout.fillHeight:true
                        Rectangle {width:1;height:parent.height-34;y:17;color:ui.line;visible:parent.index>0}
                    }
                }
            }
            Rectangle {x:root.compact?15:28;y:metricsPanel.inner+metricsPanel.loadHeight;width:parent.width-2*x;height:1;color:ui.line}
            RowLayout {
                id:thermalHeader;x:root.compact?15:28;y:metricsPanel.inner+metricsPanel.loadHeight+7
                width:parent.width-2*x+8;height:32;spacing:10
                Caption {text:root.en?"Cooling":"散热监测";color:ui.ink;font.pixelSize:15;font.weight:Font.DemiBold}
                Item {Layout.fillWidth:true}
                ActionButton {
                    objectName:"compareCooling";text:root.en?"Compare in history":"对比温度与转速"
                    flat:true;quiet:true;implicitHeight:32;leftPadding:8;rightPadding:8
                    enabled:root.cards.length===6
                    onClicked:root.explore([root.cards[5].history,root.cards[3].history,root.cards[4].history])
                }
            }
            RowLayout {
                objectName:"coolingRow";x:metricsPanel.inner;y:thermalHeader.y+thermalHeader.height+6
                width:parent.width-2*x;height:parent.height-y-metricsPanel.inner;spacing:0
                Repeater {
                    model:3
                    Readout {
                        required property int index
                        slot:index+3;Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0;Layout.fillHeight:true
                        Rectangle {width:1;height:parent.height-22;y:6;color:ui.line;visible:parent.index>0}
                    }
                }
            }
        }
        GridLayout {
            Layout.fillWidth:true;columns:root.compact?1:2;columnSpacing:20;rowSpacing:14;uniformCellWidths:true
            Panel {
                Layout.fillWidth:true;Layout.preferredWidth:5;Layout.minimumWidth:0;Layout.preferredHeight:root.compact?140:154
                ColumnLayout {
                    anchors.fill:parent;anchors.margins:root.compact?16:22;spacing:10
                    RowLayout {
                        Layout.fillWidth:true;Layout.fillHeight:false;Layout.preferredHeight:22;spacing:8
                        Icon {width:17;height:17;name:"sensors";ink:ui.minimal?ui.secondary:ui.accent}
                        Caption {Layout.fillWidth:true;text:"Desktop Stats";font.pixelSize:15;font.weight:Font.DemiBold;color:ui.ink}
                        Caption {text:(root.en?"Uptime  ":"已运行  ")+root.duration(root.snapshot.uptime);font.pixelSize:12}
                    }
                    GridLayout {
                        Layout.fillWidth:true;Layout.fillHeight:true;columns:2;rowSpacing:10;columnSpacing:22;uniformCellHeights:true
                        Repeater {
                            model:4
                            RowLayout {
                                id:stat
                                required property int index
                                Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0;Layout.preferredHeight:root.summaryRowHeight;spacing:6
                                Caption {Layout.fillWidth:true;text:(root.en?["CPU share","Memory","Sample","Visible bars"]:
                                    ["CPU 占比","内存","采样耗时","可见顶栏"])[stat.index]}
                                Digits {font.pixelSize:14
                                    text:[root.number(root.snapshot.process_cpu,2)+" %",root.number(root.snapshot.memory,1)+" MiB",
                                          root.number(root.snapshot.sample_ms,1)+" ms",root.hosts.filter(row=>row.visible).length+" / "+root.hosts.length][stat.index]}
                            }
                        }
                    }
                }
            }
            AbstractButton {
                id:codexSummary
                PressFeedback {id:codexPress;targetButton:codexSummary}
                objectName:"overviewCodex";hoverEnabled:true;focusPolicy:Qt.StrongFocus
                Layout.fillWidth:true;Layout.preferredWidth:5;Layout.minimumWidth:0;Layout.preferredHeight:root.compact?140:154;padding:0
                onClicked:root.showCodex()
                Accessible.name:"Codex"
                background:Panel {scale:codexPress.factor;color:codexSummary.hovered?ui.cardHover:ui.card
                    border.color:codexSummary.visualFocus?ui.accent:codexSummary.hovered?ui.selectedLine:ui.panelLine}
                contentItem:Item {
                    scale:codexPress.factor
                    ColumnLayout {
                        anchors.fill:parent;anchors.margins:root.compact?16:22;spacing:10
                        RowLayout {
                            Layout.fillWidth:true;Layout.fillHeight:false;Layout.preferredHeight:22;spacing:8
                            Icon {visible:!root.ai.icon;name:"sensors";width:18;height:18;ink:ui.ink}
                            ToolButton {
                                visible:!!root.ai.icon;Layout.preferredWidth:19;Layout.preferredHeight:19
                                background:null;padding:0;enabled:false;opacity:1;focusPolicy:Qt.NoFocus
                                icon.source:root.ai.icon || "";icon.width:19;icon.height:19;icon.color:ui.ink
                            }
                            Caption {text:"Codex";font.pixelSize:15;font.weight:Font.DemiBold;color:ui.ink}
                            Item {Layout.fillWidth:true}
                            Caption {visible:!!root.ai.enabled;text:(root.ai.total || 0)+(root.en?" active tasks":" 个任务运行中");font.pixelSize:12}
                            Icon {name:"chevron";width:14;height:14;ink:ui.secondary}
                        }
                        Caption {visible:!(root.ai.accounts || []).length;Layout.fillHeight:true;Layout.fillWidth:true
                            text:root.en?"View local profiles, activity and limits":"查看本机账号、任务和额度"}
                        Repeater {
                            model:Math.min(2,(root.ai.accounts || []).length)
                            RowLayout {
                                required property int index
                                readonly property var profile:(root.ai.accounts || [])[index] || ({})
                                Layout.fillWidth:true;spacing:10
                                Layout.preferredHeight:(root.ai.accounts || []).length===1 ? 2*root.summaryRowHeight+10 : root.summaryRowHeight
                                Rectangle {width:7;height:7;radius:4;color:parent.profile.count?ui.positive:ui.secondary}
                                Caption {Layout.fillWidth:true;color:ui.ink;text:parent.profile.alias || "—"}
                                Caption {text:root.en?"Week left":"本周剩余";font.pixelSize:12}
                                Rectangle {width:Math.min(92,body.width*.09);height:5;radius:3;color:ui.line
                                    Rectangle {height:5;radius:3;color:ui.accent;width:parent.width*(parent.parent.profile.stale?0:Math.max(0,parent.parent.profile.weekly || 0)/100)}}
                                Digits {Layout.preferredWidth:39;horizontalAlignment:Text.AlignRight;font.pixelSize:13
                                    text:parent.profile.stale || !(parent.profile.weekly>=0)?"—":parent.profile.weekly+"%"}
                            }
                        }
                    }
                }
            }
        }
    }
}
