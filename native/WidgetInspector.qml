import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
Item {
    id:root
    readonly property var config:stats.draft
    required property string widgetKey
    required property var canvas
    property bool inlineMode:false
    property bool separatePreview:false
    property Item displayHost:null
    property string pageMode:"contents"
    property bool active:visible
    property bool devicesOpen:true
    property bool positionOpen:true
    property bool displayOpen:true
    property bool backgroundOpen:true
    property bool defaultsOpen:false
    property bool missingOpen:false
    property Item pendingReveal:null
    readonly property bool scrollInside:!inlineMode || separatePreview
    signal revealRequested(real offset)
    property alias previewHost:previewHost
    readonly property real commonHeight:sizeRow.implicitHeight+(styleFields.visible?styleFields.implicitHeight+16:0)
    implicitHeight:fields.implicitHeight+(inlineMode?0:76)
    property string section:"style"
    signal selectSection(string section)
    readonly property var prefs:root.config.widgets[widgetKey] || ({})
    readonly property bool glassSkin:["glass","frost","tint"].includes(root.prefs.skin || root.config.skin)
    readonly property var dimensions:root.canvas.widgetResizing?root.canvas.geometry:root.canvas.dimensions
    readonly property bool percentFirst:{const draft=root.config;const ids=root.canvas.contents;return !!ids.length && stats.metricInfoFor(widgetKey,ids[0]).unit==="%"}
    property var health:({})
    property bool advanced:false
    readonly property bool pendingInput:{if(widthInput.userEdited || heightInput.userEdited)return true;for(let i=0;i<coordinateInputs.count;i++){const item=coordinateInputs.itemAt(i);if(item && item.pendingInput)return true}return false}
    Theme {id:ui}
    // Seven fields and the three section headings fit the 640px editor at
    // 42px per row. Keep the full 34px control and its keyboard focus ring.
    readonly property int formRowHeight: separatePreview && pageMode==="more" && height<510 ? 42 : 44
    component SectionButton: ActionButton {
        id:sectionButton
        Layout.fillWidth:true;implicitHeight:root.formRowHeight;quiet:true
        font.pixelSize:14;font.weight:Font.DemiBold
        background:Rectangle {
            radius:ui.controlRadius
            color:sectionButton.down?ui.pressed:sectionButton.hovered?ui.hover:"transparent"
            border.color:sectionButton.visualFocus?ui.accent:"transparent"
            Behavior on color {enabled:ui.motionAllowed;ColorAnimation {duration:100}}
        }
    }
    component Divider: Rectangle {
        Layout.fillWidth:true;Layout.leftMargin:16;Layout.rightMargin:16
        implicitHeight:1;color:ui.line
    }
    component DimensionInput: TextField {
        id:input
        required property string axis
        property bool userEdited:false
        property string targetKey:""
        Layout.preferredWidth:94;Layout.minimumWidth:82;implicitHeight:ui.controlHeight
        leftPadding:prefix.implicitWidth+16;rightPadding:10
        font.family:ui.numberFont;font.pixelSize:ui.bodySize;color:ui.ink
        horizontalAlignment:TextInput.AlignRight;selectByMouse:true
        onTextEdited:{userEdited=true;targetKey=root.widgetKey}
        onEditingFinished:root.commitSize(input)
        Keys.onShortcutOverride:event=>{if(event.key===Qt.Key_Escape && userEdited)event.accepted=true}
        Keys.onEscapePressed:event=>{
            if(!userEdited){event.accepted=false;return}
            root.resetSize()
            sizeNotice.text=""
        }
        Text {
            id:prefix;objectName:input.objectName+"Label"
            anchors.left:parent.left;anchors.leftMargin:10;anchors.verticalCenter:parent.verticalCenter
            text:input.axis;color:input.activeFocus?ui.accent:ui.secondary
            font.family:ui.fontFamily;font.pixelSize:ui.captionSize
        }
        background:GlassSurface {tone:"field";focused:input.activeFocus;highlighted:input.hovered}
        Accessible.description:validator.bottom+"–"+validator.top+" px"
        ToolTip.visible:hovered;ToolTip.delay:500
        ToolTip.text:Accessible.name+"   "+Accessible.description
    }
    component ControlRow: Item {
        id:field
        required property string label
        default property alias control:slot.data
        Layout.fillWidth:true;implicitHeight:root.formRowHeight
        Text {
            anchors.left:parent.left;anchors.right:slot.left;anchors.rightMargin:12;anchors.verticalCenter:parent.verticalCenter
            text:field.label;wrapMode:Text.WordWrap
            font.family:ui.fontFamily;font.pixelSize:13;color:ui.ink
        }
        RowLayout {
            id:slot
            anchors.right:parent.right;anchors.verticalCenter:parent.verticalCenter
            width:Math.round(field.width*.59);spacing:0
        }
    }
    function revealSection() {
        const item=pendingReveal
        pendingReveal=null
        if(!item || !item.visible)return
        const offset=item.mapToItem(fields,0,0).y
        if(!root.scrollInside){root.revealRequested(offset);return}
        scroll.contentItem.contentY=Math.max(0,Math.min(offset,fields.implicitHeight-scroll.availableHeight))
    }
    function resetScroll(){pendingReveal=null;if(scroll.contentItem)scroll.contentItem.contentY=0}
    onPageModeChanged:resetScroll()
    onSeparatePreviewChanged:resetScroll()
    function refreshHealth(){if(active)health=stats.widgetHealth(widgetKey)}
    function openSection(value){if(value==="devices")devicesOpen=true;else if(value==="position")positionOpen=true}
    function sectionPosition(value){const item=value==="devices"?dataSettings:value==="position"?positionSettings:styleFields;return item.mapToItem(root,0,0).y}
    onActiveChanged:refreshHealth()
    Component.onCompleted:refreshHealth()
    Connections {target:stats;enabled:root.active;function onDataChanged(){root.refreshHealth()}function onDraftChanged(){root.refreshHealth()}}
    function resetSize(){
        widthInput.userEdited=false
        heightInput.userEdited=false
        widthInput.text=Qt.binding(()=>String(root.dimensions.width || 168))
        heightInput.text=Qt.binding(()=>String(root.dimensions.height || 168))
    }
    function commitSize(field){
        if(!field.userEdited)return
        if(field.targetKey===widgetKey){
            const changed=stats.setWidgetDimensions(widgetKey,Number(widthInput.text),Number(heightInput.text))
            sizeNotice.text=changed?"":ui.t("尺寸未更改，请检查输入范围与布局。")
        }
        resetSize()
    }
    function revealFocus(){const win=root.Window.window,item=win?win.activeFocusItem:null,flick=scroll.contentItem;if(!item || !flick || flick.contentY===undefined)return;let ancestor=item;while(ancestor && ancestor!==fields)ancestor=ancestor.parent;if(ancestor!==fields)return;const p=item.mapToItem(fields,0,0);if(p.y<flick.contentY+5)flick.contentY=Math.max(0,p.y-5);else if(p.y+item.height>flick.contentY+scroll.availableHeight-5)flick.contentY=Math.min(Math.max(0,flick.contentHeight-scroll.availableHeight),p.y+item.height-scroll.availableHeight+5)}
    Connections {target:root.Window.window;enabled:root.scrollInside;function onActiveFocusItemChanged(){Qt.callLater(root.revealFocus)}}
    onWidgetKeyChanged:{advanced=false;devicesOpen=true;positionOpen=true;displayOpen=true;backgroundOpen=true;defaultsOpen=false;missingOpen=false;sizeNotice.text="";resetScroll();refreshHealth()}
    ColumnLayout {
        anchors.fill:parent;anchors.margins:root.inlineMode?0:16;spacing:12
        OptionTabs {visible:!root.inlineMode;Layout.fillWidth:true;options:[{id:"style",label:ui.t("外观"),objectName:"widgetStyleTab"},{id:"devices",label:ui.t("数据"),objectName:"widgetDevicesTab"},{id:"position",label:ui.t("位置"),objectName:"widgetPositionTab"}];value:root.section;onPicked:selected=>root.selectSection(selected)}
        ScrollView {
            id:scroll;objectName:"widgetInspectorScroll"
            wheelEnabled:root.scrollInside;Layout.fillWidth:true;Layout.fillHeight:root.scrollInside
            Layout.minimumHeight:0;Layout.preferredHeight:root.scrollInside?0:fields.implicitHeight
            contentWidth:availableWidth;contentHeight:fields.implicitHeight;clip:root.scrollInside
            onContentHeightChanged:if(root.pendingReveal)Qt.callLater(root.revealSection)
            ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
            ScrollBar.vertical:ScrollBar {
                objectName:"widgetInspectorScrollBar";parent:root
                x:root.width-width-2;y:scroll.y+8;height:Math.max(0,scroll.height-16)
                width:12;padding:3
                policy:root.scrollInside && scroll.contentHeight>scroll.availableHeight?ScrollBar.AlwaysOn:ScrollBar.AlwaysOff
                contentItem:Rectangle {radius:3;color:ui.secondary;opacity:parent.pressed?.85:parent.hovered?.65:.38}
            }
            Binding {target:scroll.contentItem;property:"interactive";value:root.scrollInside}
            Binding {target:scroll.contentItem;property:"boundsBehavior";value:Flickable.StopAtBounds}
            ColumnLayout {
                id:fields
                width:scroll.availableWidth-(root.inlineMode?0:5);spacing:root.inlineMode && !root.canvas.enabled?0:10
                RowLayout {
                    id:sizeRow;visible:!root.inlineMode || root.pageMode==="contents";Layout.fillWidth:true;spacing:8
                    Layout.leftMargin:root.inlineMode && !root.canvas.enabled?16:0;Layout.rightMargin:Layout.leftMargin
                    Layout.topMargin:root.inlineMode && !root.canvas.enabled?12:0;Layout.bottomMargin:root.separatePreview?16:8
                    DimensionInput {
                        id:widthInput;objectName:"widgetWidthInput";axis:ui.t("宽")
                        text:String(root.dimensions.width || 168);validator:IntValidator {bottom:80;top:4096}
                        Accessible.name:ui.t("宽度")
                    }
                    Text {visible:sizeRow.width>=360;text:"×";color:ui.muted;font.family:ui.numberFont;font.pixelSize:ui.bodySize}
                    DimensionInput {
                        id:heightInput;objectName:"widgetHeightInput";axis:ui.t("高")
                        text:String(root.dimensions.height || 168);validator:IntValidator {bottom:root.canvas.heightFloor;top:2160}
                        Accessible.name:ui.t("高度")
                    }
                    Text {text:"px";color:ui.secondary;font.family:ui.fontFamily;font.pixelSize:ui.captionSize}
                    ColumnLayout {
                        Layout.fillWidth:true;Layout.minimumWidth:0;spacing:0
                        Text {
                            Layout.fillWidth:true;Layout.minimumWidth:0
                            text:ui.t("显示标题");font.family:ui.fontFamily;font.pixelSize:ui.bodySize;color:ui.ink
                            horizontalAlignment:Text.AlignRight;wrapMode:Text.WordWrap
                        }
                        Text {
                            id:stripTitleNote;objectName:"widgetStripTitleNote"
                            visible:root.canvas.stripControls && titleToggle.checked
                            Layout.fillWidth:true;Layout.minimumWidth:0
                            text:ui.t("横条暂不显示");font.family:ui.fontFamily;font.pixelSize:ui.metaSize;color:ui.secondary
                            horizontalAlignment:Text.AlignRight;elide:Text.ElideRight
                            HoverHandler {id:noteHover}
                            ToolTip.visible:truncated && noteHover.hovered;ToolTip.text:text
                        }
                    }
                    Toggle {
                        id:titleToggle;objectName:"showTitleToggle";checked:root.prefs.show_title!==false
                        Accessible.name:ui.t("显示标题");Accessible.description:stripTitleNote.visible?stripTitleNote.text:""
                        onToggled:stats.changeWidget(root.widgetKey,"show_title",checked)
                    }
                }
                Text {id:sizeNotice;Layout.fillWidth:true;Layout.leftMargin:sizeRow.Layout.leftMargin;Layout.rightMargin:Layout.leftMargin;visible:sizeRow.visible && !!text;text:"";color:ui.danger;font.family:ui.fontFamily;font.pixelSize:ui.captionSize;wrapMode:Text.WordWrap}
                Divider {visible:root.separatePreview && root.pageMode==="contents"}
                SectionButton {
                    objectName:"widgetBackgroundToggle";visible:root.inlineMode && root.pageMode==="look"
                    text:ui.t("组件背景");sectionIcon:"sliders";sectionExpanded:root.backgroundOpen
                    onClicked:{if(!root.backgroundOpen)root.pendingReveal=this;root.backgroundOpen=!root.backgroundOpen}
                }
                ColumnLayout {
                    id:styleFields;Layout.leftMargin:root.inlineMode?16:0;Layout.rightMargin:Layout.leftMargin
                    Layout.bottomMargin:root.inlineMode?16:0
                    visible:(root.inlineMode?root.pageMode==="look" && root.backgroundOpen:root.section==="style") && !root.canvas.enabled
                    Layout.fillWidth:true;spacing:14
                    SkinPicker {objectName:"widgetSkinPicker";Layout.fillWidth:true;allowGlobal:true;compact:root.inlineMode;widgetKey:root.widgetKey;value:root.prefs.skin || "global";onPicked:selected=>stats.changeWidget(root.widgetKey,"skin",selected==="global"?null:selected)}
                    Text {objectName:"glassControlsApplicability";visible:!root.glassSkin;Layout.fillWidth:true;text:ui.t("当前皮肤不使用玻璃参数。");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:11;wrapMode:Text.WordWrap}
                    GridLayout {visible:root.glassSkin;Layout.fillWidth:true;columns:root.inlineMode && !root.separatePreview && width>=430?2:1;uniformCellWidths:true;columnSpacing:24;rowSpacing:12
                    Repeater {
                        model:root.glassSkin?[{field:"glass_transparency",label:"透明度"},{field:"glass_curvature",label:"圆角大小"}]:[]
                        ColumnLayout {
                            id:glass;required property var modelData;Layout.fillWidth:true;spacing:4
                            readonly property bool inherited:root.prefs[modelData.field]===null || root.prefs[modelData.field]===undefined
                            readonly property real resolved:inherited?root.config[modelData.field]:root.prefs[modelData.field]
                            RowLayout {
                                Layout.fillWidth:true;spacing:5
                                Text {Layout.fillWidth:true;text:ui.t(glass.modelData.label);color:ui.ink;font.family:ui.fontFamily;font.pixelSize:ui.bodySize;wrapMode:Text.WordWrap}
                                Check {objectName:"inherit_"+glass.modelData.field;text:ui.t("跟随全局");checked:glass.inherited;implicitHeight:24;Accessible.name:ui.t(glass.modelData.label)+" · "+ui.t("跟随全局");onToggled:stats.changeWidget(root.widgetKey,glass.modelData.field,checked?null:glass.resolved)}
                            }
                            RowLayout {
                                Layout.fillWidth:true;spacing:8
                                ValueSlider {objectName:"local_"+glass.modelData.field;Layout.fillWidth:true;from:0;to:100;stepSize:.1;value:glass.resolved || 0;Accessible.name:ui.t(glass.modelData.label);Accessible.description:ui.t("拖动后仅修改此组件。");onMoved:stats.changeWidget(root.widgetKey,glass.modelData.field,value);ToolTip.visible:hovered;ToolTip.text:ui.t("拖动后仅修改此组件。")}
                                Text {Layout.preferredWidth:50;horizontalAlignment:Text.AlignRight;text:Number(glass.resolved || 0).toLocaleString(Qt.locale(stats.language),"f",1)+"%";color:ui.secondary;font.family:ui.numberFont;font.pixelSize:12}
                            }
                        }
                    }}
                }
                Item {
                    id:previewHost;objectName:"widgetPreviewHost";Layout.fillWidth:true;implicitHeight:childrenRect.height
                    visible:!root.inlineMode || root.pageMode==="contents" || (root.pageMode==="look" && !root.separatePreview)
                    Layout.bottomMargin:root.inlineMode && !root.separatePreview && !root.canvas.enabled && root.pageMode==="contents"?12:0
                }
                Divider {visible:root.inlineMode && root.pageMode==="look"}
                SectionButton {
                    id:displaySettings;objectName:"displayOptionsToggle"
                    visible:!root.inlineMode || root.pageMode==="look"
                    text:ui.t("内容显示");sectionIcon:"grid";sectionExpanded:root.displayOpen
                    onClicked:{if(!root.displayOpen)root.pendingReveal=this;root.displayOpen=!root.displayOpen}
                }
                ColumnLayout {
                    visible:root.displayOpen && (!root.inlineMode || root.pageMode==="look")
                    Layout.fillWidth:true;Layout.leftMargin:16;Layout.rightMargin:16;Layout.bottomMargin:12;spacing:0
                    ControlRow {
                        label:ui.t("显示方式")
                        Choice {
                            objectName:"widgetPresentation";Layout.fillWidth:true;Layout.minimumWidth:0
                            Accessible.name:ui.t("显示方式")
                            model:[{id:"auto",label:ui.t("自动")},{id:"hero",label:ui.t("大数字")},{id:"list",label:ui.t("详细列表")}]
                                .concat(root.percentFirst || ["ring","bar"].includes(root.prefs.presentation)?[{id:"ring",label:ui.t("圆环")},{id:"bar",label:ui.t("进度条")}]:[])
                                .concat(root.prefs.kind==="cpu"?[{id:"cores",label:ui.t("每核负载")}]:[])
                            value:root.prefs.presentation;onPicked:selected=>stats.changeWidget(root.widgetKey,"presentation",selected)
                        }
                    }
                    SettingRow {
                        Layout.fillWidth:true;Layout.preferredHeight:44;label:ui.t("显示趋势图")
                        Toggle {objectName:"showChartToggle";Accessible.name:ui.t("显示趋势图");checked:root.prefs.chart || false;onToggled:stats.changeWidget(root.widgetKey,"chart",checked)}
                    }
                    Text {
                        objectName:"widgetStripDisplayNote";visible:root.canvas.stripControls
                        Layout.fillWidth:true;Layout.topMargin:4
                        text:ui.t("横条只显示读数。加高组件后会恢复所选样式。")
                        color:ui.secondary;font.family:ui.fontFamily;font.pixelSize:ui.captionSize;wrapMode:Text.WordWrap
                    }
                }
                SectionButton {
                    id:dataSettings;objectName:"inlineDataSettings";visible:root.inlineMode && root.pageMode==="more"
                    text:ui.t("数据来源与单位");sectionIcon:"sensors";sectionExpanded:root.devicesOpen
                    onClicked:{if(!root.devicesOpen)root.pendingReveal=this;root.devicesOpen=!root.devicesOpen}
                }
                ColumnLayout {
                    visible:root.inlineMode?root.pageMode==="more" && root.devicesOpen:root.section==="devices"
                    Layout.fillWidth:true;Layout.leftMargin:16;Layout.rightMargin:16;Layout.bottomMargin:10;spacing:0
                    ControlRow {
                        label:ui.t("查看内容")
                        Choice {
                            id:sourceMetric;objectName:"widgetSourceMetric";Layout.fillWidth:true;Layout.minimumWidth:0
                            visible:enabled;enabled:root.canvas.contents.length>1;Accessible.name:ui.t("选择一个指标查看数据来源")
                            Accessible.description:sourceNote.details
                            model:{const draft=root.config;return root.canvas.contents.map(key=>({id:key,label:stats.metricInfoFor(root.widgetKey,key).label || key}))}
                            value:root.canvas.selectedMetric || root.canvas.contents[0] || ""
                            onPicked:key=>root.canvas.pick(key,Qt.NoModifier)
                            ToolTip.visible:hovered && !popup.visible && !!sourceNote.details
                            ToolTip.text:sourceNote.details;ToolTip.delay:500
                        }
                        Text {
                            objectName:"widgetSingleReading";visible:!sourceMetric.enabled
                            Layout.fillWidth:true;Layout.minimumWidth:0;leftPadding:11
                            text:sourceMetric.displayText;textFormat:Text.PlainText;elide:Text.ElideRight
                            color:ui.ink;font.family:ui.fontFamily;font.pixelSize:ui.bodySize
                            HoverHandler {id:singleReadingHover}
                            ToolTip.visible:singleReadingHover.hovered && (truncated || !!sourceNote.details)
                            ToolTip.text:[text,sourceNote.details].filter(Boolean).join("\n");ToolTip.delay:500
                        }
                    }
                    RowLayout {
                        Layout.fillWidth:true;Layout.bottomMargin:4;spacing:8
                        Text {
                            id:sourceNote;objectName:"widgetSourceNote"
                            Layout.fillWidth:true;Layout.minimumWidth:0
                            readonly property var meta:root.canvas.selectedMeta
                            readonly property string details:[meta.technical_label,meta.hardware_name,meta.note].filter(Boolean).join("\n")
                            text:[meta.hardware_name,meta.note].filter(Boolean).join("  ·  ")
                            textFormat:Text.PlainText;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;elide:Text.ElideRight
                            HoverHandler {id:hardwareHover}
                            ToolTip.visible:(truncated || !!meta.technical_label) && hardwareHover.hovered;ToolTip.text:details;ToolTip.delay:400
                        }
                        Text {
                            visible:!healthButton.enabled;text:healthButton.text
                            color:ui.secondary;font.family:ui.fontFamily;font.pixelSize:12
                        }
                        ActionButton {
                            id:healthButton;visible:enabled
                            objectName:"widgetHealthDisclosure";flat:true;quiet:true;implicitHeight:34
                            enabled:!!(root.health.missing || []).length
                            Accessible.description:root.missingOpen?ui.t("收起"):ui.t("展开")
                            text:(root.health.available || 0)+" / "+(root.health.total || 0)+" "+ui.t("项可用")
                                +(enabled?(root.missingOpen?"  −":"  ＋"):"")
                            leftPadding:6;rightPadding:6;font.pixelSize:12
                            onClicked:root.missingOpen=!root.missingOpen
                        }
                    }
                    Repeater {
                        model:root.missingOpen?root.health.missing || []:[]
                        Text {
                            required property var modelData;required property int index
                            objectName:"widgetMissingReason_"+index
                            Layout.fillWidth:true;Layout.bottomMargin:5;text:modelData.label+" · "+modelData.reason
                            textFormat:Text.PlainText;color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;wrapMode:Text.Wrap
                        }
                    }
                    Repeater {
                        model:[{scope:"gpus",field:"gpu_target",label:"显卡"},{scope:"networks",field:"network_target",label:"网卡"},{scope:"disks",field:"disk_target",label:"物理磁盘"},{scope:"volumes",field:"volume_target",label:"存储分区"},{scope:"storages",field:"storage_target",label:"NVMe"}]
                        ControlRow {
                            id:device;required property var modelData
                            visible:{const draft=root.config;return root.canvas.contents.some(id=>stats.metricInfoFor(root.widgetKey,id).scope===modelData.scope)}
                            label:ui.t(modelData.label)
                            Choice {
                                objectName:"widgetDevice_"+device.modelData.scope;Layout.fillWidth:true;Layout.minimumWidth:0
                                Accessible.name:device.label
                                model:{const devices=stats.devices;return stats.deviceChoices(root.widgetKey,device.modelData.scope)}
                                value:root.prefs[device.modelData.field]
                                onPicked:selected=>stats.changeWidget(root.widgetKey,device.modelData.field,selected)
                            }
                        }
                    }
                    ControlRow {
                        visible:{const draft=root.config;return root.canvas.contents.some(id=>["°C","°F"].includes(stats.metricInfoFor(root.widgetKey,id).unit))}
                        label:ui.t("温度单位")
                        Choice {
                            objectName:"widgetTemperatureUnit";Layout.fillWidth:true;Layout.minimumWidth:0;Accessible.name:ui.t("温度单位")
                            model:[{id:"C",label:"°C"},{id:"F",label:"°F"}]
                            value:root.prefs.temperature_unit;onPicked:selected=>stats.changeWidget(root.widgetKey,"temperature_unit",selected)
                        }
                    }
                    ControlRow {
                        visible:{const draft=root.config;return root.canvas.contents.some(id=>id.startsWith("net_") || stats.metricInfoFor(root.widgetKey,id).scope==="networks")}
                        label:ui.t("网速单位")
                        Choice {
                            objectName:"widgetNetworkUnit";Layout.fillWidth:true;Layout.minimumWidth:0;Accessible.name:ui.t("网速单位")
                            model:[{id:"MBps",label:"MB/s"},{id:"Mbps",label:"Mbps"}]
                            value:root.prefs.network_unit;onPicked:selected=>stats.changeWidget(root.widgetKey,"network_unit",selected)
                        }
                    }
                    ControlRow {
                        label:ui.t("小数位数")
                        Choice {
                            objectName:"widgetPrecision";Layout.fillWidth:true;Layout.minimumWidth:0;Accessible.name:ui.t("小数位数")
                            model:[{id:"auto",label:ui.t("自动")},{id:"0",label:"0"},{id:"1",label:"1"},{id:"2",label:"2"}]
                            value:root.prefs.precision;onPicked:selected=>stats.changeWidget(root.widgetKey,"precision",selected)
                        }
                    }
                }
                Divider {visible:root.inlineMode && root.pageMode==="more"}
                SectionButton {
                    id:positionSettings;objectName:"inlinePositionSettings";visible:root.inlineMode && root.pageMode==="more"
                    text:ui.t("桌面位置");sectionIcon:"topbar";sectionExpanded:root.positionOpen
                    onClicked:{if(!root.positionOpen)root.pendingReveal=this;root.positionOpen=!root.positionOpen}
                }
                ColumnLayout {
                    visible:root.inlineMode?root.pageMode==="more" && root.positionOpen:root.section==="position"
                    Layout.fillWidth:true;Layout.leftMargin:16;Layout.rightMargin:16;Layout.bottomMargin:12;spacing:0
                    Item {
                        id:displayInline
                        Layout.fillWidth:true;implicitHeight:displayOptions.implicitHeight+8
                        visible:!root.displayHost
                        WidgetDisplays {
                            id:displayOptions
                            parent:root.displayHost || displayInline
                            width:parent.width;widgetKey:root.widgetKey
                        }
                    }
                    ControlRow {
                        label:ui.t("放置方式")
                        Choice {
                            objectName:"widgetDock";Layout.fillWidth:true;Layout.minimumWidth:0;Accessible.name:ui.t("放置方式")
                            model:[{id:"free",label:ui.t("自由放置")},{id:"top",label:ui.t("屏幕顶部")}]
                            value:root.prefs.dock || "free";onPicked:selected=>stats.changeWidget(root.widgetKey,"dock",selected)
                        }
                    }
                    ControlRow {
                        label:ui.t("显示层级")
                        Choice {
                            objectName:"widgetLayer";Layout.fillWidth:true;Layout.minimumWidth:0;Accessible.name:ui.t("显示层级")
                            Accessible.description:layerNote.text
                            ToolTip.visible:hovered && !layerNote.visible
                            ToolTip.text:layerNote.text;ToolTip.delay:500
                            model:[{id:"desktop",label:ui.t("仅在桌面")},{id:"pinned",label:ui.t("始终置顶")}]
                            value:root.prefs.layer || "desktop";onPicked:selected=>stats.changeWidget(root.widgetKey,"layer",selected)
                        }
                    }
                    Text {
                        id:layerNote
                        visible:!root.separatePreview || root.prefs.layer==="pinned"
                        Layout.fillWidth:true;Layout.topMargin:5
                        text:ui.t(root.prefs.layer==="pinned"?"置顶会覆盖其他窗口的一小部分，可右击暂时隐藏。":"桌面层级位于其他窗口下方，不遮挡工作。")
                        color:ui.muted;font.family:ui.fontFamily;font.pixelSize:12;wrapMode:Text.WordWrap
                    }
                    SettingRow {
                        Layout.fillWidth:true;visible:root.config.mode==="mixed";label:ui.t("放入组合面板")
                        Toggle {checked:root.prefs.grouped || false;Accessible.name:ui.t("放入组合面板");onToggled:stats.changeWidget(root.widgetKey,"grouped",checked)}
                    }
                }
                Divider {visible:root.inlineMode && root.pageMode==="more"}
                ColumnLayout {
                    objectName:"desktopDefaultsSection";visible:root.inlineMode && root.pageMode==="more"
                    Layout.fillWidth:true;spacing:8;Layout.bottomMargin:12
                    SectionButton {
                        objectName:"desktopDefaultsToggle";text:ui.t("桌面默认设置");sectionIcon:"grid";sectionExpanded:root.defaultsOpen
                        onClicked:{if(!root.defaultsOpen)root.pendingReveal=this;root.defaultsOpen=!root.defaultsOpen}
                    }
                    Appearance {
                        visible:root.defaultsOpen;Layout.fillWidth:true
                        Layout.leftMargin:16;Layout.rightMargin:16;Layout.bottomMargin:16
                    }
                }
                ActionButton {objectName:"advancedLayoutToggle";visible:!root.inlineMode;Layout.fillWidth:true;text:(root.advanced?"− ":"＋ ")+ui.t("高级");quiet:true;implicitHeight:30;onClicked:root.advanced=!root.advanced}
                ColumnLayout {
                    objectName:"advancedLayoutFields";visible:root.canvas.enabled && (root.inlineMode || root.advanced);Layout.fillWidth:true;spacing:10
                    GridLayout {
                        visible:root.canvas.manual && !!root.canvas.selectedRect && (!root.inlineMode || root.canvas.enabled);Layout.fillWidth:true;columns:2;columnSpacing:8;rowSpacing:8
                        Repeater {
                            id:coordinateInputs
                            model:[{field:"x",label:"横向位置"},{field:"y",label:"纵向位置"},{field:"width",label:"宽度"},{field:"height",label:"高度"}]
                            FormField {
                                id:coordinate;required property var modelData;Layout.fillWidth:true;label:ui.t(modelData.label)+" %"
                                readonly property bool pendingInput:input.userEdited
                                TextField {
                                    id:input;objectName:"metricPosition_"+coordinate.modelData.field;Layout.fillWidth:true;implicitHeight:32
                                    property real percentage:root.canvas.selectedRect?root.canvas.selectedRect[coordinate.modelData.field]*100:0
                                    property bool userEdited:false
                                    property string targetKey:""
                                    property string targetMetric:""
                                    text:percentage.toFixed(1);validator:DoubleValidator {bottom:0;top:100;decimals:1;locale:"C"}
                                    color:ui.ink;font.family:ui.fontFamily;font.pixelSize:12;selectByMouse:true
                                    onTextEdited:{userEdited=true;targetKey=root.widgetKey;targetMetric=root.canvas.selectedMetric}
                                    onEditingFinished:{if(userEdited && targetKey===root.widgetKey && targetMetric===root.canvas.selectedMetric && acceptableInput){const all=root.canvas.positions(),id=root.canvas.selectedMetric;if(all[id]){all[id][coordinate.modelData.field]=Number(text)/100;if(!stats.commitMetricPositions(root.widgetKey,all))root.canvas.notice=ui.t("当前选择无法这样排列。")}}userEdited=false;text=Qt.binding(()=>percentage.toFixed(1))}
                                    background:GlassSurface {tone:"field";radius:7;focused:input.activeFocus}
                                }
                            }
                        }
                    }
                    Text {visible:!root.inlineMode || root.canvas.enabled;Layout.fillWidth:true;text:ui.t("拖动右下角改变组件尺寸；这些数值用于精确调整。");color:ui.muted;font.family:ui.fontFamily;font.pixelSize:10;wrapMode:Text.WordWrap}
                }
            }
        }
    }
}
