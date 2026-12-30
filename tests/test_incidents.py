"""Synthetic rolling-window and process attribution checks, with no real process reads."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import incidents
from incidents import Recorder, event_detail, list_events, record_event
from process_snapshot import WindowsProcessSnapshot

BASE = 1800000000


def point(second):
    return dict(time=BASE+second, ram=3, commit=4, vram=73, gpu=65, cpu=80, ignored="secret")


class IncidentTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.scan = self.enterContext(patch("process_snapshot.WindowsProcessSnapshot"))
        self.scan.return_value.read.return_value = dict(rows=[
            dict(name=f"fixture/fake{n}.exe", private_bytes=n*1048576, memory_bytes=2**32//n)
            for n in range(1, 5)
        ])
        self.writer = Recorder(self.directory)

    def test_rolling_record_survives_restart_and_contains_only_whitelisted_values(self):
        rows = [point(i) for i in range(-35, 1)]
        self.writer.write(rows, True, False, [("alert", ["cpu"])])
        self.assertEqual(self.scan.call_count, 1)
        event, = list_events(self.directory)
        before = event_detail(self.directory, event["id"])
        self.assertEqual([row["mb"] for row in before["processes"]], [4, 3, 2])
        self.assertEqual(before["processes"][0]["name"], "fake4.exe")
        self.assertEqual(len(before["points"]), 31)
        recorder = Recorder(self.directory)
        for i in range(1, 42, 5):
            recorder.write([point(t) for t in range(max(1, i-29), i+1)], True, False, [])
        after = event_detail(self.directory, event["id"])
        self.assertEqual([p["offset"] for p in after["points"]], list(range(-30, 31)))
        self.assertNotIn("fixture", json.dumps(after))
        self.assertNotIn("secret", json.dumps(after))
        self.assertFalse(recorder.pending)

    def test_supervisor_uses_bounded_pre_crash_tail_and_never_exposes_raw_paths(self):
        self.writer.write([point(0)], True, False, [])
        key = record_event(self.directory, "crash", code=5, time=BASE+3, unknown="secret")
        detail = event_detail(self.directory, key)
        self.assertEqual(detail["code"], 5)
        self.assertEqual(detail["points"][0]["offset"], -3)
        self.assertEqual(len(detail["processes"]), 3)
        late = record_event(self.directory, "restarted", time=BASE+60)
        self.assertEqual(event_detail(self.directory, late), dict(code=None, points=[], processes=[]))
        self.assertEqual(event_detail(self.directory, "../preferences"), {})
        self.assertIsNone(record_event(self.directory, "invalid"))

    def test_late_hang_and_supervisor_restart_keep_their_context(self):
        self.writer.write([point(0)], True, False, [])
        hang = record_event(self.directory, "hang", time=BASE+48, seconds=45)
        detail = event_detail(self.directory, hang)
        self.assertEqual(detail["points"][0]["offset"], -3)
        self.assertEqual(len(detail["processes"]), 3)
        new_writer = Recorder(self.directory)
        new_writer.write([point(98)], True, False, [])
        restarted = record_event(self.directory, "restarted", time=BASE+102)
        new_writer.write([point(109)], True, False, [])
        self.assertEqual(event_detail(self.directory, restarted)["points"][-1]["offset"], 7)

    def test_pressure_skips_process_scan_and_disabled_logging_drops_transient_processes(self):
        self.writer.write([point(0)], True, False, [])
        self.writer.write([point(14)], True, True, [("pressure", ["ram"])])
        self.writer.write([point(15)], False, False, [("recovered", [])])
        self.assertEqual(self.scan.call_count, 1)
        last, first = list_events(self.directory)
        self.assertEqual(len(event_detail(self.directory, first["id"])["processes"]), 3)
        self.assertFalse(event_detail(self.directory, last["id"])["processes"])
        self.assertNotIn("fake", (self.directory / incidents.TAIL).read_text())

    def test_retention_does_not_touch_unrelated_files_and_tolerates_corruption(self):
        self.folder = self.directory / "incidents"
        self.folder.mkdir()
        note = self.folder / "notes.json"
        note.write_text("personal")
        for i in range(70):
            record_event(self.directory, "hang", time=BASE+i)
        events = list_events(self.directory)
        self.assertEqual(len(events), 64)
        self.assertEqual(events[-1]["time"], BASE+6)
        self.assertEqual(note.read_text(), "personal")
        (self.folder / (events[0]["id"] + ".json")).write_bytes(b"bad json")
        self.assertEqual(len(list_events(self.directory)), 63)
        self.assertFalse(event_detail(self.directory, events[0]["id"]))

    def test_private_snapshot_buffer_is_optional(self):
        import ctypes as c
        import struct

        reader = WindowsProcessSnapshot(private=True)
        reader.buffer = c.create_string_buffer(256)
        for offset, value in ((80, 4), (144, 250), (200, 2000)):
            struct.pack_into("<Q", reader.buffer, offset, value)
        row, = reader._decode(256)["rows"]
        self.assertEqual(row["private_bytes"], 2000)
        self.assertEqual(row["memory_bytes"], 250)
        reader.private = False
        self.assertNotIn("private_bytes", reader._decode(256)["rows"][0])

    def test_read_only_directory_does_not_break_supervision(self):
        with patch("incidents.write_json", side_effect=PermissionError):
            self.assertIsNone(record_event(self.directory, "crash"))
