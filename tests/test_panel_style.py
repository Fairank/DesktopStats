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

    def test_previous_preferences_only_gain_missing_defaults(self):
        previous = config.validate(dict(config.DEFAULT, theme="dark", skin="tint", refresh=0.75))
        previous["widgets"]["cpu"]["skin"] = "graphite"
        previous["top_bar"]["appearance"].update(follow_global=False, design="capsule")
        for field in ("panel_style", "panel_grain", "panel_transmission"):
            del previous[field]
        for style in (None, "minimal", "studio", "glass"):
            with self.subTest(style=style):
                old = dict(previous, panel_style=style) if style else previous
                config.CONFIG.write_text(json.dumps(old), encoding="utf-8")
                expected = dict(old, panel_style=style or "glass", panel_grain=22,
                                panel_transmission=55)
                self.assertEqual(config.load(), expected)
                self.assertEqual(json.loads(config.CONFIG.read_text("utf-8")), old)

    def test_only_known_styles_are_accepted(self):
        for style in ("minimal", "studio", "glass"):
            with self.subTest(style=style):
                value = dict(config.DEFAULT, panel_style=style)
                self.assertEqual(config.validate(value), value)
        for invalid in ("", "dark", "Studio", False, None, {}, []):
            with self.subTest(style=invalid), self.assertRaises(ValueError):
                config.validate(dict(config.DEFAULT, panel_style=invalid))

    def test_only_integer_percentages_are_accepted_in_saved_settings(self):
        for field in ("panel_grain", "panel_transmission"):
            for percent in (0, 1, 99, 100):
                with self.subTest(field=field, value=percent):
                    self.assertEqual(config.validate({field: percent})[field], percent)
            for invalid in (-1, 101, True, 0.5, 22.0, "55", None, {}, []):
                with self.subTest(field=field, value=invalid), self.assertRaises(ValueError):
                    config.validate({field: invalid})

    def test_qt_preview_undo_and_redo_leave_other_appearance_unchanged(self):
        ui = self.ui
        meta = ui.metaObject()
        prop = meta.property(meta.indexOfProperty("panelStyle"))
        self.assertEqual(bytes(prop.notifySignal().name()), b"draftChanged")
        self.assertEqual(ui.property("panelStyle"), "glass")
        seen = []
        ui.draftChanged.connect(lambda: seen.append(ui.property("panelStyle")))
        ui.change("panel_style", "studio")
        self.assertTrue(ui.undoDraft())
        self.assertTrue(ui.redoDraft())
        self.assertEqual(seen, ["studio", "glass", "studio"])
        ui.change("panel_grain", 67)
        ui.change("panel_transmission", 24)
        self.assertEqual(ui.scopeDirty, dict(preferences=True, desktop=False, topbar=False))
        self.assertEqual(project_appearance(ui.saved, ui.draft, True), ui.saved)
        self.assertEqual(project_top_bar_appearance(ui.saved, ui.draft, True), top_bar_style(ui.saved))
        self.assertEqual(workspace(ui.draft), workspace(ui.saved))
        self.assertFalse(config.CONFIG.exists())

    def test_continuous_slider_edits_merge_per_field(self):
        ui = self.ui
        with patch.object(controls.time, "monotonic", side_effect=[1, 1.3, 1.9, 2, 2.5]):
            for value in (36.0, 54.0, 80.0):
                ui.change("panel_grain", value)
            for value in (18.0, 5.0):
                ui.change("panel_transmission", value)
        changed = dict(config.DEFAULT, panel_grain=80, panel_transmission=5)
        self.assertEqual(ui.draft, changed)
        self.assertIs(type(ui.draft["panel_grain"]), int)
        self.assertIs(type(ui.draft["panel_transmission"]), int)
        self.assertTrue(ui.undoDraft())
        self.assertEqual(ui.draft, dict(config.DEFAULT, panel_grain=80))
        self.assertTrue(ui.undoDraft())
        self.assertEqual(ui.draft, config.DEFAULT)
        self.assertFalse(ui.canUndoDraft)
        self.assertTrue(ui.redoDraft())
        self.assertTrue(ui.redoDraft())
        self.assertEqual(ui.draft, changed)
        self.assertFalse(config.CONFIG.exists())

    def test_apply_and_revert_are_limited_to_their_own_scope(self):
        ui = self.ui
        ui.change("skin", "tint")
        ui.changeTopBarAppearance("design", "instrument")
        ui.change("panel_style", "minimal")
        ui.change("panel_grain", 0)
        ui.change("panel_transmission", 100)
        self.assertTrue(ui.applyPreferences())
        saved = dict(config.DEFAULT, panel_style="minimal", panel_grain=0, panel_transmission=100)
        self.assertEqual(config.load(), saved)
        self.assertEqual(ui.scopeDirty, dict(desktop=True, topbar=True, preferences=False))
        ui.change("panel_style", "studio")
        ui.change("panel_grain", 73)
        ui.change("panel_transmission", 26)
        self.assertTrue(ui.applyDesktop())
        self.assertTrue(ui.applyTopBar())
        self.assertEqual(ui.panelStyle, "studio")
        self.assertTrue(ui.revertPreferencesDraft())
        self.assertEqual(ui.panelStyle, "minimal")
        self.assertEqual(ui.draft["panel_grain"], 0)
        self.assertEqual(ui.draft["panel_transmission"], 100)
        self.assertEqual(ui.saved["skin"], "tint")
        self.assertEqual(ui.saved["top_bar"]["appearance"]["design"], "instrument")
        self.assertFalse(ui.dirty)

    def test_export_import_reset_and_cancel_use_the_full_draft(self):
        ui = self.ui
        path = self.folder / "export.json"
        ui.change("panel_style", "studio")
        ui.change("panel_grain", 76)
        ui.change("panel_transmission", 0)
        exported = dict(config.DEFAULT, panel_style="studio", panel_grain=76, panel_transmission=0)
        with patch.object(controls.QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            ui.exportSettings()
        self.assertTrue(ui.revertPreferencesDraft())
        ui.import_path(path)
        self.assertEqual(ui.draft, exported)
        self.assertTrue(ui.cancelReplacement())
        self.assertEqual(ui.draft, config.DEFAULT)
        ui.import_path(path)
        self.assertTrue(ui.applyReplacement())
        ui.reset()
        self.assertEqual(ui.draft, config.DEFAULT)
        self.assertTrue(ui.cancelReplacement())
        self.assertEqual(ui.draft, exported)
        ui.reset()
        self.assertTrue(ui.applyReplacement())
        self.assertEqual(config.load(), config.DEFAULT)
        self.assertEqual(json.loads(config.BACKUP.read_text("utf-8")), exported)
