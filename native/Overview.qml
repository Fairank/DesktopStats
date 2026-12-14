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

    component LabelText: Text {
        font.family:ui.fontFamily;font.pixelSize:12;color:ui.muted
        textFormat:Text.PlainText;elide:Text.ElideRight;verticalAlignment:Text.AlignVCenter
    }
    ColumnLayout {
        id:body
        width:Math.min(1000,root.availableWidth-(root.compact?38:56))
        x:Math.round((root.availableWidth-width)/2);y:24;spacing:14
        RowLayout {
            Layout.fillWidth:true;spacing:12
            ColumnLayout {
                Layout.fillWidth:true;spacing:4
                LabelText {text:root.en?"Overview":"运行概览";color:ui.ink;font.pixelSize:23;font.weight:Font.DemiBold}
                LabelText {Layout.fillWidth:true;text:root.en?"Last 40 samples · Select a reading for history":"最近 40 次采样 · 点击读数查看历史"}
            }
            Rectangle {width:7;height:7;radius:4;color:!root.snapshot.sample_time?ui.muted:ui.dark?"#65c5ac":"#16866b"}
            LabelText {text:root.timeLabel;font.pixelSize:13;font.weight:Font.Medium;color:ui.ink}
        }
        GridLayout {
            Layout.fillWidth:true;columns:root.compact?2:3;columnSpacing:12;rowSpacing:12
            Repeater {
                model:6
                AbstractButton {
                    id:card
                    required property int index
                    readonly property var dataRow:root.cards[index] || ({})
                    readonly property color tone:index===2 || index===5?(ui.dark?"#69c9b6":"#178777"):
                        index===1 || index===4?(ui.dark?"#b9a3fc":"#7756c3"):ui.accent
                    objectName:"overviewMetric_"+index
                    Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0
                    Layout.preferredHeight:root.compact?119:136
                    focusPolicy:Qt.StrongFocus;hoverEnabled:true;padding:0
                    Accessible.name:(dataRow.label || "")+" "+valueLabel.text+" "+unitLabel.text
                    onClicked:if(dataRow.history)root.explore([dataRow.history])
                    background:Rectangle {
                        radius:12;color:card.down?ui.cardSelected:card.hovered?ui.cardHover:ui.card
                        border.width:card.activeFocus?2:1;border.color:card.activeFocus?ui.accent:card.hovered?ui.selectedLine:ui.line
                    }
                    contentItem:Item {
                        RowLayout {
                            x:15;y:12;width:parent.width-30;spacing:7
                            Icon {name:card.dataRow.icon || "sensors";width:16;height:16;ink:card.tone}
                            LabelText {Layout.fillWidth:true;text:card.dataRow.label || "—";font.weight:Font.Medium;color:ui.ink}
                            LabelText {text:"›";font.pixelSize:17;color:card.hovered?ui.accent:ui.muted}
                        }
                        RowLayout {
                            x:14;y:36;width:parent.width-28;spacing:5
                            LabelText {id:valueLabel;text:root.number(card.dataRow.value,card.index===5?0:1)
                                font.pixelSize:root.compact?23:27;font.weight:Font.DemiBold;color:ui.ink}
                            LabelText {id:unitLabel;text:card.dataRow.unit || "";Layout.alignment:Qt.AlignBaseline}
                            Item {Layout.fillWidth:true}
                            LabelText {visible:card.width>252 && Number.isFinite(card.dataRow.peak)
                                text:(root.en?"Max ":"峰值 ")+root.number(card.dataRow.peak,card.index===5?0:1);font.pixelSize:11}
                        }
                        Canvas {
                            id:spark
                            anchors {bottom:parent.bottom;left:parent.left;right:parent.right;margins:14}
                            height:root.compact?31:39
                            readonly property var points:card.dataRow.points || []
                            onPointsChanged:requestPaint()
                            onWidthChanged:requestPaint()
                            onHeightChanged:requestPaint()
                            Connections {target:card;function onToneChanged(){spark.requestPaint()}}
                            onPaint:{
                                const c=getContext("2d")
                                c.clearRect(0,0,width,height)
                                c.strokeStyle=ui.line;c.lineWidth=1
                                c.beginPath();c.moveTo(0,height-1);c.lineTo(width,height-1);c.stroke()
                                const real=points.filter(n=>Number.isFinite(n))
                                if(!real.length)return
                                const low=Math.min(...real),high=Math.max(...real)
                                const range=high-low
                                c.strokeStyle=card.tone;c.lineWidth=1.8;c.lineJoin="round";c.lineCap="round"
                                let start=true
                                c.beginPath()
                                for(let i=0;i<points.length;i++){
                                    const v=points[i]
                                    if(!Number.isFinite(v)){start=true;continue}
                                    const px=2+(width-4)*(points.length===1?1:i/(points.length-1))
                                    const py=range>0?height-4-(height-8)*(v-low)/range:height/2
                                    if(start){c.moveTo(px,py);c.lineTo(px+.1,py);start=false}
                                    else c.lineTo(px,py)
                                }
                                c.stroke()
                            }
                        }
                    }
                }
            }
        }
        Rectangle {
            Layout.fillWidth:true;implicitHeight:cooling.implicitHeight+24
            radius:11;color:ui.selection;border.color:ui.line
            RowLayout {
                id:cooling;anchors.centerIn:parent;width:parent.width-30;spacing:12
                Icon {name:"fan";width:21;height:21;ink:ui.accent}
                ColumnLayout {
                    Layout.fillWidth:true;spacing:4
                    LabelText {Layout.fillWidth:true;text:root.en?"Cooling history":"散热对照";color:ui.ink;font.pixelSize:14;font.weight:Font.DemiBold}
                    LabelText {Layout.fillWidth:true;wrapMode:Text.WordWrap
                        text:(root.cards[5]?.label || "RPM")+(root.en?" · CPU and GPU temperature":" · CPU 温度 · GPU 温度")}
                }
                ActionButton {objectName:"compareCooling";text:root.en?"Compare":"查看对比";quiet:true
                    enabled:root.cards.length===6
                    onClicked:root.explore([root.cards[5].history,root.cards[3].history,root.cards[4].history])}
            }
        }
        Rectangle {
            Layout.fillWidth:true;implicitHeight:summary.implicitHeight+28
            radius:12;color:ui.card;border.color:ui.line
            ColumnLayout {
                id:summary;anchors.centerIn:parent;width:parent.width-32;spacing:12
                RowLayout {
                    Layout.fillWidth:true
                    LabelText {Layout.fillWidth:true;text:"Desktop Stats";font.pixelSize:14;font.weight:Font.DemiBold;color:ui.ink}
                    LabelText {text:(root.en?"Uptime  ":"已运行  ")+root.duration(root.snapshot.uptime)}
                }
                GridLayout {
                    Layout.fillWidth:true;columns:root.compact?2:4;rowSpacing:12;columnSpacing:10
                    Repeater {
                        model:4
                        ColumnLayout {
                            required property int index
                            Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0;spacing:4
                            LabelText {Layout.fillWidth:true;text:(root.en?["CPU share","Working set","Sampling time","Visible bars"]:
                                ["整机 CPU 占比","工作集内存","采样耗时","可见顶栏"])[parent.index]}
                            LabelText {Layout.fillWidth:true;color:ui.ink;font.pixelSize:16;font.weight:Font.Medium
                                text:[root.number(root.snapshot.process_cpu,2)+" %",root.number(root.snapshot.memory,1)+" MiB",
                                      root.number(root.snapshot.sample_ms,1)+" ms",
                                      root.hosts.filter(row=>row.visible).length+" / "+root.hosts.length][parent.index]}
                        }
                    }
                }
            }
        }
        AbstractButton {
            id:codexSummary
            objectName:"overviewCodex";hoverEnabled:true;focusPolicy:Qt.StrongFocus
            Layout.fillWidth:true;Layout.preferredHeight:64;padding:0
            onClicked:root.showCodex()
            Accessible.name:"Codex"
            background:Rectangle {radius:12;color:codexSummary.hovered?ui.cardHover:ui.card
                border.color:codexSummary.activeFocus?ui.accent:ui.line}
            contentItem:RowLayout {
                spacing:12
                Icon {Layout.leftMargin:16;visible:!root.ai.icon;name:"sensors";width:19;height:19;ink:ui.accent}
                ToolButton {
                    Layout.leftMargin:16;visible:!!root.ai.icon;Layout.preferredWidth:20;Layout.preferredHeight:20
                    background:null;padding:0;enabled:false;opacity:1;focusPolicy:Qt.NoFocus
                    icon.source:root.ai.icon || "";icon.width:20;icon.height:20;icon.color:ui.ink
                }
                ColumnLayout {
                    Layout.fillWidth:true;spacing:3
                    LabelText {Layout.fillWidth:true;text:"Codex";font.pixelSize:14;font.weight:Font.DemiBold;color:ui.ink}
                    LabelText {
                        Layout.fillWidth:true
                        text:root.ai.enabled?(root.ai.total || 0)+(root.en?" active tasks":" 个任务运行中"):
                            (root.en?"View local activity and limits":"查看本机账号、任务和额度")
                    }
                }
                Repeater {
                    model:root.compact?0:Math.min(2,(root.ai.accounts || []).length)
                    LabelText {
                        required property int index
                        readonly property var profile:(root.ai.accounts || [])[index] || ({})
                        Layout.maximumWidth:190
                        text:(profile.alias || "—")+(root.en?" · week ":" · 周余 ")+(profile.stale || !(profile.weekly>=0)?"—":profile.weekly+"%")
                    }
                }
                LabelText {Layout.rightMargin:18;text:"›";color:ui.accent;font.pixelSize:19}
            }
        }
    }
}
