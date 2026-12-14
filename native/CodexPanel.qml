import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: panel
    implicitHeight:body.implicitHeight+28
    objectName: "codexDetailPanel"
    required property var barState
    property int requestedAccount: -1
    readonly property var service: barState.insights || null
    readonly property var info: service ? (service.content.ai || {}) : ({})
    readonly property bool en: !!info.en
    readonly property var profiles: info.accounts || []
    property int picked: -1
    property string chosenKey: ""
    readonly property int activeIndex: picked >= 0 && picked < profiles.length ? picked :
        requestedAccount >= 0 && requestedAccount < profiles.length ? requestedAccount : (info.focus || 0)
    readonly property var account: profiles[activeIndex] || ({})
    readonly property var jobs: account.jobs || []
    readonly property int jobIndex: Math.max(0,jobs.findIndex(value=>value.key===chosenKey))
    readonly property var job: jobs[jobIndex] || ({})
    readonly property var outcomes: account.outcomes || []
    // The strip can be fully transparent. Keep text and its backing on the same
    // theme even when Windows supplies a dark backdrop or blur is disabled.
    property bool nativeRounded: false
    readonly property bool dark: barState.config.theme === "dark"
    readonly property color ink: dark ? "#f3f6fc" : "#152237"
    readonly property color muted: dark ? "#c0ccdf" : "#495b72"
    readonly property color accent: dark ? "#92c4ff" : "#124eaa"
    readonly property color good: dark ? "#64dfbf" : "#006849"
    readonly property color warn: dark ? "#ffcb73" : "#835008"
    readonly property color bad: dark ? "#ffa89f" : "#ab302d"
    readonly property color track: tint(ink,dark?0.13:0.09)
    readonly property color current: tone(job.phase || account.phase)
    property string notice: ""
    function t(zh,english){return en?english:zh}
    function tint(c,a){return Qt.rgba(c.r,c.g,c.b,a)}
    function tone(phase){
        if(["active","completed"].includes(phase))return good
        if(["quiet","waiting","interrupted"].includes(phase))return warn
        if(["overload","retry","failed"].includes(phase))return bad
        return muted
    }
    function feedback(message){notice=message;noticeTimer.restart()}
    function copy(report) {
        const ok=service && service.copySession(activeIndex,job.key || "",report)
        feedback(ok ? (report?t("已复制排查摘要","Summary copied"):t("已复制会话编号","Session ID copied")) : t("该任务已变动","Task changed"))
    }
    function pickAccount(index){picked=index;chosenKey="";notice=""}
    onRequestedAccountChanged: pickAccount(-1)
    onActiveIndexChanged: {chosenKey="";notice=""}
    Timer {id: noticeTimer; interval: 2400; onTriggered: panel.notice=""}
    component LabelText: Text {
        font.family: panel.barState.fontFamily
        font.pixelSize: 13
        color: panel.ink
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        maximumLineCount: 1
        HoverHandler { id: textHover; enabled: parent.truncated }
        ToolTip.visible: truncated && textHover.hovered
        ToolTip.text: text
        ToolTip.delay: 450
    }
    component ControlButton: Button {
        id: self
        property bool highlight: false
        property bool glyph: false
        implicitWidth: Math.max(27,contentItem.implicitWidth+16)
        implicitHeight: 27
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        opacity: enabled ? 1 : .55
        contentItem: LabelText {
            text: self.text; horizontalAlignment: Text.AlignHCenter
            font.pixelSize: self.glyph?18:12
            color: self.highlight?panel.accent:panel.ink
            font.weight: self.highlight?Font.DemiBold:Font.Medium
        }
        background: Rectangle {
            radius: 7
            color: panel.tint(self.highlight?panel.accent:panel.ink,self.pressed?.17:self.hovered?.105:self.highlight?.08:.045)
            border.width: 1
            border.color: self.visualFocus?panel.accent:panel.tint(panel.ink,.055)
        }
    }
    component Indicator: Rectangle {
        required property string phase
        width: 7; height: 7; radius: 4; color: panel.tone(phase)
    }
    component Quota: Column {
        id: quota
        required property int value
        required property string heading
        required property string resetAt
        spacing: 6
        RowLayout {
            width: parent.width; height: 16; spacing: 7
            LabelText {text: quota.heading; font.pixelSize:12; font.weight:Font.Medium}
            LabelText {text: quota.value>=0?quota.value+"%":"—"; font.pixelSize:12; font.weight:Font.DemiBold}
            LabelText {Layout.minimumWidth:0;Layout.fillWidth:true;horizontalAlignment:Text.AlignRight;text:quota.resetAt!=="—"?panel.t("重置 ","Resets ")+quota.resetAt:""; color:panel.muted; font.pixelSize:11}
        }
        Rectangle {
            width: parent.width; height: 5; radius: 3; color: panel.track
            Rectangle {
                color: panel.accent; radius: 3; height: parent.height
                width: parent.width*Math.max(0,Math.min(1,quota.value/100))
            }
        }
    }
    Rectangle {
        objectName: "codexPanelBackground"
        anchors.fill: parent
        radius: panel.nativeRounded ? 0 : 16
        color: panel.dark ? "#242d3d" : "#ffffff"
        border.color: panel.dark ? "#455168" : "#d2dbea"
    }
    Flickable {
        id: scroll
        anchors.fill: parent; clip:true
        contentWidth: width; contentHeight: body.implicitHeight + 28
        boundsBehavior:Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {policy:scroll.contentHeight>scroll.height+1 ? ScrollBar.AsNeeded: ScrollBar.AlwaysOff}
        Column {
            id: body
            width: scroll.width-32; x:16; y:14; spacing:panel.account.trend?.days ? 7 : 11
            RowLayout {
                width: parent.width; height:28; spacing:7
                ToolButton {
                    visible: !!panel.info.icon
                    Layout.preferredWidth:22; Layout.preferredHeight:22
                    padding:0; focusPolicy:Qt.NoFocus
                    icon.source:panel.info.icon || "";icon.color:panel.ink;icon.width:22;icon.height:22
                    background:null
                }
                LabelText { text:"Codex"; font.pixelSize:17; font.weight:Font.DemiBold }
                LabelText {
                    text:(panel.info.total || 0)+panel.t(" 个任务运行中"," active tasks")
                    color:panel.muted; font.pixelSize:12
                }
                Item { Layout.fillWidth:true }
                ControlButton {
                    objectName:"codexRefreshButton"
                    enabled: !!panel.service && !panel.info.checking
                    text:panel.info.checking?panel.t("查询中…","Checking…"):panel.t("刷新额度","Refresh limits")
                    onClicked: if(!panel.service.refresh())panel.feedback(panel.t("请稍后刷新","Try again shortly"))
                }
                ControlButton {
                    objectName:"codexClose"; glyph:true; text:"×"; Accessible.name:panel.t("关闭","Close")
                    onClicked:panel.barState.closePanel()
                }
            }
            Row {
                width: parent.width; spacing:6
                visible: panel.profiles.length>0
                Repeater {
                    model: panel.profiles.length
                    Rectangle {
                        id: tab
                        required property int index
                        readonly property var profile:panel.profiles[index] || ({})
                        readonly property bool selected:panel.activeIndex===index
                        objectName:"codexTab_"+index
                        width: (body.width-6*(panel.profiles.length-1))/Math.max(1,panel.profiles.length)
                        height:36; radius:9
                        color: panel.tint(selected?panel.accent:panel.ink,selected?.105:tabMouse.containsMouse?.08:.04)
                        border.width:1; border.color:selected?panel.tint(panel.accent,.24):"transparent"
                        Accessible.role: Accessible.Button
                        Accessible.name:profile.alias || ""
                        Accessible.onPressAction:panel.pickAccount(index)
                        RowLayout { anchors.fill:parent; anchors.leftMargin:10;anchors.rightMargin:10;spacing:6
                            Indicator {phase:tab.profile.phase || ""}
                            LabelText {
                                text:tab.profile.alias || ""; Layout.fillWidth:true; Layout.minimumWidth:0
                                font.weight:tab.selected?Font.DemiBold:Font.Medium
                            }
                            LabelText {
                                Layout.maximumWidth:80; font.pixelSize:11
                                text:tab.profile.status || "—"; color:tab.selected?panel.accent:panel.muted
                            }
                        }
                        MouseArea {id:tabMouse;anchors.fill:parent;hoverEnabled:true;cursorShape:Qt.PointingHandCursor;onClicked:panel.pickAccount(tab.index)}
                    }
                }
            }
            LabelText {
                width:parent.width; visible:!panel.profiles.length
                text:panel.t("正在查找本机 Codex 会话…","Looking for local Codex sessions…")
                color:panel.muted
            }
            RowLayout {
                width:parent.width;height:20;spacing:7
                LabelText {
                    objectName:"codexIdentity"
                    Layout.fillWidth:true;Layout.minimumWidth:0; font.weight:Font.Medium
                    text:panel.account.identity || "—"
                }
                LabelText { text:panel.account.plan || ""; color:panel.accent; font.weight:Font.DemiBold; font.pixelSize:11 }
                LabelText {
                    text:panel.jobs.length>1 ? (panel.jobIndex+1)+" / "+panel.jobs.length :
                        panel.job.running ? panel.t("当前任务","Current task") : panel.t("上次任务","Last task")
                    color:panel.muted;font.pixelSize:12
                }
                ControlButton {
                    objectName:"codexNextJob"; visible:panel.jobs.length>1
                    text:panel.t("切换任务","Next task");implicitHeight:22
                    onClicked:panel.chosenKey=panel.jobs[(panel.jobIndex+1)%panel.jobs.length].key
                }
            }
            Rectangle {
                width:parent.width; height:118; radius:11
                color:panel.dark?"#303b4e":"#f1f5fa"
                border.width:1;border.color:panel.tint(panel.ink,.065)
                Column {
                    x:12;y:9;width:parent.width-24;spacing:5
                    RowLayout {
                        width:parent.width;height:26;spacing:8
                        Indicator {phase:panel.job.phase || "unknown"}
                        LabelText {
                            objectName:"codexTaskStatus"; Layout.fillWidth:true; font.pixelSize:16; font.weight:Font.DemiBold
                            text:panel.job.status || panel.account.status || "—";color:panel.current
                        }
                        LabelText {font.pixelSize:11;color:panel.muted;text:panel.job.running?panel.t("已用","Elapsed"):panel.t("耗时","Duration")}
                        LabelText {
                            objectName:"codexDuration";font.pixelSize:19;font.weight:Font.DemiBold
                            font.features:{"tnum":1};text:panel.job.elapsed || "—"
                        }
                    }
                    LabelText {
                        width:parent.width; height:18;font.weight:Font.Medium
                        text:[panel.job.client,panel.job.model,panel.job.effort,panel.job.version?("v"+panel.job.version):""].filter(v=>!!v).join("   ·   ") || "—"
                    }
                    RowLayout {
                        width:parent.width;height:18;spacing:5
                        LabelText {font.pixelSize:12;color:panel.muted;text:panel.t("最近活动","Last event")}
                        LabelText {
                            objectName:"codexEvent";Layout.fillWidth:true;Layout.minimumWidth:0;font.pixelSize:12
                            text:(panel.job.lastEvent || "—")+"   "+(panel.job.lastTime || "")
                        }
                        LabelText {font.pixelSize:12;color:panel.muted;text:panel.job.age && panel.job.age!=="—"?panel.job.age+panel.t(" 前"," ago"):""}
                    }
                    RowLayout {
                        width:parent.width; height:20;spacing:9
                        LabelText {font.pixelSize:12;color:panel.muted;text:panel.t("工具 ","Tools ")+(panel.job.tools || "—")}
                        LabelText {font.pixelSize:12;color:panel.muted;text:panel.t("回复 ","Replies ")+(panel.job.replies || "—")}
                        Item { Layout.fillWidth:true }
                        LabelText {font.pixelSize:12;color:panel.muted;text:panel.t("开始 ","Start ")+(panel.job.started || "—")}
                    }
                }
            }
            Column {
                width:parent.width;spacing:6
                RowLayout {
                    width:parent.width; height:16; spacing:6
                    LabelText {font.pixelSize:12;text:panel.t("近 ","Last ")+panel.outcomes.length+panel.t(" 轮"," turns");font.weight:Font.DemiBold}
                    Row {
                        spacing:3
                        Repeater {
                            model:panel.outcomes.length
                            Rectangle {
                                required property int index
                                height:10;width:6;radius:2;color:panel.tone(panel.outcomes[index])
                            }
                        }
                    }
                    Item { Layout.fillWidth:true }
                    LabelText {font.pixelSize:12;color:panel.muted; text:panel.t("完成耗时中位数  ","Median  ")+(panel.account.median || "—")}
                }
                LabelText {
                    width:parent.width; height:15;font.pixelSize:12;color:panel.muted
                    text:panel.t("完成 ","Done ")+(panel.account.complete || 0)+"    "+panel.t("失败 ","Failed ")+(panel.account.failures || 0)
                        +"    "+panel.t("中断 ","Stopped ")+(panel.account.interrupted || 0)
                        +"      ·      "+panel.t("会话累计 ","Session ")+(panel.job.tokens || "—")+" tokens"
                }
            }
            Rectangle {width:parent.width;height:1;color:panel.track}
            Row {
                width:parent.width; spacing:14
                Quota {width:panel.account.five>=0?(parent.width-14)/2:parent.width;heading:panel.t("本周剩余","Week left");value:panel.account.weekly ?? -1;resetAt:panel.account.weeklyReset || "—"}
                Quota {visible:panel.account.five>=0;width:(parent.width-14)/2;heading:panel.t("5 小时剩余","5h left");value:panel.account.five ?? -1;resetAt:panel.account.fiveReset || "—"}
            }
            Column {
                width:parent.width;spacing:6
                readonly property var trend:panel.account.trend || ({})
                visible:!!trend.days && !panel.account.stale
                objectName:"quotaTrend"
                LabelText {
                    width:parent.width;font.pixelSize:11;color:panel.muted
                    text:panel.t("本次运行 · 每日观察到的周额度消耗（百分点）","This session · Observed weekly usage by day (pp)")
                }
                Row {
                    width:parent.width
                    Repeater {
                        model:parent.parent.trend.days || []
                        Column {
                            required property var modelData
                            width:parent.width/7;spacing:2
                            LabelText {width:parent.width;text:modelData.label;font.pixelSize:11;color:panel.muted}
                            LabelText {width:parent.width;text:Number.isFinite(modelData.used)?modelData.used:"—";font.pixelSize:12;font.weight:Font.Medium}
                        }
                    }
                }
                LabelText {
                    width:parent.width;font.pixelSize:12
                    text:panel.account.weekly===0?panel.t("本周额度已用完","Weekly limit reached"):
                         parent.trend.forecast==="reset"?panel.t("按近期用量，预计可用到重置","At this pace, quota should last until reset"):
                         parent.trend.forecast?panel.t("按近期用量，预计用完 ","Estimated exhaustion at current pace  ")+parent.trend.forecast:
                         panel.t("估算中 · 需至少 1 小时及 2 个百分点的变化","Estimate needs ≥1 hour and a drop of ≥2 pp")
                }
            }
            RowLayout {
                width:parent.width; height:27; spacing:6
                ControlButton {
                    objectName:"codexCopyId";enabled:!!panel.job.brief
                    text:panel.t("复制会话号","Copy ID");onClicked:panel.copy(false)
                }
                ControlButton {
                    objectName:"codexCopyReport";enabled:!!panel.job.brief;highlight:true
                    text:panel.t("复制排查摘要","Copy summary");onClicked:panel.copy(true)
                }
                LabelText {
                    Layout.fillWidth:true; Layout.minimumWidth:0
                    horizontalAlignment:Text.AlignRight; font.pixelSize:11
                    color:panel.notice?panel.accent:panel.muted
                    text: panel.notice || (panel.account.stale ? panel.t("额度更新失败","Limits stale") :
                          (panel.account.checked && panel.account.checked!=="—"?panel.t("额度更新于 ","Checked ")+panel.account.checked:panel.t("暂无额度数据","No quota data")))
                }
            }
            LabelText {
                width:parent.width;font.pixelSize:11;color:panel.muted
                text:(panel.barState.pinned?panel.t("已固定","Pinned"):panel.t("点击顶栏固定","Click bar to pin"))+"    ·    "+
                    panel.t("摘要含账号和会话编号，不含对话内容","Summary includes account and IDs, never chat text")
            }
        }
    }
}
