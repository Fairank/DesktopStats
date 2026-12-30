import QtQuick
import QtQuick.Controls

ActionButton {
    id: button
    property bool compact: false
    readonly property bool en: stats.language === "en"
    readonly property var health: visible ? stats.healthState || ({}) : ({})
    readonly property bool pressure: !!health["protected"] || ["low", "critical"].includes(health.level)
    readonly property string status: {
        if (pressure) return en ? "Memory pressure" : "内存紧张"
        const names = en
            ? {ram:"Available RAM", commit:"Commit headroom", vram:"VRAM", cpu:"CPU temperature", gpu:"GPU temperature"}
            : {ram:"可用内存", commit:"提交余量", vram:"显存占用", cpu:"CPU 温度", gpu:"GPU 温度"}
        const active = (health.active || []).map(key => names[key]).filter(Boolean)
        return active.length ? (en ? "Alert · " : "预警 · ") + active.join(" / ") : ""
    }
    Theme { id: paletteTheme }
    text: en ? (compact ? "Protection" : "Protection & replay") : "保护与回放"
    implicitHeight: 34
    leftPadding: status ? 26 : 12
    Accessible.name: status ? text + " · " + status : text
    ToolTip.visible: hovered || visualFocus
    ToolTip.delay: 400
    ToolTip.text: (status ? status + "\n" : "") +
                  (en ? "Review recent incidents and manage alerts" : "查看最近事件，设置资源预警")
    Rectangle {
        visible: !!button.status; width:8; height:8; radius:4; x:11
        anchors.verticalCenter:parent.verticalCenter; color:paletteTheme.danger
    }
}
