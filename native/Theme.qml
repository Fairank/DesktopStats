import QtQuick
QtObject {
    readonly property string presentation:typeof panelPresentation==="string"?panelPresentation:""
    readonly property bool minimal:presentation==="minimal"
    readonly property bool glass:presentation==="glass"
    readonly property bool studio:presentation==="studio"
    // A single native backdrop for the whole window. Reserve contrast at full transmission.
    readonly property real transmission: glass && typeof panelTransmission === "number" ? panelTransmission / 100 : 0
    readonly property color frostBase: dark ? "#171d29" : "#f7f9ff"
    readonly property color frostRail: dark ? "#111724" : "#f0f4fc"
    function coating(tint, amount) {
        return Qt.rgba(tint.r, tint.g, tint.b, translucentBackdrop ? 1 - amount * transmission : 1)
    }
    readonly property bool dark: studio || stats.theme === "dark"
    readonly property var materialReport: stats.material || ({})
    // Backend identity is not permission to paint a transparent surface.
    readonly property bool acrylic: materialReport.material === "desktop-acrylic"
    readonly property bool policyAllowed: !!materialReport.policy
        && materialReport.policy.state === "allowed"
        && (materialReport.coating_allowed === undefined || materialReport.coating_allowed === true)
    readonly property bool materialFallback: !!materialReport.fallback_reason
        || materialReport.ok === false
        || (materialReport.coating_translucent !== undefined && materialReport.coating_translucent !== true)
        || !["configured-unverified", "configured", "verified"].includes(materialReport.status)
    readonly property bool dwmConfigured: acrylic && materialReport.backdrop_result === 0
        && materialReport.backdrop_type === 3
    readonly property bool blurConfigured: materialReport.material === "system-blur"
        && materialReport.blur_configured === true
        && materialReport.coating_allowed === true
        && materialReport.coating_translucent === true && materialReport.ok === true
        && typeof materialReport.bool_result === "number"
        && Number.isInteger(materialReport.bool_result) && materialReport.bool_result !== 0
        && materialReport.bool_result >= -2147483648 && materialReport.bool_result <= 2147483647
    // This permits an alpha coating after a configured own-window request.
    // It never asserts that the native compositor's appearance was verified.
    readonly property bool translucentBackdrop: !minimal && !studio && policyAllowed && !materialFallback
        && (dwmConfigured || blurConfigured)
    readonly property string fontFamily: ({"zh-CN":"Microsoft YaHei UI", "zh-TW":"Microsoft JhengHei UI", "ja":"Yu Gothic UI", "ko":"Malgun Gothic"})[stats.language] || "Segoe UI Variable"
    readonly property bool motionAllowed: stats.motionEnabled === true
    readonly property int titleSize: 22
    readonly property int sectionSize: 14
    readonly property int bodySize: 13
    readonly property int captionSize: 12
    readonly property int metaSize: 11
    readonly property int controlHeight: 34
    readonly property int controlRadius: glass ? 9 : 8
    readonly property int dialogRadius: studio ? 14 : 18
    readonly property color scrim: dark ? "#85030713" : "#53162242"
    function wash(ink, strength) {
        return Qt.rgba(ink.r, ink.g, ink.b, strength * (dark ? 1.55 : 1))
    }
    readonly property color ink: translucentBackdrop ? (dark ? "#f5f6f8" : "#1f242b") :
        minimal ? (dark ? "#f3f3f1" : "#202323") : studio ? "#edf5f7" : (dark ? "#f5f6f8" : "#172132")
    readonly property color muted: translucentBackdrop ? (dark ? "#b8bdc7" : "#303945") :
        minimal ? (dark ? "#b1b5b4" : "#666c6b") : studio ? "#a1b2bf" : (dark ? "#b8c4d4" : "#515f73")
    // Neutral opaque surfaces are independent of the user's live glass palette.
    readonly property color secondary: minimal || studio ? muted : dark ? "#b6c2d2" : "#58677c"
    readonly property color panelLine: minimal ? (dark?"#3b3c3c":"#e5e7e6") : studio?"#2b3844":
        glass?(dark?"#20ffffff":"#12516a89"):dark ? "#374352" : "#dfe5ed"
    readonly property color soft: minimal ? (dark?"#292a2a":"#f6f7f6"):studio?"#141e27":glass?(dark?"#191f2d":"#f1f4fb"):dark ? "#1c2531" : "#f2f5f9"
    readonly property color activeRail: minimal ? (dark?"#383938":"#e8eae9"):studio?"#22343c":glass?(dark?"#303f63":"#dfe7ff"):dark ? "#2a3d56" : "#ffffff"
    readonly property color positive: dark ? "#61d8b6" : "#08765e"
    readonly property color chartBlue: minimal ? (dark?"#60cfb8":"#078574"):studio?"#50dbc3":dark ? "#92b6ff" : "#395fd5"
    readonly property color chartViolet: minimal ? (dark?"#98bcf6":"#507ac3"):studio?"#82acff":dark ? "#b4a2ff" : "#7955c9"
    readonly property color chartMint: minimal ? (dark?"#bca3ec":"#8767bb"):studio?"#f0b774":dark ? "#55cbb7" : "#008879"
    readonly property color danger: dark ? "#ffa6a6" : "#b63740"
    readonly property string numberFont: "Segoe UI Variable"
    readonly property int pageTitle: 24
    readonly property int panelRadius: studio ? 10 : glass ? 14 : 13
    readonly property color subtle: translucentBackdrop ? muted : dark ? "#a4aebc" : "#566478"
    readonly property color line: translucentBackdrop ? (dark ? "#1cffffff" : "#13000000") : (dark ? "#21ffffff" : "#171d324d")
    readonly property color controlBorder: minimal?(dark?"#464847":"#dfe2e1"):studio?"#354450":glass?(dark?"#37ffffff":"#24384559"):dark ? "#424e5d" : "#dce2ea"
    readonly property color hover: dark ? "#17ffffff" : "#0c000000"
    readonly property color pressed: dark ? "#24ffffff" : "#14000000"
    readonly property color disabledText: dark ? "#7e8998" : "#88929f"
    readonly property color accent: studio?"#73dfce":minimal?(dark?"#81dbc6":"#006f60"):glass?(dark?"#acc4ff":"#304fc0"):dark ? "#86b7ff" : "#285cd1"
    readonly property color accentFill: studio?"#087d71":minimal?(dark?"#127865":"#202625"):glass?"#405fd4":"#285cd1"
    readonly property color accentHover: studio||minimal&&dark?"#087164":minimal?"#363c3b":"#344fc2"
    readonly property color accentPressed: studio||minimal&&dark?"#086458":minimal?"#101716":"#2d43a9"
    readonly property color selection: minimal?(dark?"#293d38":"#e7f4ef"):studio?"#1a393a":glass?(dark?"#2c3c5c":"#eaf0ff"):dark ? "#293e5d" : "#e5edfd"
    readonly property color selectedLine: minimal?(dark?"#4a8679":"#96c6b9"):studio?"#439e95":dark ? "#7499e6" : "#96acee"
    readonly property color field: minimal?(dark?"#292b2a":"#ffffff"):studio?"#1d2833":glass?(dark?"#cf2f3641":"#cfffffff"):dark ? "#26303d" : "#ffffff"
    readonly property color group: minimal||studio||glass?card:dark ? "#222b37" : "#ffffff"
    readonly property color well: dark ? "#1f2329" : "#e9eef4"
    readonly property color segment: minimal?(dark?"#171818":"#f0f2f1"):studio?"#0e161f":glass?(dark?"#6e101621":"#14374660"):dark ? "#1d2127" : "#e7ecf3"
    readonly property color segmentSelected: minimal&&dark?"#393b3a":studio?"#29404c":dark ? "#424954" : "#ffffff"
    readonly property color tile: studio||minimal?field:dark ? "#26303d" : "#ffffff"
    readonly property color card: minimal?(dark?"#252726":"#ffffff"):studio?"#16212b":
        glass?(dark?Qt.rgba(.137,.167,.222,.97-.19*transmission):Qt.rgba(1,1,1,.98-.19*transmission)):dark ? "#222b37" : "#ffffff"
    readonly property color cardHover: minimal?(dark?"#303231":"#f6f8f7"):studio?"#1e2e39":dark ? "#293645" : "#f8fbff"
    readonly property color cardSelected: selection
    readonly property color cardTop: card
    readonly property color cardBottom: card
    readonly property color previewCanvas: dark ? "#232931" : "#e9eef4"
    readonly property color fallback: minimal?(dark?"#1e201f":"#ffffff"):studio?"#0e151e":
        glass?(dark?"#171d29":"#f1f4fa"):dark ? "#171e28" : "#f4f6f9"
    // The window is the one material plane; controls keep a stable reading fill.
    readonly property color windowTop: glass ? (translucentBackdrop ? coating(frostBase,dark?.26:.38) : fallback) : translucentBackdrop ? (dark ? "#d6242426" : "#a3ffffff") : fallback
    readonly property color windowBottom: windowTop
    // Match WUJI's chrome coating: 32% light / 72% dark; controls remain legible.
    readonly property color railTop: glass ? coating(frostRail,dark?.19:.28) : minimal?(dark?"#171918":"#f6f7f6"):studio?"#111b24":
        translucentBackdrop ? (dark ? "#b81e1e22" : "#52f4f6fa") : (dark ? "#1a1e28" : "#e8ecf3")
    readonly property color railBottom: railTop
    // Only sidebar reading groups receive this second surface; blank chrome
    // keeps WUJI's thin coating. Includes contrast headroom for hover/press.
    readonly property color railReading: translucentBackdrop && !glass ? (dark ? "#88000000" : "#90ffffff") : "transparent"
    readonly property color panelTop: group
    readonly property color panelBottom: group
    readonly property color fieldTop: field
    readonly property color fieldBottom: field
    readonly property color popupTop: studio?"#19232e":minimal&&dark?"#2b2d2c":dark ? "#222a3a" : "#ffffff"
    readonly property color popupBottom: popupTop
    readonly property color frostedPopupTop: translucentBackdrop ? (dark ? "#d12b3038" : "#e8ffffff") : popupTop
    readonly property color frostedPopupBottom: frostedPopupTop
    readonly property color glassEdgeTop: dark ? "#24ffffff" : "#66ffffff"
    readonly property color glassEdgeBottom: dark ? "#08ffffff" : "#18000000"
    function t(text) { return stats.texts[text] || text }
}
