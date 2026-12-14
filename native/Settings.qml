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
        Layout.fillWidth:true;Layout.minimumWidth:0;Layout.preferredWidth:1
        readonly property bool compact:width<225
        implicitHeight:compact?56:78;padding:compact?9:14;hoverEnabled:true;focusPolicy:Qt.StrongFocus
        ToolTip.visible:compact && hovered;ToolTip.text:text+" · "+note;ToolTip.delay:500
        Accessible.name:text;Accessible.description:note
        background:Rectangle {
            radius:ui.panelRadius;color:link.down?ui.selection:link.hovered?ui.cardHover:ui.card
            border.color:link.visualFocus?ui.accent:link.hovered?ui.selectedLine:ui.panelLine
            border.width:link.visualFocus?2:1
        }
        contentItem:RowLayout {
            spacing:link.compact?6:12
            Rectangle {
                implicitWidth:link.compact?22:32;implicitHeight:implicitWidth;radius:7;color:ui.selection
                Icon {anchors.centerIn:parent;width:link.compact?14:18;height:width;ink:ui.accent;name:link.glyph}
            }
            ColumnLayout {
                Layout.fillWidth:true;Layout.minimumWidth:0;spacing:4
                Text {Layout.fillWidth:true;text:link.text;font.family:ui.fontFamily;font.pixelSize:13;font.weight:Font.DemiBold;color:ui.ink;elide:Text.ElideRight}
                Text {Layout.fillWidth:true;visible:!link.compact;text:link.note;font.family:ui.fontFamily;font.pixelSize:12;color:ui.secondary;elide:Text.ElideRight}
            }
            Icon {name:"chevron";ink:ui.secondary;width:15;height:15;visible:!link.compact || stats.language==="zh-CN"}
        }
    }
    property int page: 0
    readonly property int codexPanelProfiles:codexWorkspace.item ? codexWorkspace.item.profiles.length : 0
    function showBarOptions(){
        root.page=3
        topBarEditor.barOptionsOpen=true
        Qt.callLater(()=>topBarEditor.revealInspector(topBarEditor.barControls))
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
    readonly property int railWidth: layoutWidth<900?184:200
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
        historyPage.calendarDay="live"
        historyPage.period="10m"
        historyPage.compareIds=ids.slice(1)
        historyPage.choose(ids[0])
        page=4
    }
    Shortcut {sequence:"Ctrl+2";enabled:!gallery.opened && !scenePopup.opened && !topBarEditor.groupPopupOpen;onActivated:root.page=6}
    Shortcut {sequence:"Ctrl+1";enabled:!gallery.opened && !scenePopup.opened && !topBarEditor.groupPopupOpen;onActivated:root.page=5}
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
    Shortcut {sequence:"Ctrl+S";enabled:root.page!==4 && root.page!==5 && root.page!==6 && !gallery.opened && !scenePopup.opened && !topBarEditor.groupPopupOpen;onActivated:root.applySettings()}
    Shortcut {sequence:"Ctrl+N";enabled:!root.atWidgetLimit && !gallery.opened && !scenePopup.opened && !topBarEditor.groupPopupOpen;onActivated:root.showGallery()}
    Shortcut {sequence:"Ctrl+Z";enabled:root.page!==4 && root.page!==5 && root.page!==6 && !gallery.opened && !scenePopup.opened && !topBarEditor.groupPopupOpen && !root.textEditing();onActivated:root.undo(false)}
    Shortcut {sequence:"Ctrl+Shift+Z";enabled:root.page!==4 && root.page!==5 && root.page!==6 && !gallery.opened && !scenePopup.opened && !topBarEditor.groupPopupOpen && !root.textEditing();onActivated:root.undo(true)}
    Shortcut {sequence:"Escape";enabled:!gallery.opened && !scenePopup.opened && !topBarEditor.groupPopupOpen;onActivated:{if(root.page===4 && historyPage.cancelInspection())return;if(!widgetEditorLoader.item || !widgetEditorLoader.item.cancelEditing())root.hide()}}
    Timer {interval:3000;running:root.visible && (root.page===2 || stats.dirty);repeat:true;triggeredOnStart:true;onTriggered:stats.inspect()}
    Item {
        id:settingsBody;objectName:"settingsBackdropSource";y:root.clientY;width:root.width;height:root.clientHeight
        Rectangle {anchors.fill:parent;visible:!ui.translucentBackdrop;color:ui.fallback}
        GlassSurface {objectName:"settingsWindowSurface";x:ui.translucentBackdrop?root.railWidth:0;width:parent.width-x;height:parent.height;tone:"window"}
        GlassSurface {objectName:"settingsRailSurface";width:root.railWidth;height:parent.height;tone:"rail"}
        Rectangle {x:root.railWidth-1;width:1;height:parent.height;color:ui.line}
        Rectangle {objectName:"sidebarBrandReadingSurface";x:12;y:brandIdentity.y-8;width:root.railWidth-24;height:brandIdentity.implicitHeight+16;radius:8;border.width:0;color:ui.railReading}
        Row {
            id:brandIdentity;objectName:"sidebarBrandContent"
            x:21;y:22;spacing:11
            ToolButton {
                width:32;height:34;enabled:false;opacity:1;padding:0;background:null;focusPolicy:Qt.NoFocus
                icon.source:"../assets/niangao-source.svg";icon.width:32;icon.height:32;icon.color:ui.dark?"#ffffff":"#000000"
            }
            Column {width:root.railWidth-80;spacing:1
                Text {width:parent.width;text:"Desktop Stats";color:ui.ink;font.family:ui.numberFont;font.pixelSize:15;font.weight:Font.DemiBold;elide:Text.ElideRight}
                Text {width:parent.width;text:stats.version;color:ui.muted;font.family:ui.numberFont;font.pixelSize:11;elide:Text.ElideRight}
            }
        }
        Item {
            id:mainNavigation;x:12;y:86;width:root.railWidth-24;height:250
            Rectangle {objectName:"sidebarNavigationReadingSurface";anchors.fill:parent;radius:8;border.width:0;color:ui.railReading}
            Rectangle {
                objectName:"sidebarSelectionSurface";width:parent.width;height:40;y:root.page===5?0:root.page===6?42:root.page===0?84:root.page===3?126:root.page===4?168:210
                radius:9;color:ui.activeRail;border.color:ui.line
                Rectangle {width:3;height:18;radius:1.5;anchors.verticalCenter:parent.verticalCenter;x:1;color:ui.accent}
                Behavior on y {NumberAnimation {duration:root.visible && stats.motionEnabled?200:0;easing.type:Easing.OutCubic}}
            }
            Column {anchors.fill:parent;spacing:2
              Repeater {
                model:[{id:5,label:stats.language==="en"?"Overview":"运行概览",icon:"voltage"},{id:6,label:"Codex",icon:"sensors"},{id:0,label:"桌面组件",icon:"grid"},{id:3,label:"顶部栏",icon:"topbar"},{id:4,label:"历史记录",icon:"time"},{id:1,label:"偏好",icon:"sliders"}]
                ItemDelegate {
                    id:nav;required property var modelData;required property int index;objectName:"nav_"+modelData.id
                    width:root.railWidth-24;height:40;leftPadding:12;rightPadding:10;focusPolicy:Qt.StrongFocus;onClicked:root.page=modelData.id
                    readonly property bool current:root.page===modelData.id || (root.page===2 && modelData.id===1)
                    background:Rectangle {radius:9;color:nav.hovered && !nav.current?ui.hover:"transparent";border.color:nav.visualFocus?ui.accent:"transparent"}
                    readonly property var codexInfo:modelData.id===6 && root.visible && stats.codexService ? stats.codexService.content.ai || ({}) : ({})
                    contentItem:RowLayout {
                        spacing:10
                        Icon {visible:!nav.codexInfo.icon;name:nav.modelData.icon;width:16;height:16;ink:nav.current?ui.accent:ui.muted}
                        ToolButton {
                            visible:!!nav.codexInfo.icon;Layout.preferredWidth:16;Layout.preferredHeight:16
                            background:null;padding:0;enabled:false;opacity:1;focusPolicy:Qt.NoFocus
                            icon.source:nav.codexInfo.icon || "";icon.width:16;icon.height:16
                            icon.color:nav.current?ui.accent:ui.muted
                        }
                        Text {Layout.fillWidth:true;text:ui.t(nav.modelData.label);color:nav.current?ui.accent:ui.ink;font.family:ui.fontFamily;font.pixelSize:13;font.weight:nav.current?Font.DemiBold:Font.Normal;elide:Text.ElideRight}
                        Rectangle {
                            visible:(nav.codexInfo.total || 0)>0
                            implicitWidth:22;implicitHeight:19;radius:6;color:ui.selection
                            Text {anchors.centerIn:parent;text:nav.codexInfo.total || 0;font.family:ui.numberFont;font.weight:Font.DemiBold;font.pixelSize:12;color:ui.accent}
                        }
                    }
                    Accessible.name:ui.t(modelData.label);ToolTip.visible:hovered;ToolTip.text:ui.t(modelData.label);ToolTip.delay:600
                }
              }
            }
        }
        Rectangle {objectName:"sidebarWidgetsReadingSurface";x:12;y:347;width:root.railWidth-24;height:Math.min(Math.max(0,languageSelector.y-y-12),Math.max(44,added.y-y+Math.min(added.height,instanceColumn.implicitHeight)+6));radius:8;border.width:0;color:ui.railReading}
        RowLayout {
            objectName:"sidebarWidgetCountContent"
            x:22;y:355;width:root.railWidth-42;height:30
            Text {Layout.fillWidth:true;text:root.railWidth<190 && stats.language==="en"?ui.t("小组件"):ui.t("小组件")+"  "+stats.catalog.instances.length;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:11;font.weight:Font.DemiBold;elide:Text.ElideRight}
            ActionButton {objectName:"openScenesButton";text:ui.t("场景");quiet:true;implicitWidth:stats.language==="en"?52:42;implicitHeight:28;leftPadding:2;rightPadding:2;onClicked:scenePopup.open();ToolTip.visible:hovered;ToolTip.text:ui.t("场景方案")}
            ActionButton {id:addWidgetButton;objectName:"addWidgetButton";text:"＋";quiet:true;implicitWidth:28;implicitHeight:28;leftPadding:0;rightPadding:0;enabled:!root.atWidgetLimit;Accessible.name:ui.t("添加小组件");onClicked:root.showGallery();ToolTip.visible:hovered;ToolTip.text:root.atWidgetLimit?ui.t("最多添加 24 个小组件"):ui.t("添加小组件")}
        }
        ScrollView {
            id:added;objectName:"widgetListScroll";x:12;y:395;width:root.railWidth-24;height:Math.max(1,languageSelector.y-y-20)
            contentWidth:availableWidth;contentHeight:instanceColumn.implicitHeight;clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
            Column {
                id:instanceColumn;width:added.availableWidth;spacing:4
                Repeater {
                    id:instanceRepeater;model:stats.catalog.instances
                    ItemDelegate {
                        id:instance;required property var modelData;objectName:"widgetRow_"+modelData.id
                        width:instanceColumn.width
                        height:added.height<168?Math.max(32,Math.floor((added.height-12)/4)):38
                        leftPadding:12;rightPadding:10;focusPolicy:Qt.StrongFocus;onClicked:root.selectWidget(modelData.id);onActiveFocusChanged:if(activeFocus)root.revealInstance(instance)
                        background:Rectangle {radius:8;color:root.page===0 && root.selectedKey===instance.modelData.id?ui.selection:instance.hovered?ui.hover:"transparent";border.color:instance.visualFocus?ui.accent:"transparent"}
                        contentItem:RowLayout {spacing:11;Icon {width:16;height:16;name:instance.modelData.kind;ink:instance.modelData.enabled?ui.ink:ui.muted;opacity:instance.modelData.enabled?1:.65}
                            Rectangle {Layout.preferredWidth:6;Layout.preferredHeight:6;radius:3;color:instance.modelData.color;visible:instance.modelData.enabled}
                            Text {Layout.fillWidth:true;text:instance.modelData.label;font.family:ui.fontFamily;font.pixelSize:12;font.weight:root.page===0 && root.selectedKey===instance.modelData.id?Font.DemiBold:Font.Normal;color:instance.modelData.enabled?ui.ink:ui.muted;elide:Text.ElideRight}}
                        Accessible.name:modelData.label;ToolTip.visible:hovered;ToolTip.text:modelData.label;ToolTip.delay:600
                    }
                }
            }
        }
        Rectangle {objectName:"sidebarFooterReadingSurface";x:12;y:languageSelector.y-7;width:root.railWidth-24;height:languageSelector.height+14;radius:8;border.width:0;color:ui.railReading}
        Column {id:languageSelector;objectName:"sidebarFooterContent";x:18;width:root.railWidth-36;anchors.bottom:parent.bottom;anchors.bottomMargin:22;spacing:7;Row {
                spacing:7
                Icon {width:15;height:15;name:"sensors";ink:ui.muted}
                Text {width:languageSelector.width-22;elide:Text.ElideRight;text:ui.t("采样间隔")+"  "+(Number.isFinite(stats.saved.refresh)?stats.saved.refresh.toFixed(2)+" s":"—");font.family:ui.fontFamily;font.pixelSize:11;color:ui.muted}
            }}
        Item {x:root.railWidth;width:parent.width-x;height:parent.height-66-root.replacementBannerHeight;clip:true
        Item {
            id:workspace;width:root.layoutWidth-root.railWidth;height:root.layoutHeight-root.clientY-66-root.replacementBannerHeight
            Loader {id:widgetEditorLoader;anchors.fill:parent;active:!!root.draftConfig.widgets[root.selectedKey];visible:root.page===0;sourceComponent:WidgetEditor {selectedKey:root.selectedKey;active:root.visible && root.page===0;resizing:root.resizeInProgress;onRequestApply:root.applySettings();onRequestReadings:key=>gallery.showReadings(key);onSelectKey:key=>root.selectWidget(key)}}
            Column {visible:root.page===0 && !widgetEditorLoader.active;anchors.centerIn:parent;spacing:20;Text {text:ui.t("你的桌面，从一个小组件开始。");font.family:ui.fontFamily;font.pixelSize:18;color:ui.ink}ActionButton {anchors.horizontalCenter:parent.horizontalCenter;text:"＋ "+ui.t("添加第一个小组件");accent:true;onClicked:root.showGallery()}}
            ScrollView {
                id:appearanceScroll;objectName:"editorScroll";anchors.fill:parent;visible:root.page===1
                contentWidth:availableWidth;contentHeight:appearance.implicitHeight+52;clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
                ColumnLayout {
                    id:appearance;objectName:"appearanceContentColumn"
                    readonly property bool narrow:appearanceScroll.availableWidth<730
                    width:Math.min(1000,appearanceScroll.availableWidth-(narrow?38:56))
                    x:Math.round((appearanceScroll.availableWidth-width)/2);y:narrow?18:26;spacing:narrow?11:15
                    Text {text:ui.t("偏好");font.family:ui.fontFamily;font.pixelSize:ui.pageTitle;font.weight:Font.DemiBold;color:ui.ink}
                    Rectangle {
                        Layout.fillWidth:true;implicitHeight:general.implicitHeight+(appearance.narrow?20:30)
                        radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
                        ColumnLayout {
                            id:general;width:parent.width-40;anchors.centerIn:parent;spacing:3
                            Text {text:ui.t("外观与启动");font.family:ui.fontFamily;font.pixelSize:15;font.weight:Font.DemiBold;color:ui.ink}
                            SettingRow {
                                Layout.fillWidth:true;Layout.minimumHeight:56;separator:true;label:ui.t("显示语言")
                                Choice {objectName:"languageChoice";width:200;model:stats.catalog.languages;value:root.draftConfig.language;onPicked:selected=>stats.change("language",selected)}
                            }
                            SettingRow {
                                Layout.fillWidth:true;Layout.minimumHeight:56;separator:true;label:ui.t("外观模式")
                                OptionTabs {options:[{id:"light",label:ui.t("浅色")},{id:"dark",label:ui.t("深色")}];value:root.draftConfig.theme;onPicked:selected=>stats.change("theme",selected)}
                            }
                            SettingRow {
                                Layout.fillWidth:true;label:ui.t("登录时自动启动")
                                Toggle {objectName:"autostartToggle";checked:root.draftConfig.autostart;Accessible.name:ui.t("登录时自动启动");onToggled:stats.change("autostart",checked)}
                            }
                        }
                    }
                    Rectangle {
                        Layout.fillWidth:true;implicitHeight:intervalBox.implicitHeight+(appearance.narrow?22:30)
                        radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
                        ColumnLayout {
                            id:intervalBox;anchors.centerIn:parent;width:parent.width-40;spacing:7
                            RowLayout {
                                Layout.fillWidth:true
                                ColumnLayout {
                                    Layout.fillWidth:true;spacing:3
                                    Text {Layout.fillWidth:true;text:ui.t("采样间隔");font.family:ui.fontFamily;font.pixelSize:15;font.weight:Font.DemiBold;color:ui.ink}
                                    Text {text:ui.t("范围：0.01–5 秒");font.family:ui.fontFamily;font.pixelSize:12;color:ui.secondary}
                                }
                                SamplingControl {id:frequency;Layout.alignment:Qt.AlignRight}
                            }
                            Text {Layout.fillWidth:true;text:ui.t("更短的间隔会增加系统开销。应用后从下一轮采样生效。");font.family:ui.fontFamily;font.pixelSize:ui.captionSize;color:ui.secondary;wrapMode:Text.WordWrap}
                        }
                    }
                    GridLayout {
                        Layout.fillWidth:true;columns:appearance.narrow && !["zh-CN","zh-TW","en"].includes(stats.language)?1:3;columnSpacing:appearance.narrow?8:12;rowSpacing:8
                        PreferenceLink {
                            objectName:"nav_2";text:compact && stats.language==="en"?ui.t("传感器"):ui.t("传感器与来源");glyph:"sensors"
                            note:ui.t("查看实时读数，诊断来源");onClicked:root.page=2
                        }
                        PreferenceLink {
                            objectName:"preferenceScenesButton";text:ui.t("场景方案");glyph:"grid"
                            note:ui.t("保存和切换布局");onClicked:scenePopup.open()
                        }
                        PreferenceLink {
                            objectName:"backupReview";text:ui.t("管理旧版本");glyph:"disk"
                            note:ui.t("查看和清理程序备份")
                            onClicked:{backupReview.confirming=false;backupReview.open();stats.backups.review(false)}
                        }
                    }
                    Rectangle {
                        Layout.fillWidth:true;implicitHeight:settingsFiles.implicitHeight+32
                        radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
                        GridLayout {
                            id:settingsFiles;width:parent.width-40;anchors.centerIn:parent;columns:width<430 || (appearance.narrow && stats.language!=="zh-CN")?3:4;columnSpacing:8;rowSpacing:12
                            Text {
                                Layout.fillWidth:true;Layout.columnSpan:settingsFiles.columns===3?3:1
                                text:ui.t("设置文件");font.family:ui.fontFamily;font.pixelSize:15;font.weight:Font.DemiBold;color:ui.ink
                            }
                            ActionButton {objectName:"importSettingsButton";text:ui.t("导入设置");quiet:true;onClicked:stats.importSettings()}
                            ActionButton {objectName:"exportSettingsButton";text:ui.t("导出设置");quiet:true;onClicked:stats.exportSettings()}
                            ActionButton {objectName:"resetSettingsButton";Layout.leftMargin:16;Layout.alignment:Qt.AlignRight;text:ui.t("恢复默认");quiet:true;onClicked:stats.reset()}
                        }
                    }
                }
            }
            Item {id:topBarHeaderHost;objectName:"topBarHeaderHost";x:Math.round((parent.width-width)/2);y:parent.width<730?18:26;width:Math.min(1000,parent.width-(parent.width<730?38:56));height:topBarEditor.headerHeight;visible:root.page===3;z:30}
            ScrollView {id:topBarScroll;objectName:"topBarSettingsScroll";anchors.fill:parent;anchors.margins:parent.width<730?19:28;anchors.topMargin:topBarHeaderHost.y+topBarHeaderHost.height+4;anchors.bottomMargin:0;visible:root.page===3;contentWidth:availableWidth;clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
                TopBarSettings {id:topBarEditor;width:Math.min(1000,topBarScroll.availableWidth);x:(topBarScroll.availableWidth-width)/2;active:root.visible && root.page===3;viewportY:topBarScroll.contentItem?topBarScroll.contentItem.contentY:0;scrollHost:topBarScroll.contentItem;headerHost:topBarHeaderHost
                    onRevealInspector:item=>{const flick=topBarScroll.contentItem;if(item && flick){const top=item.mapToItem(topBarEditor,0,0).y;const bottom=top+item.height;let target=flick.contentY;if(item.height>flick.height-16 || top<target+8)target=top-8;else if(bottom>target+flick.height-8)target=bottom-flick.height+8;flick.contentY=Math.max(0,Math.min(Math.max(0,flick.contentHeight-flick.height),target))}}
                }
            }
            ColumnLayout {
                id:sensorPage;visible:root.page===2;width:Math.min(1000,parent.width-(parent.width<730?38:56))
                height:parent.height-2*y;x:Math.round((parent.width-width)/2);y:parent.width<730?18:26;spacing:16
                RowLayout {
                    Layout.fillWidth:true;spacing:14
                    ColumnLayout {
                        Layout.fillWidth:true;spacing:2
                        Text {text:ui.t("传感器与来源");font.family:ui.fontFamily;font.pixelSize:ui.pageTitle;font.weight:Font.DemiBold;color:ui.ink}
                        Text {Layout.fillWidth:true;text:ui.t("硬件传感器的实际更新速度可能更慢。");font.family:ui.fontFamily;font.pixelSize:ui.captionSize;color:ui.muted;wrapMode:Text.WordWrap}
                    }
                    ActionButton {objectName:"sensorBackButton";text:"‹  "+ui.t("偏好");quiet:true;onClicked:root.page=1}
                }
                SensorBrowser {objectName:"sensorBrowser";active:root.visible && root.page===2;Layout.fillWidth:true;Layout.fillHeight:true}
            }
            Loader {
                objectName:"dashboardLoader";anchors.fill:parent
                active:root.page===5 && root.visible
                sourceComponent:Overview {onExplore:ids=>root.openDashboardHistory(ids);onShowCodex:root.page=6}
            }
            Loader {
                id:codexWorkspace;objectName:"codexWorkspaceLoader";anchors.fill:parent
                active:root.page===6 && root.visible && root.visibility!==Window.Minimized
                sourceComponent:CodexWorkspace {}
            }
            HistoryPage {id:historyPage;anchors.fill:parent;visible:root.page===4;active:root.visible && root.page===4}
        }}
        Rectangle {objectName:"replacementPreviewBanner";x:root.railWidth;y:parent.height-66-root.replacementBannerHeight;width:parent.width-x;height:root.replacementBannerHeight;visible:stats.replacementPending;color:ui.selection
            Text {anchors.fill:parent;anchors.leftMargin:28;anchors.rightMargin:28;text:ui.t("将替换全部设置");verticalAlignment:Text.AlignVCenter;font.family:ui.fontFamily;font.pixelSize:ui.captionSize;font.weight:Font.Medium;color:ui.ink}
        }
        Rectangle {x:root.railWidth;y:parent.height-66;width:parent.width-x;height:1;color:ui.line}
        RowLayout {x:root.railWidth+28;y:parent.height-51;width:parent.width-x-28;height:36;spacing:12
            Text {objectName:"saveStateText";Layout.fillWidth:true;text:root.page===6?(stats.language==="en"?"Local activity · No chat content":"本机任务状态 · 不读取对话正文"):root.page===5?(stats.language==="en"?"Live · Uses existing samples":"概览沿用当前采样频率"):stats.commitError || (root.page===4?ui.t("历史记录与布局设置独立保存"):root.currentDirty?ui.t("设置尚未应用"):ui.t("设置已同步"));font.family:ui.fontFamily;font.pixelSize:ui.captionSize;color:stats.commitError?ui.ink:ui.muted;elide:Text.ElideRight;ToolTip.visible:saveHover.containsMouse && !!stats.commitError;ToolTip.text:stats.commitError;MouseArea {id:saveHover;anchors.fill:parent;hoverEnabled:true;acceptedButtons:Qt.NoButton}}
            ActionButton {objectName:"codexBackToOverview";visible:root.page===6;text:stats.language==="en"?"Overview":"运行概览";quiet:true;onClicked:root.page=5}
            ActionButton {objectName:"overviewSensors";visible:root.page===5;text:ui.t("传感器与来源")+"  ›";quiet:true;onClicked:root.page=2}
            ActionButton {objectName:"overviewBar";visible:root.page===5 || root.page===6;text:ui.t("栏设置")+"  ›";quiet:true;onClicked:root.showBarOptions()}
            ActionButton {objectName:"historySourcesButton";visible:root.page===4;text:ui.t("传感器与来源")+"  ›";quiet:true;onClicked:root.page=2}
            ActionButton {objectName:"revertButton";visible:root.page!==4 && root.page!==5 && root.page!==6;text:ui.t(stats.replacementPending?"取消全部预览":"恢复");quiet:true;enabled:root.currentDirty;onClicked:root.discardChanges();ToolTip.visible:hovered;ToolTip.text:ui.t("恢复已应用")}
            ActionButton {objectName:"applyButton";visible:root.page!==4 && root.page!==5 && root.page!==6;text:ui.t(stats.replacementPending?"应用全部设置":root.page===3?"应用顶部栏":root.currentScope==="preferences"?"应用偏好":"应用到桌面");accent:true;onClicked:root.applySettings()}
        }
    }
    WindowChrome {anchors.fill:parent;visible:!root.nativeHosted;enabled:visible;targetWindow:root;titleText:"Desktop Stats"}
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
