import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: panel
    objectName: "experimentPanel"
    parent: Overlay.overlay
    width: Math.min(868, parent.width-32)
    height: Math.min(646, parent.height-32)
    x: Math.round((parent.width-width)/2)
    y: Math.round((parent.height-height)/2)
    modal: true
    focus: true
    padding: compact ? 16 : 22
    Overlay.modal: Rectangle { color: ui.scrim }
    background: DialogSurface {}
    Theme { id: ui }

    readonly property bool en: stats.language==="en"
    readonly property bool compact: width<780 || height<608
    readonly property int gap: compact ? 10 : 14
    readonly property int inset: compact ? 12 : 16
    readonly property var state: stats.experimentState || ({})
    readonly property var hosts: state.hosts || []
    readonly property var sources: hosts.filter(host=>host.type!=="local" && host.id!=="local")
    readonly property bool suspended: !state.enabled || !!state["protected"]
    readonly property color amber: ui.dark ? "#f4bc78" : "#995510"
    readonly property var devices: {
        const rows=[]
        for (const host of hosts) {
            if (host.type==="log") continue
            const gpus=host.gpus || []
            if (!gpus.length || host.status!=="ready" || suspended) rows.push({host:host})
            else for (const gpu of gpus) rows.push({host:host,gpu:gpu})
        }
        return rows
    }
    readonly property var tasks: {
        const rows=[]
        for (const host of hosts) {
            for (const job of host.jobs || []) {
                const finalState=["completed","ended","failed"].includes(job.state)
                const status=finalState ? job.state : suspended ? "paused" :
                    host.status==="ready" ? (job.state || "unknown") : host.status
                rows.push({job:job,host:host,status:status})
            }
        }
        return rows
    }
    readonly property int running: tasks.filter(t=>t.status==="running").length
    readonly property int unavailable: sources.filter(h=>["error","stale","offline"].includes(h.status)).length
    property bool managing: false
    property bool rejected: false
    function showPage() {
        managing=false
        if (!visible) open()
    }
    function number(n, digits, suffix="") {
        return Number.isFinite(n) ? Number(n.toFixed(digits)).toString()+suffix : "—"
    }
    function duration(n) {
        if (!Number.isFinite(n) || n<0) return "—"
        const format=v=>String(Math.floor(v)).padStart(2,"0")
        return format(n/3600)+":"+format(n/60%60)+":"+format(n%60)
    }
    function statusName(code) {
        const map=en ?
            {running:"Running",ended:"Ended",failed:"Failed",completed:"Complete",paused:"Paused",stale:"Stale",offline:"Offline",ready:"Live",waiting:"Waiting",error:"Error"} :
            {running:"运行中",ended:"已结束",failed:"失败",completed:"已完成",paused:"已暂停",stale:"数据过期",offline:"离线",ready:"在线",waiting:"等待中",error:"读取失败"}
        return map[code] || (en?"Unknown":"未知")
    }
    function statusColor(code) {
        if (code==="ready" || code==="running" || code==="completed") return ui.positive
        if (code==="failed" || code==="error") return ui.danger
        if (code==="stale" || code==="offline") return amber
        return ui.secondary
    }
    function title(host) {
        return host.name || host.defaultName || sourceType(host.type)
    }
    function sourceType(type) {
        if (type==="local") return en?"This PC":"本机"
        return type==="log" ? (en?"Log":"进度文件") : type==="ssh" ? "SSH" : (en?"Snapshot":"设备快照")
    }
    function kindLabel(kind) {
        const map=en ? {train:"Training",infer:"Inference",eval:"Evaluation"} :
                       {train:"训练",infer:"推理",eval:"评测"}
        return map[kind] || (en?"Task":"任务")
    }
    function updated(host) {
        return Number.isFinite(host.updated) && host.updated>0 ?
            Qt.formatDateTime(new Date(host.updated*1000),"MM/dd  HH:mm:ss") : ""
    }
    function add(type, value="") {
        const ok=stats.addExperimentSource(type,value)
        // Cancelling the file dialog needs no extra error message.
        rejected=!ok && type==="ssh"
        return ok
    }
    function remove(id) {
        rejected=!stats.removeExperimentSource(id)
    }
    component LabelText: Text {
        font.family:ui.fontFamily; font.pixelSize:13; color:ui.ink
        textFormat:Text.PlainText; elide:Text.ElideRight; verticalAlignment:Text.AlignVCenter
    }
    component Note: LabelText {font.pixelSize:12; color:ui.secondary}
    component Heading: LabelText {font.pixelSize:15; font.weight:Font.DemiBold}
    component Value: LabelText {
        font.family:ui.numberFont; font.weight:Font.DemiBold; font.features:({"tnum":1})
    }
    component Rule: Rectangle {Layout.fillWidth:true; implicitHeight:1; color:ui.line}
    component Status: RowLayout {
        id:mark
        required property string code
        spacing:6
        Rectangle {implicitWidth:7; implicitHeight:7; radius:4; color:panel.statusColor(mark.code)}
        Note {text:panel.statusName(mark.code); color:panel.statusColor(mark.code); font.weight:Font.Medium}
    }
    component Symbol: Rectangle {
        id:symbol
        required property string glyph
        required property color ink
        implicitWidth:34; implicitHeight:34; radius:10; color:ui.wash(ink,.09)
        Icon {anchors.centerIn:parent; name:symbol.glyph; ink:symbol.ink; width:18; height:18}
    }
    component Meter: Rectangle {
        required property real ratio
        required property color tint
        implicitHeight:5; Layout.fillWidth:true; radius:3; color:ui.line
        Rectangle {
            width:Math.max(0,Math.min(1,parent.ratio))*parent.width
            height:parent.height; radius:parent.radius; color:parent.tint
        }
    }
    component SwitchOption: RowLayout {
        id:setting
        required property string key
        required property string caption
        spacing:8
        LabelText {text:setting.caption}
        Toggle {
            objectName:"experimentSwitch_"+setting.key
            Accessible.name:setting.caption
            checked:!!panel.state[setting.key]
            onToggled:{
                panel.rejected=!stats.setExperimentOption(setting.key,checked)
                if (panel.rejected) toggle()
            }
        }
    }
    component SourceTool: RowLayout {
        id:tool
        required property string glyph
        required property color ink
        required property string title
        required property string note
        spacing:12; Layout.fillWidth:true; Layout.minimumHeight:panel.compact?40:46
        Symbol {glyph:tool.glyph; ink:tool.ink}
        ColumnLayout {
            Layout.fillWidth:true; Layout.minimumWidth:0; spacing:3
            LabelText {Layout.fillWidth:true; font.weight:Font.DemiBold; text:tool.title}
            Note {Layout.fillWidth:true; text:tool.note; wrapMode:Text.Wrap; maximumLineCount:2}
        }
    }

    contentItem: ColumnLayout {
        spacing:panel.gap
        RowLayout {
            Layout.fillWidth:true; spacing:12
            Heading {font.pixelSize:20; text:panel.en?"AI experiments":"AI 实验监控"}
            Item {Layout.fillWidth:true}
            OptionTabs {
                Layout.preferredWidth:panel.en?215:194
                options:[
                    {id:"overview",label:panel.en?"Monitor":"监控概览",objectName:"experimentsMonitor"},
                    {id:"settings",label:panel.en?"Sources":"来源管理",objectName:"experimentsSources"}
                ]
                value:panel.managing?"settings":"overview"
                onPicked:selected=>panel.managing=selected==="settings"
            }
            IconButton {objectName:"closeExperiments"; symbol:"close"; label:panel.en?"Close":"关闭"; onClicked:panel.close()}
        }
        ScrollView {
            id:view
            Layout.fillWidth:true; Layout.fillHeight:true; Layout.minimumHeight:0; Layout.minimumWidth:0
            clip:true; contentWidth:availableWidth; contentHeight:page.implicitHeight
            ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
            Loader {
                id:page
                width:view.availableWidth-10
                sourceComponent:panel.managing?sourcesPage:monitorPage
                onLoaded:view.contentItem.contentY=0
            }
        }
        Rule {}
        RowLayout {
            Layout.fillWidth:true; spacing:12
            SwitchOption {key:"enabled"; caption:panel.en?"Monitoring":"实验监控"}
            Item {Layout.fillWidth:true}
            SwitchOption {key:"reduce"; caption:panel.en?"Reduce overhead":"实验时降载"}
            Item {Layout.fillWidth:true}
            SwitchOption {key:"notify"; caption:panel.en?"Task notifications":"任务通知"}
        }
        Note {
            objectName:"experimentHint"
            visible:!!text; Layout.fillWidth:true; Layout.minimumWidth:0
            wrapMode:Text.Wrap; maximumLineCount:2
            text:panel.state.error || (panel.rejected?(panel.en?"Check the source or settings and try again.":"请检查来源或设置后重试。"):"")
            color:ui.danger
        }
    }

    Component {
        id:monitorPage
        ColumnLayout {
            id:monitor
            spacing:panel.compact?9:12
            readonly property int memoryWidth:panel.compact?142:174
            readonly property int fieldWidth:panel.compact?68:82
            readonly property int clockWidth:panel.compact?84:103
            readonly property int progressWidth:panel.compact?120:168
            readonly property int statusWidth:panel.compact?82:94
            RowLayout {
                Layout.fillWidth:true; spacing:8
                Heading {text:panel.en?"Devices":"设备负载"}
                Note {text:panel.suspended?"":panel.en?panel.running+" running":panel.running+" 项任务运行中"}
                Rectangle {visible:!!mode.text && !panel.suspended; implicitWidth:1; implicitHeight:13; color:ui.line}
                Note {
                    id:mode; objectName:"experimentMode"
                    Layout.minimumWidth:0; Layout.fillWidth:true
                    text:panel.state["protected"] ? (panel.en?"Memory protection":"低内存保护中") :
                         !panel.state.enabled ? (panel.en?"Monitoring paused":"监控已暂停") :
                         panel.unavailable ? (panel.en?panel.unavailable+" unavailable":panel.unavailable+" 个来源不可用"):
                         panel.state.reduced ? (panel.en?"Background load reduced":"后台降载中"):""
                    color:panel.suspended || panel.unavailable?panel.amber:ui.positive
                }
                Note {id:intervalLabel; text:panel.en?"Refresh interval":"刷新间隔"}
                Choice {
                    id:intervalChoice; objectName:"experimentInterval"
                    hoverEnabled:true
                    Layout.preferredWidth:86; Layout.minimumWidth:86
                    Layout.preferredHeight:32
                    readonly property var intervals:[0,1,2,5,10,30,60]
                    readonly property string help:panel.en ?
                        "Auto checks local tasks and logs every 6 s, snapshots every 10 s and SSH every 30 s. Other intervals are targets. Slow requests never overlap. Snapshots depend on the sender." :
                        "自动模式下，本机任务和日志每 6 秒、快照每 10 秒、SSH 每 30 秒查询一次。手动选择的是目标间隔。上次查询未结束时会等待，快照内容由共享端更新。"
                    model:intervals.map(seconds=>({id:seconds,label:seconds?seconds+(panel.en?" s":" 秒"):(panel.en?"Auto":"自动")}))
                    value:panel.state.interval || 0
                    font.pixelSize:13
                    Accessible.name:intervalLabel.text
                    Accessible.description:help
                    onPicked:seconds=>{
                        panel.rejected=!stats.setExperimentInterval(seconds)
                        if(panel.rejected)currentIndex=Qt.binding(()=>intervals.indexOf(value))
                    }
                    ToolTip {
                        objectName:"experimentIntervalTip"
                        parent:intervalChoice; x:intervalChoice.width-width; y:intervalChoice.height+5
                        visible:intervalChoice.hovered && !intervalChoice.popup.visible
                        delay:500; width:320; padding:10
                        contentItem:Note {text:intervalChoice.help; wrapMode:Text.Wrap; color:ui.ink}
                        background:GlassSurface {tone:"popup"}
                    }
                }
                ActionButton {
                    objectName:"refreshExperiments"; text:panel.en?"Refresh":"刷新"; flat:true; quiet:true
                    enabled:!panel.suspended; onClicked:stats.refreshExperiments()
                }
            }
            Rectangle {
                Layout.fillWidth:true; implicitHeight:gpus.implicitHeight+2*panel.inset
                radius:ui.panelRadius; color:ui.soft
                ColumnLayout {
                    id:gpus
                    x:panel.inset; y:panel.inset; width:parent.width-2*x; spacing:0
                    RowLayout {
                        Layout.fillWidth:true; Layout.bottomMargin:10; spacing:panel.gap
                        Note {Layout.fillWidth:true; text:panel.en?"Device / GPU":"设备 / 显卡"}
                        Note {Layout.preferredWidth:monitor.memoryWidth; text:panel.en?"Free / total VRAM":"可用显存 / 总显存"}
                        Repeater {
                            model:panel.en?["GPU load","Temp.","Power"]:["利用率","温度","功耗"]
                            Note {required property string modelData; Layout.preferredWidth:monitor.fieldWidth; text:modelData; horizontalAlignment:Text.AlignRight}
                        }
                    }
                    Note {
                        visible:!panel.devices.length; Layout.fillWidth:true; Layout.preferredHeight:48
                        text:panel.suspended?panel.statusName("paused"):(panel.en?"Waiting for device readings":"等待设备读数")
                    }
                    Repeater {
                        model:panel.devices.length
                        ColumnLayout {
                            id:device
                            required property int index
                            readonly property var row:panel.devices[index] || ({})
                            readonly property var host:row.host || ({})
                            readonly property var gpu:row.gpu || ({})
                            readonly property string status:panel.suspended?"paused":host.status || "waiting"
                            readonly property color tone:host.type==="local"?ui.chartBlue:ui.chartViolet
                            readonly property bool hasMemory:Number.isFinite(gpu.free) && Number.isFinite(gpu.total) && gpu.total>0
                            Layout.fillWidth:true; spacing:0
                            Rule {}
                            RowLayout {
                                Layout.fillWidth:true; Layout.preferredHeight:panel.compact?57:64; spacing:panel.gap
                                RowLayout {
                                    Layout.fillWidth:true; Layout.minimumWidth:0; spacing:10
                                    Symbol {glyph:device.host.type==="local"?"gpu":"network"; ink:device.tone}
                                    ColumnLayout {
                                        Layout.fillWidth:true; Layout.minimumWidth:0; spacing:3
                                        RowLayout {
                                            Layout.fillWidth:true; spacing:8
                                            LabelText {
                                                id:deviceLabel
                                                objectName:"deviceName_"+device.index
                                                Layout.maximumWidth:parent.width-linkState.implicitWidth-8; Layout.minimumWidth:0
                                                font.weight:Font.DemiBold; text:panel.title(device.host)
                                            }
                                            Status {id:linkState; code:device.status}
                                            Note {
                                                objectName:"deviceUpdate_"+device.index
                                                font.family:ui.numberFont; font.features:({"tnum":1})
                                                text:device.status==="ready" ? panel.updated(device.host).slice(-8) : ""
                                                visible:!!text && parent.width>=deviceLabel.implicitWidth+linkState.implicitWidth+implicitWidth+24
                                            }
                                            Item {Layout.fillWidth:true}
                                        }
                                        Note {
                                            objectName:"gpuName_"+device.index
                                            Layout.fillWidth:true; Layout.minimumWidth:0
                                            text:device.gpu.name || (device.status==="ready"?
                                                (panel.en?"No GPU readings":"暂无显卡读数") :
                                                panel.updated(device.host) || (panel.en?"No readings":"暂无读数"))
                                        }
                                    }
                                    HoverHandler {id:hostHover}
                                    ToolTip {
                                        id:hostTip; visible:hostHover.hovered; delay:500
                                        text:[panel.title(device.host),device.gpu.name,panel.updated(device.host)].filter(Boolean).join(" · ")
                                        contentItem:LabelText {text:hostTip.text; maximumLineCount:2}
                                        background:GlassSurface {tone:"popup"}
                                    }
                                }
                                ColumnLayout {
                                    Layout.preferredWidth:monitor.memoryWidth; Layout.maximumWidth:monitor.memoryWidth
                                    Layout.minimumWidth:monitor.memoryWidth; spacing:6
                                    Value {
                                        objectName:"freeVram_"+device.index; Layout.fillWidth:true
                                        text:device.hasMemory?panel.number(device.gpu.free,2)+" / "+panel.number(device.gpu.total,2)+" GiB":"—"
                                        font.pixelSize:panel.compact?13:14
                                    }
                                    Meter {
                                        visible:device.hasMemory
                                        ratio:device.hasMemory?device.gpu.free/device.gpu.total:0
                                        tint:device.tone
                                    }
                                }
                                Repeater {
                                    model:3
                                    Value {
                                        required property int index
                                        Layout.preferredWidth:monitor.fieldWidth; Layout.minimumWidth:0
                                        text:panel.number([device.gpu.usage,device.gpu.temp,device.gpu.power][index],1,[" %"," °C"," W"][index])
                                        horizontalAlignment:Text.AlignRight; font.pixelSize:panel.compact?14:16
                                        color:text==="—"?ui.disabledText:ui.ink
                                    }
                                }
                            }
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth:true; Layout.topMargin:2; spacing:10
                Heading {text:panel.en?"Tasks":"实验任务"}
                Note {text:panel.tasks.length>0?String(panel.tasks.length):""}
                Item {Layout.fillWidth:true}
                ActionButton {
                    objectName:"experimentManageSources"; flat:true; quiet:true
                    text:panel.en?"Manage sources":"管理来源"
                    onClicked:panel.managing=true
                }
            }
            ColumnLayout {
                Layout.fillWidth:true; spacing:0
                visible:panel.tasks.length>0
                RowLayout {
                    Layout.fillWidth:true; Layout.bottomMargin:10; spacing:panel.gap
                    Note {Layout.fillWidth:true; text:panel.en?"Task / Source":"任务 / 来源"}
                    Note {Layout.preferredWidth:monitor.progressWidth; text:panel.en?"Progress":"进度"}
                    Note {Layout.preferredWidth:monitor.clockWidth; text:panel.en?"Elapsed":"已用时间"; horizontalAlignment:Text.AlignRight}
                    Note {Layout.preferredWidth:monitor.clockWidth; text:panel.en?"Remaining":"预计剩余"; horizontalAlignment:Text.AlignRight}
                    Note {Layout.preferredWidth:monitor.statusWidth; text:panel.en?"Status":"状态"; horizontalAlignment:Text.AlignRight}
                }
                Repeater {
                    model:panel.tasks.length
                    ColumnLayout {
                        id:task
                        required property int index
                        readonly property var row:panel.tasks[index] || ({})
                        readonly property var job:row.job || ({})
                        readonly property var host:row.host || ({})
                        readonly property string status:row.status || "unknown"
                        readonly property color tone:status==="failed"?ui.danger:status==="completed"?ui.positive:
                            status!=="running"?ui.secondary:job.kind==="infer"?ui.chartViolet:job.kind==="eval"?ui.chartMint:ui.chartBlue
                        readonly property bool hasProgress:Number.isFinite(job.progress)
                        readonly property bool hasSteps:Number.isFinite(job.current) && Number.isFinite(job.total) && job.total>0
                        Layout.fillWidth:true; spacing:0
                        Rule {}
                        RowLayout {
                            Layout.fillWidth:true; Layout.preferredHeight:panel.compact?55:62; spacing:panel.gap
                            RowLayout {
                                Layout.fillWidth:true; Layout.minimumWidth:0; spacing:10
                                Rectangle {
                                    implicitWidth:4; implicitHeight:32; radius:2
                                    color:task.tone
                                }
                                ColumnLayout {
                                    Layout.fillWidth:true; Layout.minimumWidth:0; spacing:3
                                    LabelText {
                                        objectName:"experimentTask_"+task.index; Layout.fillWidth:true
                                        font.weight:Font.DemiBold; text:task.job.name || panel.kindLabel(task.job.kind)
                                    }
                                    Note {
                                        Layout.fillWidth:true; Layout.minimumWidth:0
                                        text:(task.job.name?panel.kindLabel(task.job.kind)+" · ":"")+panel.title(task.host)
                                    }
                                }
                                HoverHandler {id:taskHover}
                                ToolTip {
                                    id:taskTip; visible:taskHover.hovered; delay:500
                                    text:[task.job.name,panel.title(task.host),panel.updated(task.host)].filter(Boolean).join(" · ")
                                    contentItem:LabelText {text:taskTip.text; maximumLineCount:2}
                                    background:GlassSurface {tone:"popup"}
                                }
                            }
                            ColumnLayout {
                                Layout.preferredWidth:monitor.progressWidth; Layout.minimumWidth:monitor.progressWidth
                                Layout.maximumWidth:monitor.progressWidth; spacing:6
                                RowLayout {
                                    Layout.fillWidth:true; spacing:5
                                    Value {
                                        objectName:"experimentProgress_"+task.index
                                        text:task.hasProgress?panel.number(task.job.progress,1," %"):task.hasSteps?"":"—"
                                        color:task.hasProgress?task.tone:ui.disabledText
                                    }
                                    Note {
                                        Layout.fillWidth:true; Layout.minimumWidth:0; horizontalAlignment:Text.AlignRight
                                        visible:task.hasSteps
                                        text:task.hasSteps?task.job.current+" / "+task.job.total:""
                                        font.family:ui.numberFont; font.features:({"tnum":1})
                                        HoverHandler {id:stepHover}
                                        ToolTip.visible:truncated && stepHover.hovered; ToolTip.text:text
                                    }
                                }
                                Meter {
                                    visible:task.hasProgress
                                    ratio:task.hasProgress?task.job.progress/100:0; tint:task.tone
                                }
                            }
                            Value {
                                Layout.preferredWidth:monitor.clockWidth; horizontalAlignment:Text.AlignRight
                                text:panel.duration(task.job.elapsed); font.weight:Font.Medium
                            }
                            Value {
                                objectName:"experimentEta_"+task.index
                                Layout.preferredWidth:monitor.clockWidth; horizontalAlignment:Text.AlignRight
                                text:task.status==="running"?panel.duration(task.job.eta):"—"
                                font.weight:Font.Medium; color:text==="—"?ui.disabledText:ui.ink
                            }
                            Item {
                                Layout.preferredWidth:monitor.statusWidth; implicitHeight:24
                                Status {anchors.right:parent.right; anchors.verticalCenter:parent.verticalCenter; code:task.status}
                            }
                        }
                    }
                }
            }
            ColumnLayout {
                visible:panel.tasks.length===0; Layout.fillWidth:true; Layout.topMargin:panel.compact?4:16; spacing:8
                Symbol {Layout.alignment:Qt.AlignHCenter; glyph:"sensors"; ink:ui.accent}
                LabelText {
                    objectName:"experimentEmpty"; Layout.fillWidth:true; horizontalAlignment:Text.AlignHCenter
                    text:panel.suspended?(panel.en?"Monitoring paused":"监控已暂停"):
                        (panel.en?"No tasks detected":"尚未识别到实验任务")
                    font.weight:Font.DemiBold
                }
                Note {
                    Layout.fillWidth:true; horizontalAlignment:Text.AlignHCenter; wrapMode:Text.Wrap
                    text:panel.state["protected"]?(panel.en?"Monitoring resumes when memory recovers.":"内存恢复后将自动继续监控。"):
                        !panel.state.enabled?(panel.en?"Turn on monitoring below to detect tasks.":"开启下方的实验监控后，将自动识别任务。"):
                        (panel.en?"Start training, inference or evaluation, or add a progress file in Sources.":"启动训练、推理或评测任务，或在来源管理中添加进度文件。")
                }
            }
        }
    }

    Component {
        id:sourcesPage
        ColumnLayout {
            id:settings
            spacing:panel.compact?8:11
            property string editingId:""
            readonly property string aliasName:aliasEntry.text.trim()
            readonly property string jsonPath:remoteEntry.text.trim().replace(/\\/g,"/")
            readonly property bool badAlias:aliasName.length>0 &&
                (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(aliasName) || /^[0-9.]+$/.test(aliasName))
            readonly property bool badPath:jsonPath.length>0 &&
                (!/^(?:[A-Za-z]:)?\/[A-Za-z0-9\u0080-\uffff._ \/-]{1,230}\.json$/i.test(jsonPath) ||
                    jsonPath.includes("//") || jsonPath.split("/").includes(".."))
            function connectHost(type) {
                if (addSsh.enabled && panel.add(type,aliasName+(jsonPath?" "+jsonPath:""))) {
                    aliasEntry.clear()
                    remoteEntry.clear()
                }
            }
            Heading {text:panel.en?"Add a source":"添加来源"}
            Rectangle {
                Layout.fillWidth:true; color:ui.soft; radius:ui.panelRadius
                implicitHeight:inputs.implicitHeight+2*panel.inset
                ColumnLayout {
                    id:inputs
                    x:panel.inset; y:x; width:parent.width-2*x; spacing:panel.compact?6:7
                    SourceTool {
                        glyph:"disk_read"; ink:ui.chartBlue
                        title:panel.en?"Progress file":"进度文件"
                        note:panel.en?"Track a JSON, JSONL or text log.":"跟踪 JSON、JSONL 或文本日志中的任务进度。"
                        ActionButton {
                            objectName:"addExperimentLog"; text:panel.en?"Choose file":"选择文件"
                            onClicked:panel.add("log")
                        }
                    }
                    Rule {}
                    SourceTool {
                        glyph:"download"; ink:ui.chartViolet
                        title:panel.en?"Device snapshot":"设备快照"
                        note:panel.en?"Read the snapshot shared by another PC running Desktop Stats.":"读取另一台电脑通过 Desktop Stats 共享的快照。"
                        ActionButton {
                            objectName:"addExperimentSnapshot"; text:panel.en?"Choose file":"选择文件"
                            onClicked:panel.add("snapshot")
                        }
                    }
                    Rule {}
                    SourceTool {
                        glyph:"network"; ink:ui.chartMint
                        title:panel.en?"SSH host":"SSH 主机"
                        note:panel.en?"Read GPU and task data using a trusted OpenSSH alias with non-interactive login.":"使用已配置免交互登录的可信 OpenSSH 别名，只读查询 GPU 与任务。"
                    }
                    RowLayout {
                        Layout.fillWidth:true; spacing:8
                        TextField {
                            id:aliasEntry
                            objectName:"experimentAlias"; Layout.fillWidth:true; Layout.preferredWidth:155; Layout.minimumWidth:92
                            implicitHeight:35; leftPadding:10; rightPadding:8; maximumLength:128
                            font.family:ui.fontFamily; font.pixelSize:13; color:ui.ink
                            placeholderText:panel.en?"SSH alias":"主机别名"; placeholderTextColor:ui.secondary
                            Accessible.name:placeholderText; selectByMouse:true
                            background:GlassSurface {tone:"field"; focused:aliasEntry.activeFocus}
                            onAccepted:if(addSsh.enabled)settings.connectHost("ssh")
                        }
                        TextField {
                            id:remoteEntry
                            objectName:"experimentRemotePath"; Layout.fillWidth:true; Layout.preferredWidth:320; Layout.minimumWidth:120
                            implicitHeight:35; leftPadding:10; rightPadding:8; maximumLength:512
                            font.family:ui.fontFamily; font.pixelSize:13; color:ui.ink
                            placeholderText:panel.en?"Remote JSON path (optional)":"远程 JSON 绝对路径（可选）"; placeholderTextColor:ui.secondary
                            Accessible.name:placeholderText; selectByMouse:true
                            background:GlassSurface {tone:"field"; focused:remoteEntry.activeFocus}
                            onAccepted:if(addSsh.enabled)settings.connectHost("ssh")
                        }
                        ActionButton {
                            objectName:"addExperimentSshConfig"; text:panel.en?"Pick config":"选配置"
                            enabled:addSsh.enabled
                            onClicked:settings.connectHost("ssh-file")
                            ToolTip.visible:hovered; ToolTip.text:panel.en?"Connect with a different SSH config file":"选择其他 SSH 配置文件后添加主机"
                        }
                        ActionButton {
                            id:addSsh; objectName:"addExperimentSsh"; text:panel.en?"Add host":"添加主机"; accent:true
                            enabled:settings.aliasName.length>0 && !settings.badAlias && !settings.badPath
                            onClicked:settings.connectHost("ssh")
                        }
                    }
                    Note {
                        Layout.fillWidth:true; wrapMode:Text.Wrap
                        color:settings.badAlias || settings.badPath?ui.danger:ui.secondary
                        text:settings.badAlias?(panel.en?"Enter a host alias from your SSH config without a user name or IP address.":"请填写 SSH 配置中的主机别名，勿输入用户名或 IP 地址。"):
                            settings.badPath?(panel.en?"Use an absolute .json path with letters, digits, spaces, dots, slashes, hyphens or underscores.":"请填写 .json 绝对路径，可使用中文、字母、数字、空格、点、斜杠、短横线或下划线。"):
                            panel.en?"Use a trusted local config with a direct Host entry. Paths can look like /runs/progress.json or D:/runs/progress.json.":
                            "仅选可信的本地直连配置，默认使用 ~/.ssh/config。路径示例为 /runs/progress.json 或 D:/runs/progress.json。"
                    }
                }
            }
            RowLayout {
                Layout.fillWidth:true
                Heading {text:panel.en?"Monitored sources":"监控来源"}
                Note {text:panel.hosts.length}
                Item {Layout.fillWidth:true}
                Note {
                    visible:!!settings.editingId
                    text:panel.en?"Up to 32 characters. Leave blank to restore the default name.":"最多 32 个字符，留空恢复默认名称。"
                }
            }
            Repeater {
                // The list length stays stable while readings and source labels refresh.
                model:panel.hosts.length
                RowLayout {
                    id:entry
                    required property int index
                    readonly property var host:panel.hosts[index] || ({})
                    readonly property bool local:host.type==="local"
                    readonly property bool editing:!!host.id && settings.editingId===host.id
                    function rename() {
                        settings.editingId=host.id
                        // Keep a draft, independent of the one-second monitor updates.
                        draft.text=host.alias || ""
                        draft.forceActiveFocus()
                        draft.selectAll()
                    }
                    function finish(save) {
                        if(save && !stats.renameExperimentSource(host.id,draft.text.trim())) {
                            panel.rejected=true
                            draft.forceActiveFocus()
                            return
                        }
                        panel.rejected=false
                        settings.editingId=""
                        renameButton.forceActiveFocus()
                    }
                    Layout.fillWidth:true; spacing:10
                    Icon {name:entry.local?"gpu":entry.host.type==="log"?"disk_read":entry.host.type==="ssh"?"network":"download"; ink:ui.accent; width:16; height:16}
                    ColumnLayout {
                        visible:!entry.editing
                        Layout.fillWidth:true; Layout.minimumWidth:0; spacing:3
                        LabelText {
                            objectName:"experimentSourceTitle_"+entry.host.id
                            Layout.fillWidth:true; Layout.minimumWidth:0
                            text:panel.title(entry.host); font.weight:Font.Medium
                        }
                        Note {
                            Layout.fillWidth:true; Layout.minimumWidth:0
                            text:[entry.local && !entry.host.alias?"":panel.sourceType(entry.host.type),
                                  !entry.local && entry.host.alias?entry.host.defaultName:"",
                                  panel.updated(entry.host)].filter(Boolean).join("   ·   ")
                        }
                    }
                    TextField {
                        id:draft; objectName:"experimentName_"+entry.host.id
                        visible:entry.editing
                        Layout.fillWidth:true; Layout.minimumWidth:0
                        implicitHeight:35; leftPadding:10; rightPadding:8; maximumLength:32
                        font.family:ui.fontFamily; font.pixelSize:13; color:ui.ink
                        placeholderText:entry.host.defaultName || panel.title(entry.host)
                        placeholderTextColor:ui.secondary; selectByMouse:true
                        Accessible.name:(panel.en?"Display name for ":"显示名称  ")+placeholderText
                        background:GlassSurface {tone:"field"; focused:draft.activeFocus}
                        onAccepted:entry.finish(true)
                        Keys.onEscapePressed:event=>{event.accepted=true; entry.finish(false)}
                    }
                    Status {code:panel.suspended?"paused":entry.host.status || "waiting"}
                    ActionButton {
                        id:renameButton; objectName:"experimentRename_"+entry.host.id
                        text:entry.editing?(panel.en?"Save":"保存"):(panel.en?"Rename":"重命名")
                        flat:!entry.editing; quiet:true; accent:entry.editing
                        enabled:entry.editing || !settings.editingId
                        Accessible.name:text+" "+panel.title(entry.host)
                        onClicked:entry.editing?entry.finish(true):entry.rename()
                    }
                    Item {visible:entry.local && !entry.editing; Layout.preferredWidth:secondaryAction.implicitWidth}
                    ActionButton {
                        id:secondaryAction
                        objectName:entry.editing?"experimentCancel_"+entry.host.id:"experimentRemove_"+(entry.index-1)
                        text:entry.editing?(panel.en?"Cancel":"取消"):(panel.en?"Remove":"移除")
                        visible:entry.editing || !entry.local
                        enabled:entry.editing || !settings.editingId
                        flat:true; quiet:true
                        Accessible.name:text+" "+panel.title(entry.host)
                        onClicked:entry.editing?entry.finish(false):panel.remove(entry.host.id)
                    }
                }
            }
            Rule {}
            SourceTool {
                glyph:"upload"; ink:ui.accent
                title:panel.en?"Share this PC’s snapshot":"共享本机快照"
                note:panel.state.sharing?(panel.state.sharePath || ""):
                    (panel.en?"Write GPU and task updates to a file that another PC can read.":"持续写入本机 GPU 和任务状态，供其他电脑读取。")
                ActionButton {
                    objectName:"experimentShare"; text:panel.state.sharing?(panel.en?"Stop sharing":"停止共享"):(panel.en?"Choose location":"选择保存位置")
                    onClicked:panel.state.sharing?panel.remove("share"):panel.add("share")
                }
            }
        }
    }
}
