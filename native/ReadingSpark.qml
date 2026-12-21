import QtQuick

// One draw per new sample. A small range never fills a whole card.
Canvas {
    id:spark
    required property var samples
    required property color tone
    required property real spanFloor
    Theme {id:ui}
    property bool filled:true
    readonly property var valid:samples.filter(n=>Number.isFinite(n))
    readonly property real low:valid.length?Math.min(...valid):0
    readonly property real high:valid.length?Math.max(...valid):0
    readonly property real span:Math.max(spanFloor,high-low)
    readonly property real base:Math.max(Math.min(0,low),low-(span-high+low)/2)
    function px(i){return 4+(width-10)*(samples.length<2?1:i/(samples.length-1))}
    function py(v){return height-5-(height-11)*(v-base)/span}
    onSamplesChanged:requestPaint()
    onToneChanged:requestPaint()
    onWidthChanged:requestPaint()
    onHeightChanged:requestPaint()
    onPaint:{
        const c=getContext("2d")
        c.clearRect(0,0,width,height)
        if(width<=10 || height<=8)return
        const points=samples || []
        if(filled && !ui.minimal){
            c.strokeStyle=ui.line;c.lineWidth=1
            for(let k=1;k<4;k++){
                let y=Math.round(height*k/4)+.5
                c.beginPath();c.moveTo(1,y);c.lineTo(width-1,y);c.stroke()
            }
        }
        if(!valid.length)return
        const fade=c.createLinearGradient(0,0,0,height)
        fade.addColorStop(0,Qt.rgba(tone.r,tone.g,tone.b,ui.dark?.31:.20))
        fade.addColorStop(1,Qt.rgba(tone.r,tone.g,tone.b,.012))
        c.lineCap="round";c.lineJoin="round"
        for(let i=0;i<points.length;i++){
            if(!Number.isFinite(points[i]))continue
            const first=i
            c.beginPath();c.moveTo(px(i),py(points[i]))
            while(i+1<points.length && Number.isFinite(points[i+1])){
                ++i
                c.lineTo(px(i),py(points[i]))
            }
            if(first===i) c.lineTo(px(i)+.2,py(points[i]))
            c.lineWidth=filled?2:1.7
            c.strokeStyle=tone;c.stroke()
            if(filled && i!==first){
                c.lineTo(px(i),height);c.lineTo(px(first),height)
                c.closePath();c.fillStyle=fade;c.fill()
            }
            if(i===points.length-1){
                c.beginPath();c.arc(px(i),py(points[i]),filled?3.6:2.6,0,Math.PI*2)
                c.fillStyle=tone;c.fill()
                c.strokeStyle=ui.card;c.lineWidth=1;c.stroke()
            }
        }
    }
}
