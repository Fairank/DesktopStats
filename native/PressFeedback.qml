import QtQuick

// Animate paint layers only. Layout, pointer hit zones and click timing stay fixed.
QtObject {
    required property Item targetButton
    property bool allowed: true
    property bool down: !!targetButton && targetButton.down
    readonly property bool animate: allowed && !!targetButton && targetButton.enabled && stats.motionEnabled === true
    readonly property bool pressed: animate && down
    readonly property real factor: animate ? progress : 1
    property real progress: pressed ? 1 - Math.min(.03, 4 / Math.max(1, targetButton.width)) : 1
    Behavior on progress {
        id: motion
        enabled: animate
        // targetValue is set before Qt starts the transition. A separate
        // binding to pressed can still have the previous value at that point.
        readonly property bool shrinking: motion.targetValue < 1
        NumberAnimation {
            // Short compression, one soft overshoot at ~205 ms, then settle.
            duration: motion.shrinking ? 75 : 450
            easing.type: Easing.BezierSpline
            easing.bezierCurve: motion.shrinking
                ? [.2,.7,.3,1,1,1]
                : [.055,0, .101,.278, .2,.70898,
                   .287,1.013, .38,1.0395, .455,1.0395,
                   .606,1.0395, .63,.9997, .86,.9997,
                   .92,.9997, .96,1, 1,1]
        }
    }
}
