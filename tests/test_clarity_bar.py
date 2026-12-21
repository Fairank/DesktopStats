"""Display choices, grouped options and keyboard access on a private Qt surface."""

import unittest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from localization import LANGUAGES
from tests import test_workspace_ui as fixture


class ClarityBarTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    tearDown = fixture.IntegratedWorkspaceTests.tearDown
    item = fixture.IntegratedWorkspaceTests.item
    click = fixture.IntegratedWorkspaceTests.click
    resize = fixture.IntegratedWorkspaceTests.resize

    def setUp(self):
        fixture.IntegratedWorkspaceTests.setUp(self)
        self.ui.set_screen_inventory([
            dict(id=label, label=label, native_id=rf"\\.\DISPLAY{index}", primary=index == 2,
                 x=(index-2)*1920, y=0, width=1920, height=1080)
            for index, label in enumerate(("External", "TL140ADXP02-0"), 1)
        ])
        self.ui.change("language", "zh-CN")
        self.window.setProperty("page", 3)
        self.resize(1280, 640)
        self.click("topBarOptionsToggle")

    def box(self, name):
        item = self.item(name)
        self.assertTrue(item.isVisible(), name)
        return item.mapRectToScene(item.boundingRect())

    def test_display_titles_keep_hardware_in_secondary_text_and_edit_the_exact_screen(self):
        choice = self.item("screenLayoutChoice")
        self.assertEqual(choice.property("displayText"), "主显示器")
        self.assertEqual(choice.property("value"), r"\\.\DISPLAY2")
        self.assertLessEqual(choice.width(), 280)
        self.click("screenLayoutChoice")
        self.assertEqual(self.item("screenModel_1").property("text"), "TL140ADXP02-0")
        QTest.keyClick(self.window, Qt.Key_Home)
        QTest.keyClick(self.window, Qt.Key_Return)
        QTest.qWait(80)
        self.assertEqual(choice.property("displayText"), "显示器 1")
        self.click("screenLayoutEnabled")
        self.assertEqual(set(self.ui.draft["top_bar"]["screen_layouts"]), {r"\\.\DISPLAY1"})
        self.assertTrue(self.item("screenLayoutHeight").isVisible())
        self.save.assert_not_called()

    def test_settings_align_in_all_languages_and_stack_with_keyboard_reveal(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                self.ui.change("language", language)
                QTest.qWait(75)
                display = self.box("topBarDisplaySettings")
                motion, layout = self.box("topBarMotionSettings"), self.box("topBarLayoutSettings")
                self.assertEqual((display.left(), display.right()), (motion.left(), layout.right()))
                self.assertEqual((motion.top(), motion.bottom()), (layout.top(), layout.bottom()))
                self.assertAlmostEqual(layout.left()-motion.right(), 16, delta=1)
                self.assertLessEqual(layout.bottom(), self.box("topBarSettingsScroll").bottom()-12)
                self.assertAlmostEqual(self.box("barMotionMode").center().y(),
                                       self.box("topBarPreset_balanced").center().y(), delta=1)
        self.resize(720, 600)
        self.assertGreater(self.box("topBarLayoutSettings").top(), self.box("topBarMotionSettings").bottom())
        self.item("exportBarLayout").forceActiveFocus(Qt.TabFocusReason)
        QTest.qWait(80)
        self.assertTrue(self.box("topBarSettingsScroll").contains(self.box("exportBarLayout")))
        self.assertFalse(self.ui.scopeDirty["topbar"])


if __name__ == "__main__":
    unittest.main()
