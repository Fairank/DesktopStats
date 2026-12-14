"""Fan-only composition contract. No native device or user profile in tests."""
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("DESKTOP_STATS_DATA", str(Path(__file__).resolve().parents[1] / "qa-private/fan/profile"))

from PySide6.QtCore import QObject, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import fan_compositor as fc

ROOT = Path(__file__).resolve().parents[1]


class FanCompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise RuntimeError("Requires offscreen QPA")

    def setUp(self):
        self.device = self.enterContext(patch.object(fc, "Device")).return_value
        self.target = self.enterContext(patch.object(fc, "Target"))
        self.target.side_effect = lambda dev, hwnd: Mock(device=dev)
        self.pool = fc.GraphicsPool()
        self.validate = Mock()
        self.spec = dict(x=12, y=3, size=18, ink="#ffffff", tone="#113355",
                         opacity=.67, trail=.24, speed=1.4)

    def host(self, window=None):
        if window is None:
            window = QQuickWindow()
            window.resize(180, 40)
            window.show()
        binding = SimpleNamespace(token=object(), hwnd=int(window.winId()))
        presenter = fc.FanPresenter(window, self.pool, binding, self.validate)
        self.addCleanup(window.close)
        self.addCleanup(presenter.close)
        return presenter

    def test_cached_art_is_transparent_and_premultiplied(self):
        args = (32, 0xff123456, 0xff226677, .75, .25)
        data = fc._bitmap(*args)
        self.assertIs(data, fc._bitmap(*args))
        self.assertEqual(len(data), 32*32*4)
        self.assertEqual(data[:4], b"\0"*4)
        self.assertGreater(max(data[3::4]), 128)
        self.assertTrue(all(max(data[i:i+3]) <= data[i+3] for i in range(0, len(data), 4)))

    def test_only_changed_state_is_committed(self):
        host = self.host()
        for _ in range(12):
            self.assertTrue(host.present(1, self.spec))
        self.validate.assert_called_once_with(host.binding.token)
        self.assertEqual(host.status(), dict(active=1, updates=1, uploads=1, fallback=""))
        self.assertTrue(host.present(1, dict(self.spec, speed=1.6)))
        self.assertTrue(host.present(1, dict(self.spec, speed=1.6, x=42)))
        self.assertEqual((host.updates, host.uploads), (3, 1))
        self.assertTrue(host.present(1, dict(self.spec, tone="#123456")))
        self.assertEqual((host.updates, host.uploads), (4, 2))
        self.assertFalse(host.present(1, dict(self.spec, x=-4)))
        self.assertEqual(self.pool.owners, 0)
        self.assertFalse(host.sprites)

    def test_last_visible_rotor_releases_shared_device(self):
        one, two = self.host(), self.host()
        self.assertIsNone(self.pool.device)
        for host in one, two:
            for key in 1, 2:
                self.assertTrue(host.present(key, self.spec))
        self.assertEqual(self.pool.owners, 2)
        one.close()
        one.close()
        two.remove(2)
        self.device.close.assert_not_called()
        two.remove(1)
        self.device.close.assert_called_once()
        self.assertIsNone(self.pool.device)

    def test_invalid_window_and_lost_device_are_recoverable(self):
        host = self.host()
        self.validate.side_effect = RuntimeError("retired window")
        self.assertFalse(host.present(1, self.spec))
        self.target.assert_not_called()
        self.validate.side_effect = None
        self.assertFalse(host.present(1, self.spec))
        host.reset()
        self.assertTrue(host.present(1, self.spec))
        self.device.comp.call.side_effect = OSError("reset")
        host.check()
        self.assertFalse(host.sprites)
        self.assertEqual(host.failure, "OSError")
        self.assertEqual(self.pool.owners, 0)

    def test_live_icon_clock_fallback_stop_drag_and_recovery(self):
        engine = QQmlEngine()
        errors = []
        engine.warnings.connect(lambda entries: errors.extend(e.toString() for e in entries))
        component = QQmlComponent(engine)
        component.setData(b'''import QtQuick
Window {
    width:180; height:40; property QtObject fanPresenter:null
    property bool dragHeld:false
    Item {
        x:20; y:2
        MetricIcon {objectName:"rotor";x:7;y:4;width:18;height:18;name:"fan"
            effect:"auto";motionEnabled:true;available:true
            hardwareState:({profile:"fan",available:true,spin:.66})}
    }
}''', QUrl.fromLocalFile(str(ROOT / "native" / "FanProof.qml")))
        self.assertTrue(component.isReady(), component.errorString())
        window = component.create()
        host = self.host(window)
        icon = window.findChild(QObject, "rotor")
        window.setProperty("fanPresenter", host)
        window.show()
        QTest.qWait(70)
        self.assertTrue(icon.property("nativeSpin"))
        self.assertIsNone(icon.property("clockSubscription"))
        self.assertEqual(next(iter(host.sprites.values())).location, (27, 6))
        self.assertEqual(host.updates, 1)
        window.setProperty("dragHeld", True)
        QTest.qWait(40)
        self.assertFalse(host.sprites)
        self.assertFalse(icon.property("nativeSpin"))
        window.setProperty("dragHeld", False)
        QTest.qWait(40)
        host._fallback(OSError("unavailable"))
        QTest.qWait(40)
        self.assertFalse(icon.property("nativeSpin"))
        self.assertTrue(icon.property("animationRunning"))
        host.reset()
        QTest.qWait(40)
        self.assertTrue(icon.property("nativeSpin"))
        icon.setProperty("motionEnabled", False)
        QTest.qWait(40)
        self.assertFalse(host.sprites)
        self.assertEqual(errors, [])
        host.close()
        window.close()
        self.doCleanups()


if __name__ == "__main__":
    unittest.main()
