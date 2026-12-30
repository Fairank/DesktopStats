import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: root
    objectName: "quickFind"
    required property var destinations
    signal chosen(var destination)
    modal: true
    focus: true
    padding: 0
    width: Math.min(560, parent.width - 48)
    height: Math.min(parent.height - 64, 116 + 8 * 46)
    x: Math.round((parent.width - width) / 2)
    y: Math.round((parent.height - height) * .35)
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Theme { id: ui }

    // Resolve localized device names once per opening. Filtering never queries
    // sensors or the history database while the user types.
    property var readings: []
    property var matches: []
    function filter() {
        const words = input.text.trim().toLowerCase().split(/\s+/)
        const items = words[0] ? destinations.concat(readings) : destinations
        matches = items.filter(row => {
            const text = [row.title, row.note, row.keywords, row.shortcut].join(" ").toLowerCase()
            return words.every(word => text.includes(word))
        })
        results.currentIndex = matches.length ? 0 : -1
        results.positionViewAtBeginning()
    }
    function move(step) {
        if (!matches.length) return
        results.currentIndex = (results.currentIndex + step + matches.length) % matches.length
        results.positionViewAtIndex(results.currentIndex, ListView.Contain)
    }
    function choose(index) {
        const item = matches[index]
        if (!item) return
        close()
        chosen(item)
    }
    onOpened: {
        readings = stats.historyMetricChoices.map(row => ({
            title: row.label, glyph: row.icon, metric: row.id, keywords: row.search || row.metric,
            note: [ui.t("历史记录"), row.device_label, row.unit].filter(Boolean).join("  ·  ")
        }))
        input.clear()
        filter()
        input.forceActiveFocus()
    }
    onClosed: { readings = []; matches = [] }
    background: DialogSurface {}
    Overlay.modal: Rectangle { color: ui.scrim }
    contentItem: ColumnLayout {
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 62
            Layout.leftMargin: 20
            Layout.rightMargin: 14
            spacing: 12
            Icon { name: "search"; ink: ui.accent; width: 20; height: 20 }
            TextField {
                id: input
                objectName: "quickFindInput"
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                padding: 0
                font.family: ui.fontFamily
                font.pixelSize: 16
                color: ui.ink
                placeholderText: ui.t("搜索页面、组件或历史指标")
                placeholderTextColor: ui.muted
                Accessible.name: placeholderText
                background: null
                onTextEdited: root.filter()
                onAccepted: root.choose(results.currentIndex)
                Keys.onUpPressed: event => {
                    event.accepted = !input.inputMethodComposing
                    if (event.accepted) root.move(-1)
                }
                Keys.onDownPressed: event => {
                    event.accepted = !input.inputMethodComposing
                    if (event.accepted) root.move(1)
                }
            }
            IconButton { symbol: "close"; label: ui.t("关闭") + "  Esc"; onClicked: root.close() }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: ui.line }
        ListView {
            id: results
            objectName: "quickFindResults"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 8
            model: root.matches
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { }
            delegate: ItemDelegate {
                id: result
                required property int index
                required property var modelData
                objectName: "quickResult_" + index
                width: results.width - 8
                height: 46
                leftPadding: 13
                rightPadding: 12
                focusPolicy: Qt.NoFocus
                Accessible.name: [modelData.title, modelData.note].filter(Boolean).join(" ")
                Accessible.selected: ListView.isCurrentItem
                onClicked: root.choose(index)
                background: Rectangle {
                    radius: 8
                    color: result.ListView.isCurrentItem ? ui.selection : result.hovered ? ui.hover : "transparent"
                }
                contentItem: RowLayout {
                    spacing: 12
                    Rectangle {
                        implicitWidth: 30; implicitHeight: 30; radius: 8
                        color: result.ListView.isCurrentItem ? ui.wash(ui.accent,.11) : ui.soft
                        Icon {
                            anchors.centerIn: parent; width: 16; height: 16
                            name: result.modelData.glyph; ink: result.ListView.isCurrentItem ? ui.accent : ui.secondary
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        text: result.modelData.title
                        textFormat: Text.PlainText
                        font.family: ui.fontFamily
                        font.pixelSize: 14
                        color: result.ListView.isCurrentItem ? ui.accent : ui.ink
                        font.weight: result.ListView.isCurrentItem ? Font.DemiBold : Font.Normal
                        elide: Text.ElideRight
                    }
                    Text {
                        Layout.maximumWidth: result.width * .47
                        text: result.modelData.shortcut || result.modelData.note || ""
                        textFormat: Text.PlainText
                        font.family: result.modelData.shortcut ? ui.numberFont : ui.fontFamily
                        font.pixelSize: 12
                        color: ui.muted
                        elide: Text.ElideMiddle
                    }
                }
            }
            Text {
                objectName: "quickFindEmpty"
                visible: results.count === 0
                anchors.centerIn: parent
                text: ui.t("没有匹配的结果")
                font.family: ui.fontFamily
                font.pixelSize: 14
                color: ui.muted
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: ui.line }
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 36
            Layout.leftMargin: 20
            Layout.rightMargin: 20
            Text { text: ui.t("↑ ↓ 选择    Enter 打开    Esc 关闭"); font.family: ui.fontFamily; font.pixelSize: 12; color: ui.secondary }
            Item { Layout.fillWidth: true }
            Text { text: results.count ? (results.currentIndex + 1) + " / " + results.count : ""; font.family: ui.numberFont; font.pixelSize: 12; color: ui.muted }
        }
    }
}
