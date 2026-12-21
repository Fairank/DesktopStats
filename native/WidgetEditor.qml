import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
Item {
    id:root
    readonly property var config:stats.draft
    required property string selectedKey
    property bool active:visible
    property bool resizing:false
    signal requestReadings(string key)
    signal selectKey(string key)
    signal requestApply()
    readonly property var prefs:root.config.widgets[selectedKey] || ({})
    readonly property var meta:stats.catalog.modules.find(m=>m.id===prefs.kind) || ({})
    readonly property bool wide:width>=700
    readonly property real centerWidth:width
    readonly property bool split:headerTabs && !expandedCanvas
    readonly property bool headerTabs:workWidth-2*gutters>=760
    readonly property int headerTop:centerWidth<730?18:24
    readonly property real toolsHeight:headerTop+(headerTabs?54:98)
    readonly property int paneGap:16
    readonly property real paneWidth:Math.round((workWidth-2*gutters-paneGap)/2)
    readonly property real workWidth:Math.min(centerWidth,1080)
    readonly property real contentInset:Math.round((centerWidth-workWidth)/2)+gutters
    readonly property int gutters:centerWidth<730?20:40
    readonly property string currentPreset:prefs.form==="bar" || prefs.layout_mode==="horizontal"?"horizontal":
        prefs.layout_mode==="vertical"?"vertical":canvas.manual || prefs.layout_mode==="grid"?"":"card"
    property string section:"style"
    property string workspaceTab:"contents"
    function openTab(name) {
        canvas.cancelDrag()
        expandedCanvas=false
        workspaceTab=name
        if (workspace.contentItem) workspace.contentItem.contentY=0
    }
    property alias canvas:canvas
    readonly property bool pendingInput:inspector.pendingInput
    property bool expandedCanvas:false
    property bool gestureCompact:false
    readonly property bool compactEligible:!expandedCanvas && workWidth>=430 && canvas.zoom<=1
        && currentPreset!=="horizontal" && !canvas.stripControls
    readonly property bool compactWorkspace:canvas.widgetResizing?gestureCompact:compactEligible
    readonly property real compactStageLimit:Math.max(160,Math.min(360,workspace.height*.66))
    readonly property real naturalStageHeight:root.compactWorkspace?Math.max(150,Math.min(192,canvas.designHeight+28)):Math.max(104,Math.min(220,canvas.designHeight+64))
    Theme {id:ui}
    component EditorMenu: Menu {
        id:menuControl
        padding:6
        font.family:ui.fontFamily
        font.pixelSize:14
        onCurrentIndexChanged:Qt.callLater(()=>{
            if(menuControl.opened && menuControl.currentIndex>=0 && menuControl.contentItem)
                menuControl.contentItem.positionViewAtIndex(menuControl.currentIndex,ListView.Contain)
        })
        background:Rectangle {
            implicitWidth:208;implicitHeight:40;radius:10;antialiasing:true
            color:ui.popupTop
            border.color:ui.controlBorder
        }
    }
    component EditorMenuItem: MenuItem {
        id:entry
        property string glyph:""
        property bool danger:false
        property bool caption:false
        readonly property color normalInk:ui.ink
        readonly property color mutedInk:ui.secondary
        readonly property color disabledInk:ui.disabledText
        readonly property color dangerInk:ui.danger
        implicitHeight:caption?28:32
        implicitWidth:Math.max(196,contentItem.implicitWidth+leftPadding+rightPadding)
        leftPadding:10;rightPadding:10;topPadding:4;bottomPadding:4
        font.family:ui.fontFamily;font.pixelSize:caption?12:14
        font.weight:caption?Font.Medium:Font.Normal
        hoverEnabled:true
        contentItem:RowLayout {
            spacing:10
            Icon {
                visible:entry.glyph.length>0;name:entry.glyph
                Layout.preferredWidth:16;Layout.preferredHeight:16
                ink:!entry.enabled?entry.disabledInk:entry.danger?entry.dangerInk:entry.mutedInk
            }
            Text {
                Layout.fillWidth:true;Layout.minimumWidth:0
                text:entry.text;textFormat:Text.PlainText;font:entry.font
                color:entry.caption?entry.mutedInk:!entry.enabled?entry.disabledInk:entry.danger?entry.dangerInk:entry.normalInk
                verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight
            }
        }
        background:Rectangle {
            radius:5;antialiasing:true
            visible:entry.enabled && entry.highlighted
            color:entry.danger?Qt.alpha(ui.danger,.10):ui.hover
        }
    }
    component EditorMenuSeparator: MenuSeparator {
        leftPadding:10;rightPadding:10;topPadding:4;bottomPadding:4
        implicitHeight:9
        contentItem:Rectangle {implicitWidth:180;implicitHeight:1;color:ui.line}
    }
    function cancelEditing(){return canvas.cancelDrag()}
    function showInspector(section) {
        root.section=section || "style"
        openTab(root.section==="style"?"look":"more")
        inspector.openSection(root.section)
        if(root.split)return
        Qt.callLater(()=>{
            const flick=workspace.contentItem
            const position=inspector.sectionPosition(root.section)
            if(flick) flick.contentY=Math.min(Math.max(0,flick.contentHeight-flick.height),inspector.y+position)
        })
    }
    function revealFocus(){
        if(root.split)return
        const win=root.Window.window,item=win?win.activeFocusItem:null,flick=workspace.contentItem
        if(!item || !flick || flick.contentY===undefined)return
        let ancestor=item
        while(ancestor && ancestor!==workColumn)ancestor=ancestor.parent
        if(ancestor!==workColumn)return
        const point=item.mapToItem(workColumn,0,0)
        if(point.y<flick.contentY+5)flick.contentY=Math.max(0,point.y-5)
        else if(point.y+item.height>flick.contentY+workspace.availableHeight-5)flick.contentY=Math.min(Math.max(0,flick.contentHeight-workspace.availableHeight),point.y+item.height-workspace.availableHeight+5)
    }
    function chooseMetric(id,modifiers){canvas.pick(id,modifiers);canvas.restoreMetricFocus(canvas.selectedMetric)}
    function addShortcut(key) {
        if(stats.addMetrics(root.selectedKey,[key]))canvas.pick(key,Qt.NoModifier)
    }
    function metricStep(id,delta){const at=canvas.contents.indexOf(id);canvas.cancelDrag();if(stats.reorderMetric(root.selectedKey,at,at+delta))canvas.restoreMetricFocus(id)}
    onSelectedKeyChanged:{stage.zoomLimit=1;stage.stripZoom=0;expandedCanvas=false;workspaceTab="contents";if(workspace.contentItem)workspace.contentItem.contentY=0}
    Connections {target:root.Window.window;function onActiveFocusItemChanged(){Qt.callLater(root.revealFocus)}}
    Item {
        id:editorFrame;width:root.centerWidth;height:parent.height
        RowLayout {
            x:root.contentInset;y:root.headerTop;width:parent.width-root.contentInset*2;height:36;spacing:10
            TextField {
                objectName:"widgetTitle";Layout.fillWidth:true;Layout.minimumWidth:80;Layout.maximumWidth:root.headerTabs?Math.min(260,(parent.width-widgetTabs.width)/2-12):320;implicitHeight:36;maximumLength:12
                text:root.prefs.title || "";placeholderText:(stats.catalog.instances.find(entry=>entry.id===root.selectedKey) || root.meta).label || "";placeholderTextColor:ui.ink
                font.family:ui.fontFamily;font.pixelSize:ui.pageTitle;font.weight:Font.DemiBold;color:ui.ink;selectByMouse:true;leftPadding:0;topPadding:0;bottomPadding:0;Accessible.name:ui.t("名称")
                onTextEdited:stats.changeWidget(root.selectedKey,"title",text)
                background:Rectangle {
                    x:-6;width:parent.width+6;height:parent.height
                    color:parent.activeFocus || parent.hovered?ui.field:"transparent"
                    border.color:parent.activeFocus?ui.accent:parent.hovered?ui.panelLine:"transparent"
                    radius:ui.controlRadius
                    Behavior on border.color {enabled:ui.motionAllowed;ColorAnimation {duration:100}}
                }
            }
            Item {Layout.fillWidth:true}
            Text {text:ui.t("显示组件");font.family:ui.fontFamily;font.pixelSize:ui.captionSize;color:ui.ink}
            Toggle {objectName:"widgetVisibilityToggle";checked:root.prefs.enabled || false;Accessible.name:ui.t("显示");onToggled:stats.changeWidget(root.selectedKey,"enabled",checked)}
            ActionButton {id:widgetMoreButton;objectName:"widgetMoreButton";text:"···";quiet:true;implicitWidth:34;implicitHeight:34;leftPadding:0;rightPadding:0;Accessible.name:ui.t("更多");onClicked:widgetMenu.open()}
            EditorMenu {
                id:widgetMenu;objectName:"widgetOptionsMenu"
                x:widgetMoreButton.x+widgetMoreButton.width-width;y:widgetMoreButton.y+widgetMoreButton.height+4
                EditorMenuItem {objectName:"widgetDuplicateAction";glyph:"copy";text:ui.t("复制小组件");enabled:root.config.widget_order.length<24;onTriggered:{const key=stats.duplicateWidget(root.selectedKey);if(key)root.selectKey(key)}}
                EditorMenuItem {objectName:"widgetMoveUpAction";glyph:"up";text:ui.t("上移");enabled:root.config.widget_order.indexOf(root.selectedKey)>0;onTriggered:stats.moveWidget(root.selectedKey,-1)}
                EditorMenuItem {objectName:"widgetMoveDownAction";glyph:"down";text:ui.t("下移");enabled:root.config.widget_order.indexOf(root.selectedKey)<root.config.widget_order.length-1;onTriggered:stats.moveWidget(root.selectedKey,1)}
                EditorMenuSeparator {}
                EditorMenuItem {objectName:"widgetRemoveAction";glyph:"trash";danger:true;text:ui.t("移除小组件");onTriggered:stats.removeWidget(root.selectedKey)}
            }
        }
        OptionTabs {
            id:widgetTabs;objectName:"widgetWorkspaceTabs"
            width:root.headerTabs?Math.min(Math.max(344,implicitWidth),parent.width-2*root.contentInset-404):parent.width-2*root.contentInset
            x:Math.round((parent.width-width)/2);y:root.headerTop+(root.headerTabs?0:44)
            underline:false
            options:[{id:"contents",label:ui.t("显示内容"),objectName:"widgetContentsTab"},
                     {id:"look",label:ui.t("外观"),objectName:"widgetLookTab"},
                     {id:"more",label:ui.t("位置与设备"),objectName:"widgetMoreTab"}]
            value:root.workspaceTab;onPicked:name=>root.openTab(name)
        }
        RowLayout {
            visible:root.workspaceTab==="contents"
            id:layoutActions;parent:root.split?workColumn:editorFrame
            x:root.split?inspector.x+16:root.contentInset
            y:root.split?16:root.toolsHeight;width:root.split?root.paneWidth-32:parent.width-root.contentInset*2;height:36;spacing:8
            OptionTabs {
                objectName:"widgetLayoutPresets";layoutSymbols:root.split
                Layout.fillWidth:root.split;Layout.minimumWidth:145;Layout.preferredWidth:Math.min(implicitWidth,Math.max(145,parent.width-236))
                options:[{id:"card",label:ui.t("自动"),objectName:"layoutPreset_card"},
                         {id:"horizontal",label:ui.t("横排"),objectName:"layoutPreset_horizontal"},
                         {id:"vertical",label:ui.t("竖排"),objectName:"layoutPreset_vertical"}]
                value:root.currentPreset
                onPicked:name=>{
                    canvas.cancelDrag()
                    stats.applyLayoutPreset(root.selectedKey,name==="card"?"auto":name)
                    canvas.zoom=0
                    stage.stripZoom=0
                    root.expandedCanvas=false
                    workspace.contentItem.contentY=0
                }
            }
            Item {Layout.fillWidth:true;visible:!root.split}
            ActionButton {objectName:"expandCanvasButton";visible:!root.split;text:ui.t("调整布局");quiet:!root.expandedCanvas;Layout.maximumWidth:130;implicitWidth:root.wide?100:90;implicitHeight:34;leftPadding:8;rightPadding:8;Accessible.name:ui.t("调整布局");checkable:true;checked:root.expandedCanvas;onClicked:{canvas.cancelDrag();root.expandedCanvas=!root.expandedCanvas;workspace.contentItem.contentY=0}
                Icon {objectName:"expandCanvasIcon";visible:false;width:16;height:16;ink:ui.muted;name:root.expandedCanvas?"collapse":"expand"}
                ToolTip.visible:hovered;ToolTip.text:ui.t(root.expandedCanvas?"收起画布":"展开画布")}
            ActionButton {
                objectName:"addReadingButton";parent:root.split?metricHeading:layoutActions
                flat:root.split;quiet:true;implicitHeight:34;enabled:canvas.contents.length<6
                text:"＋ "+(stats.language==="en"?"Add reading":ui.t("添加内容"))
                onClicked:root.requestReadings(root.selectedKey)
                ToolTip.visible:hovered;ToolTip.delay:500;ToolTip.text:ui.t("新增指标会保留已有摆放。")
            }
        }
        RowLayout {
            id:selectionTools
            x:root.contentInset;y:root.toolsHeight+44;width:parent.width-root.contentInset*2;height:28;spacing:8
            visible:root.expandedCanvas && (canvas.manual || canvas.contents.length>1)
            Text {objectName:"selectedLayoutName";Layout.fillWidth:true;text:canvas.selectedIds.length>1?canvas.selectedIds.length+" "+ui.t("项已选"):canvas.manual?canvas.selectedMeta.label:ui.t("拖动指标改变顺序");textFormat:Text.PlainText;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;elide:Text.ElideRight}
            Text {objectName:"selectedLayoutReading";visible:false;text:""
                color:ui.ink;font.family:ui.fontFamily;font.pixelSize:13;font.weight:Font.DemiBold}
            IconButton {id:layoutAlignmentButton;objectName:"layoutAlignmentButton";symbol:"sliders";label:ui.t("对齐与均分");enabled:canvas.manual && canvas.selectedIds.length>0;onClicked:alignMenu.open()}
            IconButton {objectName:"removeSelectedMetric";symbol:"close";label:ui.t("移除");enabled:canvas.contents.length>1 && !!canvas.selectedMetric;onClicked:canvas.removeMetricById(canvas.selectedMetric)}
            EditorMenu {
                id:alignMenu;objectName:"layoutAlignmentMenu"
                x:layoutAlignmentButton.x+layoutAlignmentButton.width-width;y:layoutAlignmentButton.y+layoutAlignmentButton.height+4
                EditorMenuItem {caption:true;enabled:false;text:ui.t(canvas.selectedIds.length>1?"对齐选中项":"对齐到组件")}
                Repeater {
                    model:[{id:"left",label:"左对齐"},{id:"center",label:"水平居中"},{id:"right",label:"右对齐"},{id:"top",label:"顶部对齐"},{id:"middle",label:"垂直居中"},{id:"bottom",label:"底部对齐"},{id:"distribute_x",label:"水平等间距"},{id:"distribute_y",label:"垂直等间距"}]
                    EditorMenuItem {
                        required property var modelData
                        objectName:"layoutOp_"+modelData.id
                        property var result:alignMenu.visible && canvas.manual && canvas.selectedIds.length?canvas.operation(modelData.id):({valid:false,reason:""})
                        text:ui.t(modelData.label);enabled:result.valid===true;onTriggered:canvas.applyOperation(modelData.id)
                        ToolTip.visible:hovered && !enabled;ToolTip.text:result.reason || ""
                    }
                }
            }
        }
        ScrollView {
            id:workspace;objectName:"widgetWorkspaceScroll";x:0;y:root.toolsHeight+(selectionTools.visible?82:!root.split && root.workspaceTab==="contents"?50:0);width:parent.width;height:parent.height-y
            contentWidth:availableWidth;contentHeight:workColumn.height;clip:true;ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
            Item {
                id:workColumn;width:Math.min(workspace.availableWidth,1080);x:(workspace.availableWidth-width)/2
                height:root.split?stage.height+16:inspector.height+20
                Rectangle {
                    objectName:"widgetControlsSurface";visible:!root.expandedCanvas
                    x:inspector.x;width:inspector.width;height:root.split?stage.height:inspector.height
                    radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
                    Rectangle {visible:root.split && root.workspaceTab==="contents";x:16;y:parent.height-56;width:parent.width-32;height:1;color:ui.line}
                }
                WidgetInspector {
                    id:inspector
                    width:root.split?root.paneWidth:parent.width-root.gutters*2
                    x:root.split?parent.width-root.gutters-width:root.gutters
                    y:root.split && root.workspaceTab==="contents"?56:0
                    height:root.split?stage.height-2*y:implicitHeight
                    displayHost:displaySlot.active?displaySlot:null
                    widgetKey:root.selectedKey;canvas:canvas;inlineMode:true;separatePreview:root.split
                    pageMode:root.workspaceTab;active:root.active && !root.resizing;section:root.section
                    onSelectSection:selected=>root.section=selected
                    onRevealRequested:offset=>{
                        if(root.split)return
                        const flick=workspace.contentItem
                        flick.contentY=Math.max(0,Math.min(offset,flick.contentHeight-workspace.availableHeight))
                    }
                }
                Item {
                    id:stage;objectName:"widgetPreviewStage";parent:root.split?workColumn:inspector.previewHost
                    x:root.split?root.gutters:0
                    width:root.split?inspector.x-x-root.paneGap:parent.width
                    readonly property real splitHeight:Math.max(280,Math.min(520,workspace.availableHeight-16))
                    height:root.split?splitHeight:
                        Math.max(metricList.visible?metricList.y+metricList.height:0,canvasTools.y+canvasTools.height,canvas.height+(previewCaption.visible?26:0))
                    Rectangle {
                        anchors.fill:parent;visible:root.split
                        radius:ui.panelRadius;color:ui.card;border.color:ui.panelLine
                    }
                    readonly property bool withTrend:root.split && splitHeight>=378
                    // Keep the display picker below the preview on short laptop
                    // screens. Only stack it in the form when the preview would
                    // drop below 140 logical pixels.
                    readonly property bool showDisplays:withTrend && root.workspaceTab==="more" && splitHeight>=408
                    readonly property real preferredHeight:Math.max(168,Math.min(220,Math.round(splitHeight*.44)))
                    readonly property real previewHeight:showDisplays?Math.min(preferredHeight,splitHeight-268):
                        withTrend?preferredHeight:splitHeight-132
                    readonly property real fit:Math.min(canvas.strip?2:1.5,Math.floor(canvas.fitScale*100)/100)
                    property real zoomLimit:1
                    property real stripZoom:0
                    function setPreviewScale(value){
                        if(canvas.strip)stripZoom=value
                        else zoomLimit=value
                    }
                    RowLayout {
                        visible:root.split;x:16;y:12;width:parent.width-32;height:34;spacing:6
                        Text {
                            Layout.fillWidth:true;Layout.minimumWidth:0
                            text:ui.t("实时预览");font.family:ui.fontFamily;font.pixelSize:14;font.weight:Font.DemiBold
                            color:ui.ink;elide:Text.ElideRight
                        }
                        ActionButton {
                            objectName:"widgetPreviewSmaller";text:"−";flat:true;quiet:true
                            implicitWidth:30;implicitHeight:30;leftPadding:0;rightPadding:0;font.pixelSize:17
                            Accessible.name:ui.t("缩小预览");enabled:canvas.viewScale>.5
                            onClicked:stage.setPreviewScale(Math.max(.5,Math.ceil(canvas.viewScale*4-1)/4))
                        }
                        ActionButton {
                            objectName:"widgetPreviewReset";text:Math.round(canvas.paintScale*100)+"%"
                            quiet:true;implicitWidth:62;implicitHeight:30;leftPadding:4;rightPadding:4;font.pixelSize:12
                            Accessible.name:ui.t("实际大小");Accessible.description:text
                            ToolTip.visible:hovered;ToolTip.delay:550;ToolTip.text:ui.t("只改变预览大小，桌面组件的尺寸保持不变。")
                            onClicked:stage.setPreviewScale(1)
                        }
                        ActionButton {
                            objectName:"widgetPreviewLarger";text:"+";flat:true;quiet:true
                            implicitWidth:30;implicitHeight:30;leftPadding:0;rightPadding:0;font.pixelSize:17
                            Accessible.name:ui.t("放大预览");enabled:canvas.viewScale+.001<stage.fit
                            onClicked:stage.setPreviewScale(Math.min(stage.fit,Math.floor(canvas.viewScale*4+1)/4))
                        }
                    }
                    DesktopBackdrop {
                        id:wall;objectName:"widgetPreviewBackdrop";visible:!root.expandedCanvas
                        night:root.config.theme==="dark" || (root.prefs.skin || root.config.skin)==="graphite"
                        corner:ui.controlRadius
                        x:root.split?16:canvas.x+10;y:root.split?56:4
                        width:root.split?parent.width-32:canvas.width-20
                        height:root.split?stage.previewHeight:canvas.height-8
                    }
                    Item {
                        id:displaySlot
                        readonly property bool active:stage.showDisplays
                        x:trend.x;y:trend.y;width:trend.width;height:trend.height
                        visible:active
                    }
                    Item {
                        id:trend
                        objectName:"widgetSelectedTrend"
                        visible:stage.withTrend && !displaySlot.active
                        x:16;y:wall.y+wall.height+14;width:parent.width-32;height:Math.max(0,parent.height-y-68)
                        readonly property string metric:canvas.selectedMetric || canvas.contents[0] || ""
                        readonly property var info:{const draft=root.config;return metric?stats.metricInfoFor(root.selectedKey,metric):({})}
                        readonly property bool live:visible && root.active && !!metric && !root.resizing
                            && !!root.Window.window && root.Window.window.visible && root.Window.window.visibility!==Window.Minimized
                        readonly property var history:{
                            if(!live)return ({})
                            const revision=stats.sensorRevision, draft=root.config
                            return stats.widgetTrendFor(root.selectedKey,metric)
                        }
                        readonly property string current:{
                            if(!live)return ""
                            const sample=canvas.previewReadings, draft=root.config
                            return stats.readingFor(root.selectedKey,metric)
                        }
                        readonly property bool ready:history.count>=2
                        RowLayout {
                            width:parent.width;height:26;spacing:8
                            Icon {width:16;height:16;name:trend.info.icon || "sensors";ink:ui.chartBlue}
                            Text {
                                objectName:"widgetTrendLabel"
                                Layout.fillWidth:true;Layout.minimumWidth:0;text:trend.info.label || ""
                                color:ui.ink;font.family:ui.fontFamily;font.pixelSize:14;font.weight:Font.DemiBold
                                textFormat:Text.PlainText;elide:Text.ElideRight
                                HoverHandler {id:labelHover}
                                ToolTip.visible:labelHover.hovered && (truncated || !!trend.info.technical_label)
                                ToolTip.text:[text,trend.info.technical_label].filter(Boolean).join("\n");ToolTip.delay:500
                            }
                            Text {
                                text:trend.current;Layout.maximumWidth:parent.width*.5;elide:Text.ElideRight
                                color:ui.ink;font.family:ui.numberFont;font.pixelSize:17;font.weight:Font.DemiBold
                            }
                        }
                        ReadingSpark {
                            objectName:"widgetTrendChart"
                            x:0;y:33;width:parent.width;height:Math.max(1,parent.height-y-27)
                            visible:trend.ready
                            tone:ui.chartBlue;samples:trend.history.points || []
                            spanFloor:Math.max(.01,Math.abs(high)*.06)
                            Accessible.role:Accessible.Chart;Accessible.name:ui.t("最近变化")
                            Accessible.description:trend.ready?range.text:""
                        }
                        Text {
                            visible:!trend.ready;width:parent.width;y:32;height:Math.max(0,parent.height-y)
                            text:trend.current==="—"?ui.t("暂无读数"):ui.t("采样后将显示趋势")
                            verticalAlignment:Text.AlignVCenter;horizontalAlignment:Text.AlignHCenter
                            color:ui.secondary;font.family:ui.fontFamily;font.pixelSize:ui.captionSize
                        }
                        RowLayout {
                            visible:trend.ready;width:parent.width;height:20;anchors.bottom:parent.bottom
                            Text {
                                text:ui.t("最近变化");font.family:ui.fontFamily;font.pixelSize:12;color:ui.secondary
                            }
                            Text {
                                id:range;Layout.fillWidth:true;Layout.minimumWidth:0;horizontalAlignment:Text.AlignRight
                                text:ui.t("最低值")+"  "+(trend.history.low || "—")+"     "+ui.t("峰值")+"  "+(trend.history.high || "—")
                                font.family:ui.fontFamily;font.pixelSize:12;color:ui.secondary;elide:Text.ElideRight
                                HoverHandler {id:rangeHover}
                                ToolTip.visible:rangeHover.hovered && truncated;ToolTip.text:text
                            }
                        }
                    }
                    Rectangle {visible:root.split;x:16;y:stage.height-56;width:parent.width-32;height:1;color:ui.line}
                    RowLayout {
                        visible:root.split;x:16;y:stage.height-56;width:parent.width-32;height:56
                        Text {
                            objectName:"widgetSizeStatus"
                            Layout.fillWidth:true;Layout.minimumWidth:0
                            text:canvas.sizeLabel+(canvas.gridLabel?"   ·   "+canvas.gridLabel:"")
                            color:canvas.widgetResizing?ui.accent:ui.secondary
                            font.family:ui.fontFamily;font.pixelSize:12;elide:Text.ElideRight
                            font.features:{"tnum":1}
                            HoverHandler {id:sizeHover}
                            ToolTip.visible:truncated && sizeHover.hovered;ToolTip.text:text
                        }
                        ActionButton {
                            objectName:"widgetEditLayout";text:ui.t("调整布局");quiet:true;implicitHeight:34
                            onClicked:{canvas.cancelDrag();root.workspaceTab="contents";root.expandedCanvas=true;workspace.contentItem.contentY=0}
                        }
                    }
                ContentLayoutEditor {
                    id:canvas;objectName:"contentLayoutEditor"
                    y:root.split?56:0
                    x:root.split?16:root.workspaceTab==="look"?Math.round((parent.width-width)/2):0
                    width:root.split?parent.width-32:root.compactWorkspace?Math.max(196,Math.min(248,parent.width*.36)):parent.width
                    previewLimit:!root.split?preferredScale:strip?(stage.stripZoom || preferredScale):stage.zoomLimit
                    height:widgetResizing?gestureViewportHeight:root.expandedCanvas?Math.max(104,workspace.availableHeight-inspector.commonHeight-62):root.split?stage.previewHeight:root.naturalStageHeight
                    widgetKey:root.selectedKey
                    active:root.active && (root.split || root.workspaceTab!=="more")
                    resizing:root.resizing
                    enabled:root.expandedCanvas
                    previewResizable:root.active && !root.resizing && !root.expandedCanvas && root.workspaceTab!=="more"
                    onExpandRequested:{root.workspaceTab="contents";root.expandedCanvas=true}
                    onWidgetResizingChanged:if(widgetResizing)root.gestureCompact=root.compactEligible
                }
                Text {
                    id:previewCaption;objectName:"widgetCompactSizeStatus"
                    visible:!root.expandedCanvas && !root.split
                    x:canvas.x;y:canvas.height;width:canvas.width;height:26
                    text:canvas.widgetResizing?canvas.sizeLabel+(canvas.gridLabel?" · "+canvas.gridLabel:"")
                        :canvas.sizeLabel+" · "+Math.round(canvas.viewScale*100)+"%"
                    horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
                    font.family:ui.fontFamily;font.pixelSize:ui.metaSize;font.features:{"tnum":1}
                    color:canvas.widgetResizing?ui.accent:ui.secondary;elide:Text.ElideRight
                }
                RowLayout {
                    id:canvasTools;objectName:"canvasTools";x:0;y:canvas.height+8;width:parent.width;height:visible?30:0;spacing:8;visible:root.expandedCanvas
                    IconButton {objectName:"undoDraftButton";symbol:"undo";label:ui.t("撤销");enabled:stats.canUndoDraft;onClicked:{canvas.cancelDrag();stats.undoDraft()}}
                    IconButton {objectName:"redoDraftButton";symbol:"redo";label:ui.t("重做");enabled:stats.canRedoDraft;onClicked:{canvas.cancelDrag();stats.redoDraft()}}
                    Check {objectName:"manualLayoutToggle";text:ui.t("自由摆放");checked:canvas.manual;onToggled:{canvas.cancelDrag();stats.changeWidget(root.selectedKey,"layout_mode",checked?"manual":"auto")}}
                    Check {objectName:"canvasSnapToggle";text:ui.t("吸附");visible:canvas.manual;checked:canvas.snapEnabled;onToggled:canvas.snapEnabled=checked;ToolTip.visible:hovered;ToolTip.text:ui.t("按住 Alt 暂时关闭吸附")}
                    Item {Layout.fillWidth:true}
                    ActionButton {objectName:"actualCanvasSizeButton";text:Math.round(canvas.designWidth)+" × "+Math.round(canvas.designHeight);quiet:true;implicitHeight:28;font.pixelSize:10;leftPadding:4;rightPadding:4;onClicked:canvas.setZoom(1);ToolTip.visible:hovered;ToolTip.text:ui.t("实际大小")}
                    ActionButton {objectName:"fitCanvasButton";text:ui.t("适合");quiet:true;implicitHeight:28;leftPadding:7;rightPadding:7;onClicked:canvas.fitView()}
                    Choice {objectName:"canvasZoomChoice";implicitHeight:28;Layout.preferredWidth:76;model:[{id:.5,label:"50%"},{id:1,label:"100%"},{id:1.5,label:"150%"},{id:2,label:"200%"},{id:3,label:"300%"}];value:canvas.viewScale;displayText:Math.round(canvas.viewScale*100)+"%";onPicked:selected=>canvas.setZoom(selected)}
                }
                Column {
                    id:metricList;visible:root.workspaceTab==="contents";objectName:"widgetMetricList"
                    parent:root.split?inspector.previewHost:stage
                    x:root.split?16:root.compactWorkspace?canvas.width+16:root.expandedCanvas?0:16
                    y:root.split?0:root.compactWorkspace?8:canvasTools.y+canvasTools.height+14
                    width:parent.width-x-(root.expandedCanvas?0:16);height:implicitHeight;spacing:4
                    RowLayout {
                        id:metricHeading;width:metricList.width;height:root.split?44:30
                        Text {Layout.fillWidth:true;text:ui.t("已添加");color:ui.ink;font.family:ui.fontFamily;font.weight:Font.DemiBold;font.pixelSize:14;verticalAlignment:Text.AlignVCenter}
                    }
                    Repeater {
                        model:canvas.contents
                        Item {
                            id:metricRow
                            required property string modelData
                            required property int index
                            objectName:"metricListRow_"+modelData
                            width:metricList.width;height:44
                            readonly property var info:{const draft=root.config;return stats.metricInfoFor(root.selectedKey,modelData)}
                            readonly property bool stackValue: width<340
                            readonly property string caption: info.label || modelData
                            readonly property string detail: [caption, info.technical_label, info.hardware_name].filter(Boolean).join("\n")
                            readonly property bool selected: canvas.selectedIds.includes(modelData)
                            readonly property bool showActions: selected || rowHover.hovered || metricMouse.activeFocus
                                || up.activeFocus || down.activeFocus || remove.activeFocus
                            HoverHandler {id:rowHover}
                            Rectangle {
                                anchors.fill:parent;radius:ui.controlRadius
                                color:metricMouse.pressed?ui.pressed:metricRow.selected?ui.selection:rowHover.hovered?ui.hover:"transparent"
                                border.color:metricMouse.activeFocus?ui.accent:"transparent"
                                Behavior on color {enabled:ui.motionAllowed;ColorAnimation {duration:100}}
                            }
                            MouseArea {
                                id:metricMouse;objectName:"metricListSelect_"+metricRow.modelData
                                anchors.fill:parent;hoverEnabled:true;activeFocusOnTab:true;cursorShape:Qt.PointingHandCursor
                                Accessible.role:Accessible.ListItem
                                Accessible.name:metricRow.caption+" "+metricValue.text
                                Accessible.description:metricRow.info.technical_label || ""
                                Accessible.selected:metricRow.selected
                                Accessible.onPressAction:root.chooseMetric(metricRow.modelData,Qt.NoModifier)
                                onClicked:mouse=>root.chooseMetric(metricRow.modelData,mouse.modifiers)
                                Keys.onPressed:event=>{
                                    if ([Qt.Key_Enter,Qt.Key_Return,Qt.Key_Space].includes(event.key)){
                                        root.chooseMetric(metricRow.modelData,event.modifiers)
                                        event.accepted=true
                                    }
                                }
                            }
                            RowLayout {
                                anchors.fill:parent;anchors.leftMargin:10;anchors.rightMargin:6;spacing:root.compactWorkspace?6:10
                                Icon {
                                    Layout.preferredWidth:16;Layout.preferredHeight:16
                                    name:metricRow.info.icon || "sensors"
                                    ink:metricRow.selected?ui.accent:ui.secondary
                                }
                                GridLayout {
                                    Layout.fillWidth:true;Layout.minimumWidth:0
                                    columns:metricRow.stackValue?1:2;rowSpacing:0;columnSpacing:6
                                    Text {
                                        objectName:"metricListLabel_"+metricRow.modelData
                                        Layout.fillWidth:true;Layout.minimumWidth:0
                                        text:metricRow.caption;textFormat:Text.PlainText
                                        color:ui.ink;font.family:ui.fontFamily;font.pixelSize:ui.bodySize;elide:Text.ElideRight
                                        ToolTip.visible:(metricMouse.containsMouse || metricMouse.activeFocus) && (truncated || !!metricRow.info.technical_label)
                                        ToolTip.text:metricRow.detail;ToolTip.delay:550
                                    }
                                    Text {
                                        id:metricValue
                                        objectName:"metricListValue_"+metricRow.modelData
                                        text:{const data=canvas.previewReadings;return stats.readingFor(root.selectedKey,metricRow.modelData)}
                                        color:metricRow.stackValue?ui.secondary:ui.ink;font.family:ui.fontFamily
                                        font.pixelSize:metricRow.stackValue?11:13;font.weight:Font.Medium
                                        Layout.preferredWidth:metricRow.stackValue?0:Math.min(metricRow.width*.40,Math.max(root.split?100:76,implicitWidth+4))
                                        Layout.fillWidth:metricRow.stackValue
                                        horizontalAlignment:metricRow.stackValue?Text.AlignLeft:Text.AlignRight;elide:Text.ElideRight
                                        HoverHandler {id:valueHover}
                                        ToolTip.visible:valueHover.hovered && truncated;ToolTip.text:text
                                    }
                                }
                                Row {
                                    spacing:2
                                    // Keep the value column fixed. Hidden actions must not accept touch input.
                                    Layout.preferredWidth:88
                                    opacity:metricRow.showActions?1:0
                                    Behavior on opacity {enabled:ui.motionAllowed;NumberAnimation {duration:90}}
                                    IconButton {id:up;visible:metricRow.showActions;objectName:"metricListUp_"+metricRow.modelData;symbol:"up";label:ui.t("上移");implicitWidth:28;implicitHeight:30;enabled:metricRow.index>0;onClicked:root.metricStep(metricRow.modelData,-1)}
                                    IconButton {id:down;visible:metricRow.showActions;objectName:"metricListDown_"+metricRow.modelData;symbol:"down";label:ui.t("下移");implicitWidth:28;implicitHeight:30;enabled:metricRow.index<canvas.contents.length-1;onClicked:root.metricStep(metricRow.modelData,1)}
                                    IconButton {id:remove;visible:metricRow.showActions;objectName:"metricListRemove_"+metricRow.modelData;symbol:"trash";danger:true;label:ui.t("移除");implicitWidth:28;implicitHeight:30;enabled:canvas.contents.length>1;onClicked:canvas.removeMetricById(metricRow.modelData)}
                                }
                            }
                        }
                    }
                    RowLayout {
                        id:suggestions
                        objectName:"widgetQuickAdd"
                        readonly property bool room:root.split && root.active && metricList.visible
                            && canvas.contents.length<5 && inspector.height>=170+canvas.contents.length*48
                        // Keep a stable set of shortcuts while numbers refresh. Only
                        // offer items with readings from the widget's own device choices.
                        readonly property var shortcuts:{
                            if(!room)return []
                            const draft=root.config
                            const byKind={
                                cpu:["cpu_temp","cpu_usage","cpu_power","cpu_fan_rpm"],
                                gpu:["gpu_temp","gpu_usage","gpu_power","vram_percent"],
                                network:["net_download","net_upload","net_received_gb","net_sent_gb"],
                                power:["cpu_power","gpu_power","battery_percent","cpu_temp","gpu_temp"],
                                disk:["disk_read","disk_write","disk_percent","disk_free_gb"],
                                memory:["ram_percent","ram_used_gb","ram_available_gb"]
                            }
                            const pool=(byKind[root.prefs.kind] || []).concat(["cpu_usage","ram_percent","net_download","net_upload"])
                            const names=[]
                            for(const id of pool){
                                if(canvas.contents.includes(id) || names.includes(id))continue
                                if(stats.readingFor(root.selectedKey,id)!=="—")names.push(id)
                                if(names.length===2)break
                            }
                            return names
                        }
                        visible:shortcuts.length>0
                        width:metricList.width;height:52;spacing:8
                        Text {
                            text:ui.t("快速添加");font.family:ui.fontFamily;font.pixelSize:12;color:ui.secondary
                            Layout.rightMargin:4
                        }
                        Repeater {
                            model:suggestions.shortcuts
                            ActionButton {
                                required property string modelData
                                readonly property var info:{const draft=root.config;return stats.metricInfoFor(root.selectedKey,modelData)}
                                objectName:"quickAdd_"+modelData
                                Layout.minimumWidth:0;Layout.maximumWidth:Math.max(88,(suggestions.width-100)/2)
                                quiet:true;implicitHeight:30;font.pixelSize:12;leftPadding:9;rightPadding:9
                                text:"＋ "+info.label
                                Accessible.name:ui.t("添加内容")+" "+info.label
                                ToolTip.visible:hovered;ToolTip.delay:550;ToolTip.text:[info.label,info.technical_label].filter(Boolean).join("\n")
                                onClicked:root.addShortcut(modelData)
                            }
                        }
                        Item {Layout.fillWidth:true}
                    }
                    RowLayout {
                        parent:root.split?workColumn:metricList
                        objectName:"widgetAvailability";visible:metricList.visible
                        x:root.split?inspector.x+16:0
                        y:root.split?stage.height-height:0
                        width:metricList.width;height:root.split?56:36;spacing:8
                        readonly property int missing:Math.max(0,(inspector.health.total || 0)-(inspector.health.available || 0))
                        Rectangle {visible:root.split;width:7;height:7;radius:4;color:parent.missing?ui.muted:ui.positive}
                        Text {Layout.fillWidth:true;Layout.minimumWidth:0;elide:Text.ElideRight;text:parent.missing?ui.t("有 %1 项暂无数据").arg(parent.missing):ui.t("已获取 %1 项数据").arg(inspector.health.available || 0);color:ui.secondary;font.family:ui.fontFamily;font.pixelSize:12}
                        ActionButton {objectName:"metricSourcesButton";flat:root.split;text:ui.t("选择设备");quiet:true;implicitHeight:34;leftPadding:12;rightPadding:12;onClicked:root.showInspector("devices")}
                    }
                }
                }
            }
        }
    }
}
