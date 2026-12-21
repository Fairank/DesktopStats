"""Check native panel materials and preference gestures in a private Qt window."""

import unittest

from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from tests import test_workspace_ui as fixture


class FrostPreferencesTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    setUp = fixture.IntegratedWorkspaceTests.setUp
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    click = fixture.IntegratedWorkspaceTests.click
    item = fixture.IntegratedWorkspaceTests.item
    resize = fixture.IntegratedWorkspaceTests.resize

    def enable_material(self):
        self.ui.set_material(dict(
            material="desktop-acrylic", status="configured-unverified",
            policy={"state": "allowed"}, backdrop_result=0, backdrop_type=3,
        ))

    def test_only_panel_backdrop_modulates_alpha_and_has_real_grain(self):
        self.click("nav_1")
        self.enable_material()
        self.ui.change("panel_grain", 0)
        layer = self.item("panelGrainLayer")
        self.assertFalse(layer.isVisible())
        alphas = []
        for value in (0, 55, 100):
            self.ui.change("panel_transmission", value)
            QTest.qWait(55)
            alphas.append(self.window.grabWindow().pixelColor(222, 151).alpha())
        self.assertEqual(alphas[0], 255)
        self.assertGreater(alphas[0], alphas[1])
        self.assertGreater(alphas[1], alphas[2])
        self.assertGreater(alphas[2], 150)
        self.ui.set_material(dict(material="solid", status="fallback"))
        QTest.qWait(55)
        self.assertEqual(self.window.grabWindow().pixelColor(222, 151).alpha(), 255)

        def patch():
            image = self.window.grabWindow()
            return {image.pixelColor(222, y).rgb() for y in range(100, 256)}

        self.assertEqual(len(patch()), 1)
        self.ui.change("panel_grain", 100)
        QTest.qWait(90)
        self.assertTrue(layer.isVisible())
        self.assertGreater(len(patch()), 12)
        self.click("panelStyle_minimal")
        self.assertFalse(layer.isVisible())
        self.assertFalse(self.item("panelTransmissionSlider").isVisible())
        self.save.assert_not_called()

    def test_drag_previews_without_saving_then_undo_reverts_the_gesture(self):
        self.click("nav_1")
        for prop, key, default in (("panelGrain", "panel_grain", 22),
                                   ("panelTransmission", "panel_transmission", 55)):
            slider = self.item(prop + "Slider")

            def point(fraction):
                return slider.mapToScene(QPointF(8+(slider.width()-16)*fraction, slider.height()/2)).toPoint()

            QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, point(default/100))
            for fraction in (.63, .72, .88):
                QTest.mouseMove(self.window, point(fraction))
                QTest.qWait(20)
            self.assertAlmostEqual(self.window.property(prop), 88, delta=1)
            self.assertEqual(self.ui.draft[key], default)
            QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, point(.88))
            QTest.qWait(50)
            self.assertAlmostEqual(self.ui.draft[key], 88, delta=1)
            self.assertEqual(self.ui.saved[key], default)
            self.assertTrue(self.ui.undoDraft())
            self.assertEqual(self.window.property(prop), default)
            self.assertAlmostEqual(slider.property("value"), default)
        self.save.assert_not_called()

    def test_keyboard_and_compact_controls(self):
        self.click("nav_1")
        self.resize(720, 600)
        for language in ("en", "zh-CN"):
            self.ui.change("language", language)
            QTest.qWait(90)
            footer = self.item("applyButton")
            footer_y = footer.mapToScene(footer.boundingRect().topLeft()).y()
            for action in ("importSettingsButton", "exportSettingsButton", "resetSettingsButton"):
                item = self.item(action)
                self.assertLess(item.mapToScene(item.boundingRect().bottomRight()).y(), footer_y - 14)
        for name in ("panelGrainSlider", "panelTransmissionSlider"):
            slider = self.item(name)
            self.assertGreater(slider.width(), 150)
            slider.forceActiveFocus()
            for key, expected in ((Qt.Key_End, 100), (Qt.Key_Home, 0), (Qt.Key_Right, 1)):
                QTest.keyClick(self.window, key)
                QTest.qWait(25)
                self.assertEqual(self.window.property(name.removesuffix("Slider")), expected)
        self.click("applyButton")
        self.assertEqual(self.ui.saved["panel_grain"], 1)
        self.assertEqual(self.ui.saved["panel_transmission"], 1)
        self.assertFalse(self.ui.dirty)
