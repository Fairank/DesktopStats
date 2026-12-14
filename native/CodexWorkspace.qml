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
    readonly property bool narrow:availableWidth<790
    property string notice:""
    readonly property int profileCount:profiles.length
    function tr(zh,english){return en?english:zh}
    function tone(phase) {
        if(["active","completed"].includes(phase))return ui.dark?"#65c5ac":"#16866b"
        if(["retry","overload","waiting"].includes(phase))return ui.dark?"#fac47e":"#ac5d0c"
        if(phase==="failed")return ui.dark?"#ff9787":"#bd4438"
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
    contentWidth:availableWidth;contentHeight:body.implicitHeight+48
    clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
    Theme {id:ui}
    Timer {id:noticeTimer;interval:2500;onTriggered:root.notice=""}

    component Caption: Text {
        font.family:ui.fontFamily;font.pixelSize:12;color:ui.muted
        verticalAlignment:Text.AlignVCenter;textFormat:Text.PlainText
        elide:Text.ElideRight;maximumLineCount:1
    }
    component Meter: ColumnLayout {
        property string label:""
        property int remaining:-1
        property string resetAt:""
        property bool stale:false
        spacing:5
        RowLayout {
            Layout.fillWidth:true;spacing:6
            Caption {text:parent.parent.label}
            Caption {color:ui.ink;font.weight:Font.DemiBold;text:parent.parent.remaining<0?"—":parent.parent.remaining+"%"}
            Caption {
                Layout.fillWidth:true;horizontalAlignment:Text.AlignRight;font.pixelSize:11
                text:parent.parent.stale?root.tr("上次读数","Last known"):
                    parent.parent.resetAt && parent.parent.resetAt!=="—"?root.tr("重置 ","Reset ")+parent.parent.resetAt:""
            }
        }
        Rectangle {
            Layout.fillWidth:true;implicitHeight:5;radius:3;color:ui.line
            Rectangle {height:parent.height;radius:3;color:parent.parent.stale?ui.muted:ui.accent
                width:parent.width*Math.max(0,Math.min(100,parent.parent.remaining))/100}
        }
    }

    ColumnLayout {
        id:body
        width:Math.min(1000,root.availableWidth-(root.narrow?38:56))
        x:Math.round((root.availableWidth-width)/2);y:24;spacing:14
        RowLayout {
            Layout.fillWidth:true;spacing:10
            ToolButton {
                visible:!!root.info.icon;Layout.preferredHeight:28;Layout.preferredWidth:28
                padding:0;focusPolicy:Qt.NoFocus;enabled:false;opacity:1;background:null
                icon.source:root.info.icon || "";icon.color:ui.ink;icon.width:26;icon.height:26
            }
            ColumnLayout {
                Layout.fillWidth:true;spacing:4
                Caption {text:"Codex";font.pixelSize:23;font.weight:Font.DemiBold;color:ui.ink}
                Caption {Layout.fillWidth:true
                    text:root.profiles.length?root.profiles.length+root.tr(" 个账号  ·  "," accounts  ·  ")+(root.info.total || 0)+root.tr(" 个任务运行中"," active tasks"):
                        root.tr("本机账号、任务和额度","Local profiles, tasks and limits")}
            }
            ActionButton {
                objectName:"workspaceQuotaRefresh";visible:root.reading && root.info.enabled===true
                text:root.info.checking?root.tr("查询中…","Checking…"):root.tr("刷新额度","Refresh limits")
                quiet:true;enabled:!root.info.checking
                onClicked:if(!root.service.refresh())root.tell(root.tr("请稍后再刷新","Try again shortly"))
            }
        }
        Rectangle {
            Layout.fillWidth:true;visible:!root.profiles.length
            radius:12;color:ui.card;border.color:ui.line;implicitHeight:emptyBody.implicitHeight+56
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
            Layout.fillWidth:true;columns:root.narrow?1:2;columnSpacing:12;rowSpacing:10
            visible:root.profiles.length>0
            Repeater {
                model:root.profiles.length
                AbstractButton {
                    id:tile
                    required property int index
                    readonly property var profile:root.profiles[index] || ({})
                    readonly property bool current:index===root.accountIndex
                    objectName:"codexProfile_"+index
                    Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0
                    Layout.columnSpan:root.profiles.length===1 && !root.narrow?2:1
                    Layout.preferredHeight:accountBody.implicitHeight+30
                    Accessible.name:profile.identity || profile.alias || "Codex"
                    focusPolicy:Qt.StrongFocus;hoverEnabled:true;padding:0
                    background:Rectangle {radius:12;color:tile.current?ui.cardSelected:tile.hovered?ui.cardHover:ui.card
                        border.width:tile.activeFocus?2:1;border.color:tile.current || tile.activeFocus?ui.accent:ui.line}
                    onClicked:root.selected=index
                    contentItem:Item {
                        ColumnLayout {
                            id:accountBody
                            anchors.centerIn:parent;width:parent.width-32;spacing:10
                            RowLayout {
                                Layout.fillWidth:true;spacing:8
                                Rectangle {width:8;height:8;radius:4;color:root.tone(tile.profile.phase)}
                                Caption {Layout.fillWidth:true;Layout.minimumWidth:0;font.weight:Font.DemiBold;font.pixelSize:14;color:ui.ink
                                    text:tile.profile.identity || tile.profile.alias || "—"}
                                Caption {text:tile.profile.plan || "";font.weight:Font.DemiBold;color:ui.accent;font.pixelSize:11}
                            }
                            RowLayout {
                                Layout.fillWidth:true
                                Caption {Layout.fillWidth:true;color:root.tone(tile.profile.phase)
                                    text:[tile.profile.status,tile.profile.model].filter(v=>!!v).join("  ·  ")}
                                Caption {font.pixelSize:11;text:tile.profile.checked && tile.profile.checked!=="—"?root.tr("额度更新于 ","Checked ")+tile.profile.checked:""}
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
        Rectangle {
            Layout.fillWidth:true;visible:root.profiles.length>0;radius:12;color:ui.card;border.color:ui.line
            implicitHeight:jobBody.implicitHeight+30
            ColumnLayout {
                id:jobBody;anchors.centerIn:parent;width:parent.width-32;spacing:12
                RowLayout {
                    Layout.fillWidth:true
                    Caption {Layout.fillWidth:true;color:ui.ink;font.pixelSize:15;font.weight:Font.DemiBold
                        text:root.tr("任务详情","Task details")+"  ·  "+(root.account.alias || "—")}
                    Choice {
                        objectName:"workspaceTaskChoice";visible:root.jobs.length>1;Layout.preferredWidth:Math.min(325,jobBody.width*.6)
                        model:root.jobs.map((entry,n)=>({id:entry.key,label:[n+1,entry.client,entry.model,entry.lastTime].filter(v=>!!v).join("  ·  ")}))
                        value:root.job.key || "";onPicked:key=>root.selectedTask=key
                    }
                }
                RowLayout {
                    Layout.fillWidth:true;spacing:10
                    Rectangle {width:8;height:8;radius:4;color:root.tone(root.job.phase || root.account.phase)}
                    Caption {objectName:"workspaceJobStatus";font.pixelSize:16;font.weight:Font.DemiBold;color:root.tone(root.job.phase || root.account.phase)
                        text:root.job.status || root.account.status || "—"}
                    Caption {Layout.fillWidth:true;Layout.minimumWidth:0;text:[root.job.client,root.job.model,root.job.effort,root.job.version?"v"+root.job.version:""].filter(v=>!!v).join("  ·  ")}
                    Caption {text:root.job.running?root.tr("已用","Elapsed"):root.tr("耗时","Duration")}
                    Caption {text:root.job.elapsed || "—";color:ui.ink;font.weight:Font.DemiBold;font.pixelSize:20}
                }
                Caption {Layout.fillWidth:true;text:root.tr("最近活动  ","Last event  ")+[root.job.lastEvent,root.job.lastTime,
                    root.job.age && root.job.age!=="—"?root.job.age+root.tr(" 前"," ago"):""].filter(v=>!!v).join("  ·  ")}
                Rectangle {Layout.fillWidth:true;implicitHeight:1;color:ui.line}
                GridLayout {
                    Layout.fillWidth:true;columns:root.narrow?2:4;columnSpacing:14;rowSpacing:10
                    Repeater {
                        model:4
                        ColumnLayout {
                            required property int index
                            Layout.preferredWidth:1;Layout.fillWidth:true;Layout.minimumWidth:0;spacing:4
                            Caption {Layout.fillWidth:true;text:(root.en?["Tool calls","Replies","Session tokens","Started"]:
                                ["工具调用","回复次数","会话累计 tokens","开始时间"])[parent.index]}
                            Caption {Layout.fillWidth:true;text:[root.job.tools,root.job.replies,root.job.tokens,root.job.started][parent.index] || "—"
                                font.pixelSize:15;color:ui.ink;font.weight:Font.Medium}
                        }
                    }
                }
                Caption {Layout.fillWidth:true
                    text:root.tr("近 ","Last ")+(root.account.outcomes || []).length+root.tr(" 轮    完成 "," turns    Done ")+(root.account.complete || 0)
                       +root.tr("    失败 ","    Failed ")+(root.account.failures || 0)+root.tr("    中断 ","    Stopped ")+(root.account.interrupted || 0)
                       +root.tr("    完成耗时中位数  ","    Median  ")+(root.account.median || "—")}
                RowLayout {
                    Layout.fillWidth:true;spacing:8
                    ActionButton {objectName:"workspaceCopyId";quiet:true;text:root.tr("复制会话号","Copy ID")
                        enabled:!!root.job.brief;onClicked:root.copy(false)}
                    ActionButton {objectName:"workspaceCopyReport";quiet:true;text:root.tr("复制排查摘要","Copy summary")
                        enabled:!!root.job.brief;onClicked:root.copy(true)}
                    Caption {Layout.fillWidth:true;Layout.minimumWidth:0;font.pixelSize:11;color:root.notice?ui.accent:ui.muted
                        text:root.notice || root.tr("摘要包含账号和会话编号","Includes account and session IDs")}
                }
            }
        }
        Rectangle {
            Layout.fillWidth:true;visible:root.profiles.length>0;radius:12;color:ui.card;border.color:ui.line
            implicitHeight:usageBody.implicitHeight+30
            ColumnLayout {
                id:usageBody;anchors.centerIn:parent;width:parent.width-32;spacing:10
                Caption {Layout.fillWidth:true;font.weight:Font.DemiBold;font.pixelSize:14;color:ui.ink
                    text:root.tr("本次运行 · 每日观察到的周额度消耗（百分点）","This session · Observed weekly usage by day (pp)")}
                Row {
                    Layout.fillWidth:true;visible:!!root.trend.days && !root.account.stale;spacing:0
                    Repeater {
                        model:7
                        ColumnLayout {
                            required property int index
                            readonly property var day:(root.trend.days || [])[index] || ({})
                            width:parent.width/7;spacing:5
                            Caption {text:parent.day.label || "—";font.pixelSize:11}
                            Rectangle {
                                Layout.fillWidth:true;Layout.rightMargin:10;implicitHeight:4;radius:2;color:ui.line
                                Rectangle {
                                    height:parent.height;radius:2;color:ui.accent
                                    width:parent.width*Math.min(1,(parent.parent.day.used || 0)/Math.max(1,...(root.trend.days || []).map(d=>d.used || 0)))
                                }
                            }
                            Caption {text:Number.isFinite(parent.day.used)?parent.day.used:"—";color:ui.ink;font.pixelSize:14}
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
