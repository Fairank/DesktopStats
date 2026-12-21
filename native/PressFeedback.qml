import QtQuick

// Animate paint layers only. Layout, pointer hit zones and click timing stay fixed.
QtObject {
    required property Item targetButton
    property bool allowed: true
    readonly property bool animate: allowed && !!targetButton && targetButton.enabled && stats.motionEnabled === true
    readonly property bool pressed: animate && targetButton.down
    readonly property real factor: animate ? progress : 1
    property real progress: pressed ? 1 - Math.min(.035, 3 / Math.max(1, targetButton.width)) : 1
    Behavior on progress {
        id: motion
        enabled: animate
        // targetValue is set before Qt starts the transition. A separate
        // binding to pressed can still have the previous value at that point.
        readonly property bool shrinking: motion.targetValue < 1
        NumberAnimation {
            duration: motion.shrinking ? 75 : 310
            easing.type: motion.shrinking ? Easing.OutCubic : Easing.OutBack
            easing.overshoot: .95
        }
    }
}
