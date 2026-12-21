import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
Window {
    id: root
    readonly property var draftConfig:stats.draft
    objectName: "settingsWindow"
    component PreferenceLink: AbstractButton {
        id:link
        required property string glyph
        required property string note
        Layout.fillWidth:true;Layout.minimumWidth:0
        implicitHeight:appearance.narrow?43:78;padding:10;hoverEnabled:true;focusPolicy:Qt.StrongFocus
        ToolTip.visible:hovered;ToolTip.text:note;ToolTip.delay:500
        Accessible.name:text;Accessible.description:note
        background:Rectangle {
            radius:8;color:link.down?ui.selection:link.hovered?ui.hover:"transparent"
            border.color:link.visualFocus?ui.accent:"transparent"
        }
        contentItem:RowLayout {
            spacing:12
            Rectangle {
                Layout.preferredWidth:appearance.narrow?24:36;Layout.preferredHeight:Layout.preferredWidth;radius:9
                color:link.glyph==="sensors"?(ui.dark?"#1f4745":"#dcf4ed"):link.glyph==="grid"?(ui.dark?"#3b355a":"#eee9fe"):ui.selection
                Icon {
                    anchors.centerIn:parent;width:appearance.narrow?15:19;height:width;name:link.glyph
                    ink:link.glyph==="sensors"?ui.positive:link.glyph==="grid"?ui.chartViolet:ui.accent
                }
            }
            ColumnLayout {
                Layout.fillWidth:true;Layout.minimumWidth:0;spacing:4
                Text {Layout.fillWidth:true;text:link.text;font.family:ui.fontFamily;font.pixelSize:14;font.weight:Font.Medium;color:ui.ink;elide:Text.ElideRight}
                Text {visible:!appearance.narrow;Layout.fillWidth:true;text:link.note;font.family:ui.fontFamily;font.pixelSize:12;color:ui.muted;elide:Text.ElideRight}
            }
            Icon {name:"chevron";ink:ui.secondary;width:15;height:15}
        }
    }
    component MonitorLink: ItemDelegate {
        id:linkButton
        property string symbol
        property string note:""
        width:parent.width;height:36;leftPadding:13;rightPadding:12;topPadding:0;bottomPadding:0
        focusPolicy:Qt.StrongFocus;Accessible.name:text;Accessible.description:note
        background:Rectangle {color:linkButton.hovered?ui.hover:"transparent";radius:8;border.color:linkButton.visualFocus?ui.accent:"transparent"}
        contentItem:RowLayout {
            spacing:11
            Icon {name:linkButton.symbol;ink:ui.muted;width:16;height:16}
            Text {text:linkButton.text;Layout.fillWidth:true;Layout.minimumWidth:0;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:13;elide:Text.ElideRight}
            Icon {name:"chevron";width:14;height:14;ink:ui.muted}
        }
        ToolTip.visible:hovered;ToolTip.delay:600;ToolTip.text:note || text
    }
    property int page: 0
    onPageChanged: {
        // Shortcuts can bypass a mouse click, leaving focus inside a hidden page.
        Qt.callLater(()=>{
            if(root.activeFocusItem && !root.activeFocusItem.visible)settingsBody.forceActiveFocus()
        })
    }
    property int sensorOrigin: 1
    function showSensors() {
        if(page===2)return
        sensorOrigin=page
        page=2
    }
    readonly property bool railShortcuts:(page===5 || page===6) && layoutHeight<712
    readonly property bool hideFooter:railShortcuts || (page===4 && !stats.commitError) || (page===2 && !currentDirty && !stats.commitError)
    readonly property int actionSpace:hideFooter?0:60
    readonly property int codexPanelProfiles:codexWorkspace.item ? codexWorkspace.item.profiles.length : 0
    function showBarOptions() {
        root.page=3
        topBarEditor.openSection("options")
    }
    property string selectedKey: root.draftConfig.widget_order[0] || ""
    Popup {
        id:backupReview; objectName:"backupReviewDialog"; parent:Overlay.overlay
        x:Math.round((parent.width-width)/2); y:Math.round((parent.height-height)/2)
        width:Math.min(490,parent.width-32); height:Math.min(parent.height-24,backupView.implicitHeight+48)
        modal:true; padding:24
        readonly property var state:stats.backups ? stats.backups.state : ({})
        readonly property bool en:root.draftConfig.language==="en"
        property bool confirming:false
        background:GlassSurface {tone:"popup"}
        ColumnLayout {
            id:backupView; width:parent.width; spacing:14
            Text { text:backupReview.en?"Program backups":"管理旧版本"; font.family:ui.fontFamily; font.pixelSize:19; font.weight:Font.DemiBold; color:ui.ink }
            Text {
                Layout.fillWidth:true; color:ui.ink; font.family:ui.fontFamily; font.pixelSize:13
                textFormat:Text.PlainText; wrapMode:Text.Wrap; lineHeight:1.3; maximumLineCount:12; elide:Text.ElideRight
                text:{
                    const s=backupReview.state, en=backupReview.en
                    if(s.busy)return en?"Checking program files…":"正在核对安装清单…"
                    if(s.error)return en?"Check failed. Re-scan from the installed app.":"检查未通过，请从已安装的应用重新扫描。"
                    if(s.moved!==undefined)return en?"Moved to Recycle Bin  "+s.moved+" / "+s.requested:"已移入回收站  "+s.moved+" / "+s.requested
                    if(s.count===undefined)return ""
                    const summary=(en?"Protected  ":"自动保留  ")+(s.kept || "—")+"\n"+(en?"Excluded  ":"跳过含数据或无法验证的目录  ")+s.excluded
                    if(!s.count)return summary+"\n\n"+(en?"No older copies to clean.":"没有可清理的旧版本。")
                    return summary+"\n\n"+(en?"Older copies  ":"可清理的旧版本  ")+s.count+"   ·   "+s.gib+" GiB\n"+s.names
                }
            }
            Text {
                Layout.fillWidth:true; color:ui.muted; font.family:ui.fontFamily; font.pixelSize:12
                wrapMode:Text.Wrap; text:backupReview.confirming?(backupReview.en?"Move the listed older versions to Recycle Bin?":"确认将上述可清理的旧版本移入回收站？"):(backupReview.en?"Protect the three most recent versions. Preferences and history are excluded.":"保护最近三个可回滚版本。清理不会改动偏好或监控历史。")
            }
            RowLayout {Layout.fillWidth:true
                Item { Layout.fillWidth:true }
                ActionButton {text:ui.t("关闭");quiet:true;onClicked:backupReview.close()}
                ActionButton {
                    visible:!!backupReview.state.count
                    text:backupReview.confirming?(backupReview.en?"Confirm move":"确认移入回收站"):(backupReview.en?"Review cleanup":"清理旧版本…")
                    onClicked:{if(backupReview.confirming){stats.backups.review(true);backupReview.confirming=false}else backupReview.confirming=true}
                }
            }
        }
    }
    property bool nativeHosted:false
    readonly property int titlebarHeight:nativeHosted?0:34
    readonly property int clientY:titlebarHeight
    readonly property real clientHeight:Math.max(0,height-clientY)
    readonly property int replacementBannerHeight:stats.replacementPending?40:0
    readonly property string currentScope:page===3?"topbar":page===1 || page===2 || page===4?"preferences":"desktop"
    readonly property int railWidth: layoutWidth<900?184:layoutWidth<1160?196:212
    readonly property bool atWidgetLimit: root.draftConfig.widget_order.length >= 24
    property bool editorReady: false
    // Keep editor instances and uncommitted input alive during native resize.
    // Only the lightweight shell follows every pixel; content settles once.
    property real layoutWidth:width
    property real layoutHeight:height
    property bool resizeInProgress:false
    function scheduleLayout(){if(!visible || !editorReady){layoutWidth=width;layoutHeight=height;resizeInProgress=false}else{resizeInProgress=true;layoutSettle.restart()}}
    onWidthChanged:scheduleLayout()
    onHeightChanged:scheduleLayout()
    onVisibleChanged:if(visible){layoutWidth=width;layoutHeight=height;resizeInProgress=false}
    Timer {id:layoutSettle;interval:120;onTriggered:{root.layoutWidth=root.width;root.layoutHeight=root.height;root.resizeInProgress=false}}
    readonly property bool pendingInput:frequency.pendingInput || (!!widgetEditorLoader.item && widgetEditorLoader.item.pendingInput)
    readonly property bool pendingEdits: stats.dirty || pendingInput || topBarEditor.pendingGroupEdits
    readonly property bool currentPendingInput:currentScope==="preferences"?frequency.pendingInput:currentScope==="desktop" && !!widgetEditorLoader.item && widgetEditorLoader.item.pendingInput
    readonly property bool currentDirty:stats.replacementPending || !!stats.scopeDirty[currentScope] || currentPendingInput
    width:1280; height:760; minimumWidth:720; minimumHeight:600
    color:"transparent"; title:"Desktop Stats"
    flags:nativeHosted?Qt.Widget:Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint
    Theme {id:ui}
    Component.onCompleted:Qt.callLater(()=>root.editorReady=true)
    onClosing:function(close){close.accepted=false;root.hide()}
    onSelectedKeyChanged:Qt.callLater(root.revealSelected)
    function selectWidget(key){if(root.draftConfig.widget_order.includes(key))selectedKey=key;page=0;Qt.callLater(root.revealSelected)}
    function selectHistory(identifier){page=4;if(identifier)historyPage.choose(identifier)}
    function openDashboardHistory(ids){
        if(!ids.length)return
        historyPage.openSeries(ids)
        page=4
    }
    readonly property bool shortcutsAvailable: !gallery.visible && !scenePopup.visible &&
        !topBarEditor.groupPopupOpen && !backupReview.visible && !quickFind.visible
    readonly property bool editingPage: page!==4 && page!==5 && page!==6
    function hasDraft(id) {
        if(id===0)return !!stats.scopeDirty.desktop || (!!widgetEditorLoader.item && widgetEditorLoader.item.pendingInput)
        if(id===3)return !!stats.scopeDirty.topbar || topBarEditor.pendingGroupEdits
        if(id===1)return !!stats.scopeDirty.preferences || frequency.pendingInput
        return false
    }
    Shortcut {sequence:"Ctrl+K";enabled:root.shortcutsAvailable;onActivated:quickFind.open()}
    Shortcut {sequence:"Alt+Left";enabled:root.shortcutsAvailable && root.page===2;onActivated:root.page=root.sensorOrigin}
    function showGallery(){if(!atWidgetLimit)gallery.showWidgets()}
    function selectNext(){if(!root.draftConfig.widget_order.includes(selectedKey))selectedKey=root.draftConfig.widget_order[0] || ""}
    function restoreGalleryFocus(){const row=instanceRepeater.itemAt(root.draftConfig.widget_order.indexOf(selectedKey));if(row)row.forceActiveFocus();else addWidgetButton.forceActiveFocus()}
    function applySettings(rearrange){settingsBody.forceActiveFocus();if(widgetEditorLoader.item)widgetEditorLoader.item.cancelEditing();if(stats.replacementPending)stats.applyReplacement();else if(page===3)stats.applyTopBar();else if(currentScope==="preferences")stats.applyPreferences();else if(rearrange===true)stats.rearrangeDesktop();else stats.applyDesktop()}
    function discardChanges(){settingsBody.forceActiveFocus();if(widgetEditorLoader.item)widgetEditorLoader.item.cancelEditing();if(stats.replacementPending)stats.cancelReplacement();else if(page===3)stats.revertTopBarDraft();else if(currentScope==="preferences")stats.revertPreferencesDraft();else stats.revertDesktopDraft()}
    function revealSelected(){const row=instanceRepeater.itemAt(root.draftConfig.widget_order.indexOf(selectedKey));if(row)revealInstance(row)}
    function revealInstance(item){const flick=added.contentItem;if(!flick || flick.contentY===undefined)return;const point=item.mapToItem(instanceColumn,0,0);if(point.y<flick.contentY)flick.contentY=point.y;else if(point.y+item.height>flick.contentY+added.availableHeight)flick.contentY=point.y+item.height-added.availableHeight}
    function textEditing(){const item=root.activeFocusItem;return !!item && item.cursorPosition!==undefined && item.text!==undefined}
    function undo(redo){if(widgetEditorLoader.item)widgetEditorLoader.item.cancelEditing();if(redo)stats.redoDraft();else stats.undoDraft()}
    Connections {target:stats;function onDraftChanged(){root.selectNext()}}
    Shortcut {sequence:"Ctrl+S";enabled:root.editingPage && root.shortcutsAvailable;onActivated:root.applySettings()}
    Shortcut {sequence:"Ctrl+N";enabled:!root.atWidgetLimit && root.shortcutsAvailable;onActivated:root.showGallery()}
    Shortcut {sequence:"Ctrl+Z";enabled:root.editingPage && root.shortcutsAvailable && !root.textEditing();onActivated:root.undo(false)}
    Shortcut {sequence:"Ctrl+Shift+Z";enabled:root.editingPage && root.shortcutsAvailable && !root.textEditing();onActivated:root.undo(true)}
    Shortcut {
        sequence:"Escape"; enabled:root.shortcutsAvailable
        onActivated:{
            if(root.page===4 && historyPage.cancelInspection())return
            if(root.page===5 && dashboard.item && dashboard.item.clearInspection())return
            if(root.page===2){
                if(!sensorBrowser.cancelSearch())root.page=root.sensorOrigin
                return
            }
            if(!widgetEditorLoader.item || !widgetEditorLoader.item.cancelEditing())root.hide()
        }
    }
    Timer {interval:3000;running:root.visible && (root.page===2 || stats.dirty);repeat:true;triggeredOnStart:true;onTriggered:stats.inspect()}
    Item {
        id:settingsBody;objectName:"settingsBackdropSource";y:root.clientY;width:root.width;height:root.clientHeight
        Rectangle {anchors.fill:parent;visible:!ui.translucentBackdrop;color:ui.fallback}
        GlassSurface {objectName:"settingsWindowSurface";x:ui.translucentBackdrop?root.railWidth:0;width:parent.width-x;height:parent.height;tone:"window"}
        GlassSurface {objectName:"settingsRailSurface";width:root.railWidth;height:parent.height;tone:"rail"}
        Rectangle {x:root.railWidth-1;width:1;height:parent.height;color:ui.line}
        readonly property int railSpacing:height>=690?16:0
        Rectangle {objectName:"sidebarBrandReadingSurface";x:12;y:brandIdentity.y-5;width:root.railWidth-24;height:brandIdentity.implicitHeight+10;radius:8;border.width:0;color:ui.railReading}
        Row {
            id:brandIdentity;objectName:"sidebarBrandContent"
            x:20;y:7+settingsBody.railSpacing*.625;spacing:11
            ToolButton {
                width:36;height:36;enabled:false;opacity:1;padding:0;focusPolicy:Qt.NoFocus
                background:Rectangle {radius:10;color:ui.card;border.color:ui.line}
                icon.source:"../assets/niangao-source.svg";icon.width:27;icon.height:27;icon.color:ui.dark?"#ffffff":"#000000"
            }
            Text {
                width:root.railWidth-81;height:36;verticalAlignment:Text.AlignVCenter;text:"Desktop Stats"
                color:ui.ink;font.family:ui.numberFont;font.pixelSize:16;font.weight:Font.DemiBold;elide:Text.ElideRight
                HoverHandler {id:brandHover}
                ToolTip.visible:brandHover.hovered;ToolTip.delay:450;ToolTip.text:stats.version
            }
        }
        AbstractButton {
            id:searchButton;objectName:"openQuickFind"
            x:12;y:49+settingsBody.railSpacing;width:root.railWidth-24;height:30
            focusPolicy:Qt.StrongFocus;hoverEnabled:true;leftPadding:10;rightPadding:7
            onClicked:quickFind.open()
            Accessible.name:ui.t("快速查找");Accessible.description:"Ctrl+K"
            background:Rectangle {
                color:searchButton.hovered?ui.cardHover:ui.field;radius:8
                border.color:searchButton.visualFocus?ui.accent:ui.controlBorder
            }
            contentItem:RowLayout {
                spacing:8
                Icon {name:"search";ink:ui.secondary;width:15;height:15}
                Text {
                    Layout.fillWidth:true;Layout.minimumWidth:0;text:ui.t("快速查找")
                    font.family:ui.fontFamily;font.pixelSize:12;color:ui.muted;elide:Text.ElideRight
                }
                Rectangle {
                    implicitWidth:45;implicitHeight:19;radius:5;color:ui.soft
                    Text {anchors.centerIn:parent;text:"Ctrl+K";font.family:ui.numberFont;font.pixelSize:11;color:ui.secondary}
                }
            }
        }
        Item {
            id:mainNavigation;x:12;y:88+settingsBody.railSpacing;width:root.railWidth-24;height:250
            readonly property var links:[
                {id:5,label:stats.language==="en"?"Overview":"运行概览",icon:"voltage",color:"#2871e2"},
                {id:6,label:"Codex",icon:"sensors",color:"#253040"},
                {id:4,label:"历史记录",icon:"time",color:"#eb7924"},
                {id:0,label:root.railWidth<190 && !["zh-CN","zh-TW"].includes(stats.language)?"小组件":"桌面组件",icon:"grid",color:"#8653cf"},
                {id:3,label:"顶部栏",icon:"topbar",color:"#0b9691"},
                {id:1,label:"偏好",icon:"sliders",color:"#657288"}
            ]
            readonly property int selected:links.findIndex(link=>link.id===(root.page===2?1:root.page))
            function rowY(index){return index*39 + (index>=3?17:0)}
            Rectangle {objectName:"sidebarNavigationReadingSurface";anchors.fill:parent;radius:12;border.width:0;color:ui.railReading}
            Rectangle {x:12;width:parent.width-24;y:124;height:1;color:ui.line}
            Rectangle {
                objectName:"sidebarSelectionSurface";width:parent.width;height:37;y:mainNavigation.rowY(mainNavigation.selected)
                radius:9;color:ui.dark?"#2862bb":"#1965d6"
                Behavior on y {NumberAnimation {duration:root.visible && stats.motionEnabled?140:0;easing.type:Easing.OutCubic}}
            }
            Repeater {
                model:mainNavigation.links
                ItemDelegate {
                    id:nav;required property var modelData;required property int index;objectName:"nav_"+modelData.id
                    width:mainNavigation.width;y:mainNavigation.rowY(index);height:37
                    topPadding:0;bottomPadding:0;leftPadding:13;rightPadding:10;focusPolicy:Qt.StrongFocus;onClicked:root.page=modelData.id
                    readonly property bool current:mainNavigation.selected===index
                    readonly property bool pending:root.hasDraft(modelData.id)
                    readonly property string shortcut:"Ctrl+"+(index+1)
                    Shortcut {sequence:nav.shortcut;enabled:root.shortcutsAvailable;onActivated:root.page=nav.modelData.id}
                    readonly property var codexInfo:modelData.id===6 && root.visible && stats.codexService ? stats.codexService.content.ai || ({}) : ({})
                    background:Rectangle {
                        radius:9;color:nav.hovered && !nav.current?ui.hover:"transparent"
                        border.color:nav.visualFocus?(nav.current?"white":ui.accent):"transparent"
                        Rectangle {
                            width:23;height:23;radius:6;x:9;anchors.verticalCenter:parent.verticalCenter
                            color:nav.current?"#30ffffff":nav.modelData.color
                        }
                    }
                    contentItem:RowLayout {
                        spacing:13
                        Icon {visible:!nav.codexInfo.icon;name:nav.modelData.icon;Layout.preferredWidth:15;Layout.preferredHeight:15;ink:"white"}
                        ToolButton {
                            visible:!!nav.codexInfo.icon;Layout.preferredWidth:15;Layout.preferredHeight:15
                            background:null;padding:0;enabled:false;opacity:1;focusPolicy:Qt.NoFocus
                            icon.source:nav.codexInfo.icon || "";icon.width:15;icon.height:15;icon.color:"white"
                        }
                        Text {
                            Layout.fillWidth:true;Layout.minimumWidth:0;text:ui.t(nav.modelData.label)
                            color:nav.current?"white":ui.ink;font.family:ui.fontFamily;font.pixelSize:14
                            font.weight:nav.current?Font.DemiBold:Font.Normal;elide:Text.ElideRight
                        }
                        Rectangle {
                            objectName:"navPending_"+nav.modelData.id
                            visible:nav.pending;implicitWidth:8;implicitHeight:8;radius:4
                            color:nav.current?"#ffe1a2":ui.dark?"#ffbc61":"#bf6a0e"
                        }
                        Rectangle {
                            visible:!nav.current && (nav.codexInfo.total || 0)>0
                            implicitWidth:Math.max(20,count.implicitWidth+10);implicitHeight:18;radius:9;color:ui.card
                            Text {id:count;anchors.centerIn:parent;text:nav.codexInfo.total || 0;font.family:ui.numberFont;font.weight:Font.DemiBold;font.pixelSize:11;color:ui.secondary}
                        }
                    }
                    Accessible.name:ui.t(modelData.label);Accessible.selected:current
                    Accessible.description:shortcut+(pending?"  ·  "+ui.t("设置尚未应用"):"")
                    ToolTip.visible:hovered;ToolTip.text:Accessible.name+"   "+Accessible.description;ToolTip.delay:600
                }
            }
        }
        Item {
            objectName:"editorWidgetRail";width:root.railWidth;y:settingsBody.railSpacing;height:parent.height-y;visible:root.page===0
            Rectangle {objectName:"sidebarWidgetsReadingSurface";x:12;y:344;width:root.railWidth-24;height:Math.min(Math.max(0,languageSelector.y-y-12),Math.max(44,added.y-y+Math.min(added.height,instanceColumn.implicitHeight)+6));radius:8;border.width:0;color:ui.railReading}
            RowLayout {
                objectName:"sidebarWidgetCountContent"
                x:22;y:348;width:root.railWidth-42;height:30
                Text {Layout.fillWidth:true;text:root.railWidth<190 && stats.language==="en"?ui.t("小组件"):ui.t("小组件")+"  "+stats.catalog.instances.length;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:11;font.weight:Font.DemiBold;elide:Text.ElideRight}
                ActionButton {id:addWidgetButton;objectName:"addWidgetButton";text:"＋";quiet:true;implicitWidth:28;implicitHeight:28;leftPadding:0;rightPadding:0;enabled:!root.atWidgetLimit;Accessible.name:ui.t("添加小组件");onClicked:root.showGallery();ToolTip.visible:hovered;ToolTip.text:root.atWidgetLimit?ui.t("最多添加 24 个小组件"):ui.t("添加小组件")}
            }
            ScrollView {
                id:added;objectName:"widgetListScroll";x:12;y:381;width:root.railWidth-24;height:Math.max(1,languageSelector.y-parent.y-y-20)
                contentWidth:availableWidth;contentHeight:instanceColumn.implicitHeight;clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
                Column {
                    id:instanceColumn;width:added.availableWidth;spacing:2
                    Repeater {
                        id:instanceRepeater;model:stats.catalog.instances
                        ItemDelegate {
                            id:instance;required property var modelData;objectName:"widgetRow_"+modelData.id
                            width:instanceColumn.width
                            height:Math.max(27,Math.min(36,Math.floor((added.height-8)/5)))
                            leftPadding:12;rightPadding:10;focusPolicy:Qt.StrongFocus;onClicked:root.selectWidget(modelData.id);onActiveFocusChanged:if(activeFocus)root.revealInstance(instance)
                            background:Rectangle {radius:8;color:root.page===0 && root.selectedKey===instance.modelData.id?ui.activeRail:instance.hovered?ui.hover:"transparent";border.color:instance.visualFocus?ui.accent:"transparent"}
                            contentItem:RowLayout {spacing:12;Icon {width:16;height:16;name:instance.modelData.kind;ink:instance.modelData.enabled?(root.selectedKey===instance.modelData.id?ui.accent:ui.secondary):ui.muted;opacity:instance.modelData.enabled?1:.65}
                                Text {Layout.fillWidth:true;text:instance.modelData.label;font.family:ui.fontFamily;font.pixelSize:13;font.weight:root.page===0 && root.selectedKey===instance.modelData.id?Font.DemiBold:Font.Normal;color:instance.modelData.enabled?ui.ink:ui.muted;elide:Text.ElideRight}}
                            Accessible.name:modelData.label;ToolTip.visible:hovered;ToolTip.text:modelData.label;ToolTip.delay:600
                        }
                    }
                }
            }
        }
        Rectangle {
            visible:root.railShortcuts;x:12;y:languageSelector.y-90;width:root.railWidth-24;height:76
            radius:9;color:ui.railReading
            Column {
                width:parent.width;y:2
                MonitorLink {
                    objectName:root.railShortcuts?"codexBackToOverview":"";visible:root.page===6
                    text:stats.language==="en"?"Overview":ui.t("运行概览");symbol:"voltage"
                    note:stats.language==="en"?"Local activity · No chat content":"本机任务状态 · 不读取对话正文"
                    onClicked:root.page=5
                }
                MonitorLink {
                    objectName:root.railShortcuts?"overviewSensors":"";visible:root.page===5
                    text:ui.t("传感器");note:ui.t("传感器与来源");symbol:"sensors";onClicked:root.showSensors()
                }
                MonitorLink {
                    objectName:root.railShortcuts?"overviewBar":""
                    text:ui.t("栏设置");symbol:"sliders";onClicked:root.showBarOptions()
                }
            }
        }
        Rectangle {objectName:"sidebarFooterReadingSurface";x:12;y:languageSelector.y-7;width:root.railWidth-24;height:languageSelector.height+14;radius:8;border.width:0;color:ui.railReading}
        Item {
            id:languageSelector;objectName:"sidebarFooterContent"
            x:12;width:root.railWidth-24;height:34;anchors.bottom:parent.bottom;anchors.bottomMargin:18
            ItemDelegate {
                id:scenesLink;objectName:"openScenesButton";anchors.fill:parent;leftPadding:12;rightPadding:12
                focusPolicy:Qt.StrongFocus;Accessible.name:fullSceneLabel.text;onClicked:scenePopup.open()
                TextMetrics {id:fullSceneLabel;font:sceneName.font;text:ui.t("场景方案")}
                ToolTip.visible:(hovered || visualFocus) && sceneName.text!==fullSceneLabel.text
                ToolTip.text:fullSceneLabel.text;ToolTip.delay:500
                background:Rectangle {radius:8;color:scenesLink.hovered?ui.hover:"transparent";border.color:scenesLink.visualFocus?ui.accent:"transparent"}
                contentItem:RowLayout {
                    spacing:10
                    Icon {name:"topbar";width:16;height:16;ink:ui.muted}
                    Text {
                        id:sceneName;Layout.fillWidth:true;Layout.minimumWidth:0;Layout.preferredWidth:1
                        text:width>=Math.ceil(fullSceneLabel.advanceWidth)?fullSceneLabel.text:ui.t("场景")
                        font.family:ui.fontFamily;font.pixelSize:13;color:ui.muted;elide:Text.ElideRight
                    }
                    Icon {name:"chevron";width:14;height:14;ink:ui.muted}
                }
            }
        }
        Item {x:root.railWidth;width:parent.width-x;height:parent.height-root.actionSpace-root.replacementBannerHeight;clip:true
        Item {
            id:workspace;width:root.layoutWidth-root.railWidth;height:root.layoutHeight-root.clientY-root.actionSpace-root.replacementBannerHeight
            Loader {id:widgetEditorLoader;anchors.fill:parent;active:!!root.draftConfig.widgets[root.selectedKey];visible:root.page===0;sourceComponent:WidgetEditor {selectedKey:root.selectedKey;active:root.visible && root.page===0;resizing:root.resizeInProgress;onRequestApply:root.applySettings();onRequestReadings:key=>gallery.showReadings(key);onSelectKey:key=>root.selectWidget(key)}}
            Column {visible:root.page===0 && !widgetEditorLoader.active;anchors.centerIn:parent;spacing:20;Text {text:ui.t("你的桌面，从一个小组件开始。");font.family:ui.fontFamily;font.pixelSize:18;color:ui.ink}ActionButton {anchors.horizontalCenter:parent.horizontalCenter;text:"＋ "+ui.t("添加第一个小组件");accent:true;onClicked:root.showGallery()}}
            ScrollView {
                id:appearanceScroll;objectName:"editorScroll";anchors.fill:parent;visible:root.page===1
                contentWidth:availableWidth;contentHeight:appearance.implicitHeight+52;clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
                ColumnLayout {
                    id:appearance;objectName:"appearanceContentColumn"
                    readonly property bool narrow:appearanceScroll.availableWidth<840
                    width:Math.min(1000,appearanceScroll.availableWidth-(narrow?40:80))
                    x:Math.round((appearanceScroll.availableWidth-width)/2);y:narrow?18:24;spacing:narrow?12:16
                    Text {text:ui.t("偏好");font.family:ui.fontFamily;font.pixelSize:ui.pageTitle;font.weight:Font.DemiBold;color:ui.ink}
                    GridLayout {
                        Layout.fillWidth:true;columns:appearance.narrow?1:2;uniformCellWidths:true;columnSpacing:22;rowSpacing:12
                        ColumnLayout {
                            Layout.fillWidth:true;Layout.minimumWidth:0;Layout.alignment:Qt.AlignTop;spacing:12
                            Text {visible:!appearance.narrow;text:ui.t("外观模式");font.family:ui.fontFamily;font.pixelSize:15;font.weight:Font.DemiBold;color:ui.ink}
                            RowLayout {
                                visible:!appearance.narrow;Layout.fillWidth:true;spacing:14
                                Repeater {
                                    model:["light","dark"]
                                    AbstractButton {
                                        id:scheme;required property string modelData
                                        readonly property bool night:modelData==="dark"
                                        readonly property bool chosen:root.draftConfig.theme===modelData
                                        objectName:"scheme_"+modelData
                                        Layout.fillWidth:true;Layout.preferredWidth:1;implicitHeight:146
                                        focusPolicy:Qt.StrongFocus;hoverEnabled:true;padding:7
                                        text:ui.t(night?"深色":"浅色");Accessible.name:text;Accessible.checked:chosen
                                        onClicked:stats.change("theme",modelData)
                                        background:Rectangle {
                                            radius:14;color:ui.card
                                            border.width:scheme.chosen || scheme.visualFocus?2:1
                                            border.color:scheme.chosen || scheme.visualFocus?ui.accent:scheme.hovered?ui.selectedLine:ui.panelLine
                                        }
                                        contentItem:Item {
                                            DesktopBackdrop {width:parent.width;height:99;night:scheme.night;corner:9}
                                            Rectangle {
                                                width:parent.width*.68;height:66;x:(parent.width-width)/2;y:17;radius:7
                                                color:scheme.night?"#232833":"#ffffff";border.color:"#24000000"
                                                Rectangle {x:1;y:1;height:parent.height-2;width:parent.width*.31;color:scheme.night?"#393f50":"#e5eaf3";radius:6}
                                                Rectangle {x:6;y:18;height:9;width:parent.width*.31-10;color:"#337be5";radius:3}
                                                Repeater {
                                                    model:3
                                                    Rectangle {
                                                        required property int index
                                                        x:parent.width*.38;y:10+index*17;height:12;width:parent.width*.54;radius:3
                                                        color:scheme.night?"#3d4759":"#e8ecf5"
                                                    }
                                                }
                                            }
                                            Row {
                                                spacing:7;anchors.horizontalCenter:parent.horizontalCenter;y:107
                                                Rectangle {
                                                    anchors.verticalCenter:parent.verticalCenter;width:15;height:15;radius:8
                                                    color:scheme.chosen?ui.accentFill:"transparent";border.color:scheme.chosen?ui.accentFill:ui.muted
                                                    Icon {anchors.centerIn:parent;visible:scheme.chosen;name:"check";ink:"white";width:11;height:11}
                                                }
                                                Text {text:scheme.text;font.family:ui.fontFamily;font.pixelSize:13;color:ui.ink}
                                            }
                                        }
                                    }
                                }
                            }
                            Text {visible:!appearance.narrow;Layout.topMargin:8;text:ui.t("通用设置");font.family:ui.fontFamily;font.pixelSize:15;font.weight:Font.DemiBold;color:ui.ink}
                            Rectangle {
                                Layout.fillWidth:true;implicitHeight:general.implicitHeight+12
                                radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
                                ColumnLayout {
                                    id:general;width:parent.width-40;anchors.centerIn:parent;spacing:0
                                    readonly property int rowHeight:appearance.narrow?50:56
                                    SettingRow {
                                        Layout.fillWidth:true;Layout.minimumHeight:general.rowHeight;separator:true;label:ui.t("显示语言")
                                        Choice {objectName:"languageChoice";width:200;model:stats.catalog.languages;value:root.draftConfig.language;onPicked:selected=>stats.change("language",selected)}
                                    }
                                    SettingRow {
                                        Layout.fillWidth:true;visible:appearance.narrow;Layout.minimumHeight:general.rowHeight;separator:true;label:ui.t("外观模式")
                                        OptionTabs {options:[{id:"light",label:ui.t("浅色")},{id:"dark",label:ui.t("深色")}];value:root.draftConfig.theme;onPicked:selected=>stats.change("theme",selected)}
                                    }
                                    SettingRow {
                                        Layout.fillWidth:true;Layout.minimumHeight:general.rowHeight;separator:true;label:ui.t("登录时自动启动")
                                        Toggle {objectName:"autostartToggle";checked:root.draftConfig.autostart;Accessible.name:ui.t("登录时自动启动");onToggled:stats.change("autostart",checked)}
                                    }
                                    SettingRow {
                                        Layout.fillWidth:true;Layout.minimumHeight:general.rowHeight+4
                                        label:ui.t("采样间隔");note:ui.t("范围：0.01–5 秒")
                                        SamplingControl {
                                            id:frequency
                                            HoverHandler {id:samplingHelp}
                                            ToolTip.visible:samplingHelp.hovered;ToolTip.delay:500
                                            ToolTip.text:ui.t("更短的间隔会增加系统开销。应用后从下一轮采样生效。")
                                            Accessible.description:ToolTip.text
                                        }
                                    }
                                }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth:true;Layout.alignment:Qt.AlignTop;Layout.minimumWidth:0;spacing:12
                            Text {visible:!appearance.narrow;text:ui.t("工具与数据");font.family:ui.fontFamily;font.pixelSize:15;font.weight:Font.DemiBold;color:ui.ink}
                            Rectangle {
                                Layout.fillWidth:true;implicitHeight:tools.implicitHeight+16
                                radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
                                ColumnLayout {
                                    id:tools;anchors.centerIn:parent;width:parent.width-20;spacing:0
                                    component Divider:Rectangle {
                                        Layout.fillWidth:true;Layout.leftMargin:10;Layout.rightMargin:10;implicitHeight:1;color:ui.line
                                    }
                                    PreferenceLink {
                                        objectName:"nav_2";text:ui.t("传感器与来源");glyph:"sensors"
                                        note:ui.t("查看实时读数，诊断来源");onClicked:root.showSensors()
                                    }
                                    Divider {}
                                    PreferenceLink {
                                        objectName:"preferenceScenesButton";text:ui.t("场景方案");glyph:"grid"
                                        note:ui.t("保存和切换布局");onClicked:scenePopup.open()
                                    }
                                    Divider {}
                                    PreferenceLink {
                                        objectName:"backupReview";text:ui.t("管理旧版本");glyph:"disk"
                                        note:ui.t("查看和清理程序备份")
                                        onClicked:{backupReview.confirming=false;backupReview.open();stats.backups.review(false)}
                                    }
                                    Divider {}
                                    GridLayout {
                                        id:settingsFiles;readonly property real widthAvailable:tools.width-20;Layout.fillWidth:true;Layout.leftMargin:10;Layout.rightMargin:10;Layout.topMargin:appearance.narrow?10:18;Layout.bottomMargin:appearance.narrow?6:12;columns:widthAvailable<430 || stats.language!=="zh-CN"?3:4;columnSpacing:8;rowSpacing:12
                                        Text {
                                            Layout.fillWidth:true;Layout.columnSpan:settingsFiles.columns===3?3:1
                                            text:ui.t("设置文件");font.family:ui.fontFamily;font.pixelSize:ui.bodySize;color:ui.ink
                                        }
                                        ActionButton {objectName:"importSettingsButton";text:ui.t("导入设置");quiet:true;onClicked:stats.importSettings()}
                                        ActionButton {objectName:"exportSettingsButton";text:ui.t("导出设置");quiet:true;onClicked:stats.exportSettings()}
                                        ActionButton {objectName:"resetSettingsButton";flat:true;Layout.leftMargin:6;Layout.alignment:Qt.AlignRight;text:ui.t("恢复默认");quiet:true;onClicked:stats.reset()}
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Item {id:topBarHeaderHost;objectName:"topBarHeaderHost";x:Math.round((parent.width-width)/2);y:parent.width<730?18:22;width:Math.min(1000,parent.width-(parent.width<730?40:80));height:topBarEditor.headerHeight;visible:root.page===3;z:30}
            ScrollView {id:topBarScroll;objectName:"topBarSettingsScroll";anchors.fill:parent;anchors.margins:parent.width<730?20:40;anchors.topMargin:topBarHeaderHost.y+topBarHeaderHost.height+4;anchors.bottomMargin:0;visible:root.page===3;contentWidth:availableWidth;clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
                TopBarSettings {id:topBarEditor;width:Math.min(1000,topBarScroll.availableWidth);x:(topBarScroll.availableWidth-width)/2;active:root.visible && root.page===3;viewportY:topBarScroll.contentItem?topBarScroll.contentItem.contentY:0;scrollHost:topBarScroll.contentItem;headerHost:topBarHeaderHost
                    onRevealInspector:item=>{const flick=topBarScroll.contentItem;if(item && flick){const top=item.mapToItem(topBarEditor,0,0).y;const bottom=top+item.height;let target=flick.contentY;if(item.height>flick.height-16 || top<target+8)target=top-8;else if(bottom>target+flick.height-8)target=bottom-flick.height+8;flick.contentY=Math.max(0,Math.min(Math.max(0,flick.contentHeight-flick.height),target))}}
                }
            }
            ColumnLayout {
                id:sensorPage;visible:root.page===2;width:Math.min(1000,parent.width-(parent.width<730?40:80))
                height:parent.height-2*y;x:Math.round((parent.width-width)/2);y:parent.width<730?18:26;spacing:16
                RowLayout {
                    Layout.fillWidth:true;spacing:10
                    IconButton {
                        objectName:"sensorBackButton";symbol:"chevron"
                        label:ui.t(mainNavigation.links.find(row=>row.id===root.sensorOrigin).label)+"   Alt+←"
                        implicitWidth:26;implicitHeight:30;contentItem:Icon {ink:ui.muted;name:"chevron";rotation:180}
                        onClicked:root.page=root.sensorOrigin
                    }
                    Text {Layout.fillWidth:true;text:ui.t("传感器与来源");font.family:ui.fontFamily;font.pixelSize:ui.pageTitle;font.weight:Font.DemiBold;color:ui.ink;elide:Text.ElideRight}
                }
                SensorBrowser {
                    id:sensorBrowser;objectName:"sensorBrowser"
                    active:root.visible && root.page===2;Layout.fillWidth:true;Layout.fillHeight:true
                    onHistoryRequested:identifier=>root.openDashboardHistory([identifier])
                }
            }
            Loader {
                id:dashboard;objectName:"dashboardLoader";anchors.fill:parent
                active:root.page===5 && root.visible
                sourceComponent:Overview {onExplore:ids=>root.openDashboardHistory(ids);onShowCodex:root.page=6}
            }
            Loader {
                id:codexWorkspace;objectName:"codexWorkspaceLoader";anchors.fill:parent
                active:root.page===6 && root.visible && root.visibility!==Window.Minimized
                sourceComponent:CodexWorkspace {}
            }
            HistoryPage {id:historyPage;anchors.fill:parent;onShowSources:root.showSensors();visible:root.page===4;active:root.visible && root.page===4}
        }}
        Rectangle {objectName:"replacementPreviewBanner";x:root.railWidth;y:parent.height-root.actionSpace-root.replacementBannerHeight;width:parent.width-x;height:root.replacementBannerHeight;visible:stats.replacementPending;color:ui.selection
            Text {anchors.fill:parent;anchors.leftMargin:28;anchors.rightMargin:28;text:ui.t("将替换全部设置");verticalAlignment:Text.AlignVCenter;font.family:ui.fontFamily;font.pixelSize:ui.captionSize;font.weight:Font.Medium;color:ui.ink}
        }
        Rectangle {
            visible:!root.hideFooter;x:root.railWidth;y:parent.height-root.actionSpace;width:parent.width-x;height:root.actionSpace
            color:ui.dark?"#55232933":"#55ffffff"
            Rectangle {width:parent.width;height:1;color:ui.line}
        }
        RowLayout {visible:!root.hideFooter;x:root.railWidth+(parent.width-root.railWidth-width)/2;y:parent.height-48;width:Math.min(1000,parent.width-root.railWidth-(parent.width-root.railWidth<730?40:80));height:36;spacing:12
            Rectangle {
                visible:root.page!==5 && root.page!==6;width:7;height:7;radius:4
                color:stats.commitError?ui.danger:root.currentDirty?"#d2831e":ui.positive
            }
            Text {objectName:"saveStateText";Layout.fillWidth:true;text:root.page===6?(stats.language==="en"?"Local activity · No chat content":"本机任务状态 · 不读取对话正文"):root.page===5?(stats.language==="en"?"Live · Uses existing samples":"概览沿用当前采样频率"):stats.commitError || (root.page===4?ui.t("历史记录与布局设置独立保存"):root.currentDirty?ui.t("设置尚未应用"):ui.t("设置已同步"));font.family:ui.fontFamily;font.pixelSize:ui.captionSize;color:stats.commitError?ui.ink:ui.muted;elide:Text.ElideRight;ToolTip.visible:saveHover.containsMouse && !!stats.commitError;ToolTip.text:stats.commitError;MouseArea {id:saveHover;anchors.fill:parent;hoverEnabled:true;acceptedButtons:Qt.NoButton}}
            ActionButton {objectName:root.railShortcuts?"":"codexBackToOverview";visible:root.page===6;text:stats.language==="en"?"Overview":"运行概览";quiet:true;onClicked:root.page=5}
            ActionButton {objectName:root.railShortcuts?"":"overviewSensors";visible:root.page===5;text:ui.t("传感器与来源")+"  ›";quiet:true;onClicked:root.showSensors()}
            ActionButton {objectName:root.railShortcuts?"":"overviewBar";visible:root.page===5 || root.page===6;text:ui.t("栏设置")+"  ›";quiet:true;onClicked:root.showBarOptions()}
            ActionButton {objectName:"revertButton";flat:true;visible:root.page!==4 && root.page!==5 && root.page!==6;text:ui.t(stats.replacementPending?"取消全部预览":"恢复");quiet:true;enabled:root.currentDirty;onClicked:root.discardChanges();ToolTip.visible:hovered;ToolTip.text:ui.t("恢复已应用")}
            ActionButton {objectName:"applyButton";leftPadding:21;rightPadding:21;visible:root.page!==4 && root.page!==5 && root.page!==6;text:ui.t(stats.replacementPending?"应用全部设置":root.page===3?"应用顶部栏":root.currentScope==="preferences"?"应用偏好":"应用到桌面");accent:true;onClicked:root.applySettings()}
        }
    }
    WindowChrome {anchors.fill:parent;visible:!root.nativeHosted;enabled:visible;targetWindow:root;titleText:"Desktop Stats"}
    QuickFind {
        id:quickFind;parent:Overlay.overlay
        destinations:{
            if(!visible)return []
            const rows=mainNavigation.links.map((link,index)=>({
                title:ui.t(link.label),glyph:link.icon,page:link.id,shortcut:"Ctrl+"+(index+1),
                keywords:["overview 概览","任务 额度 quota","history 历史","widgets 组件","bar 顶栏","settings preferences 偏好 主题 语言"][index]
            }))
            rows.push({title:ui.t("传感器与来源"),glyph:"sensors",page:2,keywords:"sensors 硬件 诊断"})
            rows.push({title:ui.t("场景方案"),glyph:"grid",scene:true,keywords:"scenes 布局"})
            if(!root.atWidgetLimit)rows.push({title:ui.t("添加小组件"),glyph:"plus",gallery:true,shortcut:"Ctrl+N"})
            rows.push({title:ui.t("栏设置"),note:ui.t("顶部栏"),glyph:"sliders",bar:"options",keywords:"顶栏 屏幕 动效"})
            rows.push({title:ui.t("外观"),note:ui.t("顶部栏"),glyph:"topbar",bar:"style",keywords:"顶栏 透明度"})
            if(widgetEditorLoader.item){
                rows.push({title:ui.t("外观"),note:ui.t("桌面组件"),glyph:"grid",tab:"look"})
                rows.push({title:ui.t("数据与位置"),note:ui.t("桌面组件"),glyph:"grid",tab:"more"})
            }
            for(const w of stats.catalog.instances)
                rows.push({title:w.label,note:ui.t("桌面组件"),glyph:w.kind,widget:w.id,keywords:w.kind})
            return rows
        }
        onChosen:row=>{
            if(row.metric)root.openDashboardHistory([row.metric])
            else if(row.scene)scenePopup.open()
            else if(row.gallery)root.showGallery()
            else if(row.widget)root.selectWidget(row.widget)
            else if(row.tab){root.page=0;widgetEditorLoader.item.openTab(row.tab)}
            else if(row.bar){root.page=3;topBarEditor.openSection(row.bar)}
            else if(row.page===2)root.showSensors()
            else root.page=row.page
        }
    }
    Gallery {id:gallery;backdropSource:settingsBody;onDismissed:root.restoreGalleryFocus();onChosen:key=>root.selectWidget(key)}
    Popup {
        id:scenePopup;objectName:"scenePopup";parent:Overlay.overlay
        property string selectedId:""
        property var proposal:({})
        property string confirmId:""
        width:Math.min(860,parent.width-40);height:Math.min(740,parent.height-40)
        x:(parent.width-width)/2;y:(parent.height-height)/2;padding:20;modal:true;focus:true
        background:GlassSurface {tone:"popup"}
        onOpened:{stats.refreshScenes();confirmId="";proposal=selectedId?stats.scenePreview(selectedId):({})}
        function useScene(identifier){
            if((stats.scopeDirty.desktop || stats.scopeDirty.topbar) && confirmId!==identifier){confirmId=identifier;return}
            if(stats.applyScene(identifier)){confirmId="";close()}
        }
        ColumnLayout {anchors.fill:parent;spacing:12
            RowLayout {Layout.fillWidth:true
                Text {Layout.fillWidth:true;text:ui.t("场景方案");color:ui.ink;font.family:ui.fontFamily;font.pixelSize:20;font.weight:Font.DemiBold}
                IconButton {symbol:"close";label:ui.t("关闭");onClicked:scenePopup.close()}
            }
            ColumnLayout {Layout.fillWidth:true;visible:!!scenePopup.selectedId;spacing:6
                ScenePreview {objectName:"selectedSceneLivePreview";Layout.fillWidth:true;Layout.preferredHeight:150;proposal:scenePopup.proposal;readings:scenePopup.opened?stats.readings:({})}
                Text {Layout.fillWidth:true;text:ui.t("当前读数预览 · 尚未应用");font.family:ui.fontFamily;font.pixelSize:11;color:ui.muted}
            }
            ScrollView {id:sceneScroll;objectName:"scenePickerScroll";Layout.fillWidth:true;Layout.fillHeight:true;contentWidth:availableWidth;clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
                ScenarioPicker {id:scenarioPicker;width:sceneScroll.availableWidth-8;scenarios:stats.scenes;selectedId:scenePopup.selectedId;appliedId:stats.appliedSceneId;errorText:stats.sceneError;showHeading:false
                    onPreviewRequested:identifier=>{scenePopup.selectedId=identifier;scenePopup.confirmId="";scenePopup.proposal=stats.scenePreview(identifier)}
                    onApplyRequested:identifier=>scenePopup.useScene(identifier)
                    onSaveRequested:name=>stats.saveScene(name)
                    onRemoveRequested:identifier=>{if(stats.removeScene(identifier) && scenePopup.selectedId===identifier){scenePopup.selectedId="";scenePopup.proposal=({});scenePopup.confirmId=""}}
                }
            }
            Text {Layout.fillWidth:true;text:ui.t("切换桌面组件与顶部栏，保留语言和采样设置；可用“上次布局”恢复。");font.family:ui.fontFamily;font.pixelSize:11;color:ui.muted;wrapMode:Text.WordWrap}
            ColumnLayout {Layout.fillWidth:true;visible:!!scenePopup.confirmId;spacing:8
                Text {Layout.fillWidth:true;text:ui.t("这会替换尚未应用的桌面与顶部栏修改。");font.family:ui.fontFamily;font.pixelSize:12;color:ui.ink;wrapMode:Text.WordWrap}
                RowLayout {Layout.alignment:Qt.AlignRight
                    ActionButton {text:ui.t("取消");quiet:true;onClicked:scenePopup.confirmId=""}
                    ActionButton {objectName:"confirmSceneApply";text:ui.t("确认使用");accent:true;onClicked:scenePopup.useScene(scenePopup.confirmId)}
                }
            }
        }
    }
}
