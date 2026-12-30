"""Synthetic experiment dashboard checks. No sensor, process, network or file sources."""

import unittest
from pathlib import Path

from tests import test_workspace_ui as fixture
from PySide6.QtCore import QObject, Property, Signal, Slot, Qt, QUrl, qInstallMessageHandler
from PySide6.QtQml import QQmlEngine, QQmlComponent
from PySide6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[1]


class Backend(QObject):
    experimentsChanged = Signal()

    def __init__(self):
        super().__init__()
        self.lang, self.mode = "zh-CN", "light"
        self.calls = []
        self.reject = False
        self.data = dict(enabled=True, notify=True, reduce=True, sharing=False, reduced=True, interval=0, hosts=[
            dict(id="local", type="local", status="ready", name="本机", alias="", defaultName="本机", updated=1800000000,
                 gpus=[dict(name="NVIDIA GeForce RTX 4070", usage=85, temp=66, power=168, free=4.8, total=12)],
                 jobs=[dict(id="1", name="Transformers", kind="train", state="running", elapsed=1354,
                            eta=564, progress=70.6, current=706, total=1000)]),
            dict(id="worker-a", type="ssh", status="ready", name="compute-01", alias="", defaultName="compute-01", updated=1800000000,
                 gpus=[dict(name="NVIDIA RTX A6000", usage=96, temp=74, power=266, free=11.5, total=48)],
                 jobs=[dict(id="2", name="Evaluation", kind="eval", state="running", elapsed=5220,
                            eta=6830, progress=43.3, current=433, total=1000)]),
        ])

    @Property("QVariantMap", notify=experimentsChanged)
    def experimentState(self):
        local = self.data["hosts"][0] if self.data["hosts"] else None
        if local:
            local["defaultName"] = "This PC" if self.lang == "en" else "本机"
            local["name"] = local["alias"] or local["defaultName"]
        return self.data

    @Property("QVariantMap", constant=True)
    def material(self):
        return {}

    @Property(str, notify=experimentsChanged)
    def language(self):
        return self.lang

    @Property(str, notify=experimentsChanged)
    def theme(self):
        return self.mode

    @Property(bool, constant=True)
    def motionEnabled(self):
        return False

    @Slot(str, bool, result=bool)
    def setExperimentOption(self, key, value):
        if self.reject:
            return False
        self.data[key] = value
        self.experimentsChanged.emit()
        return True

    @Slot(int, result=bool)
    def setExperimentInterval(self, seconds):
        self.calls.append(("interval", seconds))
        if self.reject:
            return False
        self.data["interval"] = seconds
        self.experimentsChanged.emit()
        return True

    @Slot(str, str, result=bool)
    def renameExperimentSource(self, uid, name):
        self.calls.append(("rename", uid, name))
        if self.reject:
            return False
        host = next(item for item in self.data["hosts"] if item["id"] == uid)
        host.update(alias=name, name=name or host["defaultName"])
        self.experimentsChanged.emit()
        return True

    @Slot(str, str, result=bool)
    def addExperimentSource(self, key, value):
        self.calls.append((key, value))
        return True

    @Slot(str, result=bool)
    def removeExperimentSource(self, key):
        self.calls.append(("remove", key))
        return True

    @Slot()
    def refreshExperiments(self):
        self.calls.append(("refresh", ""))


class ExperimentPanelTests(unittest.TestCase):
    setUpClass = classmethod(fixture.IntegratedWorkspaceTests.setUpClass.__func__)
    click = fixture.IntegratedWorkspaceTests.click
    item = fixture.IntegratedWorkspaceTests.item

    def setUp(self):
        self.ui = Backend()
        self.messages = []
        self.previous = qInstallMessageHandler(lambda kind, context, text: self.messages.append(text))
        self.addCleanup(qInstallMessageHandler, self.previous)
        self.engine = QQmlEngine()
        self.engine.rootContext().setContextProperty("stats", self.ui)
        self.component = QQmlComponent(self.engine)
        self.component.setData(b"""
            import QtQuick
            import QtQuick.Controls
            Window {
                width: 1180; height: 760; color: "#e7edfa"
                readonly property string panelPresentation: "glass"
                function openPanel() { experiments.showPage() }
                ExperimentPanel { id: experiments }
            }
        """, QUrl.fromLocalFile(str(ROOT / "native/ExperimentTest.qml")))
        self.assertFalse(self.component.isError(), [x.toString() for x in self.component.errors()])
        self.window = self.component.create()
        self.assertIsNotNone(self.window, self.messages)
        self.window.show()
        self.window.openPanel()
        QTest.qWait(120)

    def tearDown(self):
        self.window.hide()
        self.window.destroy()
        for obj in (self.window, self.component, self.engine):
            obj.deleteLater()
        fixture.QCoreApplication.sendPostedEvents(None, fixture.QEvent.DeferredDelete)
        self.app.processEvents()
        self.assertFalse(self.messages, self.messages[:8])

    def update(self):
        self.ui.experimentsChanged.emit()
        QTest.qWait(80)

    def test_refresh_interval_and_failed_save(self):
        choice = self.item("experimentInterval")
        self.assertTrue(choice.property("hoverEnabled"))
        self.assertEqual(choice.property("displayText"), "自动")
        self.assertEqual(choice.property("count"), 7)
        self.assertFalse(self.ui.calls)
        self.click("experimentInterval")
        QTest.keyClick(self.window, Qt.Key_Down)
        QTest.keyClick(self.window, Qt.Key_Return)
        QTest.qWait(60)
        self.assertEqual(self.ui.calls, [("interval", 1)])
        self.assertEqual(choice.property("displayText"), "1 秒")
        self.assertTrue(self.item("experimentSwitch_reduce").property("checked"))
        self.ui.reject = True
        self.click("experimentInterval")
        QTest.keyClick(self.window, Qt.Key_End)
        QTest.keyClick(self.window, Qt.Key_Return)
        QTest.qWait(60)
        self.assertEqual(self.ui.calls[-1], ("interval", 60))
        self.assertEqual(choice.property("displayText"), "1 秒")
        self.assertTrue(self.item("experimentHint").isVisible())
        self.ui.reject = False
        self.click("experimentInterval")
        QTest.keyClick(self.window, Qt.Key_Home)
        QTest.keyClick(self.window, Qt.Key_Return)
        QTest.qWait(60)
        self.assertEqual(self.ui.calls[-1], ("interval", 0))
        self.assertEqual(choice.property("displayText"), "自动")
        self.assertFalse(self.item("experimentHint").isVisible())

    def test_refresh_interval_updates_with_state_on_compact_dark_page(self):
        self.window.resize(720, 600)
        self.ui.lang, self.ui.mode = "en", "dark"
        self.ui.data.update(interval=60)
        self.update()
        self.assertEqual(self.item("experimentInterval").property("displayText"), "60 s")
        self.assertFalse(self.item("experimentMode").property("truncated"))
        self.assertFalse(self.ui.calls)
        self.click("experimentsSources")
        self.click("experimentsMonitor")
        self.assertEqual(self.item("experimentInterval").property("displayText"), "60 s")
        self.click("refreshExperiments")
        self.assertEqual(self.ui.calls, [("refresh", "")])

    def test_remote_staleness_withholds_old_gpu_values_and_eta(self):
        self.assertEqual(self.item("freeVram_1").property("text"), "11.5 / 48 GiB")
        self.assertEqual(self.item("experimentEta_1").property("text"), "01:53:50")
        self.assertTrue(self.item("deviceUpdate_1").isVisible())
        self.assertEqual(len(self.item("deviceUpdate_1").property("text")), 8)
        self.ui.data["hosts"][1]["status"] = "stale"
        self.update()
        self.assertFalse(self.item("deviceUpdate_1").isVisible())
        self.assertEqual(self.item("freeVram_1").property("text"), "—")
        self.assertEqual(self.item("experimentEta_1").property("text"), "—")
        self.click("refreshExperiments")
        self.assertIn(("refresh", ""), self.ui.calls)
        self.ui.data.update(protected=True)
        self.update()
        self.assertFalse(self.item("refreshExperiments").isEnabled())
        self.assertEqual(self.item("freeVram_0").property("text"), "—")
        self.assertIn("内存", self.item("experimentMode").property("text"))

    def test_rename_local_and_remote_drafts_survive_refresh(self):
        self.window.resize(720, 600)
        self.update()
        self.click("experimentsSources")
        self.click("experimentRename_local")
        field = self.item("experimentName_local")
        self.assertTrue(field.hasActiveFocus())
        self.assertEqual(field.property("maximumLength"), 32)
        field.setProperty("text", "  训练机  ")
        self.ui.data["hosts"][0]["updated"] += 1
        self.update()
        self.assertEqual(field.property("text"), "  训练机  ")
        QTest.keyClick(self.window, Qt.Key_Return)
        QTest.qWait(50)
        self.assertEqual(self.ui.calls, [("rename", "local", "训练机")])
        self.click("experimentRename_worker-a")
        field = self.item("experimentName_worker-a")
        self.assertEqual(field.property("placeholderText"), "compute-01")
        field.setProperty("text", "GPU 实验室")
        self.click("experimentRename_worker-a")
        self.assertEqual(self.ui.calls[-1], ("rename", "worker-a", "GPU 实验室"))
        self.assertEqual(self.ui.data["hosts"][1]["defaultName"], "compute-01")
        self.click("experimentsMonitor")
        self.assertEqual(self.item("deviceName_0").property("text"), "训练机")
        self.assertEqual(self.item("deviceName_1").property("text"), "GPU 实验室")
        self.click("experimentsSources")
        self.click("experimentRename_worker-a")
        self.assertEqual(self.item("experimentName_worker-a").property("text"), "GPU 实验室")
        self.item("experimentName_worker-a").setProperty("text", "")
        self.click("experimentRename_worker-a")
        self.assertEqual(self.ui.calls[-1], ("rename", "worker-a", ""))
        self.assertEqual(self.item("experimentSourceTitle_worker-a").property("text"), "compute-01")

    def test_rename_rejection_preserves_draft_and_escape_cancels(self):
        self.ui.lang, self.ui.mode = "en", "dark"
        self.update()
        self.click("experimentsSources")
        self.click("experimentRename_worker-a")
        field = self.item("experimentName_worker-a")
        field.setProperty("text", "Compute node")
        self.ui.reject = True
        self.click("experimentRename_worker-a")
        self.assertTrue(field.isVisible())
        self.assertTrue(field.hasActiveFocus())
        self.assertTrue(self.item("experimentHint").isVisible())
        self.assertEqual(field.property("text"), "Compute node")
        QTest.keyClick(self.window, Qt.Key_Escape)
        QTest.qWait(60)
        self.assertEqual(self.ui.calls, [("rename", "worker-a", "Compute node")])
        self.assertTrue(self.item("experimentSourceTitle_worker-a").isVisible())
        self.assertFalse(self.item("experimentHint").isVisible())
        self.click("experimentRename_worker-a")
        self.assertEqual(field.property("text"), "")
        self.click("experimentCancel_worker-a")
        self.assertEqual(len(self.ui.calls), 1)

    def test_file_and_snapshot_names_use_source_identity(self):
        self.ui.data["hosts"] = self.ui.data["hosts"][:1] + [
            dict(id=uid, type=kind, name="run", defaultName="run", alias="", status="waiting")
            for uid, kind in (("logs", "log"), ("device", "snapshot"))
        ]
        self.update()
        self.click("experimentsSources")
        for uid, label in (("logs", "训练进度"), ("device", "设备快照 A")):
            self.click("experimentRename_"+uid)
            self.item("experimentName_"+uid).setProperty("text", label)
            self.click("experimentRename_"+uid)
            self.assertEqual(self.ui.calls[-1], ("rename", uid, label))
            self.assertEqual(self.item("experimentSourceTitle_"+uid).property("text"), label)
        self.click("experimentsMonitor")
        self.assertEqual(self.item("deviceName_1").property("text"), "设备快照 A")

    def test_sources_are_explicit_and_ssh_config_is_optional(self):
        self.click("experimentsSources")
        self.assertFalse(self.ui.calls)
        self.click("addExperimentLog")
        self.click("addExperimentSnapshot")
        self.assertFalse(self.item("addExperimentSsh").isEnabled())
        for alias in ("10.0.0.1", "name@server", "--help", "alias command"):
            self.item("experimentAlias").setProperty("text", alias)
            self.assertFalse(self.item("addExperimentSsh").isEnabled(), alias)
        self.item("experimentAlias").setProperty("text", "compute-02")
        for path in ("relative.json", "/runs/../progress.json", "/runs/log.txt"):
            self.item("experimentRemotePath").setProperty("text", path)
            self.assertFalse(self.item("addExperimentSshConfig").isEnabled(), path)
        self.item("experimentRemotePath").setProperty("text", "/lab/progress.json")
        self.click("addExperimentSsh")
        self.item("experimentAlias").setProperty("text", "lab")
        self.click("addExperimentSshConfig")
        self.item("experimentAlias").setProperty("text", "worker-03")
        self.item("experimentRemotePath").setProperty("text", r"D:\test run\progress.json")
        self.click("addExperimentSshConfig")
        self.click("experimentRemove_0")
        self.click("experimentShare")
        self.ui.data.update(sharing=True, sharePath="snapshot.json")
        self.update()
        self.click("experimentShare")
        self.assertEqual(self.ui.calls, [
            ("log", ""), ("snapshot", ""), ("ssh", "compute-02 /lab/progress.json"),
            ("ssh-file", "lab"), ("ssh-file", "worker-03 D:/test run/progress.json"),
            ("remove", "worker-a"), ("share", ""), ("remove", "share")
        ])

    def test_missing_progress_and_disabled_monitoring_on_compact_dark_page(self):
        self.window.resize(720, 600)
        self.ui.lang, self.ui.mode = "en", "dark"
        self.ui.data["hosts"][0]["jobs"][0].update(progress=None, eta=None, current=None)
        self.update()
        self.assertEqual(self.item("experimentProgress_0").property("text"), "—")
        for name in ("deviceName_0", "freeVram_0", "experimentEta_1", "experimentTask_1"):
            self.assertFalse(self.item(name).property("truncated"), name)
        self.click("experimentSwitch_reduce")
        self.assertFalse(self.ui.data["reduce"])
        self.ui.reject = True
        self.click("experimentSwitch_notify")
        self.assertTrue(self.item("experimentSwitch_notify").property("checked"))
        self.assertTrue(self.item("experimentHint").isVisible())
        self.ui.reject = False
        self.ui.data.update(hosts=[], error="")
        self.update()
        self.click("experimentSwitch_enabled")
        self.assertEqual(self.item("experimentEmpty").property("text"), "Monitoring paused")
        self.click("experimentManageSources")
        self.click("addExperimentLog")
        QTest.keyClick(self.window, Qt.Key_Escape)
        QTest.qWait(50)
        self.assertTrue(self.window.isVisible())
