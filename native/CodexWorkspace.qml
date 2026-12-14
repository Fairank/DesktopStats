import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ScrollView {
    id:root
    objectName:"codexWorkspace"
    signal goBack()
    signal showBar()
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
    contentWidth:availableWidth;contentHeight:body.implicitHeight+48
    clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
    Theme {id:ui}
    Timer {id:noticeTimer;interval:2500;onTriggered:root.notice=""}

    component Caption: Text {
        font.family:ui.fontFamily;font.pixelSize:12;color:ui.secondary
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
            Caption {color:ui.ink;font.family:ui.numberFont;font.pixelSize:18;font.weight:Font.DemiBold;text:parent.parent.remaining<0?"—":parent.parent.remaining+"%"}
            Caption {
                Layout.fillWidth:true;horizontalAlignment:Text.AlignRight;font.pixelSize:11
                text:parent.parent.stale?root.tr("上次读数","Last known"):
                    parent.parent.resetAt && parent.parent.resetAt!=="—"?root.tr("重置 ","Reset ")+parent.parent.resetAt:""
            }
        }
        Rectangle {
            Layout.fillWidth:true;implicitHeight:6;radius:3;color:ui.line
            Rectangle {height:parent.height;radius:3;color:parent.parent.stale?ui.muted:ui.accent
                width:parent.width*Math.max(0,Math.min(100,parent.parent.remaining))/100}
        }
    }

    property bool sessionOpen:false
    property bool quotaOpen:false
    function percent(profile) {
        return Number.isFinite(profile.weekly) && profile.weekly>=0?profile.weekly+"%":"—"
    }
    component Fold: AbstractButton {
        id:fold
        required property string detail
        required property bool expanded
        Layout.fillWidth:true;implicitHeight:root.narrow?54:62;padding:0
        hoverEnabled:true;focusPolicy:Qt.StrongFocus;Accessible.name:text;Accessible.description:detail
        background:Rectangle {
            radius:8;color:fold.hovered?ui.cardHover:"transparent"
            border.color:fold.visualFocus?ui.accent:"transparent"
        }
        contentItem:RowLayout {
            spacing:12
            Caption {text:fold.text;font.pixelSize:14;font.weight:Font.Medium;color:fold.hovered?ui.accent:ui.ink}
            Caption {Layout.fillWidth:true;Layout.minimumWidth:0;horizontalAlignment:Text.AlignRight;font.pixelSize:12;text:fold.detail}
            Icon {name:fold.expanded?"up":"down";width:16;height:16;ink:ui.secondary}
        }
    }
    component Rule: Rectangle {Layout.fillWidth:true;implicitHeight:1;color:ui.line}
    ColumnLayout {
        id:body
        width:Math.min(976,root.availableWidth-(root.narrow?40:80))
        x:Math.round((root.availableWidth-width)/2);y:root.narrow?22:34;spacing:root.narrow?16:23
        RowLayout {
            Layout.fillWidth:true;spacing:10
            IconButton {
                objectName:"codexBackToOverview";symbol:"chevron";label:root.tr("运行概览","Overview")
                implicitWidth:26;implicitHeight:30;contentItem:Icon {ink:ui.muted;name:"chevron";rotation:180}
                onClicked:root.goBack()
            }
            Caption {text:"Codex";font.pixelSize:ui.pageTitle;font.weight:Font.DemiBold;color:ui.ink}
            Item {Layout.fillWidth:true}
            Caption {visible:!!root.notice;Layout.maximumWidth:body.width*.35;color:ui.accent;text:root.notice}
            ActionButton {
                objectName:"workspaceQuotaRefresh";visible:root.reading && root.info.enabled===true
                text:root.info.checking?root.tr("查询中…","Checking…"):root.tr("刷新额度","Refresh limits")
                quiet:true;enabled:!root.info.checking
                onClicked:if(!root.service.refresh())root.tell(root.tr("请稍后再刷新","Try again shortly"))
            }
            ToolButton {
                id:cdOptions;objectName:"codexOptions";text:"•••";Accessible.name:ui.t("更多")
                implicitWidth:32;implicitHeight:32;focusPolicy:Qt.StrongFocus;hoverEnabled:true
                contentItem:Caption {text:cdOptions.text;horizontalAlignment:Text.AlignHCenter;color:ui.muted}
                background:Rectangle {radius:7;color:cdOptions.hovered?ui.hover:"transparent";border.color:cdOptions.visualFocus?ui.accent:"transparent"}
                onClicked:cdMenu.open()
                Menu {
                    id:cdMenu;x:cdOptions.width-width;y:cdOptions.height+3
                    MenuItem {text:root.tr("复制会话号","Copy ID");enabled:!!root.job.brief;onTriggered:root.copy(false)}
                    MenuSeparator {}
                    MenuItem {text:ui.t("栏设置");onTriggered:root.showBar()}
                }
            }
        }
        Rectangle {
            Layout.fillWidth:true;visible:!root.profiles.length
            radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine;implicitHeight:emptyBody.implicitHeight+56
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
            id:profileTabs;Layout.fillWidth:true;columns:body.width<450?1:2;columnSpacing:0;rowSpacing:10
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
                    Layout.columnSpan:root.profiles.length===1?profileTabs.columns:1
                    Layout.preferredHeight:root.narrow?80:86
                    Accessible.name:[profile.identity || profile.alias || "Codex",profile.status,root.percent(profile)].join(" ")
                    Accessible.selected:current
                    ToolTip.visible:hovered;ToolTip.delay:500
                    ToolTip.text:[profile.identity || profile.alias,profile.plan,profile.model,profile.checked && profile.checked!=="—"?root.tr("更新于 ","Checked ")+profile.checked:""].filter(v=>!!v).join("  ·  ")
                    focusPolicy:Qt.StrongFocus;hoverEnabled:true;padding:0
                    background:Rectangle {
                        radius:8;color:tile.hovered?ui.hover:"transparent";border.color:tile.visualFocus?ui.accent:"transparent"
                        Rectangle {
                            anchors.bottom:parent.bottom;width:parent.width;height:tile.current?2:1
                            color:tile.current?ui.accent:ui.panelLine
                        }
                    }
                    onClicked:root.selected=index
                    contentItem:ColumnLayout {
                        spacing:4
                        RowLayout {
                            Layout.fillWidth:true;Layout.leftMargin:root.narrow?10:20;Layout.rightMargin:Layout.leftMargin;Layout.topMargin:6;spacing:10
                            Caption {
                                Layout.fillWidth:true;Layout.minimumWidth:0;color:tile.current?ui.ink:ui.muted
                                font.weight:tile.current?Font.DemiBold:Font.Medium;font.pixelSize:root.narrow?13:16
                                text:tile.profile.identity || tile.profile.alias || "—";elide:Text.ElideMiddle
                            }
                            Caption {visible:!root.narrow;color:ui.muted;text:tile.profile.plan || ""}
                        }
                        RowLayout {
                            Layout.fillWidth:true;Layout.leftMargin:root.narrow?10:20;Layout.rightMargin:Layout.leftMargin;Layout.bottomMargin:12;spacing:6
                            Rectangle {width:7;height:7;radius:4;color:root.tone(tile.profile.phase)}
                            Caption {Layout.fillWidth:true;Layout.minimumWidth:0;text:tile.profile.status || "—";color:ui.muted}
                            Caption {text:tile.profile.stale?root.tr("上次读数","Last known"):root.tr("本周剩余","Week left");color:ui.muted}
                            Caption {font.family:ui.numberFont;font.pixelSize:15;color:ui.ink;font.weight:Font.DemiBold;text:root.percent(tile.profile)}
                        }
                    }
                }
            }
        }
        Rectangle {
            Layout.fillWidth:true;visible:root.profiles.length>0;radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
            implicitHeight:jobBody.implicitHeight+(root.narrow?24:34)
            ColumnLayout {
                id:jobBody;x:root.narrow?18:30;y:root.narrow?15:24;width:parent.width-2*x;spacing:0
                RowLayout {
                    Layout.fillWidth:true;spacing:10;Layout.bottomMargin:root.narrow?12:20
                    Caption {Layout.fillWidth:true;font.pixelSize:13;text:root.job.running?root.tr("当前任务","Current task"):root.tr("最近任务","Latest task")}
                    Choice {
                        objectName:"workspaceTaskChoice";visible:root.jobs.length>1;Layout.preferredWidth:Math.min(245,jobBody.width*.56)
                        model:root.jobs.map((entry,n)=>({id:entry.key,label:[n+1,entry.client,entry.model,entry.lastTime].filter(v=>!!v).join("  ·  ")}))
                        value:root.job.key || "";onPicked:key=>root.selectedTask=key
                    }
                }
                RowLayout {
                    objectName:"jobActivityBand";Layout.fillWidth:true;spacing:18
                    ColumnLayout {
                        Layout.fillWidth:true;Layout.minimumWidth:0;spacing:6
                        Caption {
                            objectName:"workspaceJobStatus";Layout.fillWidth:true;font.pixelSize:root.narrow?22:27
                            font.weight:Font.DemiBold;color:root.job.phase==="failed"?ui.danger:ui.ink
                            text:root.job.status || root.account.status || root.tr("暂无任务","No task")
                        }
                        Caption {
                            Layout.fillWidth:true;Layout.minimumWidth:0;font.pixelSize:13
                            text:root.jobs.length?[root.job.client,root.job.model,root.job.effort].filter(v=>!!v).join("  ·  "):root.tr("暂无会话活动","No recent session activity")
                        }
                    }
                    ColumnLayout {
                        visible:root.jobs.length>0;spacing:4
                        Caption {
                            Layout.alignment:Qt.AlignRight;text:root.job.elapsed || "—";color:ui.ink
                            font.family:ui.numberFont;font.features:({"tnum":1});font.weight:Font.DemiBold;font.pixelSize:root.narrow?27:32
                        }
                        Caption {Layout.alignment:Qt.AlignRight;text:root.job.running?root.tr("已运行","Elapsed"):root.tr("耗时","Duration")}
                    }
                }
                RowLayout {
                    Layout.fillWidth:true;visible:root.jobs.length>0;spacing:root.narrow?15:36
                    Layout.topMargin:root.narrow?20:30
                    Repeater {
                        model:3
                        ColumnLayout {
                            required property int index
                            Layout.fillWidth:true;Layout.preferredWidth:1;Layout.minimumWidth:0;spacing:4
                            Caption {Layout.fillWidth:true;text:(root.en?["Last activity","Tool calls","Replies"]:["最近活动","工具调用","回复次数"])[parent.index]}
                            Caption {
                                Layout.fillWidth:true;color:ui.ink;font.family:ui.numberFont;font.pixelSize:root.narrow?16:19;font.weight:Font.DemiBold
                                text:parent.index===0?(root.job.age && root.job.age!=="—"?root.job.age+root.tr(" 前"," ago"):root.job.lastTime || "—"):
                                     (parent.index===1?root.job.tools:root.job.replies) ?? "—"
                            }
                        }
                    }
                }
                Rule {Layout.topMargin:root.narrow?19:28}
                Fold {
                    objectName:"sessionDisclosure";expanded:root.sessionOpen
                    text:root.tr("会话详情与排查","Session details")
                    detail:!root.sessionOpen && root.jobs.length?root.tr("开始于 ","Started ")+(root.job.started || "—"):""
                    onClicked:{root.sessionOpen=!root.sessionOpen;if(root.sessionOpen)root.quotaOpen=false}
                }
                ColumnLayout {
                    id:sessionBody;visible:root.sessionOpen;Layout.fillWidth:true;spacing:14;Layout.bottomMargin:20
                    Caption {
                        Layout.fillWidth:true;wrapMode:Text.WordWrap;maximumLineCount:3;visible:root.jobs.length>0
                        text:[root.job.started,root.job.version?"v"+root.job.version:"",root.job.lastEvent,root.job.lastTime,
                              root.tr("累计 Token  ","Session tokens  ")+(root.job.tokens ?? "—")].filter(v=>!!v).join("    ·    ")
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
                        Layout.fillWidth:true;spacing:8;visible:root.jobs.length>0
                        ActionButton {objectName:"workspaceCopyId";quiet:true;text:root.tr("复制会话号","Copy ID")
                            enabled:!!root.job.brief;onClicked:root.copy(false)}
                        ActionButton {objectName:"workspaceCopyReport";quiet:true;text:root.tr("复制排查摘要","Copy summary")
                            enabled:!!root.job.brief;onClicked:root.copy(true)}
                        Caption {Layout.fillWidth:true;Layout.minimumWidth:0;font.pixelSize:12;color:root.notice?ui.accent:ui.muted
                            text:root.notice || root.tr("摘要包含账号和会话编号","Includes account and session IDs")}
                    }
                    Caption {
                        Layout.fillWidth:true;text:root.tr("仅显示本机任务状态，不读取对话正文。","Local activity only. Chat content is not read.")
                    }
                }
                Rule {}
                Fold {
                    objectName:"quotaDisclosure";expanded:root.quotaOpen
                    text:root.tr("额度与趋势","Usage and limits")
                    detail:root.quotaOpen?"":root.account.stale?root.tr("上次读数","Last known"):
                        root.account.weeklyReset && root.account.weeklyReset!=="—"?root.tr("重置于 ","Resets ")+root.account.weeklyReset:""
                    onClicked:{root.quotaOpen=!root.quotaOpen;if(root.quotaOpen)root.sessionOpen=false}
                }
                ColumnLayout {
                    id:usageBody;visible:root.quotaOpen;Layout.fillWidth:true;spacing:14;Layout.bottomMargin:16
                    Caption {Layout.fillWidth:true;text:[root.account.plan,root.account.checked && root.account.checked!=="—"?root.tr("额度更新于 ","Checked ")+root.account.checked:""].filter(v=>!!v).join("    ·    ")}
                    Meter {Layout.fillWidth:true;label:root.tr("本周剩余","Week left")
                        remaining:root.account.weekly ?? -1;resetAt:root.account.weeklyReset || "";stale:!!root.account.stale}
                    Meter {Layout.fillWidth:true;visible:root.account.five>=0;label:root.tr("5 小时剩余","5 hours left")
                        remaining:root.account.five ?? -1;resetAt:root.account.fiveReset || "";stale:!!root.account.stale}
                    RowLayout {
                        Layout.fillWidth:true
                        Caption {font.weight:Font.DemiBold;font.pixelSize:15;color:ui.ink;text:root.tr("周额度每日用量","Weekly usage by day")}
                        Caption {Layout.fillWidth:true;horizontalAlignment:Text.AlignRight
                            text:root.tr("本次运行期间  ·  单位为百分点  ·  — 表示无记录","This run  ·  Percentage points  ·  — No data")}
                    }
                    Row {
                        Layout.fillWidth:true;visible:!!root.trend.days && !root.account.stale;spacing:0
                        Repeater {
                            model:7
                            ColumnLayout {
                                required property int index
                                readonly property var day:(root.trend.days || [])[index] || ({})
                                width:parent.width/7;spacing:4
                                Caption {text:parent.day.label || "—";font.pixelSize:12}
                                Rectangle {
                                    Layout.fillWidth:true;Layout.rightMargin:10;implicitHeight:4;radius:2;color:ui.line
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
}
