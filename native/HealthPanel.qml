import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: panel
    objectName: "healthPanel"
    parent: Overlay.overlay
    x: Math.round((parent.width-width)/2)
    y: Math.round((parent.height-height)/2)
    width: Math.min(790, parent.width-32)
    height: Math.min(606, parent.height-32)
    modal: true
    focus: true
    padding: compact ? 16 : 22
    Overlay.modal: Rectangle {color:ui.scrim}
    background: DialogSurface {}
    Theme {id:ui}
    readonly property bool en: stats.language==="en"
    readonly property bool compact: width<730 || height<596
    readonly property var state: stats.healthState || ({})
    readonly property var readings: state.readings || ({})
    readonly property var activeKeys: state.active || []
    readonly property bool pressure: !!state["protected"] || ["low","critical"].includes(state.level)
    readonly property bool warning: pressure || activeKeys.length>0
    readonly property string levelLabel: {
        if (pressure) {
            const ram=Number.isFinite(readings.ram) && readings.ram<1.5
            const commit=Number.isFinite(readings.commit) && readings.commit<2
            if (ram && commit) return en?"Low RAM & commit":"内存和提交余量低"
            if (ram) return en?"Low RAM":"可用内存低"
            if (commit) return en?"Low commit":"提交余量低"
            return en?"Waiting to resume":"等待恢复"
        }
        if (activeKeys.length) return en?"Alert active":"正在预警"
        if (state.level!=="normal") return en?"Waiting":"等待读数"
        return en?"Normal":"正常"
    }
    readonly property var rules: [
        {key:"ram", icon:"memory", name:en?"Available RAM":"可用内存", min:0.5, max:32, step:0.5, unit:"GiB"},
        {key:"commit", icon:"voltage", name:en?"Commit headroom":"提交余量", min:1, max:64, step:0.5, unit:"GiB"},
        {key:"vram", icon:"gpu", name:en?"VRAM in use":"显存占用", min:50, max:100, step:1, unit:"%"},
        {key:"cpu", icon:"cpu", name:en?"CPU temperature":"CPU 温度", min:50, max:110, step:1, unit:"°C"},
        {key:"gpu", icon:"temperature", name:en?"GPU temperature":"GPU 温度", min:50, max:110, step:1, unit:"°C"}
    ]
    property string page: "alerts"
    property string requestedEventId: ""
    readonly property var incidents: page==="alerts" ? [] : (stats.incidents || [])
    property bool saveFailed: false
    function showPage(replayPage) {
        requestedEventId=""
        page=replayPage?"events":"alerts"
        if (!visible) open()
    }
    function update(name, value) {
        saveFailed=!stats.setHealthOption(name,value)
    }
    function number(value, digits) {
        return Number.isFinite(value) ? Number(value.toFixed(digits)).toString() : "—"
    }
    function reading(rule) {
        const value=readings[rule.key]
        return Number.isFinite(value) ? number(value,rule.unit==="GiB"?2:1)+" "+rule.unit : "—"
    }
    function incidentName(kind) {
        const names={
            alert:en?"Alert":"资源预警", pressure:en?"Memory protection":"进入内存保护",
            hibernate:en?"Desktop suspended":"界面已休眠", recovered:en?"Memory recovered":"内存恢复",
            hang:en?"Not responding":"界面无响应", crash:en?"Unexpected exit":"意外退出",
            restarted:en?"Restarted":"已重新启动", retry_limit:en?"Retries exhausted":"已达重试上限"
        }
        return names[kind] || (en?"System event":"系统事件")
    }
    function incidentMetrics(keys) {
        const labels=en?{ram:"RAM",commit:"Commit",vram:"VRAM",cpu:"CPU",gpu:"GPU"}:
                        {ram:"内存",commit:"提交",vram:"显存",cpu:"CPU",gpu:"GPU"}
        return rules.filter(rule=>(keys||[]).includes(rule.key)).map(rule=>labels[rule.key]).join(" · ")
    }
    function stamp(epoch) {
        return Number.isFinite(epoch) ? Qt.formatDateTime(new Date(epoch*1000),"MM/dd   HH:mm:ss") : "—"
    }
    function eventTone(kind) {
        if (["restarted","recovered"].includes(kind)) return ui.positive
        if (["crash","hang","retry_limit"].includes(kind)) return ui.danger
        return ui.dark?"#f0b86a":"#a25b13"
    }
    function tint(color, opacity) {
        return Qt.rgba(color.r,color.g,color.b,opacity)
    }
    component Glyph: Rectangle {
        id:glyph
        required property string symbol
        required property color ink
        property int size:28
        implicitWidth:size; implicitHeight:size
        radius:Math.round(size*.29); color:panel.tint(ink,ui.dark?.14:.09)
        Icon {anchors.centerIn:parent; width:parent.size>30?20:17; height:width; name:glyph.symbol; ink:glyph.ink}
    }
    component LabelText: Text {
        font.family:ui.fontFamily; font.pixelSize:13; color:ui.ink; textFormat:Text.PlainText
        elide:Text.ElideRight; verticalAlignment:Text.AlignVCenter
    }
    component Note: LabelText {font.pixelSize:12; color:ui.secondary}
    component Value: LabelText {
        font.family:ui.numberFont; font.weight:Font.DemiBold; font.features:({"tnum":1})
    }
    component Divider: Rectangle {Layout.fillWidth:true; implicitHeight:1; color:ui.line}
    component OptionSwitch: Toggle {
        required property string key
        required property string caption
        objectName:"healthSwitch_"+key
        Accessible.name:caption
        checked:key.startsWith("rule.") ? !!(panel.state.enabledRules || {})[key.slice(5)] : !!panel.state[key]
        onToggled:{
            panel.update(key, checked)
            // Re-apply even when a write failed and the backend sent no new value.
            if (panel.saveFailed) toggle()
        }
    }
    // The header and each row use the same sizes, including on the narrowest window.
    readonly property int inset: compact?10:14
    readonly property int directionWidth: compact?80:100
    readonly property int stepWidth: compact?156:174
    readonly property int switchGap: compact?8:20
    component Step: AbstractButton {
        id:stepButton
        required property string label
        implicitWidth:35; implicitHeight:30
        focusPolicy:Qt.StrongFocus; hoverEnabled:true; padding:0
        Accessible.name:label
        background:Rectangle {
            radius:6; color:stepButton.down?ui.selection:stepButton.hovered?ui.hover:"transparent"
            border.color:stepButton.visualFocus?ui.accent:"transparent"
        }
        contentItem:LabelText {
            font.pixelSize:19; font.family:ui.numberFont; color:stepButton.enabled?ui.accent:ui.disabledText
            horizontalAlignment:Text.AlignHCenter; text:stepButton.text
        }
    }
    component RuleRow: Rectangle {
        id:row
        required property var modelData
        readonly property string key:modelData.key
        readonly property real limit:(panel.state.limits || {})[key] ?? modelData.min
        readonly property bool active:panel.activeKeys.includes(key)
        readonly property bool below:key==="ram" || key==="commit"
        readonly property bool editable:!!panel.state.enabled && !!(panel.state.enabledRules || {})[key]
        readonly property string excess:{
            // The alarm stays active through a recovery margin. Only describe
            // an actual breach and agree with the precision shown in the row.
            const value=panel.readings[key]
            if (!active || !editable || panel.compact || !Number.isFinite(value)) return ""
            const digits=below?2:1
            const difference=Number(value.toFixed(digits))-Number(limit.toFixed(1))
            const amount=panel.number(below?-difference:difference,digits)
            if (!(Number(amount)>0)) return ""
            if (key==="vram")
                return panel.en?amount+(amount==="1"?" percentage point over":" percentage points over"):
                    "超出 "+amount+" 个百分点"
            const quantity=amount+" "+modelData.unit
            return panel.en?quantity+(below?" below limit":" over limit"):(below?"低于阈值 ":"超出 ")+quantity
        }
        readonly property color foreground:active?ui.danger:!editable?ui.secondary:ui.ink
        readonly property color symbolColor:active?ui.danger:!editable?ui.secondary:below?ui.accent:ui.chartViolet
        Layout.fillWidth:true; Layout.fillHeight:true; Layout.preferredHeight:48; Layout.minimumHeight:38
        Layout.topMargin:1; Layout.bottomMargin:1
        color:active?panel.tint(ui.danger,ui.dark?.12:.065):"transparent"; radius:ui.controlRadius
        Rectangle {
            visible:row.active; x:0; anchors.verticalCenter:parent.verticalCenter
            width:3; height:Math.round(parent.height*.6); radius:2; color:ui.danger
        }
        RowLayout {
            anchors.fill:parent; anchors.leftMargin:panel.inset; anchors.rightMargin:panel.inset; spacing:10
            Glyph {symbol:row.modelData.icon; ink:row.symbolColor}
            Item {
                Layout.fillWidth:true; Layout.minimumWidth:0; Layout.preferredHeight:24
                LabelText {
                    id:ruleName
                    anchors.verticalCenter:parent.verticalCenter
                    text:row.modelData.name
                    color:row.foreground; font.pixelSize:14; font.weight:row.active?Font.DemiBold:Font.Medium
                    ToolTip.visible:ruleHover.hovered && row.key==="commit"
                    ToolTip.text:panel.en?"How much more memory Windows can commit.":"Windows 仍可承诺分配的内存，包含可用的分页文件额度。"
                    HoverHandler {id:ruleHover}
                }
                Note {
                    objectName:"healthExcess_"+row.key
                    x:ruleName.width+12; anchors.verticalCenter:parent.verticalCenter
                    text:row.excess; color:ui.danger
                    visible:!!text && x+implicitWidth<=parent.width
                }
            }
            Value {
                objectName:"healthValue_"+row.key
                Layout.preferredWidth:100; horizontalAlignment:Text.AlignRight; text:panel.reading(row.modelData)
                color:row.foreground; font.pixelSize:14
            }
            Note {
                Layout.preferredWidth:panel.directionWidth; horizontalAlignment:Text.AlignRight
                text:row.below?(panel.en?"At or below":"不高于"):(panel.en?"At or above":"不低于")
            }
            Rectangle {
                Layout.preferredWidth:panel.stepWidth; Layout.preferredHeight:34; radius:ui.controlRadius
                border.color:row.editable?ui.controlBorder:ui.line; color:row.editable?ui.field:ui.soft
                RowLayout {
                    anchors.fill:parent; anchors.margins:1; spacing:0
                    Step {
                        objectName:"healthMinus_"+row.key; text:"−"
                        label:(panel.en?"Lower limit for ":"降低预警值 ")+row.modelData.name
                        enabled:row.editable && row.limit>row.modelData.min
                        onClicked:panel.update("limit."+row.key,Math.max(row.modelData.min,row.limit-row.modelData.step))
                    }
                    Rectangle {implicitWidth:1; implicitHeight:16; color:ui.line}
                    Value {
                        objectName:"healthLimit_"+row.key
                        Layout.fillWidth:true; horizontalAlignment:Text.AlignHCenter
                        text:panel.number(row.limit,1)+" "+row.modelData.unit
                        color:row.editable?ui.ink:ui.secondary
                    }
                    Rectangle {implicitWidth:1; implicitHeight:16; color:ui.line}
                    Step {
                        objectName:"healthPlus_"+row.key; text:"+"
                        label:(panel.en?"Raise limit for ":"提高预警值 ")+row.modelData.name
                        enabled:row.editable && row.limit<row.modelData.max
                        onClicked:panel.update("limit."+row.key,Math.min(row.modelData.max,row.limit+row.modelData.step))
                    }
                }
            }
            OptionSwitch {
                Layout.leftMargin:panel.switchGap; key:"rule."+row.key; enabled:!!panel.state.enabled
                caption:row.modelData.name+(panel.en?" alert":"预警")
            }
        }
    }
    contentItem: ColumnLayout {
        spacing:panel.compact?10:14
        RowLayout {
            Layout.fillWidth:true; spacing:12
            LabelText {
                font.pixelSize:20; font.weight:Font.DemiBold
                text:panel.en?"Protection & replay":"保护与回放"
            }
            Item {Layout.fillWidth:true}
            OptionTabs {
                Layout.preferredWidth:panel.en?304:282
                options:[
                    {id:"alerts",label:panel.en?"Alerts":"预警设置",objectName:"healthAlertsTab"},
                    {id:"events",label:panel.en?"Incidents":"事件回放",objectName:"healthEventsTab"},
                    {id:"runtime",label:panel.en?"App health":"运行健康",objectName:"healthRuntimeTab"}
                ]
                value:panel.page
                onPicked:selected=>{panel.requestedEventId="";panel.page=selected}
            }
            IconButton {objectName:"closeHealth"; symbol:"close"; label:panel.en?"Close":"关闭"; onClicked:panel.close()}
        }
        Loader {
            id:bodyLoader
            Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:0; Layout.minimumWidth:0
            sourceComponent:panel.page==="events"?eventsPage:panel.page==="runtime"?runtimePage:rulesPage
        }
    }
    Component {
        id:rulesPage
        ColumnLayout {
            spacing:panel.compact?9:11
            Rectangle {
                Layout.fillWidth:true; Layout.preferredHeight:panel.compact?68:76; radius:ui.panelRadius; color:ui.soft
                RowLayout {
                    anchors.fill:parent; anchors.leftMargin:panel.inset; anchors.rightMargin:panel.inset; spacing:panel.compact?8:16
                    Repeater {
                        model:3
                        RowLayout {
                            id:stat
                            required property int index
                            Layout.fillWidth:true; Layout.preferredWidth:1; Layout.minimumWidth:0; spacing:panel.compact?9:13
                            Rectangle {visible:stat.index>0; implicitWidth:1; implicitHeight:34; color:ui.line}
                            Glyph {
                                size:panel.compact?34:38; symbol:["sensors","time","undo"][stat.index]
                                ink:stat.index===0?(panel.warning?ui.danger:panel.state.level==="normal"?ui.positive:ui.secondary)
                                   :stat.index===1?ui.accent:panel.state.supervised?ui.positive:ui.secondary
                            }
                            ColumnLayout {
                                Layout.fillWidth:true; spacing:3
                                Note {
                                    Layout.fillWidth:true
                                    text:(panel.en?["Status","Sampling interval","Recovery"]:["监测状态","采样间隔","自动恢复"])[stat.index]
                                }
                                LabelText {
                                    id:modeLabel
                                    objectName:"healthStatus_"+stat.index
                                    readonly property var modes:panel.en?({normal:"Normal",idle:"Idle",busy:"Busy",low_memory:"Reduced"}):
                                        ({normal:"标准",idle:"空闲",busy:"高负载",low_memory:"低内存"})
                                    Layout.fillWidth:true; Layout.minimumWidth:0
                                    font.pixelSize:panel.compact?14:16; font.weight:Font.DemiBold
                                    color:stat.index===0 && panel.warning?ui.danger:ui.ink
                                    text:stat.index===0?panel.levelLabel:
                                        stat.index===1?panel.number(panel.state.interval,2)+(panel.en?" s · ":" 秒 · ")+(modes[panel.state.mode] || "—"):
                                        !panel.state.supervised?(panel.en?"Inactive":"未启用"):panel.state.watchdog?(panel.en?"Crash & hang":"闪退和无响应"):(panel.en?"Crash only":"仅闪退")
                                }
                            }
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth:true; Layout.topMargin:3; spacing:10
                LabelText {font.pixelSize:16; font.weight:Font.DemiBold; text:panel.en?"Alerts":"资源预警"}
                OptionSwitch {key:"enabled"; caption:panel.en?"Resource alerts":"资源预警"}
                Item {Layout.fillWidth:true}
                Note {
                    Layout.minimumWidth:0; horizontalAlignment:Text.AlignRight
                    text:panel.en?"After 5 s beyond the limit · 5 min cooldown":"持续越限 5 秒后提醒，同类预警间隔 5 分钟"
                }
            }
            ColumnLayout {
                Layout.fillWidth:true; Layout.fillHeight:true; spacing:0
                RowLayout {
                    Layout.fillWidth:true; Layout.leftMargin:panel.inset; Layout.rightMargin:panel.inset
                    Layout.bottomMargin:7; spacing:10
                    Note {Layout.fillWidth:true; text:panel.en?"Metric":"监测指标"}
                    Note {Layout.preferredWidth:100; horizontalAlignment:Text.AlignRight; text:panel.en?"Current":"当前值"}
                    Note {Layout.preferredWidth:panel.directionWidth}
                    Note {Layout.preferredWidth:panel.stepWidth; horizontalAlignment:Text.AlignHCenter; text:panel.en?"Threshold":"预警阈值"}
                    Note {Layout.preferredWidth:40; Layout.leftMargin:panel.switchGap; horizontalAlignment:Text.AlignHCenter; text:panel.en?"On":"启用"}
                }
                Divider {Layout.bottomMargin:4}
                Repeater {model:panel.rules; RuleRow {}}
                Divider {Layout.topMargin:4}
            }
            RowLayout {
                Layout.fillWidth:true; Layout.leftMargin:4; Layout.rightMargin:panel.inset; spacing:10
                Repeater {
                    model:[
                        {key:"adaptive",name:panel.en?"Adaptive sampling":"自适应采样"},
                        {key:"notify",name:panel.en?"Notifications":"桌面通知"},
                        {key:"processes",name:panel.en?"Log top processes":"记录进程"}
                    ]
                    RowLayout {
                        id:option
                        required property var modelData
                        spacing:8
                        LabelText {text:option.modelData.name; font.weight:Font.Medium}
                        OptionSwitch {key:option.modelData.key; caption:option.modelData.name}
                        Item {visible:option.modelData.key!=="processes"; Layout.fillWidth:true}
                    }
                }
            }
            Note {
                objectName:"healthHint"
                Layout.fillWidth:true; Layout.leftMargin:4; wrapMode:Text.Wrap; maximumLineCount:2
                color:panel.saveFailed || panel.state.writeError?ui.danger:ui.secondary
                text:panel.saveFailed?(panel.en?"Could not save the change. Please try again.":"未能保存修改，请重试。"):
                    panel.state.writeError?(panel.en?"Incident history could not be saved. Check free space and folder permissions.":"无法保存事件，请检查磁盘空间和目录权限。"):
                    panel.en?"Changes save immediately. Process logging stores up to three names and private memory locally.":
                    "设置即时生效。开启记录后，仅在本机保存私有内存占用前三的进程名称和用量。"
            }
        }
    }
    component GuardLine: RowLayout {
        id:line
        required property string key
        required property string icon
        required property string title
        required property string explanation
        required property string status
        required property color tone
        Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:52
        Layout.leftMargin:4; Layout.rightMargin:4
        spacing:panel.compact?12:15
        Glyph {symbol:line.icon; ink:line.tone; size:panel.compact?34:38}
        ColumnLayout {
            Layout.fillWidth:true; Layout.minimumWidth:0; spacing:4
            LabelText {
                Layout.fillWidth:true; font.pixelSize:14; font.weight:Font.DemiBold
                text:line.title
            }
            Note {objectName:"healthExplain_"+line.key; Layout.fillWidth:true; text:line.explanation}
        }
        Rectangle {
            implicitWidth:statusText.implicitWidth+24; implicitHeight:28
            color:panel.tint(line.tone,ui.dark?.14:.08); radius:8
            LabelText {
                id:statusText
                objectName:"healthGuard_"+line.key
                anchors.centerIn:parent
                text:line.status; color:line.tone; font.weight:Font.DemiBold
            }
        }
    }
    Component {
        id:runtimePage
        ColumnLayout {
            id:runtime
            objectName:"healthRuntimePage"
            readonly property bool supervised:panel.state.supervised===true
            readonly property bool heartbeat:supervised && panel.state.watchdog===true
            readonly property bool protecting:panel.state["protected"]===true
            readonly property bool measured:["normal","low","critical"].includes(panel.state.level)
            readonly property color caution:ui.dark?"#f0b86a":"#98530d"
            readonly property var lastRecovery:panel.incidents.reduce((latest,record)=>
                ["restarted","recovered"].includes(record.kind) && Number.isFinite(record.time) &&
                (!latest || record.time>latest.time) ? record : latest,null)
            property var snapshot:({})
            spacing:panel.compact?10:14
            function elapsed(seconds) {
                if (!Number.isFinite(seconds)) return "—"
                const t=Math.floor(seconds)
                return [Math.floor(t/3600),Math.floor(t/60)%60,t%60].map(n=>String(n).padStart(2,"0")).join(":")
            }
            // Project already collected measurements only while this page is open.
            // Incident metadata has its own change signal, never polled by this timer.
            Timer {
                objectName:"healthRuntimeTick"
                running:panel.visible && runtime.visible && !!runtime.Window.window &&
                        runtime.Window.window.visibility!==Window.Minimized
                interval:1000; repeat:true; triggeredOnStart:true
                onTriggered:runtime.snapshot=stats.dashboardSnapshot()
            }
            Rectangle {
                Layout.fillWidth:true; Layout.preferredHeight:panel.compact?132:146
                radius:ui.panelRadius; color:ui.soft
                ColumnLayout {
                    anchors.fill:parent; anchors.margins:panel.compact?15:18
                    spacing:panel.compact?10:12
                    RowLayout {
                        Layout.fillWidth:true; spacing:8
                        LabelText {text:"Desktop Stats"; font.weight:Font.DemiBold; font.pixelSize:16}
                        Note {text:panel.en?"This app":"本程序占用"}
                        Item {Layout.fillWidth:true}
                        Rectangle {
                            implicitWidth:7; implicitHeight:7; radius:4
                            color:runtime.snapshot.sample_time?ui.positive:ui.disabledText
                        }
                        Note {
                            objectName:"healthAppSample"
                            text:runtime.snapshot.sample_time ?
                                (panel.en?"Sampled at ":"最近采样 ")+Qt.formatTime(new Date(runtime.snapshot.sample_time*1000),"HH:mm:ss") :
                                (panel.en?"Waiting for a sample":"等待采样")
                        }
                    }
                    Divider {}
                    RowLayout {
                        Layout.fillWidth:true; Layout.fillHeight:true; spacing:0
                        Repeater {
                            model:4
                            Item {
                                id:appStat
                                required property int index
                                readonly property var reading:[runtime.snapshot.process_cpu,runtime.snapshot.memory,
                                                               runtime.snapshot.sample_ms,runtime.snapshot.uptime][index]
                                readonly property string key:["cpu","memory","sample","uptime"][index]
                                Layout.fillWidth:true; Layout.fillHeight:true; Layout.preferredWidth:1; Layout.minimumWidth:0
                                Rectangle {
                                    anchors.verticalCenter:parent.verticalCenter
                                    visible:appStat.index>0; width:1; height:40; color:ui.line
                                }
                                ColumnLayout {
                                    anchors.verticalCenter:parent.verticalCenter
                                    x:appStat.index===0?0:panel.compact?16:22
                                    spacing:4
                                    RowLayout {
                                        spacing:7
                                        Icon {
                                            Layout.preferredWidth:16; Layout.preferredHeight:16
                                            name:["cpu","memory","voltage","time"][appStat.index]
                                            ink:[ui.chartBlue,ui.chartViolet,ui.chartMint,ui.secondary][appStat.index]
                                        }
                                        Note {
                                            text:(panel.en?["CPU share","Resident memory","Sample duration","Uptime"]:
                                                 ["CPU 占比","驻留内存","采样耗时","已运行"])[appStat.index]
                                        }
                                    }
                                    RowLayout {
                                        spacing:5
                                        Value {
                                            objectName:"healthApp_"+appStat.key
                                            Layout.alignment:Qt.AlignBaseline
                                            font.pixelSize:panel.compact?22:25
                                            text:appStat.index===3 ? runtime.elapsed(appStat.reading) :
                                                 Number.isFinite(appStat.reading)?appStat.reading.toFixed(appStat.index===0?2:1):"—"
                                        }
                                        Note {
                                            Layout.alignment:Qt.AlignBaseline
                                            visible:appStat.index!==3 && Number.isFinite(appStat.reading)
                                            text:["%","MiB","ms",""][appStat.index]
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            LabelText {
                Layout.topMargin:3; font.pixelSize:16; font.weight:Font.DemiBold
                text:panel.en?"Protection status":"保护状态"
            }
            ColumnLayout {
                Layout.fillWidth:true; Layout.fillHeight:true; spacing:panel.compact?6:9
                GuardLine {
                    key:"supervisor"; icon:"sensors"
                    title:panel.en?"Process supervisor":"进程守护"
                    explanation:panel.en?"Monitors Desktop Stats for unexpected exits.":"由独立进程监测 Desktop Stats 是否意外退出。"
                    status:!runtime.supervised?(panel.en?"Inactive":"未启用"):(panel.en?"Running":"运行中")
                    tone:runtime.supervised?ui.positive:ui.secondary
                }
                Divider {}
                GuardLine {
                    key:"recovery"; icon:"undo"
                    title:panel.en?"Automatic recovery":"自动恢复"
                    explanation:!runtime.supervised?(panel.en?"Recovery requires the supervisor.":"启用进程守护后可自动恢复。"):
                        runtime.heartbeat?(panel.en?"Can restart the app after a crash or a sustained freeze.":
                        "程序闪退或后台界面持续无响应时，可自动重启。"):
                        (panel.en?"Crash recovery is available. Freeze detection is off.":"支持闪退后重启，当前未启用无响应检测。")
                    status:!runtime.supervised?(panel.en?"Inactive":"未启用"):runtime.heartbeat?
                        (panel.en?"Crash & freeze":"闪退和无响应"):(panel.en?"Crash only":"仅闪退")
                    tone:!runtime.supervised?ui.secondary:runtime.heartbeat?ui.positive:runtime.caution
                }
                Divider {}
                GuardLine {
                    key:"memory"; icon:"memory"
                    title:panel.en?"Low-memory protection":"低内存保护"
                    explanation:runtime.protecting?(panel.en?"Sampling less often until memory recovers.":"已降低采样频率，等待可用内存和提交余量恢复。"):
                        (panel.en?"Available RAM ":"可用内存 ")+panel.reading(panel.rules[0])+"   ·   "+
                        (panel.en?"Commit headroom ":"提交余量 ")+panel.reading(panel.rules[1])
                    status:runtime.protecting?(panel.en?"Protecting":"保护中"):!runtime.supervised?(panel.en?"Inactive":"未启用"):
                        !runtime.measured?(panel.en?"Waiting":"等待读数"):panel.pressure?(panel.en?"Low memory":"余量偏低"):(panel.en?"Ready":"就绪")
                    tone:runtime.protecting || panel.pressure?runtime.caution:
                        runtime.supervised && runtime.measured?ui.positive:ui.secondary
                }
            }
            AbstractButton {
                id:lastEvent
                objectName:"healthLastRecovery"
                Layout.fillWidth:true; Layout.preferredHeight:panel.compact?62:70
                padding:panel.compact?12:15; hoverEnabled:true; focusPolicy:Qt.StrongFocus
                enabled:!!runtime.lastRecovery
                Accessible.name:recoveryTitle.text+" "+recoveryWhen.text
                onClicked:{panel.requestedEventId=runtime.lastRecovery.id;panel.page="events"}
                background:Rectangle {
                    color:lastEvent.down?ui.selection:lastEvent.hovered?ui.hover:"transparent"
                    radius:ui.panelRadius; border.color:lastEvent.visualFocus?ui.accent:ui.controlBorder
                }
                contentItem:RowLayout {
                    spacing:12
                    Glyph {symbol:"time"; ink:lastEvent.enabled?ui.accent:ui.secondary; size:32; Layout.maximumWidth:32}
                    ColumnLayout {
                        spacing:3
                        LabelText {
                            id:recoveryTitle
                            font.weight:Font.DemiBold; text:panel.en?"Latest recovery":"最近恢复"
                        }
                        Note {
                            id:recoveryWhen
                            objectName:"healthRecoveryTime"
                            text:runtime.lastRecovery?panel.incidentName(runtime.lastRecovery.kind)+"   ·   "+
                                Qt.formatDateTime(new Date(runtime.lastRecovery.time*1000),"yyyy/MM/dd  HH:mm:ss"):
                                (panel.en?"No recovery recorded":"暂无恢复记录")
                        }
                    }
                    Item {Layout.fillWidth:true}
                    LabelText {
                        visible:lastEvent.enabled; color:ui.accent
                        text:panel.en?"View incident":"查看回放"
                    }
                    Icon {visible:lastEvent.enabled; name:"chevron"; ink:ui.accent; Layout.preferredWidth:16; Layout.preferredHeight:16}
                }
            }
        }
    }
    Component {
        id:eventsPage
        Item {
            id:events
            readonly property var records:panel.incidents
            property string selectedId:panel.requestedEventId
            readonly property int selectedIndex:Math.max(0,records.findIndex(event=>event.id===selectedId))
            readonly property var selected:records[selectedIndex] || ({})
            property int revision:0
            readonly property var detail:{
                const update=revision
                return selected.id?(stats.incidentDetail(selected.id) || ({})):({})
            }
            readonly property var points:detail.points || []
            readonly property var processes:detail.processes || []
            readonly property string metrics:panel.incidentMetrics(selected.keys)
            readonly property color tone:panel.eventTone(selected.kind)
            readonly property real maxMemory:Math.max(1,...processes.map(process=>process.mb))
            readonly property var availableRules:panel.rules.filter(rule=>points.some(p=>Number.isFinite(p[rule.key])))
            property string requestedKey:""
            readonly property string incidentId:selected.id || ""
            onIncidentIdChanged:requestedKey=""
            readonly property var metric:availableRules.find(rule=>rule.key===requestedKey)
                || availableRules.find(rule=>(selected.keys || []).includes(rule.key)) || availableRules[0]
            readonly property string subtitle:metrics || (Number.isFinite(detail.code)?
                (panel.en?"Exit code ":"退出代码 ")+"0x"+(detail.code>>>0).toString(16).toUpperCase():"")
            ColumnLayout {
                objectName:"healthEmpty"; anchors.centerIn:parent; spacing:8; visible:!events.records.length
                Glyph {symbol:"time"; ink:ui.accent; size:42; Layout.alignment:Qt.AlignHCenter}
                LabelText {
                    Layout.alignment:Qt.AlignHCenter; font.weight:Font.DemiBold; font.pixelSize:16
                    text:panel.en?"No incidents yet":"暂无事件"
                }
                Note {text:panel.en?"Alerts, pauses and restarts will appear here.":"预警、休眠和重启记录会显示在这里。"}
            }
            RowLayout {
                anchors.fill:parent; spacing:panel.compact?12:16
                visible:!!events.records.length
                ColumnLayout {
                    Layout.preferredWidth:panel.compact?178:202; Layout.maximumWidth:Layout.preferredWidth
                    Layout.fillHeight:true; spacing:10
                    RowLayout {
                        Layout.fillWidth:true; Layout.leftMargin:9; spacing:9
                        LabelText {
                            font.pixelSize:14; font.weight:Font.DemiBold
                            text:panel.en?"Recent incidents":"最近事件"
                        }
                        Value {color:ui.secondary; text:events.records.length}
                        Item {Layout.fillWidth:true}
                    }
                    ListView {
                        id:logList
                        objectName:"healthIncidentList"
                        Layout.fillHeight:true; Layout.fillWidth:true; clip:true
                        model:events.records
                        currentIndex:events.selectedIndex
                        spacing:3; keyNavigationEnabled:false; boundsBehavior:Flickable.StopAtBounds
                        ScrollBar.vertical:ScrollBar {}
                        Keys.onDownPressed:events.selectedId=events.records[Math.min(count-1,currentIndex+1)].id
                        Keys.onUpPressed:events.selectedId=events.records[Math.max(0,currentIndex-1)].id
                        delegate:AbstractButton {
                            id:eventRow
                            required property int index
                            required property var modelData
                            objectName:"healthEvent_"+index
                            width:logList.width-8; height:64; padding:10; hoverEnabled:true; focusPolicy:Qt.StrongFocus
                            Accessible.name:panel.incidentName(modelData.kind)+" "+panel.stamp(modelData.time)
                            Accessible.selected:events.selectedIndex===index
                            onClicked:events.selectedId=modelData.id
                            onActiveFocusChanged:if (activeFocus) logList.positionViewAtIndex(index,ListView.Contain)
                            background:Rectangle {
                                radius:ui.controlRadius
                                color:eventRow.index===events.selectedIndex?ui.selection:eventRow.hovered?ui.hover:"transparent"
                                border.color:eventRow.visualFocus?ui.accent:"transparent"
                            }
                            contentItem:RowLayout {
                                spacing:10
                                Item {
                                    Layout.preferredWidth:14; Layout.fillHeight:true
                                    Rectangle {
                                        visible:eventRow.index>0
                                        width:1; x:7; y:-12; height:parent.height/2+5; color:ui.controlBorder
                                    }
                                    Rectangle {
                                        visible:eventRow.index<logList.count-1
                                        width:1; x:7; y:parent.height/2+7; height:parent.height/2+5; color:ui.controlBorder
                                    }
                                    Rectangle {
                                        anchors.centerIn:parent; width:14; height:14; radius:7
                                        color:panel.tint(dot.color,.15)
                                        Rectangle {
                                            id:dot
                                            anchors.centerIn:parent; width:8; height:8; radius:4
                                            color:panel.eventTone(eventRow.modelData.kind)
                                        }
                                    }
                                }
                                ColumnLayout {
                                    Layout.fillWidth:true; Layout.minimumWidth:0; spacing:3
                                    LabelText {
                                        Layout.fillWidth:true; Layout.minimumWidth:0; font.weight:Font.DemiBold
                                        color:eventRow.index===events.selectedIndex?ui.accent:ui.ink
                                        text:panel.incidentName(eventRow.modelData.kind)
                                        ToolTip.visible:truncated && eventRow.hovered; ToolTip.text:text
                                    }
                                    Note {text:panel.stamp(eventRow.modelData.time); font.family:ui.numberFont}
                                }
                            }
                        }
                    }
                }
                Rectangle {Layout.fillHeight:true; width:1; color:ui.line}
                ColumnLayout {
                    Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumWidth:0; spacing:10
                    RowLayout {
                        Layout.fillWidth:true; spacing:10
                        LabelText {
                            objectName:"healthEventTitle"
                            font.pixelSize:17; font.weight:Font.DemiBold; text:panel.incidentName(events.selected.kind)
                        }
                        LabelText {
                            Layout.fillWidth:true; Layout.minimumWidth:0
                            text:events.subtitle; color:events.tone
                            ToolTip.visible:truncated && metricHover.hovered; ToolTip.text:text
                            HoverHandler {id:metricHover}
                        }
                        Note {text:panel.stamp(events.selected.time); font.family:ui.numberFont}
                        ActionButton {
                            text:panel.en?"Refresh":"刷新"; quiet:true; flat:true; implicitHeight:30
                            objectName:"refreshEvent"; onClicked:events.revision++
                        }
                    }
                    RowLayout {
                        visible:!!events.metric; Layout.fillWidth:true; spacing:12
                        ColumnLayout {
                            Layout.preferredWidth:panel.compact?138:154; Layout.maximumWidth:Layout.preferredWidth; spacing:1
                            LabelText {
                                Layout.fillWidth:true; font.weight:Font.DemiBold; color:ui.accent
                                text:events.metric?.name || ""
                            }
                            Value {
                                id:eventReading
                                Layout.fillWidth:true; font.pixelSize:18
                                readonly property int digits:events.metric?.unit==="GiB"?2:1
                                text:Number.isFinite(trend.samples[30])?
                                    panel.number(trend.samples[30],digits)+" "+(events.metric?.unit || ""):"—"
                            }
                            Note {
                                Layout.fillWidth:true; font.family:ui.numberFont
                                text:panel.number(trend.low,eventReading.digits)+" – "+panel.number(trend.high,eventReading.digits)
                                     +" "+(events.metric?.unit || "")
                                ToolTip.visible:truncated && rangeHover.hovered; ToolTip.text:text
                                HoverHandler {id:rangeHover}
                            }
                        }
                        Item {
                            Layout.fillWidth:true; Layout.minimumWidth:180; Layout.preferredHeight:panel.compact?68:78
                            ReadingSpark {
                                id:trend
                                anchors.fill:parent; anchors.bottomMargin:19
                                tone:ui.chartBlue; spanFloor:events.metric?.unit==="GiB" ? .25 : 4
                                // The incident store has one slot per second. Keep holes and
                                // the time of the incident fixed, even before recording ends.
                                samples:{
                                    const values=new Array(61).fill(null)
                                    if (events.metric)
                                        for (const point of events.points) values[point.offset+30]=point[events.metric.key]
                                    return values
                                }
                                Rectangle {
                                    x:Math.round(trend.px(30)); width:1; height:parent.height
                                    color:panel.tint(ui.accent,.36)
                                }
                                Rectangle {
                                    visible:Number.isFinite(trend.samples[30])
                                    width:9; height:9; radius:5; color:ui.accent; border.width:2; border.color:ui.popupTop
                                    x:trend.px(30)-4.5; y:visible?trend.py(trend.samples[30])-4.5:0
                                }
                            }
                            Note {anchors.bottom:parent.bottom; text:panel.en?"−30 s":"−30 秒"}
                            Note {
                                anchors.bottom:parent.bottom; anchors.horizontalCenter:parent.horizontalCenter
                                text:panel.en?"Incident":"事件时刻"; color:ui.accent
                            }
                            Note {anchors.bottom:parent.bottom; anchors.right:parent.right; text:panel.en?"+30 s":"+30 秒"}
                        }
                    }
                    Note {
                        Layout.fillWidth:true; Layout.minimumWidth:0; wrapMode:Text.Wrap; maximumLineCount:2
                        visible:!!events.points.length
                        text:panel.en?"Select a column heading to change the chart. RAM and commit show headroom.":
                            "点击列标题切换趋势 · 内存和提交均为剩余额度，缺测显示为 —"
                    }
                    Rectangle {
                        Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:80
                        radius:ui.panelRadius; color:ui.soft
                        Row {
                            id:tableHeader
                            visible:!!samples.count
                            x:4; y:5; width:parent.width-14; height:38
                            Repeater {
                                model:panel.en?["Time\ns","RAM\nGiB","Commit\nGiB","VRAM\n%","CPU\n°C","GPU\n°C"]:
                                               ["时间\n秒","内存\nGiB","提交\nGiB","显存\n%","CPU\n°C","GPU\n°C"]
                                AbstractButton {
                                    id:column
                                    required property string modelData
                                    required property int index
                                    readonly property var rule:panel.rules[index-1]
                                    readonly property bool plotted:!!rule && events.metric?.key===rule.key
                                    objectName:rule?"healthChart_"+rule.key:"healthTime"
                                    Accessible.name:rule?rule.name:modelData
                                    Accessible.selected:plotted
                                    enabled:!!rule && events.availableRules.some(item=>item.key===rule.key)
                                    width:tableHeader.width/6; height:tableHeader.height
                                    focusPolicy:Qt.StrongFocus; hoverEnabled:true; padding:0
                                    onClicked:events.requestedKey=rule.key
                                    background:Rectangle {
                                        radius:6; color:column.hovered?ui.hover:"transparent"
                                        border.color:column.visualFocus?ui.accent:"transparent"
                                        Rectangle {
                                            visible:column.plotted
                                            anchors.horizontalCenter:parent.horizontalCenter; anchors.bottom:parent.bottom
                                            anchors.bottomMargin:-4; width:parent.width*.55; height:2; radius:1; color:ui.accent
                                        }
                                    }
                                    contentItem:Note {
                                        color:column.plotted?ui.accent:column.rule && !column.enabled?ui.disabledText:ui.secondary
                                        font.weight:column.plotted?Font.DemiBold:Font.Medium
                                        text:column.modelData; horizontalAlignment:Text.AlignHCenter
                                    }
                                }
                            }
                        }
                        Rectangle {visible:!!samples.count; x:10; y:46; width:parent.width-20; height:1; color:ui.line}
                        ColumnLayout {
                            visible:!samples.count; anchors.centerIn:parent; spacing:10
                            Glyph {symbol:"sensors"; ink:ui.secondary; size:38; Layout.alignment:Qt.AlignHCenter}
                            Note {text:panel.en?"No samples for this incident":"该事件没有可用采样"}
                        }
                        ListView {
                            id:samples
                            objectName:"healthSampleList"
                            readonly property int visibleRows:Math.max(1,Math.floor((parent.height-58-23)/46)*2+1)
                            readonly property int rowHeight:Math.min(32,Math.floor((parent.height-58)/visibleRows))
                            x:4; y:50+Math.floor((parent.height-58-height)/2); width:parent.width-6
                            height:visibleRows*rowHeight
                            clip:true; boundsBehavior:Flickable.StopAtBounds
                            model:events.points
                            ScrollBar.vertical:ScrollBar {}
                            function centerSample() {
                                if (!count) return
                                const after=events.points.findIndex(row=>row.offset>=0)
                                positionViewAtIndex(after<0?count-1:after,ListView.Center)
                            }
                            onModelChanged:Qt.callLater(centerSample)
                            onHeightChanged:Qt.callLater(centerSample)
                            delegate:Rectangle {
                                id:sample
                                required property var modelData
                                width:tableHeader.width; height:samples.rowHeight; radius:5
                                readonly property bool exact:modelData.offset===0
                                color:exact?ui.selection:"transparent"
                                readonly property var cells:[
                                    (modelData.offset>0?"+":"")+panel.number(modelData.offset,0),
                                    ...panel.rules.map(rule=>panel.number(modelData[rule.key],rule.unit==="GiB"?2:1))
                                ]
                                Row {
                                    anchors.fill:parent
                                    Repeater {
                                        model:sample.cells
                                        Value {
                                            required property string modelData
                                            width:sample.width/6; height:sample.height
                                            color:sample.exact?ui.accent:ui.ink; font.pixelSize:13
                                            font.weight:sample.exact?Font.DemiBold:Font.Normal
                                            text:modelData; horizontalAlignment:Text.AlignHCenter
                                        }
                                    }
                                }
                            }
                        }
                    }
                    LabelText {font.weight:Font.DemiBold; text:panel.en?"Top processes by private memory":"进程私有内存占用"}
                    ColumnLayout {
                        Layout.fillWidth:true; Layout.minimumWidth:0; spacing:5
                        Note {
                            visible:!events.processes.length
                            text:panel.en?"No process snapshot":"该事件没有进程快照"
                        }
                        Repeater {
                            model:events.processes.slice(0,3)
                            RowLayout {
                                id:process
                                required property var modelData
                                required property int index
                                Layout.fillWidth:true; spacing:10
                                LabelText {
                                    objectName:"healthProcess_"+process.index
                                    Layout.fillWidth:true; Layout.minimumWidth:0; text:process.modelData.name || "—"
                                    ToolTip.visible:truncated && procHover.hovered; ToolTip.text:text
                                    HoverHandler {id:procHover}
                                }
                                Rectangle {
                                    Layout.preferredWidth:panel.compact?132:180; implicitHeight:5; radius:3; color:ui.segment
                                    Rectangle {
                                        width:parent.width*process.modelData.mb/events.maxMemory
                                        height:parent.height; radius:parent.radius; color:ui.chartBlue
                                    }
                                }
                                Value {
                                    Layout.preferredWidth:94; horizontalAlignment:Text.AlignRight
                                    text:panel.number(process.modelData.mb,0)+" MiB"
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
