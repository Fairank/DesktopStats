import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ScrollView {
    id:root
    objectName:"codexWorkspace"
    readonly property bool en:stats.language==="en"
    readonly property var service:stats.codexService
    readonly property var info:service ? (service.content.ai || {}) : ({})
    readonly property var profiles:info.accounts || []
    readonly property bool configured:!!stats.saved.top_bar.ai_status
    property bool requested:false
    readonly property bool reading:configured || requested
    property int selected:-1
    property string selectedTask:""
    readonly property int accountIndex:selected>=0 && selected<profiles.length?selected:info.focus || 0
    readonly property var account:profiles[accountIndex] || ({})
    readonly property var jobs:account.jobs || []
    readonly property var job:jobs.find(entry=>entry.key===selectedTask) || jobs[0] || ({})
    readonly property var trend:account.trend || ({})
    readonly property bool narrow:availableWidth<730
    readonly property int inset:narrow?14:20
    property string notice:""
    readonly property int profileCount:profiles.length
    function tr(zh,english){return en?english:zh}
    function tone(phase) {
        if(["active","completed"].includes(phase))return ui.positive
        if(["retry","overload","waiting"].includes(phase))return ui.dark?"#fac47e":"#ac5d0c"
        if(phase==="failed")return ui.danger
        return ui.muted
    }
    function tell(message){notice=message;noticeTimer.restart()}
    function copy(report) {
        const done=service.copySession(accountIndex,job.key || "",report)
        tell(!done?tr("任务已更新，请重试","Task changed. Try again"):
             report?tr("已复制排查摘要","Summary copied"):tr("已复制会话编号","Session ID copied"))
    }
    onReadingChanged:stats.setCodexPanelActive(reading)
    Component.onCompleted:stats.setCodexPanelActive(reading)
    Component.onDestruction:if(stats)stats.setCodexPanelActive(false)
    onAccountIndexChanged:{selectedTask="";notice=""}
    contentWidth:availableWidth;contentHeight:body.y+body.implicitHeight+24
    clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
    Theme {id:ui}
    Timer {id:noticeTimer;interval:2500;onTriggered:root.notice=""}

    component Caption: Text {
        font.family:ui.fontFamily;font.pixelSize:12;color:ui.secondary
        verticalAlignment:Text.AlignVCenter;textFormat:Text.PlainText
        elide:Text.ElideRight;maximumLineCount:1
    }
    component Section: Rectangle {
        Layout.fillWidth:true
        radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
    }
    component Meter: ColumnLayout {
        id:meter
        property string label:""
        property int remaining:-1
        property string resetAt:""
        property bool stale:false
        spacing:6
        RowLayout {
            Layout.fillWidth:true;spacing:6
            Caption {text:meter.label}
            Caption {
                color:ui.ink;font.family:ui.numberFont;font.pixelSize:accountGrid.slim?17:19
                font.features:({"tnum":1});font.weight:Font.DemiBold
                text:meter.remaining<0?"—":meter.remaining+"%"
            }
            Caption {
                Layout.fillWidth:true;Layout.minimumWidth:0;horizontalAlignment:Text.AlignRight;font.pixelSize:accountGrid.slim?11:12
                text:meter.stale?root.tr("上次读数","Last known"):
                    meter.resetAt && meter.resetAt!=="—"?root.tr("重置 ","Reset ")+meter.resetAt:""
                HoverHandler {id:resetHover}
                ToolTip.visible:truncated && resetHover.hovered;ToolTip.text:text;ToolTip.delay:450
            }
        }
        Rectangle {
            Layout.fillWidth:true;implicitHeight:5;radius:3;color:ui.line
            Rectangle {height:parent.height;radius:3;color:meter.stale?ui.muted:ui.accent
                width:parent.width*Math.max(0,Math.min(100,meter.remaining))/100}
        }
    }

    ColumnLayout {
        id:body
        width:Math.min(1000,root.availableWidth-(root.narrow?40:80))
        x:Math.round((root.availableWidth-width)/2);y:root.narrow?18:24;spacing:root.narrow?14:18
        RowLayout {
            Layout.fillWidth:true;Layout.preferredHeight:36;spacing:10
            Caption {text:"Codex";font.pixelSize:ui.pageTitle;font.weight:Font.DemiBold;color:ui.ink}
            Caption {
                Layout.fillWidth:true;Layout.minimumWidth:0;Layout.leftMargin:6
                text:root.profiles.length?root.profiles.length+root.tr(" 个账号  ·  ",root.profiles.length===1?" account  ·  ":" accounts  ·  ")
                    +(root.info.total || 0)+root.tr(" 个任务运行中",root.info.total===1?" active task":" active tasks"):
                    root.tr("本机账号、任务和额度","Local profiles, tasks and limits")
            }
            ActionButton {
                objectName:"workspaceQuotaRefresh";visible:root.reading && root.info.enabled===true
                text:root.info.checking?root.tr("查询中…","Checking…"):root.tr("刷新额度","Refresh limits")
                quiet:true;flat:true;enabled:!root.info.checking
                onClicked:if(!root.service.refresh())root.tell(root.tr("请稍后再刷新","Try again shortly"))
            }
        }
        Section {
            visible:!root.profiles.length;implicitHeight:emptyBody.implicitHeight+56
            ColumnLayout {
                id:emptyBody;anchors.centerIn:parent;width:parent.width-52;spacing:12
                Caption {Layout.fillWidth:true;color:ui.ink;font.pixelSize:16;font.weight:Font.DemiBold
                    text:!root.reading?root.tr("在主面板查看 Codex","View Codex in Desktop Stats"):
                        root.info.checking?root.tr("正在读取本机账号…","Checking local profiles…"):root.tr("未找到可用的本机会话","No local sessions found")}
                Caption {Layout.fillWidth:true;wrapMode:Text.WordWrap;maximumLineCount:4
                    text:root.reading?root.tr("请确认 Codex 已登录并在本机使用过。","Sign in and start a local Codex session."):
                        root.tr("使用本机 Codex 状态和 CLI 额度查询。离开此页即停止临时读取，不需要打开顶栏。","Uses local status and CLI limits while this page is open. The bar can stay off.")}
                ActionButton {objectName:"enableCodexPage";visible:!root.reading;accent:true
                    text:root.tr("仅在本页读取","Read on this page");onClicked:root.requested=true}
            }
        }

        GridLayout {
            id:accountGrid;Layout.fillWidth:true;columns:body.width<456?1:2;columnSpacing:root.narrow?10:14;rowSpacing:10
            readonly property bool slim:body.width<680 && columns===2 && root.profiles.length>1
            visible:root.profiles.length>0
            Repeater {
                model:root.profiles.length
                AbstractButton {
                    id:tile
                    PressFeedback {id:tilePress;targetButton:tile}
                    required property int index
                    readonly property var profile:root.profiles[index] || ({})
                    readonly property bool current:index===root.accountIndex
                    objectName:"codexProfile_"+index
                    Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0
                    Layout.columnSpan:root.profiles.length===1?accountGrid.columns:1
                    Layout.preferredHeight:accountBody.implicitHeight+(accountGrid.slim?26:36);Layout.fillHeight:true;Layout.alignment:Qt.AlignTop
                    Accessible.name:[profile.identity || profile.alias || "Codex",profile.status].join(" ")
                    Accessible.selected:current
                    ToolTip.visible:hovered && (accountGrid.slim || identityText.truncated);ToolTip.delay:500
                    ToolTip.text:Accessible.name+"  ·  "+root.tr("额度更新于 ","Checked ")+(profile.checked || "—")
                    focusPolicy:Qt.StrongFocus;hoverEnabled:true;padding:0
                    background:Rectangle {
                        scale:tilePress.factor;radius:ui.panelRadius;color:tile.current?ui.cardSelected:ui.card
                        Behavior on color {enabled:ui.motionAllowed;ColorAnimation {duration:135}}
                        border.width:tile.visualFocus?2:1
                        border.color:tile.visualFocus?ui.accent:tile.current?ui.selectedLine:ui.panelLine
                        Rectangle {
                            anchors.fill:parent;radius:parent.radius
                            color:tile.down?ui.pressed:tile.hovered?ui.hover:"transparent"
                            Behavior on color {enabled:ui.motionAllowed;ColorAnimation {duration:110}}
                        }
                    }
                    onClicked:root.selected=index
                    contentItem:Item {
                        scale:tilePress.factor
                        ColumnLayout {
                            id:accountBody
                            anchors.horizontalCenter:parent.horizontalCenter;y:accountGrid.slim?13:18
                            width:parent.width-(accountGrid.slim?24:2*root.inset);spacing:accountGrid.slim?7:9
                            RowLayout {
                                Layout.fillWidth:true;spacing:8
                                Caption {id:identityText;Layout.fillWidth:true;Layout.minimumWidth:0;font.weight:Font.DemiBold;font.pixelSize:accountGrid.slim?12:14;color:ui.ink;elide:Text.ElideMiddle
                                    text:tile.profile.identity || tile.profile.alias || "—"}
                                Caption {text:tile.profile.plan || "";font.family:ui.numberFont;font.weight:Font.DemiBold;color:ui.secondary;font.pixelSize:12}
                                Icon {visible:tile.current;implicitWidth:16;implicitHeight:16;ink:ui.accent;name:"check"}
                            }
                            RowLayout {
                                Layout.fillWidth:true;spacing:7
                                Rectangle {width:6;height:6;radius:3;color:root.tone(tile.profile.phase)}
                                Caption {Layout.fillWidth:true;Layout.minimumWidth:0
                                    text:[tile.profile.status,tile.profile.model].filter(v=>!!v).join("  ·  ")}
                                Caption {font.pixelSize:accountGrid.slim?11:12;text:tile.profile.checked && tile.profile.checked!=="—"?(accountGrid.slim?"":root.tr("额度更新于 ","Checked "))+tile.profile.checked:""}
                            }
                            Meter {Layout.fillWidth:true;label:root.tr("本周剩余","Week left")
                                remaining:tile.profile.weekly ?? -1;resetAt:tile.profile.weeklyReset || "";stale:!!tile.profile.stale}
                            Meter {Layout.fillWidth:true;visible:tile.profile.five>=0;label:root.tr("5 小时剩余","5 hours left")
                                remaining:tile.profile.five ?? -1;resetAt:tile.profile.fiveReset || "";stale:!!tile.profile.stale}
                        }
                    }
                }
            }
        }
        Section {
            visible:root.profiles.length>0
            implicitHeight:jobBody.implicitHeight+2*root.inset
            ColumnLayout {
                id:jobBody;anchors.centerIn:parent;width:parent.width-2*root.inset;spacing:root.narrow?12:16
                RowLayout {
                    Layout.fillWidth:true;spacing:10
                    Caption {color:ui.ink;font.pixelSize:16;font.weight:Font.DemiBold;text:root.tr("任务详情","Task details")}
                    Caption {
                        Layout.fillWidth:true;Layout.minimumWidth:0;text:root.account.alias || "—"
                        HoverHandler {id:aliasHover}
                        ToolTip.visible:truncated && aliasHover.hovered;ToolTip.text:text;ToolTip.delay:450
                    }
                    Choice {
                        objectName:"workspaceTaskChoice";visible:root.jobs.length>1;Layout.preferredWidth:Math.min(300,jobBody.width*.55)
                        Accessible.name:root.tr("切换任务","Switch task")
                        model:root.jobs.map((entry,n)=>({id:entry.key,label:[n+1,entry.client,entry.model,entry.lastTime].filter(v=>!!v).join("  ·  ")}))
                        value:root.job.key || "";onPicked:key=>root.selectedTask=key
                    }
                }
                Item {
                    objectName:"jobActivityBand"
                    Layout.fillWidth:true;implicitHeight:activityRow.implicitHeight
                    RowLayout {
                        id:activityRow;anchors.fill:parent;spacing:12
                        ColumnLayout {
                            Layout.fillWidth:true;Layout.minimumWidth:0;spacing:6
                            RowLayout {
                                Layout.fillWidth:true;spacing:8
                                Rectangle {width:7;height:7;radius:4;color:root.tone(root.job.phase || root.account.phase)}
                                Caption {
                                    objectName:"workspaceJobStatus";font.pixelSize:15;font.weight:Font.DemiBold
                                    color:ui.ink
                                    text:root.job.status || root.account.status || root.tr("暂无任务","No task")
                                }
                                Caption {
                                    Layout.fillWidth:true;Layout.minimumWidth:0
                                    text:[root.job.client,root.job.model,root.job.effort,root.job.version?"v"+root.job.version:""].filter(v=>!!v).join("  ·  ")
                                    HoverHandler {id:modelHover}
                                    ToolTip.visible:truncated && modelHover.hovered;ToolTip.text:text;ToolTip.delay:400
                                }
                            }
                            Caption {
                                Layout.fillWidth:true;Layout.minimumWidth:0
                                text:!root.jobs.length?root.tr("暂无会话活动","No recent session activity"):
                                    root.tr("最近活动  ","Last event  ")+[root.job.lastEvent,root.job.lastTime,
                                    root.job.age && root.job.age!=="—"?root.job.age+root.tr(" 前"," ago"):""].filter(v=>!!v).join("  ·  ")
                                HoverHandler {id:eventHover}
                                ToolTip.visible:truncated && eventHover.hovered;ToolTip.text:text;ToolTip.delay:400
                            }
                        }
                        ColumnLayout {
                            visible:root.jobs.length>0;spacing:0
                            Caption {Layout.alignment:Qt.AlignRight;text:root.job.running?root.tr("已运行","Elapsed"):root.tr("耗时","Duration")}
                            Caption {Layout.alignment:Qt.AlignRight;text:root.job.elapsed || "—";color:ui.ink
                                font.family:ui.numberFont;font.features:({"tnum":1});font.weight:Font.DemiBold;font.pixelSize:root.narrow?23:26}
                        }
                    }
                }
                GridLayout {
                    id:jobMetrics;visible:root.jobs.length>0
                    Layout.fillWidth:true;columns:width<452?2:4;columnSpacing:0;rowSpacing:10
                    Repeater {
                        model:4
                        Item {
                            id:field
                            required property int index
                            readonly property bool divider:index%jobMetrics.columns!==0
                            Layout.preferredWidth:1;Layout.fillWidth:true;Layout.minimumWidth:0
                            implicitHeight:44
                            Rectangle {visible:field.divider;width:1;y:2;height:parent.height-6;color:ui.line}
                            Column {
                                x:field.divider?(root.narrow?12:20):0;width:parent.width-x-4;spacing:3
                                Caption {width:parent.width;text:(root.en?["Tool calls","Replies","Session tokens","Started"]:
                                    ["工具调用","回复次数","会话累计 Token","开始时间"])[field.index]}
                                Caption {width:parent.width;height:24
                                    text:[root.job.tools,root.job.replies,root.job.tokens,root.job.started][field.index] ?? "—"
                                    font.family:ui.numberFont;font.features:({"tnum":1})
                                    font.pixelSize:field.index===3?(root.narrow?13:15):19;color:ui.ink;font.weight:Font.DemiBold
                                    HoverHandler {id:metricHover}
                                    ToolTip.visible:truncated && metricHover.hovered;ToolTip.text:text;ToolTip.delay:400}
                            }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth:true;spacing:root.narrow?10:18
                    visible:(root.account.outcomes || []).length>0
                    Caption {text:root.tr("近 ","Last ")+(root.account.outcomes || []).length+root.tr(" 轮"," turns")}
                    Repeater {
                        model:3
                        Row {
                            required property int index
                            spacing:6
                            Rectangle {
                                anchors.verticalCenter:parent.verticalCenter
                                width:6;height:6;radius:3;color:[ui.positive,ui.danger,ui.secondary][parent.index]
                            }
                            Caption {color:ui.ink;text:(root.en?["Done","Failed","Stopped"]:["完成","失败","中断"])[parent.index]
                                +"  "+([root.account.complete,root.account.failures,root.account.interrupted][parent.index] || 0)}
                        }
                    }
                    Caption {
                        Layout.fillWidth:true;Layout.minimumWidth:0;horizontalAlignment:Text.AlignRight
                        text:root.tr("完成耗时中位数  ","Median duration  ")+(root.account.median || "—")
                    }
                }
                RowLayout {
                    Layout.fillWidth:true;spacing:4;visible:root.jobs.length>0
                    Caption {
                        Layout.fillWidth:true;Layout.minimumWidth:0;color:root.notice?ui.accent:ui.muted
                        text:root.notice || root.tr("摘要包含账号和会话编号","Includes account and session IDs")
                        wrapMode:Text.WordWrap;maximumLineCount:2
                    }
                    ActionButton {objectName:"workspaceCopyId";quiet:true;flat:true;text:root.tr("复制会话号","Copy ID")
                        enabled:!!root.job.brief;onClicked:root.copy(false)}
                    ActionButton {objectName:"workspaceCopyReport";quiet:true;flat:true;text:root.tr("复制排查摘要","Copy summary")
                        enabled:!!root.job.brief;onClicked:root.copy(true)}
                }
                Rectangle {Layout.fillWidth:true;implicitHeight:1;color:ui.line}
                RowLayout {
                    Layout.fillWidth:true;spacing:12
                    Caption {font.weight:Font.DemiBold;font.pixelSize:16;color:ui.ink;text:root.tr("周额度每日用量","Weekly usage by day")}
                    Caption {
                        Layout.fillWidth:true;Layout.minimumWidth:0;horizontalAlignment:Text.AlignRight
                        wrapMode:Text.WordWrap;maximumLineCount:2
                        text:root.tr("本次运行  ·  单位为百分点  ·  — 表示无记录","This run  ·  Percentage points  ·  — No data")
                    }
                }
                RowLayout {
                    Layout.fillWidth:true;visible:!!root.trend.days && !root.account.stale;spacing:root.narrow?8:14
                    Repeater {
                        model:7
                        ColumnLayout {
                            required property int index
                            readonly property var day:(root.trend.days || [])[index] || ({})
                            Layout.fillWidth:true;Layout.minimumWidth:0;Layout.preferredWidth:1;spacing:5
                            Caption {text:parent.day.label || "—";font.pixelSize:12}
                            Rectangle {
                                Layout.fillWidth:true;implicitHeight:4;radius:2;color:ui.line
                                Rectangle {
                                    height:parent.height;radius:2;color:ui.accent
                                    width:parent.width*Math.min(1,(parent.parent.day.used || 0)/Math.max(1,...(root.trend.days || []).map(d=>d.used || 0)))
                                }
                            }
                            Caption {text:Number.isFinite(parent.day.used)?parent.day.used:"—";color:Number.isFinite(parent.day.used)?ui.ink:ui.secondary;font.family:ui.numberFont;font.pixelSize:15;font.weight:Font.DemiBold}
                        }
                    }
                }
                Caption {Layout.fillWidth:true;wrapMode:Text.WordWrap;maximumLineCount:3
                    text:root.account.stale?root.tr("额度更新失败，稍后可手动刷新。","Limits are stale. Refresh to check again."):
                         !root.trend.days?root.tr("等待同一周期的周额度及重置时间。","Waiting for weekly limits and reset time."):
                         root.account.weekly===0?root.tr("本周额度已用完","Weekly limit reached"):
                         root.trend.forecast==="reset"?root.tr("按近期用量，预计可用到重置","At this pace, quota should last until reset"):
                         root.trend.forecast?root.tr("按近期用量，预计用完 ","Estimated exhaustion at current pace  ")+root.trend.forecast:
                         root.tr("正在积累读数，估算需要至少 1 小时和 2 个百分点的降幅。","An estimate needs at least an hour and a drop of two percentage points.")}
            }
        }
    }
}
