import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

ColumnLayout {
    id: root
    objectName: "topBarSettings"
    property bool active: false
    property Item headerHost: null
    readonly property bool toolbarTabs:width>=760
    property Item scrollHost: null
    property real viewportY: 0
    property string selectedItem: ""
    property string addingPlacement: "right"
    property bool barOptionsOpen: false
    property bool placementOpen: false
    property bool editingStyle:false
    readonly property string section:barOptionsOpen?"options":editingStyle?"style":"metrics"
    function openSection(name) {
        editingStyle=name==="style"
        barOptionsOpen=name==="options"
    }
    onSectionChanged: {
        cancelDrag()
        if (scrollHost) {scrollHost.cancelFlick();scrollHost.contentY=0}
        if(section!=="style")designExampleRows=[]
    }
    readonly property var config: stats.draft.top_bar
    readonly property var rows: { const revision = stats.sensorRevision; const draft = stats.draft; return active ? stats.topBarDraftRows() : [] }
    readonly property var selected: config.items.find(item => item.id === selectedItem)
    readonly property var selectedRow: rows.find(item => item.id === selectedItem) || ({})
    readonly property bool groupPopupOpen:selectedInspector.groupPopupOpen
    readonly property bool pendingGroupEdits:selectedInspector.pendingGroupEdits
    readonly property var sensorChoices:{if(!root.active || !picker.opened)return [];const revision=stats.sensorRevision;return stats.sensorRows}
    readonly property bool sideInspector: width >= 740
    readonly property bool splitView:sideInspector && !!scrollHost
    readonly property int inspectorWidth: width >= 900 ? 368 : 298
    readonly property string addLabel:ui.t("添加内容")
    readonly property bool unapplied: JSON.stringify(config) !== JSON.stringify(stats.saved.top_bar)
    readonly property var liveStatus: stats.topBarStatus || ({})
    readonly property var appearance: config.appearance || ({follow_global:true,skin:"glass",glass_transparency:50})
    readonly property string appearanceSkin: (appearance.follow_global ? stats.draft.skin : appearance.skin) === "minimal" ? "glass" : (appearance.follow_global ? stats.draft.skin : appearance.skin)
    readonly property real appearanceTransparency: appearance.follow_global ? stats.draft.glass_transparency : appearance.glass_transparency
    readonly property string selectedDesign:appearance.design || "classic"
    readonly property bool compactDesigns:width<660
    readonly property var designOptions:[
        {id:"classic",label:ui.t("经典菜单栏"),note:ui.t("轻盈留白")},
        {id:"capsule",label:ui.t("分组胶囊"),note:ui.t("清晰分组")},
        {id:"instrument",label:ui.t("精密仪表"),note:ui.t("精确对齐")}
    ]
    property var designExampleRows:[]
    readonly property var previewConfig: {
        const value=Object.assign({},stats.draft)
        if(appearance.follow_global===false){value.skin=appearance.skin;value.glass_transparency=appearance.glass_transparency}
        if(value.skin==="minimal")value.skin="glass"
        value.bar_design=selectedDesign
        return value
    }
    readonly property real headerHeight: fixedHeader.height
    readonly property real stickyHeaderInset: headerHost ? 0 : fixedHeader.height + 10
    readonly property bool dragging: dragActive
    property string draggedId: ""
    property bool dragActive: false
    property string dropPlacement: ""
    property string dropBeforeId: ""
    property point dragScenePoint: Qt.point(0, 0)
    signal revealInspector(var item)
    spacing: 10
    Theme { id: ui }

    function rowFor(identifier) { return rows.find(row => row.id === identifier) || ({}) }
    function refreshDesignExamples(){
        if(!active || section!=="style"){designExampleRows=[];return}
        const examples=rows.slice(0,2).map(row=>{
            const leaf=row.grouped && (row.group_rows || []).length?row.group_rows[0]:row
            return Object.assign({},leaf,{grouped:false,group_rows:[],style:"icon_value",placement:"right"})
        })
        if(JSON.stringify(examples)!==JSON.stringify(designExampleRows))designExampleRows=examples
    }
    Timer {objectName:"topBarDesignSamplesTimer";interval:2000;running:root.active && root.section==="style";repeat:true;triggeredOnStart:true;onTriggered:root.refreshDesignExamples()}
    function chooseMetric(identifier) {
        if(identifier && stats.addTopBarMetric(identifier)){
            const items=stats.draft.top_bar.items
            root.selectedItem=items[items.length-1].id
            if(addingPlacement!=="right")stats.placeTopBarMetric(root.selectedItem,"",addingPlacement)
            Qt.callLater(root.revealCurrentInspector)
            picker.close()
        }
    }
    function refreshChoices() {
        if(!picker.opened)return
        const q=query.text.toLowerCase().trim()
        const ids=sensorChoices.filter(row=>!q || [row.label,row.search,row.hardware_name,row.unit].join(" ").toLowerCase().includes(q)).map(row=>row.id)
        const oldId=picker.choiceIds[choices.currentIndex]
        if(JSON.stringify(ids)!==JSON.stringify(picker.choiceIds)){
            const hadFocus=choices.activeFocus || !!(choices.currentItem && choices.currentItem.activeFocus)
            const previous=choices.currentIndex
            picker.choiceIds=ids
            choices.currentIndex=ids.length?Math.max(0,ids.includes(oldId)?ids.indexOf(oldId):Math.min(previous,ids.length-1)):-1
            if(hadFocus)Qt.callLater(()=>{if(choices.currentItem)choices.currentItem.forceActiveFocus()})
        }
    }
    onSensorChoicesChanged:refreshChoices()
    function selectItem(identifier) { openSection("metrics");selectedItem = identifier; Qt.callLater(revealCurrentInspector) }
    function revealCurrentInspector() {
        if (!selected)return
        if (!splitView) {root.revealInspector(selectedInspector);return}
        selectedInspector.scrollView.cancelFlick()
        selectedInspector.scrollView.contentY=0
        const row=leftZone.findCard(selectedItem) || rightZone.findCard(selectedItem)
        if(row)revealIn(listView,row)
    }
    function revealIn(view,control) {
        const y=control.mapToItem(view.contentItem,0,0).y
        const end=y+control.height
        let target=view.contentY
        if(y<target+3)target=y-3
        else if(end>target+view.height-3)target=end+3-view.height
        view.contentY=Math.max(0,Math.min(target,view.contentHeight-view.height))
    }
    function revealControl(control) {
        if(!active || !control || !control.visible)return
        if(section==="options"){
            for(let node=control;node;node=node.parent){
                if(node===barOptions){root.revealInspector(control);break}
            }
            return
        }
        if(section!=="metrics")return
        let node=control
        while(node && node!==metricsBody) {
            if(splitView && (node===listView || node===selectedInspector.scrollView)){
                revealIn(node,control)
                return
            }
            node=node.parent
        }
        if(node && !splitView)root.revealInspector(control)
    }
    Connections {
        target:root.Window.window
        enabled:root.active && root.section!=="style"
        function onActiveFocusItemChanged() {
            const focused=root.Window.window.activeFocusItem
            if(focused && focused.visualFocus)Qt.callLater(root.revealControl,focused)
        }
    }
    function stateLabel() {
        const state = liveStatus.state || "disabled"
        if (["failed", "error", "unavailable", "unsupported"].includes(state)) return ui.t("无法显示")
        if (state === "partial") return ui.t("部分显示器不可用")
        if (!stats.saved.top_bar.enabled) return ui.t("未启用")
        if (state === "paused" || liveStatus.paused === true) return ui.t("已暂停")
        if (state === "missing_screen") return ui.t("未连接显示器")
        return state === "ready" ? ui.t("运行中") : ui.t("等待显示")
    }
    function stateDetail() {
        if (!stats.saved.top_bar.enabled && liveStatus.state === "disabled") return ""
        return liveStatus.detail || liveStatus.reason || (liveStatus.errors || []).join("\n") || ""
    }
    function cancelDrag() {
        dragActive = false; draggedId = ""; dropPlacement = ""; dropBeforeId = ""
    }
    function updateDrag(scenePoint) {
        dragScenePoint = scenePoint
        dropPlacement = ""; dropBeforeId = ""
        const inHeader = fixedHeader.mapFromItem(null, scenePoint.x, scenePoint.y)
        if (inHeader.x >= 0 && inHeader.x <= fixedHeader.width && inHeader.y >= 0 && inHeader.y <= fixedHeader.height) return
        const local=listView.mapFromItem(null,scenePoint.x,scenePoint.y)
        if(root.splitView && (local.y<0 || local.y>listView.height))return
        for (const zone of [leftZone, rightZone]) {
            const point = zone.mapFromItem(null, scenePoint.x, scenePoint.y)
            if (point.x >= 0 && point.x <= zone.width && point.y >= 0 && point.y <= zone.height) {
                dropPlacement = zone.placement
                dropBeforeId = zone.beforeAt(point.y)
                return
            }
        }
    }
    function finishDrag() {
        const identifier = draggedId, before = dropBeforeId, placement = dropPlacement
        const valid = dragActive && !!placement && identifier !== before
        cancelDrag()
        if (valid && stats.placeTopBarMetric(identifier, before, placement)) selectedItem = identifier
    }
    function moveWithinZone(identifier, delta) {
        const item = config.items.find(value => value.id === identifier)
        if (!item) return
        const placement = item.prefs.placement || "right"
        const peers = config.items.filter(value => (value.prefs.placement || "right") === placement)
        const index = peers.findIndex(value => value.id === identifier)
        if (index + delta < 0 || index + delta >= peers.length) return
        const before = delta < 0 ? peers[index - 1].id : (peers[index + 2] ? peers[index + 2].id : "")
        stats.placeTopBarMetric(identifier, before, placement)
    }
    onConfigChanged: {
        if (draggedId && !config.items.some(item => item.id === draggedId)) cancelDrag()
        if (!config.items.some(item => item.id === selectedItem)) selectedItem = config.items.length ? config.items[0].id : ""
        Qt.callLater(root.refreshDesignExamples)
    }
    onActiveChanged: {if (!active) {cancelDrag();selectedInspector.cancelGroupEditing();designExampleRows=[]}else Qt.callLater(root.refreshDesignExamples)}
    Keys.onShortcutOverride: function(event) { if (dragging && event.key === Qt.Key_Escape) event.accepted = true }
    Keys.onEscapePressed: function(event) { if (dragging || draggedId) { cancelDrag(); event.accepted = true } }
    Timer {
        interval: 40; repeat: true; running: root.dragging && !!root.scrollHost
        onTriggered: {
            const flick = root.splitView ? listView : root.scrollHost
            const point = flick.mapFromItem(null, root.dragScenePoint.x, root.dragScenePoint.y)
            const delta = point.y < root.stickyHeaderInset + 24 ? -12 : point.y > flick.height - 28 ? 12 : 0
            if (delta) {
                flick.contentY = Math.max(0, Math.min(Math.max(0, flick.contentHeight - flick.height), flick.contentY + delta))
                root.updateDrag(root.dragScenePoint)
            }
        }
    }
    component PlainTip: ToolTip {
        id: tip
        delay: 650
        contentItem: Text { text: tip.text; textFormat: Text.PlainText; color: ui.ink; font.family: ui.fontFamily; font.pixelSize: 11; wrapMode: Text.Wrap; width: Math.min(360, implicitWidth) }
        background: GlassSurface { tone: "popup"; radius: 7 }
    }
    Item {
        id: headerSlot
        Layout.fillWidth: true
        implicitHeight: root.headerHost ? 0 : fixedHeader.height + 8
        z: 30
        Item {
            id: fixedHeader
            objectName: "topBarFixedHeader"
            parent: root.headerHost || headerSlot
            width: parent.width
            height: headerContent.implicitHeight+(root.toolbarTabs?4:48)
            y: root.headerHost ? 0 : Math.max(0, root.viewportY - headerSlot.y)
            z: 30
            Rectangle { visible: !root.headerHost; anchors.fill: parent; anchors.topMargin: -8; color: ui.translucentBackdrop ? (ui.dark ? "#e6242426" : "#d9ffffff") : ui.fallback }
            ColumnLayout {
                id: headerContent
                x: 0; y: 0; width: parent.width
                spacing: 3
                RowLayout {
                    id:titleRow;Layout.fillWidth: true;Layout.minimumHeight:36;spacing:10
                    Text { objectName: "topBarTitle"; text: ui.t("顶部栏"); textFormat: Text.PlainText; color: ui.ink; font.family: ui.fontFamily; font.pixelSize: ui.pageTitle; font.weight: Font.DemiBold }
                    Item { Layout.fillWidth: true }
                    Text {
                        objectName:"topBarLiveState";text:root.stateLabel();textFormat:Text.PlainText
                        color:ui.muted;font.family:ui.fontFamily;font.pixelSize:13
                        Layout.maximumWidth:root.toolbarTabs?Math.max(98,(fixedHeader.width-barSections.width)/2-64):180;elide:Text.ElideRight
                        HoverHandler {id:statusHint}
                        PlainTip {visible:statusHint.hovered;text:root.stateLabel()+" · "+ui.t("即时生效")}
                    }
                    Toggle {
                        objectName:"topBarEnabled";checked:stats.saved.top_bar.enabled;Accessible.name:ui.t("启用顶部栏")
                        ToolTip.visible:hovered;ToolTip.text:ui.t("即时生效")
                        onToggled:stats.setTopBarEnabled(checked)
                    }
                }
                Text {
                    id: runtimeMessage
                    objectName: "topBarRuntimeMessage"
                    Layout.fillWidth: true
                    visible: text.length > 0
                    text: root.stateDetail()
                    textFormat: Text.PlainText
                    color: ui.muted; font.family: ui.fontFamily; font.pixelSize: 12
                    wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                    MouseArea { id: statusHover; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                    PlainTip { visible: statusHover.containsMouse; text: runtimeMessage.text }
                }
                OptionTabs {
                    id:barSections;objectName:"barWorkspaceTabs";parent:fixedHeader;underline:false
                    x:root.toolbarTabs?Math.round((fixedHeader.width-width)/2):0
                    y:root.toolbarTabs?0:headerContent.implicitHeight+8
                    width:root.toolbarTabs?Math.min(Math.max(344,implicitWidth),fixedHeader.width-404):fixedHeader.width
                    options:[{id:"metrics",label:ui.t("显示内容"),objectName:"barMetricsTab"},
                             {id:"style",label:ui.t("外观"),objectName:"barAppearanceTab"},
                             {id:"options",label:ui.t("更多设置"),objectName:"topBarOptionsToggle"}]
                    value:root.section;onPicked:name=>root.openSection(name)
                }
            }
        }
    }
    Item {
        id:previewStage;objectName:"topBarPreviewStage"
        Layout.fillWidth:true;implicitHeight:root.config.height+(root.toolbarTabs?48:32);visible:!root.barOptionsOpen
        Rectangle {
            anchors.fill:parent;radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
        }
        RowLayout {
            visible:root.toolbarTabs
            x:16;y:9;width:parent.width-32;height:18;spacing:12
            Text {
                objectName:"topBarLiveCaption"
                text:ui.t("实时预览");font.family:ui.fontFamily;font.pixelSize:ui.bodySize
                font.weight:Font.DemiBold;color:ui.ink
            }
            Text {
                visible:root.rows.length>1
                Layout.fillWidth:true;horizontalAlignment:Text.AlignRight;elide:Text.ElideRight
                text:ui.t("拖动调整顺序");font.family:ui.fontFamily;font.pixelSize:ui.captionSize;color:ui.secondary
            }
        }
        // Only the bar itself needs a contrasting background to show its opacity.
        Rectangle {
            anchors.fill:barSample;radius:ui.controlRadius
            gradient:Gradient {
                orientation:Gradient.Horizontal
                GradientStop {position:0;color:barSample.darkMaterial?"#314666":"#c3d8f1"}
                GradientStop {position:1;color:barSample.darkMaterial?"#384956":"#bed9d9"}
            }
        }
        TopBarPreviewStrip {
        id:barSample;objectName:"topBarMainPreview";framed:true
        x:16;y:root.toolbarTabs?34:16;width:parent.width-32

        rows: root.rows; barHeight: root.config.height; itemSpacing: root.config.spacing
        barEnabled: stats.saved.top_bar.enabled; unapplied: root.unapplied; selectedId: root.selectedItem
        appearanceConfig:root.previewConfig;freezeModel:root.dragging || !!root.draggedId
        onSelected: identifier => root.selectItem(identifier)
        onReordered:(identifier,before,placement)=>{if(stats.placeTopBarMetric(identifier,before,placement))root.selectedItem=identifier}
        }
    }
    ColumnLayout {
        objectName:"topBarDesignSelector";visible:root.section==="style";Layout.fillWidth:true;Layout.topMargin:root.compactDesigns?2:6;spacing:root.compactDesigns?8:12
        Text {text:ui.t("整体外观");font.family:ui.fontFamily;font.pixelSize:14;color:ui.ink;font.weight:Font.DemiBold}
        GridLayout {
            Layout.fillWidth:true;columns:root.compactDesigns?1:3;uniformCellWidths:true;columnSpacing:12;rowSpacing:8
            Repeater {model:root.designOptions
                ItemDelegate {
                    id:designTile;required property var modelData
                    readonly property bool chosen:root.selectedDesign===modelData.id
                    objectName:"topBarDesign_"+modelData.id
                    Layout.fillWidth:true;Layout.minimumWidth:0;implicitHeight:root.compactDesigns?56:94;padding:root.compactDesigns?8:12
                    focusPolicy:Qt.StrongFocus
                    Accessible.role:Accessible.RadioButton;Accessible.checked:chosen
                    Accessible.name:modelData.label+" · "+modelData.note
                    onClicked:stats.changeTopBarAppearance("design",modelData.id)
                    PressFeedback {id:designPress;targetButton:designTile}
                    background:Rectangle {
                        scale:designPress.factor
                        radius:ui.panelRadius;color:designTile.hovered?ui.cardHover:ui.card
                        border.width:designTile.visualFocus?2:1
                        border.color:designTile.visualFocus?ui.accent:designTile.chosen?ui.selectedLine:ui.panelLine
                        Behavior on color {enabled:ui.motionAllowed;ColorAnimation {duration:100}}
                    }
                    contentItem:GridLayout {scale:designPress.factor;columns:root.compactDesigns?2:1;columnSpacing:12;rowSpacing:root.compactDesigns?3:6
                        TopBarPreviewStrip {
                            objectName:"topBarDesignSample_"+designTile.modelData.id
                            Layout.row:root.compactDesigns?0:0;Layout.column:root.compactDesigns?1:0
                            Layout.rowSpan:1
                            Layout.fillWidth:true;Layout.preferredHeight:32
                            sampleOnly:true;interactivePreview:false;barHeight:32;itemSpacing:8
                            rows:width>=260?root.designExampleRows:root.designExampleRows.slice(0,1)
                            appearanceConfig:Object.assign({},root.previewConfig,{bar_design:designTile.modelData.id})
                        }
                        RowLayout {Layout.row:root.compactDesigns?0:1;Layout.column:0;Layout.preferredWidth:root.compactDesigns?146:-1;Layout.fillWidth:!root.compactDesigns;spacing:6
                            Text {Layout.fillWidth:true;Layout.minimumWidth:0;text:designTile.modelData.label;color:ui.ink;font.family:ui.fontFamily;font.pixelSize:13;font.weight:designTile.chosen?Font.DemiBold:Font.Medium;elide:Text.ElideRight}
                            Icon {visible:designTile.chosen;name:"check";width:16;height:16;ink:ui.accent}
                        }
                    }
                    ToolTip.visible:hovered;ToolTip.text:Accessible.name;ToolTip.delay:600
                }
            }
        }
    }
    Rectangle {
        visible:root.section==="style";Layout.fillWidth:true;Layout.topMargin:6;implicitHeight:appearanceFields.implicitHeight+32
        radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
        GridLayout {
            id:appearanceFields;objectName:"topBarAppearanceSettings"
            width:parent.width-32;anchors.centerIn:parent;columnSpacing:24;rowSpacing:12
            columns:root.compactDesigns?2:3
            RowLayout {
                Layout.fillWidth:true;Layout.preferredWidth:root.compactDesigns?1:290;spacing:12
                Text {text:ui.t("材质");font.family:ui.fontFamily;font.pixelSize:13;color:ui.ink}
                Choice {objectName:"topBarSkinChoice";Layout.fillWidth:true;implicitHeight:34;model:[{id:"glass",label:ui.t("清透玻璃")},{id:"frost",label:ui.t("柔雾玻璃")},{id:"tint",label:ui.t("柔彩玻璃")},{id:"card",label:ui.t("经典卡片")},{id:"graphite",label:ui.t("石墨黑")}];value:root.appearanceSkin;onPicked:selected=>stats.changeTopBarAppearance("skin",selected)}
            }
            RowLayout {
                visible:["glass","frost","tint"].includes(root.appearanceSkin)
                Layout.row:root.compactDesigns?1:0;Layout.column:root.compactDesigns?0:1
                Layout.columnSpan:root.compactDesigns?2:1
                Layout.fillWidth:true;Layout.preferredWidth:340;spacing:12
                Text {text:ui.t("透明度");font.family:ui.fontFamily;font.pixelSize:13;color:ui.ink}
                ValueSlider {objectName:"topBarTransparency";Layout.fillWidth:true;from:0;to:100;stepSize:0;value:root.appearanceTransparency;Accessible.name:ui.t("透明度");onMoved:stats.changeTopBarAppearance("glass_transparency",value)}
                Text {objectName:"topBarTransparencyValue";Layout.preferredWidth:38;horizontalAlignment:Text.AlignRight;text:Math.round(root.appearanceTransparency)+"%";color:ui.muted;font.family:ui.numberFont;font.pixelSize:12}
            }
            Check {
                objectName:"topBarFollowGlobal";Layout.column:root.compactDesigns?1:2;Layout.row:0
                Layout.alignment:Qt.AlignRight;text:ui.t("跟随全局")
                checked:root.appearance.follow_global;onToggled:stats.changeTopBarAppearance("follow_global",checked)
                ToolTip.visible:hovered;ToolTip.text:ui.t("单独调整时自动取消跟随全局。")
            }
        }
    }
    GridLayout {
        parent:readingsCard
        id:metricsHeading;objectName:"topBarMetricsHeading"
        x:16;y:16;width:parent.width-32;height:implicitHeight
        readonly property bool singleLine:width>=380 || (width>=332 && stats.language==="zh-CN")
        columns:singleLine?3:2;columnSpacing:8;rowSpacing:6
        RowLayout {
            Layout.row:0;Layout.column:0;Layout.columnSpan:metricsHeading.singleLine?1:2
            Layout.fillWidth:true;Layout.minimumWidth:0;spacing:8
            Text { Layout.minimumWidth:0; text:ui.t("显示内容"); color:ui.ink; font.family:ui.fontFamily; font.pixelSize:14; font.weight:Font.DemiBold; elide:Text.ElideRight }
            Text {text:root.config.items.length+" / 64";color:ui.muted;font.family:ui.numberFont;font.pixelSize:12}
            Item { Layout.fillWidth:true }
        }
        ActionButton { objectName:"topBarPlacementToggle"; Layout.row:metricsHeading.singleLine?0:1;Layout.column:metricsHeading.singleLine?1:0;Layout.alignment:Qt.AlignLeft;text:ui.t("左右布局");flat:!root.placementOpen;quiet:!root.placementOpen;implicitHeight:34;leftPadding:8;rightPadding:8;onClicked:root.placementOpen=!root.placementOpen }
        ActionButton { id:addMetricButton;objectName:"topBarAddMetric";Layout.row:metricsHeading.singleLine?0:1;Layout.column:metricsHeading.singleLine?2:1;Layout.alignment:Qt.AlignRight;text:"＋ "+root.addLabel;flat:true;quiet:true;implicitHeight:34;leftPadding:8;rightPadding:8;enabled:root.config.items.length<64;onClicked:{root.addingPlacement="right";picker.open()} }
    }
    component MetricZone: ColumnLayout {
        id: zone
        required property string placement
        readonly property var items: root.config.items.filter(item => (item.prefs.placement || "right") === placement)
        visible: items.length > 0 || root.dragging || root.placementOpen
        objectName: "topBarZone_" + placement
        spacing: 3
        function findCard(identifier) {
            const index=items.findIndex(item=>item.id===identifier)
            return index>=0?entries.itemAt(index):null
        }
        function beforeAt(localY) {
            for (let index = 0; index < entries.count; index++) {
                const item = entries.itemAt(index)
                if (item.modelData.id === root.draggedId) continue
                const point = item.mapToItem(zone, 0, item.height / 2)
                if (localY < point.y) return item.modelData.id
            }
            return ""
        }
        RowLayout {
            Layout.fillWidth: true
            visible:root.placementOpen || root.dragging || (leftZone.items.length>0 && rightZone.items.length>0)
            Text { text: zone.placement === "left" ? ui.t("左侧") : ui.t("右侧"); color: ui.ink; font.family: ui.fontFamily; font.pixelSize: 12; font.weight: Font.Medium }
            Text { text: zone.items.length; color: ui.subtle; font.family: ui.fontFamily; font.pixelSize: 10 }
            Item { Layout.fillWidth: true }
        }
        Repeater {
            id: entries
            model: zone.items
            delegate: ItemDelegate {
                id: card
                required property var modelData
                required property int index
                readonly property var reading: root.rowFor(modelData.id)
                readonly property bool selected: root.selectedItem===modelData.id
                readonly property bool showActions: !root.sideInspector || selected || hovered || activeFocus || adjustAction.activeFocus || deleteAction.activeFocus
                hoverEnabled:true
                objectName: "topBarItem_" + modelData.id
                Layout.fillWidth: true; Layout.minimumWidth: 0
                implicitHeight: 44; padding: 5
                PressFeedback {id:cardPress;targetButton:card;allowed:!root.draggedId}
                opacity: root.dragging && root.draggedId === modelData.id ? 0.4 : 1
                focusPolicy: Qt.StrongFocus
                onClicked: root.selectItem(modelData.id)
                Accessible.name: (reading.grouped?reading.group_label:reading.label || "") + " " + (reading.grouped?reading.group_value:reading.value || "—")
                Keys.onPressed: function(event) {
                    if (event.key === Qt.Key_Delete) { stats.removeTopBarMetric(modelData.id); event.accepted = true }
                    else if (event.modifiers & Qt.AltModifier) {
                        if ([Qt.Key_Up, Qt.Key_Down].includes(event.key)) { root.moveWithinZone(modelData.id, event.key === Qt.Key_Up ? -1 : 1); event.accepted = true }
                        else if ([Qt.Key_Left, Qt.Key_Right].includes(event.key)) { stats.placeTopBarMetric(modelData.id, "", event.key === Qt.Key_Left ? "left" : "right"); event.accepted = true }
                    }
                }
                background: Rectangle {
                    radius:ui.controlRadius
                    color:root.selectedItem===card.modelData.id?ui.cardSelected:card.hovered?ui.cardHover:"transparent"
                    border.width:card.visualFocus?1:0;border.color:ui.accent
                    Behavior on color {enabled:ui.motionAllowed && !root.dragging;ColorAnimation {duration:100}}
                }
                contentItem: RowLayout {
                    spacing: card.width>=480 ? 8 : 6;scale:cardPress.factor
                    Item {
                        id: dragHandle
                        objectName: "topBarDrag_" + card.modelData.id
                        Layout.preferredWidth: 20; Layout.fillHeight: true
                        Item {
                            anchors.centerIn: parent; width: 10; height: 16
                            Repeater { model: 6; Rectangle { required property int index; x: (index % 2) * 6; y: Math.floor(index / 2) * 6; width: 2; height: 2; radius: 1; color: ui.subtle } }
                        }
                        MouseArea {
                            anchors.fill: parent; cursorShape: Qt.SizeAllCursor;preventStealing:true
                            property point pressPoint: Qt.point(0, 0)
                            onPressed: function(mouse) { root.cancelDrag(); root.draggedId = card.modelData.id; pressPoint = mapToItem(null, mouse.x, mouse.y); root.forceActiveFocus() }
                            onPositionChanged: function(mouse) {
                                if (!pressed || !root.draggedId) return
                                const point = mapToItem(null, mouse.x, mouse.y)
                                if (!root.dragActive && Math.hypot(point.x - pressPoint.x, point.y - pressPoint.y) >= 6) root.dragActive = true
                                if (root.dragActive) root.updateDrag(point)
                            }
                            onReleased: root.finishDrag()
                            onCanceled: root.cancelDrag()
                        }
                    }
                    Rectangle {
                        visible:card.width>=(stats.language==="en"?440:390)
                        Layout.preferredWidth:28;Layout.preferredHeight:28;radius:8
                        readonly property color tint: {
                            const id = card.modelData.metric || ""
                            if (id.startsWith("gpu") || id.startsWith("vram")) return ui.chartViolet
                            if (/^(ram|commit|swap|battery|net)/.test(id)) return ui.chartMint
                            return ui.chartBlue
                        }
                        color:ui.wash(tint,card.selected?.13:.08)
                        Icon {
                            anchors.centerIn:parent;width:16;height:16
                            name:card.reading.grouped?"grid":card.reading.icon || "sensors"
                            ink:parent.tint
                        }
                    }
                    Text { Layout.fillWidth: true; Layout.minimumWidth: 0; text: (card.reading.grouped?card.reading.group_label:card.reading.label) || ""; textFormat: Text.PlainText; color: ui.ink; font.family: ui.fontFamily; font.pixelSize: 13; elide: Text.ElideRight }
                    Text {
                        visible:!card.reading.grouped
                        text:card.reading.value || "—";textFormat:Text.PlainText;color:ui.ink
                        font.family:ui.numberFont;font.weight:Font.Medium;font.pixelSize:14;font.features:({"tnum":1})
                        Layout.maximumWidth:card.width*.38;elide:Text.ElideRight;Layout.rightMargin:6
                    }
                    Flickable {
                        visible:!!card.reading.grouped
                        Layout.preferredWidth:Math.min(listReading.implicitWidth,Math.max(80,card.width*.46))
                        Layout.preferredHeight:Math.max(24,listReading.implicitHeight)
                        contentWidth:listReading.implicitWidth;contentHeight:height;clip:true
                        interactive:contentWidth>width;boundsBehavior:Flickable.StopAtBounds
                        flickableDirection:Flickable.HorizontalFlick
                        TapHandler {onTapped:{card.forceActiveFocus();root.selectItem(card.modelData.id)}}
                        ScrollBar.horizontal:ScrollBar {policy:ScrollBar.AsNeeded;height:3}
                        TopBarGroupContent {id:listReading;objectName:"topBarValue_"+card.modelData.id;row:card.reading;reserveValueWidth:true;ink:ui.ink;muted:ui.muted;fontFamily:ui.fontFamily;motionEnabled:stats.motionEnabled;width:implicitWidth;height:implicitHeight;y:(parent.height-height)/2}
                    }
                    IconButton {
                        id:adjustAction;objectName:"topBarItemAdjust_"+card.modelData.id
                        symbol:"sliders";label:ui.t("调整");outlined:!root.sideInspector;padding:9
                        opacity:card.showActions || hovered ? 1 : .56
                        onClicked:root.selectItem(card.modelData.id)
                    }
                    IconButton {
                        id:deleteAction;objectName:"topBarItemDelete_"+card.modelData.id
                        symbol:"trash";label:ui.t("移除");danger:true;outlined:!root.sideInspector;padding:9
                        enabled:card.showActions || adjustAction.hovered || hovered
                        opacity:enabled?1:0
                        onClicked:stats.removeTopBarMetric(card.modelData.id)
                    }
                }
                Rectangle { x: 0; y: -3; width: parent.width; height: 2; color: ui.accent; visible: root.dragging && root.dropPlacement === zone.placement && root.dropBeforeId === card.modelData.id }
                PlainTip { visible: card.hovered && !root.dragging; text: [card.reading.grouped?card.reading.group_label:card.reading.label,card.reading.grouped?card.reading.group_value:card.reading.value,card.reading.grouped?"":card.reading.technical_label,card.reading.hardware_name,card.reading.source,card.reading.reason].filter(Boolean).join("\n") }
            }
        }
        Item {
            Layout.fillWidth: true
            implicitHeight: zone.items.length ? (root.dragging?12:0) : 44
            Rectangle { anchors.fill: parent; radius: 6; color: root.dragging && root.dropPlacement === zone.placement && !root.dropBeforeId ? ui.hover : "transparent"; border.width: zone.items.length ? 0 : 1; border.color: ui.line }
            Rectangle { x: 0; y: 1; width: parent.width; height: 2; color: ui.accent; visible: root.dragging && root.dropPlacement === zone.placement && !root.dropBeforeId }
            Text { anchors.centerIn: parent; visible: !zone.items.length; text: ui.t("拖到这里"); color: ui.muted; font.family: ui.fontFamily; font.pixelSize: 11 }
        }
    }
    GridLayout {
        id: metricsBody;visible:root.section==="metrics"
        Layout.topMargin:6; Layout.fillWidth: true; columns: root.sideInspector ? 2 : 1; columnSpacing:16; rowSpacing:16
        // Keep both panes stable when switching readings. The host already
        // excludes the title and footer. Keep a final 16 px gutter.
        readonly property real available:root.splitView
            ?Math.max(176,root.scrollHost.height-previewStage.implicitHeight-2*root.spacing-Layout.topMargin-16):0
        readonly property real paneHeight:Math.min(available,Math.max(520,readingsCard.naturalHeight,
            root.selected?selectedInspector.implicitHeight:0))
        Rectangle {
            id:readingsCard;objectName:"topBarReadingsSurface"
            Layout.fillWidth:true;Layout.minimumWidth:0;Layout.alignment:Qt.AlignTop
            readonly property real naturalHeight:listView.y+metricsListColumn.implicitHeight+16
            implicitHeight:root.splitView?metricsBody.paneHeight:naturalHeight
            radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
            Flickable {
                id:listView;objectName:"barReadingsScroll"
                x:16;y:metricsHeading.y+metricsHeading.height+8;width:parent.width-32;height:Math.max(0,parent.height-y-16)
                contentWidth:width;contentHeight:metricsListColumn.implicitHeight
                interactive:root.splitView && contentHeight>height;clip:root.splitView
                boundsBehavior:Flickable.StopAtBounds;flickableDirection:Flickable.VerticalFlick
                ScrollBar.vertical:ScrollBar {
                    objectName:"barReadingsScrollBar";parent:readingsCard
                    x:parent.width-width-2;y:listView.y;height:listView.height;width:12;padding:3
                    policy:listView.interactive?ScrollBar.AlwaysOn:ScrollBar.AlwaysOff
                    contentItem:Rectangle {radius:3;color:ui.secondary;opacity:parent.pressed ? .85 : parent.hovered ? .65 : .38}
                }
                GridLayout {
                    id:metricsListColumn;width:listView.width;columns:1;rowSpacing:8
                    MetricZone { id: leftZone; placement: "left"; Layout.fillWidth: true; Layout.row: items.length ? 0 : 1; Layout.column: 0 }
                    MetricZone { id: rightZone; placement: "right"; Layout.fillWidth: true; Layout.row: leftZone.items.length ? 1 : 0; Layout.column: 0 }
                }
            }
        }
        TopBarItemInspector {
            id:selectedInspector;objectName:"topBarSelectedInspector";design:root.selectedDesign
            Layout.preferredWidth: root.sideInspector ? root.inspectorWidth : -1
            Layout.fillWidth: !root.sideInspector
            Layout.alignment: Qt.AlignTop
            Layout.preferredHeight:root.splitView?metricsBody.paneHeight:implicitHeight
            visible: !!root.selected
            item:root.selected || null;row:root.selectedRow
            index:root.config.items.findIndex(item=>item.id===root.selectedItem);count:root.config.items.length
            narrow:!root.sideInspector;bounded:root.splitView;onRevealRequested:target=>root.revealControl(target)
        }
    }
    readonly property var barControls: barOptions
    readonly property var screenOptions: (stats.topBarScreenChoices || []).map((s,index)=>{
        const number=String(s.id).match(/DISPLAY([0-9]+)$/i)
        const name=s.primary?ui.t("主显示器"):ui.t("显示器 %1").arg(number?number[1]:index+1)
        return {id:s.id,primary:s.primary,label:s.disconnected?name+" · "+ui.t("未连接"):name,
                detail:s.label || s.id,duplicate:!!s.label && s.label.endsWith(" · "+s.id)}
    })
    component OptionGroup: Rectangle {
        default property alias fields: stack.data
        Layout.fillWidth:true;Layout.minimumWidth:0;implicitHeight:stack.implicitHeight+32
        radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
        ColumnLayout {id:stack;width:parent.width-32;x:16;y:16;spacing:10}
    }
    component Separator: Rectangle {Layout.fillWidth:true;implicitHeight:1;color:ui.line}
    component GroupTitle: Text {
        Layout.fillWidth:true;wrapMode:Text.WordWrap
        font.family:ui.fontFamily;font.pixelSize:ui.sectionSize;font.weight:Font.DemiBold;color:ui.ink
    }
    component Note: Text {
        Layout.fillWidth:true;wrapMode:Text.WordWrap;textFormat:Text.PlainText
        font.family:ui.fontFamily;font.pixelSize:ui.captionSize;color:ui.muted
    }
    GridLayout {
        id:barOptions;objectName:"topBarSecondarySettings";Layout.fillWidth:true;visible:root.barOptionsOpen
        columns:root.width>=736?2:1;columnSpacing:16;rowSpacing:16;uniformCellWidths:true
        Layout.bottomMargin:16
        Layout.rightMargin:root.scrollHost && root.scrollHost.height<implicitHeight+26?12:0
        OptionGroup {
            objectName:"topBarDisplaySettings";Layout.columnSpan:barOptions.columns
            GroupTitle {text:ui.t("屏幕与尺寸")}
            GridLayout {
                Layout.fillWidth:true;columns:width>=660?3:width>=400?2:1
                uniformCellWidths:true;columnSpacing:16;rowSpacing:10
                FormField {
                    Layout.fillWidth:true;label:ui.t("显示器")
                    Choice {
                        objectName:"topBarMonitorChoice";Layout.fillWidth:true;Accessible.name:ui.t("显示器")
                        model:[{id:"primary",label:ui.t("主显示器")},{id:"all",label:ui.t("所有显示器")},{id:"selected",label:ui.t("选择显示器")}]
                        value:root.config.monitor_mode;onPicked:selected=>stats.changeTopBar("monitor_mode",selected)
                    }
                }
                FormField {
                    Layout.fillWidth:true;label:ui.t("高度")
                    Choice {
                        objectName:"topBarHeightChoice";Layout.fillWidth:true;Accessible.name:ui.t("高度")
                        model:[{id:"28",label:ui.t("紧凑")+" · 28 px"},{id:"32",label:ui.t("标准")+" · 32 px"},{id:"40",label:ui.t("宽松")+" · 40 px"}]
                        value:String(root.config.height);onPicked:selected=>stats.changeTopBar("height",Number(selected))
                    }
                }
                FormField {
                    Layout.fillWidth:true;Layout.columnSpan:parent.columns===2?2:1;label:ui.t("项目间距")
                    RowLayout {
                        Layout.fillWidth:true;spacing:8
                        ValueSlider {objectName:"topBarSpacing";Layout.fillWidth:true;implicitHeight:34;from:4;to:24;stepSize:1;value:root.config.spacing;Accessible.name:ui.t("项目间距");onMoved:stats.changeTopBar("spacing",Math.round(value))}
                        Text {Layout.preferredWidth:38;horizontalAlignment:Text.AlignRight;text:root.config.spacing+" px";color:ui.muted;font.family:ui.numberFont;font.pixelSize:12}
                    }
                }
            }
            Flow {
                Layout.fillWidth:true;spacing:12;visible:root.config.monitor_mode==="selected"
                Repeater {
                    model:root.screenOptions
                    Check {
                        required property var modelData
                        objectName:"topBarScreen_"+modelData.id
                        width:Math.min(implicitWidth,parent.width)
                        text:modelData.duplicate?modelData.label+" · "+modelData.id:modelData.label
                        ToolTip.visible:hovered;ToolTip.text:modelData.detail;Accessible.description:modelData.detail
                        checked:root.config.screens.includes(modelData.id)
                        onToggled:stats.setTopBarScreenSelected(modelData.id,checked)
                    }
                }
            }
            Note {visible:root.config.monitor_mode==="selected" && !root.config.screens.length;text:ui.t("选择至少一个显示器后应用。")}
            Separator {visible:screenLoader.active}
            Loader {
                id:screenLoader;Layout.fillWidth:true;active:root.active && root.barOptionsOpen && root.screenOptions.length>0
                visible:active;sourceComponent:ScreenLayouts {editor:root;objectName:"screenLayouts"}
            }
        }
        OptionGroup {
            objectName:"topBarMotionSettings";Layout.fillHeight:true
            GroupTitle {text:ui.t("图标动效")}
            OptionTabs {
                objectName:"barMotionMode";Layout.fillWidth:true
                options:[{id:"custom",label:ui.t("按图标设置")},{id:"fan",label:ui.t("仅风扇")},{id:"static",label:ui.t("全部静止")}]
                value:root.config.motion_mode || "custom";onPicked:key=>stats.changeTopBar("motion_mode",key)
            }
            Check {
                objectName:"barGameMode";text:ui.t("全屏时暂停动效");Layout.fillWidth:true
                ToolTip.visible:hovered;ToolTip.text:ui.t("全屏时暂停图标动效，读数照常更新。")
                checked:!!root.config.game_mode;onToggled:stats.changeTopBar("game_mode",checked)
            }
            Separator {}
            GroupTitle {text:ui.t("额外显示")}
            Flow {
                Layout.fillWidth:true;spacing:16
                Check {
                    objectName:"barPowerSummary";text:ui.t("电源概览")
                    checked:!!root.config.power_summary;onToggled:stats.changeTopBar("power_summary",checked)
                }
                Check {
                    objectName:"barCodexStatus";text:ui.t("Codex 运行状态")
                    ToolTip.visible:hovered;ToolTip.text:ui.t("本地任务每秒更新，额度每 30 分钟更新。")
                    checked:!!root.config.ai_status;onToggled:stats.changeTopBar("ai_status",checked)
                }
            }
        }
        OptionGroup {
            objectName:"topBarLayoutSettings";Layout.fillHeight:true
            GroupTitle {text:ui.t("快捷样式")}
            RowLayout {
                Layout.fillWidth:true;Layout.minimumHeight:36;spacing:8;uniformCellSizes:true
                Repeater {model:[{id:"compact",label:ui.t("紧凑数字")},{id:"balanced",label:ui.t("均衡")},{id:"graphs",label:ui.t("迷你图表")}]
                    ActionButton {
                        required property var modelData;objectName:"topBarPreset_"+modelData.id
                        Layout.fillWidth:true;Layout.minimumWidth:0;text:modelData.label;quiet:true
                        leftPadding:5;rightPadding:5;ToolTip.visible:hovered;ToolTip.text:text
                        onClicked:stats.applyTopBarPreset(modelData.id)
                    }
                }
            }
            Note {Layout.minimumHeight:28;verticalAlignment:Text.AlignVCenter;text:ui.t("只调整样式和间距，保留已选内容。")}
            Separator {}
            GroupTitle {text:ui.t("布局文件")}
            RowLayout {
                Layout.fillWidth:true;spacing:8;uniformCellSizes:true
                ActionButton {objectName:"importBarLayout";Layout.fillWidth:true;quiet:true;text:ui.t("导入布局")
                    onClicked:layoutMessage.text=ui.t(stats.importBarLayout())}
                ActionButton {objectName:"exportBarLayout";Layout.fillWidth:true;quiet:true;text:ui.t("导出布局")
                    onClicked:layoutMessage.text=ui.t(stats.exportBarLayout())}
            }
            Note {id:layoutMessage;visible:text.length>0;color:ui.ink}
            Note {
                text:ui.t("导入后可先预览，应用后才会更改顶部栏。")
                HoverHandler {id:fileHint}
                ToolTip.visible:fileHint.hovered;ToolTip.text:ui.t("文件包含屏幕和设备信息，导入不会更改桌面组件或 Codex 开关。")
            }
        }
    }
    Rectangle {
        parent: fixedHeader
        visible: root.dragging
        x: parent.mapFromItem(null, root.dragScenePoint.x, root.dragScenePoint.y).x + 12
        y: parent.mapFromItem(null, root.dragScenePoint.x, root.dragScenePoint.y).y + 12
        z: 100
        width: Math.min(220, dragLabel.implicitWidth + 20); height: 32; radius: 7
        color: ui.popupTop; border.width: 1; border.color: ui.selectedLine
        Text { id: dragLabel; anchors.centerIn: parent; text: root.rowFor(root.draggedId).label || ""; textFormat: Text.PlainText; color: ui.ink; font.family: ui.fontFamily; font.pixelSize: 11 }
    }
    Popup {
        id:picker;objectName:"topBarMetricPicker";parent:Overlay.overlay
        property var choiceIds:[]
        x:Math.max(12,(parent.width-width)/2);y:Math.max(12,(parent.height-height)/2)
        width:Math.min(540,parent.width-24);height:Math.min(520,parent.height-24);padding:22;modal:true;focus:true;closePolicy:Popup.CloseOnEscape | Popup.CloseOnPressOutside
        background: DialogSurface {}
        Overlay.modal: Rectangle { color:ui.scrim }
        ColumnLayout {anchors.fill:parent;spacing:10
            RowLayout {Layout.fillWidth:true
                Text {Layout.fillWidth:true;text:root.addLabel;color:ui.ink;font.family:ui.fontFamily;font.pixelSize:20;font.weight:Font.DemiBold}
                IconButton {objectName:"topBarPickerClose";symbol:"close";label:ui.t("关闭");onClicked:picker.close()}
            }
            TextField {id:query;objectName:"topBarMetricSearch";Layout.fillWidth:true;implicitHeight:38;leftPadding:38;placeholderText:ui.t("搜索名称、缩写或单位");placeholderTextColor:ui.secondary;color:ui.ink;font.family:ui.fontFamily;font.pixelSize:13;selectByMouse:true
                background:GlassSurface {tone:"field";focused:query.activeFocus
                    Icon {x:12;anchors.verticalCenter:parent.verticalCenter;name:"search";width:16;height:16;ink:query.activeFocus?ui.accent:ui.secondary}
                }
                onTextChanged:root.refreshChoices()
                Keys.onDownPressed:event=>{if(choices.count){if(choices.currentIndex<0)choices.currentIndex=0;choices.positionViewAtIndex(choices.currentIndex,ListView.Contain);if(choices.currentItem)choices.currentItem.forceActiveFocus()}event.accepted=true}
                Keys.onReturnPressed:event=>{root.chooseMetric(picker.choiceIds[choices.currentIndex]);event.accepted=true}
                Keys.onEnterPressed:event=>{root.chooseMetric(picker.choiceIds[choices.currentIndex]);event.accepted=true}
            }
            ListView {id:choices;objectName:"topBarMetricChoices";Layout.fillWidth:true;Layout.fillHeight:true;clip:true;boundsBehavior:Flickable.StopAtBounds;reuseItems:true
                model:picker.choiceIds
                ScrollBar.vertical:ScrollBar {}
                delegate:ItemDelegate {id:option;required property var modelData;required property int index;readonly property var entry:root.sensorChoices.find(row=>row.id===modelData) || ({});objectName:"topBarMetricOption_"+modelData;width:choices.width-6;height:54;padding:10;onClicked:root.chooseMetric(modelData)
                    onActiveFocusChanged:if(activeFocus){choices.currentIndex=index;choices.positionViewAtIndex(index,ListView.Contain)}
                    Keys.onReturnPressed:event=>{root.chooseMetric(modelData);event.accepted=true}
                    Keys.onEnterPressed:event=>{root.chooseMetric(modelData);event.accepted=true}
                    Keys.onDownPressed:event=>{if(index<choices.count-1){choices.currentIndex=index+1;choices.positionViewAtIndex(index+1,ListView.Contain);Qt.callLater(()=>{if(choices.currentItem)choices.currentItem.forceActiveFocus()})}event.accepted=true}
                    Keys.onUpPressed:event=>{if(index>0){choices.currentIndex=index-1;choices.positionViewAtIndex(index-1,ListView.Contain);Qt.callLater(()=>{if(choices.currentItem)choices.currentItem.forceActiveFocus()})}else query.forceActiveFocus();event.accepted=true}
                    background:Rectangle {radius:7;color:option.activeFocus?ui.cardSelected:option.hovered?ui.hover:"transparent";border.width:option.activeFocus?1:0;border.color:ui.accent}
                    contentItem:RowLayout {spacing:12
                        ColumnLayout {Layout.fillWidth:true;Layout.minimumWidth:0;spacing:3
                            Text {Layout.fillWidth:true;text:option.entry.label || "";textFormat:Text.PlainText;color:ui.ink;font.family:ui.fontFamily;font.pixelSize:13;font.weight:Font.Medium;elide:Text.ElideRight}
                            Text {Layout.fillWidth:true;text:[option.entry.technical_label, option.entry.hardware_name || option.entry.reason || option.entry.source].filter(Boolean).join("  ·  ");textFormat:Text.PlainText;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:11;elide:Text.ElideRight}
                        }
                        Text {Layout.maximumWidth:150;text:option.entry.value || "—";textFormat:Text.PlainText;color:ui.ink;font.family:ui.numberFont;font.pixelSize:14;font.weight:Font.DemiBold;font.features:({"tnum":1});elide:Text.ElideRight}
                    }
                }
            }
            ActionButton {Layout.alignment:Qt.AlignRight;text:ui.t("取消");quiet:true;onClicked:picker.close()}
        }
        onOpened:{query.text="";root.refreshChoices();query.forceActiveFocus();stats.inspect()}
        onClosed:addMetricButton.forceActiveFocus()
        Timer {interval:3000;running:picker.opened;repeat:true;onTriggered:stats.inspect()}
    }
}

