import QtQuick
import QtQuick.Window
import QtQuick.Controls
import DesktopStats 1.0
Window {
    id: root
    required property var spec
    property bool registered: false
    property bool resizing: false
    readonly property string widgetId: spec.widget_id || spec.id
    property int nativeFlags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnBottomHint | Qt.WindowDoesNotAcceptFocus
    property var composition: ({material:"solid"})
    property var appearanceConfig: null
    property var appearancePolicy: null
    readonly property var paintConfig: appearanceConfig || stats.saved
    readonly property var surfacePolicy: appearancePolicy || spec.material_policy || ({panel_skin:null,card_surfaces:true})
    width: spec.width; height: spec.height
    maximumWidth: 8192; maximumHeight: 8192
    visible: false; color: "transparent"
    title: "Desktop Stats · " + spec.id
    function cardAt(xx, yy) {
        for (let i = 0; i < cards.count; ++i) {
            const card = cards.itemAt(i)
            if (card && xx >= card.x && xx < card.x + card.width
                     && yy >= card.y && yy < card.y + card.height) return card
        }
        return null
    }
    function keyAt(xx, yy) {
        const card = cardAt(xx, yy)
        return card ? card.moduleKey : root.widgetId
    }
    flags: nativeFlags
    onClosing: function(event) {
        event.accepted = false
        if (registered) stats.closeWindow(spec.id)
    }
    onXChanged: if (registered) stats.moved(spec.id,x,y)
    onYChanged: if (registered) stats.moved(spec.id,x,y)
    MaterialSurface {
        anchors.fill:parent; visible:!!root.surfacePolicy.panel_skin
        config: {
            const cfg=Object.assign({},root.paintConfig)
            cfg.skin=root.surfacePolicy.panel_skin || cfg.skin
            const options=root.surfacePolicy.panel_options || ({})
            if(options.transparency!==undefined)cfg.glass_transparency=options.transparency
            if(options.curvature!==undefined)cfg.glass_curvature=options.curvature
            return cfg
        }
        frosted:root.composition.coating_translucent===true
    }
    Repeater {
        id:cards
        model:root.spec.cells
        HardwareCard {
            required property var modelData
            property var cardPrefs: root.paintConfig.widgets[modelData.key] || ({})
            // Leave the frame around a single grouped card at its original
            // thickness, just as resizeWindow does when the drag finishes.
            readonly property bool single: root.spec.cells.length === 1
            x: single ? modelData.x : modelData.x * root.width / root.spec.width
            y: single ? modelData.y : modelData.y * root.height / root.spec.height
            width: single ? root.width - (root.spec.width - modelData.width)
                          : modelData.width * root.width / root.spec.width
            height: single ? root.height - (root.spec.height - modelData.height)
                           : modelData.height * root.height / root.spec.height
            moduleKey:modelData.key
            config: {
                if(!root.resizing)return root.paintConfig
                const cfg=Object.assign({},root.paintConfig)
                cfg.widgets=Object.assign({},cfg.widgets)
                const prefs=Object.assign({},cfg.widgets[modelData.key])
                prefs.width=Math.round(width);prefs.height=Math.round(height)
                if(prefs.form!=="bar")prefs.form="free"
                cfg.widgets[modelData.key]=prefs
                return cfg
            }
            readings:stats.readings
            history:cardPrefs.chart===false?[]:stats.history
            frosted:root.composition.coating_translucent===true
            surface:root.surfacePolicy.card_surfaces
        }
    }
    MouseArea {
        id:moveArea
        objectName:"moveHandle"
        property bool manualMove:false
        property bool moving:false
        property bool dragged:false
        property string hoverLabel:""
        property point pointerOrigin:Qt.point(0,0)
        property point windowOrigin:Qt.point(0,0)
        anchors.fill:parent; acceptedButtons:Qt.LeftButton|Qt.RightButton; hoverEnabled:true
        cursorShape:stats.saved.locked?Qt.ArrowCursor:Qt.SizeAllCursor
        onPressed:function(mouse) {
            if(mouse.button===Qt.LeftButton) {moving=false;dragged=false;manualMove=false}
            if(mouse.button===Qt.LeftButton && !stats.saved.locked) {
                pointerOrigin=mapToGlobal(mouse.x,mouse.y)
                windowOrigin=Qt.point(root.x,root.y)
            }
        }
        onPositionChanged:function(mouse) {
            if(!pressed) {
                const card = root.cardAt(mouse.x, mouse.y)
                hoverLabel = card ? card.metricLabelAt(mouse.x - card.x, mouse.y - card.y) : ""
                return
            }
            if(stats.saved.locked || !(pressedButtons&Qt.LeftButton))return
            const point=mapToGlobal(mouse.x,mouse.y)
            if(!moving) {
                if(Math.hypot(point.x-pointerOrigin.x,point.y-pointerOrigin.y)<6)return
                moving=true;dragged=true
                stats.beginMove(root.spec.id)
                manualMove=!!root.spec.screen_area || !root.startSystemMove()
            }
            if(!manualMove)return
            const area=root.spec.screen_area
            const x=Math.round(windowOrigin.x+point.x-pointerOrigin.x)
            const y=Math.round(windowOrigin.y+point.y-pointerOrigin.y)
            root.x=area?Math.max(area[0],Math.min(x,area[0]+area[2]-root.width)):x
            root.y=area?Math.max(area[1],Math.min(y,area[1]+area[3]-root.height)):y
        }
        onReleased:function(mouse) {
            if(mouse.button===Qt.LeftButton) {
                if(moving)stats.endMove(root.spec.id)
                manualMove=false;moving=false
            }
        }
        onCanceled: {
            if(moving)stats.endMove(root.spec.id)
            manualMove=false;moving=false;dragged=true
        }
        onClicked:function(mouse) {
            if(mouse.button===Qt.RightButton)stats.widgetMenu(root.keyAt(mouse.x,mouse.y))
            else if(!dragged) {
                const card = root.cardAt(mouse.x, mouse.y)
                if (card && card.cardPrefs.form === "bar") {
                    const index = card.metricAt(mouse.x - card.x, mouse.y - card.y)
                    if (index >= 0)
                        stats.openDetails(card.moduleKey, index, root.x + mouse.x, root.y + root.height)
                }
            }
        }
        onDoubleClicked:function(mouse) {
            if(mouse.button===Qt.LeftButton)stats.openSettings(root.keyAt(mouse.x,mouse.y))
        }
        ToolTip.visible:containsMouse && !pressed && hoverLabel.length>0
        ToolTip.text:hoverLabel
        ToolTip.delay:750
        ToolTip.timeout:4000
    }
    // A thin widget keeps its middle free for dragging, opening readings
    // and double-clicking. The only visible strip grip sits in the end padding.
    readonly property bool thin: height < 38
    readonly property color gripColor: stats.saved.theme==="dark" ? "#d9e4f2" : "#65768b"
    component ResizeZone: MouseArea {
        property bool changeWidth: true
        property bool changeHeight: true
        property point origin
        property size originalSize
        property bool dragged: false
        visible: !stats.saved.locked
        z: 3
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        preventStealing: true
        propagateComposedEvents: true
        cursorShape: changeWidth && changeHeight ? Qt.SizeFDiagCursor
                   : changeWidth ? Qt.SizeHorCursor : Qt.SizeVerCursor
        Accessible.name: stats.tr("缩放小组件")
        ToolTip.visible: containsMouse && !pressed
        ToolTip.delay: 600
        ToolTip.text: Accessible.name
        onPressed: function(mouse) {
            origin = mapToGlobal(mouse.x, mouse.y)
            originalSize = Qt.size(root.width, root.height)
            dragged = false
            moveArea.dragged = false
        }
        onPositionChanged: function(mouse) {
            if (!pressed || stats.saved.locked) return
            const point = mapToGlobal(mouse.x, mouse.y)
            const dx = changeWidth ? point.x - origin.x : 0
            const dy = changeHeight ? point.y - origin.y : 0
            if (!dragged && Math.hypot(dx, dy) < 3) return
            const area = root.spec.screen_area
            const maxWidth = area ? area[2] : root.screen.width
            const maxHeight = area ? area[3] : root.screen.height
            const w = Math.max(1, Math.min(maxWidth, Math.round(originalSize.width + dx)))
            const h = Math.max(1, Math.min(maxHeight, Math.round(originalSize.height + dy)))
            let limits = stats.resizeLimits(root.widgetId, w, h)
            // A display too narrow for one row needs the wrapped height.
            if (limits.min_width > maxWidth)
                limits = stats.resizeLimits(root.widgetId, w, 0)
            if (!limits.min_width || limits.min_width > maxWidth || limits.min_height > maxHeight) return
            dragged = true
            root.resizing = true
            root.width = Math.round(Math.max(limits.min_width, Math.min(limits.max_width, w)))
            root.height = Math.round(Math.max(limits.min_height, Math.min(limits.max_height, h)))
        }
        onReleased: {
            if (!dragged) return
            const changed = root.width !== originalSize.width || root.height !== originalSize.height
            // Dragging just the bottom on a narrower mirror should not shorten
            // the user's requested width on the other displays.
            const prefs = root.paintConfig.widgets[root.widgetId]
            const w = !changeWidth && root.width === originalSize.width && prefs
                    ? Math.max(root.width, prefs.width || 0) : root.width
            const accepted = changed && stats.resizeWindow(root.widgetId, w, root.height)
            root.resizing = false
            if (!accepted) {
                root.width = originalSize.width
                root.height = originalSize.height
            }
        }
        onCanceled: {
            if (!dragged) return
            root.resizing = false
            root.width = originalSize.width
            root.height = originalSize.height
        }
        onClicked: mouse => mouse.accepted = dragged
        onDoubleClicked: mouse => mouse.accepted = false
    }
    ResizeZone {
        id: rightEdge
        objectName: "resizeRightEdge"
        changeHeight: false
        anchors.right: parent.right
        anchors.top: parent.top
        width: 7
        height: root.height - resizeHandle.height
    }
    ResizeZone {
        id: bottomEdge
        objectName: "resizeBottomEdge"
        changeWidth: false
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        width: root.width - resizeHandle.width
        height: root.thin ? 3 : 5
        Rectangle {
            anchors.bottom: parent.bottom
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(36, parent.width / 3)
            height: 1
            color: root.gripColor
            opacity: bottomEdge.containsMouse || bottomEdge.pressed ? .85 : 0
            Behavior on opacity {enabled: stats.motionEnabled; NumberAnimation {duration: 90}}
        }
    }
    ResizeZone {
        id: resizeHandle
        objectName: "resizeHandle"
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        width: root.thin ? 8 : 20
        height: Math.min(root.thin ? 12 : 20, Math.floor(root.height / 2))
        Canvas {
            visible: !root.thin
            anchors.right:parent.right;anchors.bottom:parent.bottom;anchors.margins:5;width:12;height:12
            opacity:resizeHandle.containsMouse || resizeHandle.pressed ? 1 : moveArea.containsMouse ? .72 : .24
            scale:resizeHandle.pressed ? .92 : resizeHandle.containsMouse ? 1.15 : 1
            Behavior on opacity {enabled:stats.motionEnabled;NumberAnimation {duration:110}}
            Behavior on scale {enabled:stats.motionEnabled;NumberAnimation {duration:180;easing.type:Easing.OutBack}}
            onPaint: {
                let ctx=getContext("2d")
                ctx.clearRect(0,0,width,height);ctx.strokeStyle=root.gripColor.toString();ctx.lineWidth=1.2
                ctx.beginPath();ctx.moveTo(3,10);ctx.lineTo(10,3);ctx.moveTo(7,10);ctx.lineTo(10,7);ctx.stroke()
            }
        }
    }
    Rectangle {
        objectName: "stripEdgeHint"
        anchors.verticalCenter: parent.verticalCenter
        anchors.right: parent.right
        anchors.rightMargin: 4
        visible: root.thin && !stats.saved.locked
        width: 2
        height: Math.min(12, root.height - 8)
        radius: 1
        color: root.gripColor
        opacity: rightEdge.containsMouse || resizeHandle.containsMouse || root.resizing ? 1
               : moveArea.containsMouse ? .65 : .28
        Behavior on opacity {enabled: stats.motionEnabled; NumberAnimation {duration: 100}}
    }
}
