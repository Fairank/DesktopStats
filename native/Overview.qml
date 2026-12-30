import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

ScrollView {
    id:root
    objectName:"systemDashboard"
    signal explore(var identifiers)
    signal showCodex()
    signal showHealth()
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
    readonly property bool tight:compact || height<665
    readonly property bool narrow:body.width<760
    readonly property int gap:tight?12:18
    readonly property int inset:compact?12:(narrow || tight)?16:20
    readonly property var accounts:ai.accounts || []
    readonly property var health:stats.healthState || ({})
    readonly property var alerts:health.active || []
    readonly property bool hasHistory:cards.slice(0,3).some(hasSeries)
    readonly property bool hasCoolingHistory:cards.slice(3).some(hasSeries)
    function hasSeries(entry) {
        return (entry.points || []).filter(Number.isFinite).length>1
    }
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
    contentHeight:body.implicitHeight+2*body.y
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
    component Heading: Caption {
        color:ui.ink;font.pixelSize:root.compact?14:16;font.weight:Font.DemiBold
    }
    component Meter: Rectangle {
        required property real percent
        required property color tone
        radius:height/2;color:ui.line
        Rectangle {
            height:parent.height;radius:parent.radius;color:parent.tone
            width:parent.width*Math.max(0,Math.min(parent.percent,100))/100
        }
    }
    component Spark: ReadingSpark {
        id:spark
        required property int slot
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
        readonly property var values:chart.valid
        readonly property bool hasTrend:values.length>1
        readonly property bool missing:!Number.isFinite(reading)
        readonly property bool temperatureAlert:!root.inspecting && !missing &&
            (slot===3 && root.alerts.includes("cpu") || slot===4 && root.alerts.includes("gpu"))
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
        ToolTip.text:(entry.label || "")+(values.length?
                     "   "+(root.en?"Average ":"均值 ")+mean+"   "+(root.en?"Peak ":"峰值 ")+peak:"")
        background:Rectangle {
            radius:ui.panelRadius
            color:control.down?ui.selection:control.hovered?ui.cardHover:control.cooling?"transparent":ui.card
            border.width:control.visualFocus?2:1
            border.color:control.visualFocus?ui.accent:control.hovered?ui.selectedLine:
                         control.cooling?"transparent":ui.panelLine
        }
        contentItem:Item {
            RowLayout {
                id:caption
                x:root.inset;y:control.cooling?7:root.compact?11:17
                width:parent.width-2*x;spacing:root.compact?6:9
                Rectangle {
                    readonly property color tint:control.missing && !control.hasTrend?ui.secondary:control.tone
                    Layout.preferredWidth:control.cooling?16:root.compact?23:30
                    Layout.preferredHeight:Layout.preferredWidth
                    radius:ui.controlRadius
                    color:control.cooling || ui.minimal?"transparent":ui.wash(tint,.10)
                    Icon {
                        anchors.centerIn:parent;width:control.cooling || root.compact?16:18;height:width
                        name:control.entry.icon || "sensors";ink:ui.minimal?ui.secondary:parent.tint
                    }
                }
                Caption {
                    Layout.fillWidth:true;Layout.minimumWidth:0
                    font.pixelSize:root.compact?12:control.cooling?13:14
                    color:control.cooling?ui.secondary:ui.ink;font.weight:Font.Medium
                    text:control.entry.label || "—"
                }
                Icon {
                    visible:!control.cooling && !root.compact
                    Layout.preferredWidth:14;Layout.preferredHeight:14;name:"chevron"
                    ink:control.hovered || control.visualFocus?ui.accent:ui.secondary
                }
            }
            Row {
                id:valueRow
                x:root.inset;y:caption.y+caption.height+(root.compact?3:6);spacing:4
                Digits {
                    id:num;text:control.main
                    color:control.missing?ui.disabledText:control.temperatureAlert?ui.danger:root.inspecting?control.tone:ui.ink
                    font.pixelSize:control.cooling?(root.compact?22:27):(root.compact?30:40)
                }
                Caption {
                    text:control.unit;anchors.baseline:num.baseline
                    font.pixelSize:root.compact?12:control.cooling?13:16
                }
                Caption {
                    visible:control.cooling && control.missing
                    anchors.verticalCenter:num.verticalCenter
                    text:root.en?"No data":"暂无读数"
                }
            }
            Spark {
                id:chart
                objectName:"overviewSpark_"+control.slot
                slot:control.slot
                anchors.left:parent.left
                anchors.right:parent.right
                anchors.leftMargin:control.cooling && !root.compact?(root.narrow?125:137):root.inset-3
                anchors.rightMargin:root.inset-2
                y:control.cooling && !root.compact?27:valueRow.y+valueRow.height+2
                height:control.cooling?(root.compact?28:38):Math.max(20,foot.y-y-5)
                samples:control.entry.points || [];tone:control.tone
                filled:!control.cooling && control.hasTrend
                spanFloor:control.cooling?(control.slot===5?900:15):28
                opacity:control.hasTrend || root.inspecting?1:0
            }
            // A single current reading can show usage, never a fabricated trend.
            Meter {
                visible:!control.cooling && !control.hasTrend && !control.missing && !root.inspecting
                x:root.inset;width:parent.width-2*x;height:root.compact?5:7
                y:chart.y+Math.max(0,(foot.y-chart.y-height)/2)
                percent:control.missing?0:control.reading;tone:control.tone
            }
            RowLayout {
                id:foot
                visible:!control.cooling
                x:root.inset;width:parent.width-2*x;height:root.compact?18:21
                anchors.bottom:parent.bottom;anchors.bottomMargin:root.compact?11:17
                spacing:root.compact?3:5
                Caption {visible:control.hasTrend;text:root.en?"Avg":"均值"}
                Digits {visible:control.hasTrend;text:control.mean;font.pixelSize:root.compact?12:14}
                Item {Layout.fillWidth:true;visible:control.hasTrend}
                Caption {visible:control.hasTrend;text:root.en?"Max":"峰值"}
                Digits {visible:control.hasTrend;text:control.peak;font.pixelSize:root.compact?12:14}
                Caption {
                    visible:!control.hasTrend;Layout.fillWidth:true
                    text:control.missing?(root.en?"No reading available":"暂无可用读数"):
                         (root.en?"Waiting for samples":"等待更多采样")
                }
            }
        }
    }

    ColumnLayout {
        id:body
        width:Math.min(1000,root.availableWidth-(root.compact?40:80))
        x:Math.round((root.availableWidth-width)/2);y:root.tight?18:24
        spacing:root.gap
        RowLayout {
            Layout.fillWidth:true;Layout.preferredHeight:36;spacing:root.compact?7:10
            Heading {
                text:root.en?"Overview":"运行概览";font.pixelSize:root.compact?22:ui.pageTitle
            }
            Rectangle {
                Layout.leftMargin:root.compact?2:8
                width:8;height:8;radius:4
                color:root.inspecting?ui.accent:root.snapshot.sample_time?ui.positive:ui.disabledText
            }
            Caption {
                visible:!root.compact || !root.inspecting
                text:root.inspecting?(root.en?"Sample ":"采样点 ")+(root.sampleIndex+1)+" / "+root.times.length:
                     root.snapshot.sample_time?(root.en?"Live":"实时"):(root.en?"Waiting":"等待读数")
            }
            Digits {
                text:root.timeLabel;font.pixelSize:13;visible:!!root.displayedTime
                color:root.inspecting?ui.accent:ui.secondary
            }
            Item {Layout.fillWidth:true}
            ActionButton {
                objectName:"compareUsage"
                text:root.compact && root.en?"Compare":ui.t("对比负载")
                flat:true;quiet:true;implicitHeight:34
                leftPadding:root.compact?8:31;rightPadding:root.compact?8:12
                enabled:root.cards.length===6
                ToolTip.visible:hovered;ToolTip.delay:400;ToolTip.text:root.cards.slice(0,3).map(row=>row.label).join(" · ")
                onClicked:root.explore(root.cards.slice(0,3).map(row=>row.history))
                Icon {
                    visible:!root.compact;x:10;anchors.verticalCenter:parent.verticalCenter
                    width:15;height:15;name:"time";ink:parent.enabled?ui.accent:ui.disabledText
                }
            }
            HealthButton {
                objectName:"overviewHealth"
                compact:root.compact
                onClicked:root.showHealth()
            }
        }
        ColumnLayout {
            objectName:"overviewReadings"
            Layout.fillWidth:true
            spacing:root.gap
            RowLayout {
                objectName:"usageRow"
                Layout.fillWidth:true
                Layout.preferredHeight:root.hasHistory?
                    (root.compact?168:Math.max(192,Math.min(275,root.height-(root.tight?413:448)))):
                    (root.compact?136:185)
                spacing:root.gap;uniformCellSizes:true
                Repeater {
                    model:3
                    Readout {
                        required property int index
                        slot:index;Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0;Layout.fillHeight:true
                    }
                }
            }
            Panel {
                Layout.fillWidth:true
                implicitHeight:root.compact?(root.hasCoolingHistory?144:116):root.tight?132:147
                RowLayout {
                    id:thermalHeader
                    x:root.inset;y:root.tight?6:11;width:parent.width-2*x+8;height:32
                    Heading {text:root.en?"Cooling":"散热监测"}
                    Item {Layout.fillWidth:true}
                    ActionButton {
                        objectName:"compareCooling";text:root.en?"Compare in history":"对比温度与转速"
                        flat:true;quiet:true;implicitHeight:32;leftPadding:8;rightPadding:8
                        enabled:root.cards.length===6
                        onClicked:root.explore([root.cards[5].history,root.cards[3].history,root.cards[4].history])
                    }
                }
                Rectangle {
                    x:root.inset;width:parent.width-2*x;y:thermalHeader.y+thermalHeader.height+(root.tight?3:9)
                    height:1;color:ui.line
                }
                RowLayout {
                    objectName:"coolingRow";y:root.tight?45:62
                    width:parent.width;height:parent.height-y-(root.compact?5:10)
                    spacing:root.gap;uniformCellSizes:true
                    Repeater {
                        model:3
                        Readout {
                            required property int index
                            slot:index+3;Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0;Layout.fillHeight:true
                            Rectangle {
                                visible:parent.index>0;color:ui.line;width:1
                                x:-root.gap/2;y:8;height:parent.height-16
                            }
                        }
                    }
                }
            }
        }
        GridLayout {
            Layout.fillWidth:true;columns:body.width<450?1:2
            columnSpacing:root.gap;rowSpacing:root.gap;uniformCellWidths:true
            Panel {
                Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0
                Layout.preferredHeight:root.narrow?168:156
                ColumnLayout {
                    anchors.fill:parent;anchors.margins:root.inset
                    spacing:root.narrow?9:15
                    RowLayout {
                        Layout.fillWidth:true;Layout.fillHeight:false;Layout.preferredHeight:22;spacing:7
                        Icon {Layout.preferredWidth:17;Layout.preferredHeight:17;name:"voltage";ink:ui.accent}
                        Heading {Layout.fillWidth:true;text:"Desktop Stats"}
                        Caption {visible:!root.narrow && Number.isFinite(root.snapshot.uptime);text:root.en?"Uptime":"已运行"}
                        Icon {
                            visible:root.narrow && Number.isFinite(root.snapshot.uptime)
                            name:"time";Layout.preferredWidth:14;Layout.preferredHeight:14;ink:ui.secondary
                        }
                        Digits {
                            visible:Number.isFinite(root.snapshot.uptime)
                            text:root.duration(root.snapshot.uptime);color:ui.secondary
                            HoverHandler {id:uptimeHint}
                            ToolTip.visible:uptimeHint.hovered
                            ToolTip.text:(root.en?"Uptime · ":"已运行 ")+text
                        }
                    }
                    Rectangle {Layout.fillWidth:true;height:1;color:ui.line}
                    Item {
                        Layout.fillWidth:true;Layout.fillHeight:true
                        GridLayout {
                            anchors.fill:parent
                            columns:root.narrow?2:4;rowSpacing:7;columnSpacing:6
                            uniformCellWidths:true;uniformCellHeights:true
                            Repeater {
                                model:4
                                Column {
                                    id:stat
                                    required property int index
                                    readonly property var value:[root.snapshot.process_cpu,root.snapshot.memory,
                                                                  root.snapshot.sample_ms,root.hosts.length][index]
                                    readonly property bool available:index===3?root.hosts.length>0:Number.isFinite(value)
                                    Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0
                                    spacing:root.narrow?2:6
                                    Caption {
                                        text:(root.en?["CPU share","Memory","Sample","Visible bars"]:
                                            ["CPU 占比","内存","采样耗时","可见顶栏"])[stat.index]
                                    }
                                    Row {
                                        spacing:3
                                        Digits {
                                            id:amount;font.pixelSize:root.narrow?16:18
                                            color:stat.available?ui.ink:ui.disabledText
                                            text:!stat.available?"—":stat.index===3?
                                                 root.hosts.filter(row=>row.visible).length:
                                                 root.number(stat.value,stat.index===0?2:1)
                                        }
                                        Caption {
                                            anchors.baseline:amount.baseline;visible:stat.available
                                            text:["%","MiB","ms","/ "+root.hosts.length][stat.index]
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            AbstractButton {
                id:codexSummary
                PressFeedback {id:codexPress;targetButton:codexSummary}
                objectName:"overviewCodex";hoverEnabled:true;focusPolicy:Qt.StrongFocus
                Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0
                Layout.preferredHeight:root.narrow?168:156;padding:0
                onClicked:root.showCodex()
                Accessible.name:"Codex"
                background:Panel {
                    scale:codexPress.factor;color:codexSummary.hovered?ui.cardHover:ui.card
                    border.color:codexSummary.visualFocus?ui.accent:codexSummary.hovered?ui.selectedLine:ui.panelLine
                    border.width:codexSummary.visualFocus?2:1
                }
                contentItem:Item {
                    scale:codexPress.factor
                    ColumnLayout {
                        anchors.fill:parent;anchors.margins:root.inset
                        spacing:root.narrow?9:15
                        RowLayout {
                            Layout.fillWidth:true;Layout.fillHeight:false;Layout.preferredHeight:22;spacing:7
                            Icon {
                                visible:!root.ai.icon;name:"sensors";ink:ui.accent
                                Layout.preferredWidth:18;Layout.preferredHeight:18
                            }
                            ToolButton {
                                visible:!!root.ai.icon;Layout.preferredWidth:19;Layout.preferredHeight:19
                                background:null;padding:0;enabled:false;opacity:1;focusPolicy:Qt.NoFocus
                                icon.source:root.ai.icon || "";icon.width:19;icon.height:19;icon.color:ui.ink
                            }
                            Heading {text:"Codex"}
                            Item {Layout.fillWidth:true}
                            Caption {
                                visible:!!root.ai.enabled
                                text:(root.ai.total || 0)+(root.en?(root.ai.total===1?" active task":" active tasks"):" 个任务运行中")
                                color:root.ai.total?ui.positive:ui.secondary
                            }
                            Icon {
                                Layout.preferredWidth:14;Layout.preferredHeight:14;name:"chevron"
                                ink:codexSummary.hovered?ui.accent:ui.secondary
                            }
                        }
                        Rectangle {Layout.fillWidth:true;height:1;color:ui.line}
                        Item {
                            Layout.fillHeight:true;Layout.fillWidth:true
                            ColumnLayout {
                                visible:!root.accounts.length;anchors.fill:parent;spacing:5
                                Caption {
                                    Layout.fillWidth:true;wrapMode:Text.WordWrap;maximumLineCount:2
                                    text:root.en?"Local profiles, running tasks and usage limits":"本机账号、运行中的任务和额度"
                                }
                                Caption {
                                    text:root.en?"View details":"查看详情"
                                    color:ui.accent;font.weight:Font.Medium;font.pixelSize:13
                                }
                            }
                            ColumnLayout {
                                visible:root.accounts.length>0;anchors.fill:parent;spacing:6
                                Repeater {
                                    model:Math.min(2,root.accounts.length)
                                    RowLayout {
                                        id:quota
                                        required property int index
                                        readonly property var profile:root.accounts[index] || ({})
                                        readonly property bool available:!profile.stale && Number.isFinite(profile.weekly)
                                                                          && profile.weekly>=0 && profile.weekly<=100
                                        Layout.fillWidth:true;Layout.fillHeight:true;spacing:root.compact?6:9
                                        Rectangle {
                                            width:7;height:7;radius:4;color:quota.profile.count?ui.positive:ui.disabledText
                                        }
                                        Caption {
                                            Layout.fillWidth:true;Layout.minimumWidth:0
                                            text:quota.profile.alias || "—";font.pixelSize:13;color:ui.ink
                                        }
                                        Caption {text:root.en?"Week left":"本周剩余"}
                                        Meter {
                                            visible:quota.available && quota.width>=270
                                            Layout.preferredWidth:Math.min(112,quota.width*.26);Layout.preferredHeight:6
                                            percent:quota.available?quota.profile.weekly:0;tone:ui.accent
                                        }
                                        Digits {
                                            Layout.preferredWidth:40;horizontalAlignment:Text.AlignRight;font.pixelSize:14
                                            text:quota.available?quota.profile.weekly+"%":"—"
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
