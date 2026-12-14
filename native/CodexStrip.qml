import QtQuick
import QtQuick.Controls

Item {
    id: strip
    objectName: "barCodex"
    required property var barState
    required property var info
    readonly property var profiles: info.accounts || []
    readonly property bool dark: barState.ink.r > 0.5
    readonly property color ink: barState.ink
    readonly property color muted: barState.muted
    readonly property int n: Math.min(profiles.length,2)
    readonly property int titleWidth: width < 125 ? 27 : width < 430 ? 72 : 96
    readonly property real room: n ? Math.min(342, Math.max(0,(width-titleWidth)/n)) : 0
    readonly property real zoneWidth: room > 268 ? Math.min(338,room) : room
    readonly property bool showModel: zoneWidth > 324
    function tone(phase) {
        if (phase === "active") return dark ? "#50e3ae" : "#05845e"
        if (phase === "waiting" || phase === "quiet") return dark ? "#f6bf55" : "#b87205"
        if (phase === "retry" || phase === "overload" || phase === "failed") return dark ? "#ff9581" : "#cc493e"
        return dark ? "#abb6c3" : "#7b8999"
    }
    component Type: Text {
        color: strip.ink
        font.family: strip.barState.fontFamily
        font.pixelSize: 12
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }
    component Zone: Rectangle {
        id: zone
        required property int profileIndex
        property string alt: ""
        height: strip.height - 6
        y: 3
        radius: 6
        readonly property bool selected: !!strip.barState.detail.codex && strip.barState.detail.account === profileIndex
        color: mouse.containsMouse || selected ? Qt.rgba(strip.ink.r,strip.ink.g,strip.ink.b,strip.dark ? 0.12 : 0.07) : "transparent"
        Accessible.role: Accessible.Button
        Accessible.name: alt
        Accessible.onPressAction: action(true)
        function action(pin) {
            const center = zone.mapToItem(null, zone.width/2, zone.height/2)
            strip.barState.codexAction(profileIndex,center.x,pin)
        }
        MouseArea {
            id: mouse
            anchors.fill: parent
            z: 3
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            acceptedButtons: Qt.LeftButton
            onEntered: zone.action(false)
            onExited: strip.barState.leaveBar()
            onClicked: zone.action(true)
        }
    }
    Zone {
        id: titleZone
        objectName: "codexTitleZone"
        profileIndex: -1
        alt: "Codex"
        width: strip.titleWidth
        Row {
            anchors.centerIn: parent
            spacing: 5
            ToolButton {
                visible: !!strip.info.icon
                width: 19; height: 20; padding: 0; focusPolicy: Qt.NoFocus
                icon.source: strip.info.icon || ""; icon.color: strip.ink
                icon.width: 18; icon.height: 18
                background: null
            }
            Type { height: 20; visible: !strip.info.icon; text: ">_"; font.bold: true }
            Type { height: 20; visible: strip.titleWidth >= 72; text: "Codex"; font.weight: Font.DemiBold }
            Type { height: 20; visible: strip.titleWidth > 80; text: "×" + (strip.info.total || 0); color: strip.muted }
        }
    }
    Repeater {
        model: strip.room>=23 ? strip.n : 0
        Zone {
            id: zone
            required property int index
            readonly property var dataRow: strip.profiles[index] || ({})
            readonly property string status: dataRow.status || "—"
            readonly property string aliasName: dataRow.alias || "CLI"
            readonly property bool running: !!dataRow.count
            readonly property color statusColor: strip.tone(dataRow.phase)
            objectName: "codexZone_" + index
            profileIndex: index
            x: strip.titleWidth + index*strip.zoneWidth
            width: strip.zoneWidth
            alt: aliasName + "  " + status + "  " + (dataRow.elapsed || "")
            Rectangle {
                height: 13; width: 1; x: 0; anchors.verticalCenter: parent.verticalCenter
                color: strip.muted; opacity: 0.34
            }
            Rectangle {
                id: dot
                objectName: "codexDot_" + zone.index
                width: 7; height: 7; radius: 4
                x: zone.width<54 ? (zone.width-7)/2 : 10
                anchors.verticalCenter: parent.verticalCenter
                color: zone.statusColor
                Rectangle {
                    anchors.centerIn: parent; width: 12; height: 12; radius: 6
                    visible: zone.running
                    color: zone.statusColor; opacity: 0.15
                }
            }
            Row {
                x: 24; height: parent.height
                spacing: zone.width>230 ? 8 : 5
                visible: zone.width>54
                Type {
                    id: nameLabel
                    height: parent.height
                    width: Math.max(0, Math.min(implicitWidth, zone.width - 34 - tail.width - parent.spacing))
                    text: zone.aliasName; font.weight: Font.DemiBold
                }
                Row {
                    id: tail
                    height: parent.height
                    spacing: parent.spacing
                    Type {
                        visible: strip.showModel && !!zone.dataRow.model && zone.status.length<9
                        text: zone.dataRow.model || ""; font.pixelSize: 11
                        height: parent.height; color: strip.muted
                    }
                    Type {
                        visible: zone.width>=134
                        width: Math.min(implicitWidth,zone.width>220?90:64)
                        text: zone.status; height: parent.height
                        font.pixelSize: 11
                        color: zone.dataRow.phase==="idle" ? strip.muted : strip.ink
                    }
                    Type {
                        visible: zone.width>195 && zone.running && !["overload","retry"].includes(zone.dataRow.phase)
                        text: zone.dataRow.elapsed || ""; height: parent.height
                        font.features: {"tnum": 1}
                    }
                    Type {
                        visible: zone.width>255 && zone.dataRow.weekly>=0
                        text: (strip.info.en ? "wk " : "周余 ") + (zone.dataRow.weekly || 0) + "%"
                        height: parent.height; color: strip.muted; font.pixelSize: 11
                    }
                }
            }
        }
    }
}
