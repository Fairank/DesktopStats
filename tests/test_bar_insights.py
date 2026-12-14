"""Local fixtures only. Never launch a CLI or move real program copies."""
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from backup_manager import inventory, recycle
from bar_insights import codex_text, local_status, power_text, retry_until
from history_store import HistoryStore
from sensors import next_sample_at
from top_bar_config import validate_top_bar


class InsightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)

    def test_config(self):
        self.assertFalse(validate_top_bar({})["ai_status"])
        self.assertTrue(validate_top_bar(dict(ai_status=True, power_summary=True))["power_summary"])
        with self.assertRaises(ValueError):
            validate_top_bar(dict(ai_status=1))

    def test_power_direction(self):
        state = dict(cpu_power=19, gpu_power=7, voltage=16.212, power_online=True,
                     battery_charge_watts=0, battery_discharge_watts=0, battery_watts=0)
        result = power_text(state)
        self.assertEqual(result["text"], "AC  16.21 V")
        self.assertIn("DC Power In   —",result["tip"])
        self.assertNotIn("26.0 W",result["tip"])
        self.assertIn("放电", power_text(dict(state, battery_discharge_watts=11))["text"])
        self.assertEqual(power_text(dict(state,dc_input_watts=52))["text"], "DC IN  52.0 W")

    def test_deadline(self):
        self.assertEqual(next_sample_at(13,1,13.08),14)
        self.assertEqual(next_sample_at(13,1,16.3),17)

    def test_turn_and_quota(self):
        retry = 'retrying response stream turn_id=abc request=Sampling retries=1 max_retries=5 delay=311.99s error_kind="server_overloaded"'
        self.assertEqual(retry_until(retry, "wrong", 10), 0)
        self.assertEqual(retry_until(retry.replace('server_overloaded','stream'),"abc",10),0)
        self.assertAlmostEqual(retry_until(retry,"abc",10),321.99)
        for db,script in (
            ("state_5", "create table threads(id,model,updated_at,archived);insert into threads values('t','gpt-6.3-astra',100,0);"),
            ("thread_history_1", "create table thread_turns(thread_id,turn_id,started_at,status,completed_at,final_agent_item_id,rollout_ordinal);insert into thread_turns values('t','abc',91,'inProgress',null,null,1);"),
            ("logs_2", "create table logs(id,thread_id,ts,ts_nanos,target,feedback_log_body);")):
            c=sqlite3.connect(self.path/(db+".sqlite"))
            c.executescript(script)
            if db=="logs_2":
                c.execute("insert into logs values(1,'t',100,0,'codex_core::responses_retry',?)",(retry,))
            c.commit()
            c.close()
        row=local_status(self.path,320)
        self.assertEqual(row["count"],1)
        info=codex_text([dict(row,email="test@example.org",weekly=0)],320)
        self.assertIn("过载 92s",info["text"])
        self.assertIn("0%",info["text"])
        self.assertNotIn("@",info["text"])
        self.assertEqual(local_status(self.path,500)["count"],0)
        c=sqlite3.connect(self.path/"thread_history_1.sqlite")
        c.execute("update thread_turns set status='completed',completed_at=104")
        c.commit()
        c.close()
        self.assertEqual(local_status(self.path,107)["count"],0)

    def test_exact_flush_and_reopen(self):
        stamp=[10000.]
        def open_db():
            return HistoryStore(self.path/"h.sqlite",flush_interval=5,
                                clock=lambda:stamp[0],wall_clock=lambda:stamp[0])
        store=open_db()
        query=lambda:store.query("net_download",scope="networks",device_id="n",points=600,end=10010)
        for sec in (0,1,2,4,5,6,7):
            stamp[0]=10000+sec+.15
            store.record(dict(time=stamp[0],networks={"n":{"net_download":7 if sec==6 else 0}}))
        self.assertEqual(store.status["write_transactions"],2)
        self.assertEqual(query()["summary"]["count"],7)
        store.close()
        store=open_db()
        try:
            result=query()
            self.assertEqual(result["summary"]["count"],7)
            self.assertEqual(result["summary"]["mean"],1)
            self.assertEqual(result["summary"]["latest_time"],10007.15)
            self.assertTrue(result["points"][-7]["gap"])
            self.assertEqual(result["points"][-6]["mean"],0)
            self.assertTrue(store.clear())
            self.assertEqual(query()["summary"]["count"],0)
        finally:
            store.close()

    def test_program_only_and_revalidate(self):
        for n in range(1,6):
            base=self.path/(f".DesktopStats.backup-preview{n}-before-preview{n+1}")
            (base/"source").mkdir(parents=True)
            (base/"_internal").mkdir()
            paths=["DesktopStats.exe","source/app.py","source/product_version.py","_internal/test.dll"]
            for name in paths:
                (base/name).write_text(f'VERSION = "0.26.0-preview.{n}"')
            (base/"install-manifest.json").write_text(json.dumps(paths))
        (base/"preferences.json").write_text("{}")
        keep,eligible,excluded=inventory(self.path)
        self.assertEqual(([v.version[-1] for v in keep],len(eligible),excluded),([4,3,2],1,1))
        (eligible[0].path/"extra.txt").write_text("user data")
        with patch("backup_manager.QFile.moveToTrash") as move:
            with self.assertRaises(ValueError):
                recycle(self.path,eligible)
            move.assert_not_called()
