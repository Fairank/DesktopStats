"""Panel appearance belongs to preferences, independent of desktop and bar skins."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import native_controller as controls
import stats_config as config
from appearance_preview import project_appearance, project_top_bar_appearance
from top_bar_config import top_bar_style
from workspace_scenarios import workspace


class PanelStyleTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(
            config,
            CONFIG=self.folder / "preferences.json",
            BACKUP=self.folder / "preferences.backup.json",
        ))
        self.ui = controls.Controller()
        self.addCleanup(self.ui.close)

    def test_previous_preferences_only_gain_the_default_style(self):
        previous = config.validate(dict(config.DEFAULT, theme="dark", skin="tint", refresh=0.75))
        previous["widgets"]["cpu"]["skin"] = "graphite"
        previous["top_bar"]["appearance"].update(follow_global=False, design="capsule")
        del previous["panel_style"]
        config.CONFIG.write_text(json.dumps(previous), encoding="utf-8")
        self.assertEqual(config.load(), dict(previous, panel_style="minimal"))
        self.assertEqual(json.loads(config.CONFIG.read_text(encoding="utf-8")), previous)

    def test_only_known_styles_are_accepted(self):
        for style in ("minimal", "studio", "glass"):
            with self.subTest(style=style):
                value = dict(config.DEFAULT, panel_style=style)
                self.assertEqual(config.validate(value), value)
        for invalid in ("", "dark", "Studio", False, None, {}, []):
            with self.subTest(style=invalid), self.assertRaises(ValueError):
                config.validate(dict(config.DEFAULT, panel_style=invalid))

    def test_qt_preview_undo_and_redo_leave_other_appearance_unchanged(self):
        ui = self.ui
        meta = ui.metaObject()
        prop = meta.property(meta.indexOfProperty("panelStyle"))
        self.assertEqual(bytes(prop.notifySignal().name()), b"draftChanged")
        self.assertEqual(ui.property("panelStyle"), "minimal")
        seen = []
        ui.draftChanged.connect(lambda: seen.append(ui.property("panelStyle")))
        ui.change("panel_style", "studio")
        self.assertEqual(ui.scopeDirty, dict(preferences=True, desktop=False, topbar=False))
        self.assertEqual(project_appearance(ui.saved, ui.draft, True), ui.saved)
        self.assertEqual(project_top_bar_appearance(ui.saved, ui.draft, True), top_bar_style(ui.saved))
        self.assertEqual(workspace(ui.draft), workspace(ui.saved))
        self.assertTrue(ui.undoDraft())
        self.assertTrue(ui.redoDraft())
        self.assertEqual(seen, ["studio", "minimal", "studio"])
        self.assertFalse(config.CONFIG.exists())

    def test_apply_and_revert_are_limited_to_their_own_scope(self):
        ui = self.ui
        ui.change("skin", "tint")
        ui.changeTopBarAppearance("design", "instrument")
        ui.change("panel_style", "glass")
        self.assertTrue(ui.applyPreferences())
        self.assertEqual(config.load(), dict(config.DEFAULT, panel_style="glass"))
        self.assertEqual(ui.scopeDirty, dict(desktop=True, topbar=True, preferences=False))
        ui.change("panel_style", "studio")
        self.assertTrue(ui.applyDesktop())
        self.assertTrue(ui.applyTopBar())
        self.assertEqual(config.load()["panel_style"], "glass")
        self.assertEqual(ui.panelStyle, "studio")
        self.assertTrue(ui.revertPreferencesDraft())
        self.assertEqual(ui.panelStyle, "glass")
        self.assertEqual(ui.saved["skin"], "tint")
        self.assertEqual(ui.saved["top_bar"]["appearance"]["design"], "instrument")
        self.assertFalse(ui.dirty)

    def test_export_import_reset_and_cancel_use_the_full_draft(self):
        ui = self.ui
        path = self.folder / "export.json"
        ui.change("panel_style", "studio")
        with patch.object(controls.QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            ui.exportSettings()
        self.assertTrue(ui.revertPreferencesDraft())
        ui.import_path(path)
        self.assertEqual(ui.panelStyle, "studio")
        self.assertTrue(ui.cancelReplacement())
        self.assertEqual(ui.panelStyle, "minimal")
        ui.import_path(path)
        self.assertTrue(ui.applyReplacement())
        ui.reset()
        self.assertEqual(ui.panelStyle, "minimal")
        self.assertTrue(ui.cancelReplacement())
        self.assertEqual(ui.panelStyle, "studio")
        ui.reset()
        self.assertTrue(ui.applyReplacement())
        self.assertEqual(config.load()["panel_style"], "minimal")
        self.assertEqual(json.loads(config.BACKUP.read_text("utf-8"))["panel_style"], "studio")
