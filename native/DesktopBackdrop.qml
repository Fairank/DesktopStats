import QtQuick

// A quiet reference surface for previewing transparency. The 16 px dot pattern
// stays fixed when the selected reading changes or a sensor sample arrives.
Rectangle {
    id:scene
    property bool night:false
    property real corner:12
    radius:corner
    gradient:Gradient {
        orientation:Gradient.Horizontal
        GradientStop {position:0;color:scene.night?"#273748":"#e5eef9"}
        GradientStop {position:1;color:scene.night?"#2b3844":"#e7f1f3"}
    }
    Image {
        anchors.fill:parent
        anchors.margins:6
        fillMode:Image.Tile
        opacity:scene.night?.17:.16
        source:"data:image/svg+xml;base64," + Qt.btoa(
            '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">'
            + '<circle cx="8" cy="8" r="0.85" fill="'+(scene.night?'#b2cfea':'#5c7a98')+'"/></svg>')
    }
}
