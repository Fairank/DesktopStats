import QtQuick

// A still desktop sample for editor previews. No animation or live desktop capture.
Canvas {
    id: scene
    property bool night: false
    property real corner: 16
    onNightChanged: requestPaint()
    onCornerChanged: requestPaint()
    onVisibleChanged: if(visible) requestPaint()
    onPaint: {
        if(!visible || width<1 || height<1)return
        const ctx=getContext("2d"), w=width, h=height
        ctx.reset()
        const r=Math.min(corner,w/2,h/2)
        ctx.beginPath()
        ctx.roundedRect(0,0,w,h,r,r)
        ctx.clip()
        function fill(stops,x1,y1,x2,y2){
            const g=ctx.createLinearGradient(w*x1,h*y1,w*x2,h*y2)
            for(let i=0;i<stops.length;i++)g.addColorStop(i/(stops.length-1),stops[i])
            ctx.fillStyle=g
            ctx.fill()
        }
        ctx.beginPath();ctx.rect(0,0,w,h)
        fill(night?["#152148","#334987","#826999"]:["#8ac5ff","#b6d6ff","#e7defe","#ffdfd4"],.15,0,.82,.69)
        function sweep(y,curve,day,evening,start,end) {
            ctx.beginPath()
            ctx.moveTo(0,h*y)
            for(let i=0;i<curve.length;i+=6)
                ctx.bezierCurveTo(curve[i]*w,curve[i+1]*h,curve[i+2]*w,curve[i+3]*h,curve[i+4]*w,curve[i+5]*h)
            ctx.lineTo(w,h);ctx.lineTo(0,h);ctx.closePath()
            fill(night?evening:day,0,start,1,end)
        }
        if(w>h*3) {
            sweep(.4,[.27,1.52,.66,-.45,1,.34],
                ["#afc4ff","#eef2ff","#fcdce4"],["#315498","#5759a4","#947aa0"],.2,.7)
            sweep(.13,[.21,.15,.48,1.51,1,.55],
                ["#70a7ee","#b6caff","#baaff1"],["#193f82","#5265b5","#45387e"],.09,.89)
            sweep(.8,[.29,.31,.56,1.51,1,.76],
                ["#a9d8ff","#80aafa","#9299ed"],["#254f9a","#30408e","#473f94"],.7,1)
            return
        }
        sweep(.25,[.26,.66,.39,.06,.68,.26,.82,.35,.93,.29,1,.21],
            ["#ecf6ff","#efeaff","#ffd9da"],["#1b3277","#675aa4","#be829f"],.3,.4)
        sweep(.38,[.35,.02,.56,.95,1,.36],
            ["#aacbff","#9caffe","#e9d0ff","#ffe2d2"],["#162862","#3d4998","#9076c7"],.16,.66)
        sweep(.51,[.17,.31,.36,.41,.53,.56,.76,.77,.86,.57,1,.46],
            ["#9fbcff","#e9e9ff","#b8b0ff"],["#344889","#5854ac","#3d3d8c"],.51,.48)
        sweep(.62,[.29,.15,.39,1.02,1,.53],
            ["#658cf0","#94c7ff","#baadff","#907ce2"],["#204080","#2e56ac","#765aa7","#333264"],.24,.94)
        sweep(.48,[.13,.68,.25,.77,.44,.72,.69,.64,.84,.77,1,.63],
            ["#c6e8ff","#aac4ff","#777ee8"],["#3f6ed0","#29438d","#362961"],.49,.8)
        sweep(.66,[.2,.97,.51,.83,.73,.72,.85,.66,.93,.63,1,.66],
            ["#68adee","#477dec","#9897ef"],["#2352af","#182e6c","#494795"],.66,1)
        sweep(.98,[.32,.73,.65,1.15,1,.72],
            ["#c4e7ff","#839ffd","#525ad2"],["#4264ad","#203573","#151d4f"],.8,.88)
    }
}
