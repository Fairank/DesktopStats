import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    required property string widgetKey
    readonly property var prefs: stats.draft.widgets[widgetKey] || ({})
    readonly property string mode: prefs.screen_mode || "auto"
    readonly property var screens: {
        const inventory = stats.screenChoices, settings = prefs, lang = stats.language
        return visible ? stats.widgetDisplays(widgetKey) : []
    }
    readonly property var chosen: screens.find(s => s.selected) || null
    readonly property string note: {
        if (chosen && chosen.disconnected) return ui.t("暂时显示在主屏，接回原屏幕后自动移回。")
        if (mode === "all") return ui.t("每屏一份，可分别移动。大小和内容保持一致。")
        if (mode === "primary") return ui.t("始终跟随系统的主显示器。")
        if (mode === "selected") return ui.t("只在选中的屏幕上显示。")
        if (prefs.dock === "top") return ui.t("停靠在屏幕顶部，也可以点选其他屏幕。")
        return ui.t("拖到哪块屏幕，就留在哪块屏幕。")
    }
    spacing: 7
    Theme { id: ui }
    RowLayout {
        Layout.fillWidth: true
        spacing: 10
        Text {
            text: ui.t("显示器")
            font.family: ui.fontFamily
            font.weight: Font.DemiBold
            font.pixelSize: 14
            color: ui.ink
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            elide: Text.ElideRight
        }
        Choice {
            id: selector
            objectName: "widgetScreen"
            Layout.preferredWidth: Math.min(222, Math.round(root.width * .59))
            Layout.minimumWidth: 0
            Accessible.name: ui.t("选择显示器")
            Accessible.description: root.note
            model: [
                {id:"auto", label:ui.t("自动")},
                {id:"primary", label:ui.t("主显示器")},
                {id:"all", label:ui.t("所有显示器")}
            ].concat(root.screens.map(s => ({id:"screen:" + s.id, label:s.label + " · " + s.modelName})))
            value: root.mode === "selected" && root.chosen ? "screen:" + root.chosen.id : root.mode
            onPicked: selection => {
                const specific = selection.startsWith("screen:")
                stats.setWidgetDisplay(root.widgetKey, specific ? "selected" : selection, specific ? selection.slice(7) : "")
            }
        }
    }
    Flickable {
        id: strip
        Layout.fillWidth: true
        Layout.preferredHeight: 60
        visible: root.screens.length > 0
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        contentWidth: tiles.width
        contentHeight: height
        flickableDirection: Flickable.HorizontalFlick
        ScrollBar.horizontal: ScrollBar { policy: strip.contentWidth > strip.width ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
        Row {
            id: tiles
            spacing: 8
            Repeater {
                model: root.screens.length
                delegate: AbstractButton {
                    id: tile
                    required property int index
                    readonly property var screenInfo: root.screens[index] || ({})
                    readonly property bool marked: root.mode === "all" || (root.mode === "primary" && !!screenInfo.primary) || !!screenInfo.selected
                    objectName: "widgetDisplay_" + index
                    enabled: !screenInfo.disconnected
                    width: Math.max(144, Math.floor((strip.width - (root.screens.length - 1) * tiles.spacing) / Math.max(1, root.screens.length)))
                    height: 52
                    padding: 0
                    hoverEnabled: true
                    Accessible.name: [screenInfo.label, screenInfo.modelName, screenInfo.primary ? ui.t("主显示器") : ""].filter(Boolean).join(" · ")
                    Accessible.description: root.note
                    Accessible.selected: marked
                    ToolTip.visible: hovered
                    ToolTip.delay: 600
                    ToolTip.text: Accessible.name
                    onClicked: stats.setWidgetDisplay(root.widgetKey, "selected", screenInfo.id)
                    onActiveFocusChanged: if (activeFocus) {
                        strip.contentX = Math.max(0, Math.min(x, Math.max(strip.contentX, x + width - strip.width)))
                    }
                    PressFeedback { id: response; targetButton: tile }
                    background: Rectangle {
                        scale: response.factor
                        color: tile.marked ? ui.selection : tile.hovered ? ui.hover : ui.soft
                        border.width: tile.visualFocus ? 2 : 1
                        border.color: tile.visualFocus ? ui.accent : tile.marked ? ui.selectedLine : "transparent"
                        radius: ui.controlRadius
                        Behavior on color { enabled: ui.motionAllowed; ColorAnimation { duration: 110 } }
                    }
                    contentItem: RowLayout {
                        scale: response.factor
                        spacing: 10
                        Item {
                            Layout.leftMargin: 12
                            implicitWidth: 34
                            implicitHeight: 36
                            Rectangle {
                                id: monitor
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: 8
                                width: tile.screenInfo.portrait ? 18 : 34
                                height: tile.screenInfo.portrait ? 27 : 21
                                radius: 4
                                color: tile.marked ? ui.accentFill : ui.field
                                border.color: tile.marked ? ui.accentFill : ui.secondary
                                Text {
                                    anchors.centerIn: parent
                                    text: tile.screenInfo.disconnected ? "–" : tile.index + 1
                                    font.family: ui.numberFont
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                    color: tile.marked ? "white" : ui.secondary
                                }
                            }
                            Rectangle { anchors.top: monitor.bottom; anchors.horizontalCenter: parent.horizontalCenter; width: 2; height: 4; color: monitor.border.color }
                            Rectangle { anchors.top: monitor.bottom; anchors.topMargin: 4; anchors.horizontalCenter: parent.horizontalCenter; width: 15; height: 1; color: monitor.border.color }
                        }
                        Column {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            Layout.rightMargin: 10
                            spacing: 2
                            Text {
                                width: parent.width
                                text: tile.screenInfo.primary ? ui.t("主显示器") : tile.screenInfo.label || ""
                                color: tile.marked ? ui.accent : ui.ink
                                font.family: ui.fontFamily
                                font.pixelSize: ui.bodySize
                                font.weight: Font.Medium
                                elide: Text.ElideRight
                            }
                            Text {
                                width: parent.width
                                text: tile.screenInfo.modelName || ""
                                textFormat: Text.PlainText
                                color: ui.secondary
                                font.family: ui.fontFamily
                                font.pixelSize: ui.captionSize
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
            }
        }
    }
    Text {
        objectName: "widgetScreenHint"
        text: root.note
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        font.family: ui.fontFamily
        font.pixelSize: ui.captionSize
        color: root.chosen && root.chosen.disconnected ? ui.danger : ui.secondary
        elide: Text.ElideRight
        HoverHandler { id: noteHover }
        ToolTip.visible: noteHover.hovered && truncated
        ToolTip.text: text
    }
}
