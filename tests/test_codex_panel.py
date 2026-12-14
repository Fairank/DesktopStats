"""Only generated activity metadata, no user accounts or clipboard writes."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_top_bar_runtime as fixture
from bar_insights import Insights
from codex_activity import local_status, project, support_text, job_key, _retry


def example(now):
    jobs=[dict(thread="session-abc",turn="a4",client="CLI",model="gpt-6.3-astra",
               start=now-120,activity=now-3,effort="max",tools=7,replies=1,event="commandExecution",
               pending=True,version="0.177.4"),
          dict(thread="session-def",turn="a3",client="Desktop",model="gpt-6.2",
               start=now-240,activity=now-8,effort="high",tools=3,replies=2)]
    return [dict(ok=True,count=2,weekly=0,weekly_reset=now+90,email="one@example.org",
                 plan="PRO",checked=now-18,jobs=jobs,outcomes=["completed","failed","interrupted"]),
            dict(ok=True,count=0,email="two@example.org",plan="PRO",jobs=[])]


class ActivityTests(unittest.TestCase):
    def test_metadata_pending_after_intermediate_output_and_closed(self):
        with TemporaryDirectory() as d:
            home=Path(d)
            state=sqlite3.connect(home/"state_5.sqlite")
            state.executescript("""
                CREATE TABLE threads(id,model,updated_at,archived,originator,reasoning_effort,cli_version,tokens_used);
                INSERT INTO threads VALUES ('one','gpt-test',199,0,'codex-tui','max','1.2',42);
                INSERT INTO threads VALUES ('two','gpt-test',198,0,'Codex Desktop','high','1.2',39);
                INSERT INTO threads VALUES ('old','gpt-test',1,0,'Dot','low','1.2',39);
            """)
            state.close()
            db=sqlite3.connect(home/"thread_history_1.sqlite")
            db.executescript("""
                CREATE TABLE thread_turns(thread_id,turn_id,started_at,completed_at,status,rollout_ordinal,final_agent_item_id,duration_ms);
                INSERT INTO thread_turns VALUES('old','0',1,NULL,'inProgress',1,NULL,NULL);
                INSERT INTO thread_turns VALUES('one','a',125,165,'completed',1,'done',40000);
                INSERT INTO thread_turns VALUES('one','b',176,NULL,'inProgress',2,'partial',NULL);
                INSERT INTO thread_turns VALUES('two','c',175,NULL,'inProgress',1,'partial',NULL);
                CREATE TABLE thread_items(thread_id,turn_id,rollout_ordinal,item_type,started_at_ms,completed_at_ms,created_at_ms);
                INSERT INTO thread_items VALUES('one','b',1,'agentMessage',176000,180000,176000);
                INSERT INTO thread_items VALUES('one','b',2,'fileChange',190000,NULL,190000);
            """)
            result=local_status(home,200)
            self.assertEqual(result["count"],2)
            self.assertEqual(result["median"],40)
            self.assertEqual({j["client"] for j in result["jobs"]},{"CLI","Desktop"})
            self.assertEqual(result["jobs"][0]["tools"],1)
            self.assertEqual(result["jobs"][0]["replies"],1)
            self.assertEqual(project([result],200)["accounts"][0]["jobs"][0]["status"],"修改文件")
            db.execute("UPDATE thread_turns SET status='completed',completed_at=201 WHERE turn_id='b'")
            db.commit()
            db.close()
            self.assertEqual(local_status(home,203)["count"],1)
            self.assertEqual(local_status(home,410)["count"],0)

    def test_limits_retry_and_no_guess(self):
        rows=example(500)
        dashboard=project(rows,500)
        self.assertEqual(dashboard["accounts"][0]["weekly"],0)
        self.assertEqual(dashboard["accounts"][1]["weekly"],-1)
        retry=_retry('retrying response stream turn_id=a4 request=Sampling retries=2 max_retries=5 delay=31500ms error_kind="server_overloaded"',"a4",500)
        rows[0]["jobs"][0].update(retry=retry["until"],reason=retry["reason"],attempt=2,maximum=5)
        job=project(rows,510)["accounts"][0]["jobs"][0]
        self.assertEqual(job["status"],"服务过载 22s")
        self.assertIn("2/5",job["lastEvent"])
        self.assertNotEqual(project(rows,532)["accounts"][0]["phase"],"overload")
        self.assertEqual(project(rows,550)["accounts"][0]["phase"],"quiet")

    def test_support_is_explicit_and_bound_to_turn(self):
        rows=example(500)
        service=Insights(None)
        service._rows=rows
        job=rows[0]["jobs"][0]
        job.update(command="PRIVATE",title="PRIVATE",text="PRIVATE")
        key=job_key(job)
        self.assertNotIn("PRIVATE",support_text(rows[0],job,500))
        with patch("PySide6.QtGui.QGuiApplication.clipboard") as cb:
            self.assertTrue(service.copySession(0,key,False))
            cb.return_value.setText.assert_called_once_with("session-abc")
            cb.reset_mock()
            job["turn"]="other"
            self.assertFalse(service.copySession(0,key,True))
            cb.assert_not_called()


class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.QmlTopBarTests.setUpClass()

    def setUp(self):
        self.engine=fixture.QQmlEngine()
        self.warnings=[]
        self.engine.warnings.connect(lambda notes:self.warnings.extend(v.toString() for v in notes))
        self.screen=fixture.Screen("DISPLAY1",fixture.PixelRect(0,0,1680,980))
        self.controller=fixture.Controller()
        svc=Insights(self.controller)
        self.controller.insights=svc
        self.now=time.time()
        svc._rows=example(self.now)
        svc._value=dict(power={},ai=dict(project(svc._rows,self.now),enabled=True,checking=False))
        self.runtime=SimpleNamespace(app=fixture.Application([self.screen]),controller=self.controller,
                                     headless=True,show_settings=lambda _: None,engine=self.engine)
        self.manager=fixture.TopBarManager(self.runtime,adapter=fixture.QmlAdapter())
        conf=fixture.config()
        conf['top_bar']['ai_status']=True
        self.manager.apply(conf)
        self.window=self.manager.hosts["DISPLAY1"].window
        fixture.QTest.qWait(60)

    def tearDown(self):
        self.manager.close()
        fixture.QTest.qWait(20)
        self.assertEqual(self.warnings,[])

    def find(self,window,name):
        obj=fixture.QmlTopBarTests.visual(window,name)
        self.assertIsNotNone(obj,name)
        return obj

    def point(self,window,name):
        obj=self.find(window,name)
        return obj.mapToScene(fixture.QPointF(obj.width()/2,obj.height()/2)).toPoint()

    def click(self,window,name):
        fixture.QTest.mouseClick(window,fixture.Qt.LeftButton,fixture.Qt.NoModifier,self.point(window,name))
        fixture.QTest.qWait(70)

    def test_one_clock_drives_strip_and_hover_without_new_hardware_or_io(self):
        import threading
        svc=self.controller.insights
        self.manager._show_panel(self.manager.hosts["DISPLAY1"],"__codex_0__",True)
        fixture.QTest.qWait(75)
        zone=self.find(self.window,"codexZone_0")
        label=self.find(self.manager._panel["window"],"codexDuration")
        svc._stop=threading.Event()
        self.addCleanup(svc.close)
        rows=example(500)
        rows[0]["jobs"][0].update(retry=504,reason="retry")
        with patch("bar_insights.time.time",return_value=500.25) as wall, \
                patch("bar_insights.local_status") as read, \
                patch("bar_insights.account_status") as quota:
            svc._accept(svc._generation,(rows,False))
            self.assertTrue(svc._clock.isActive())
            self.assertEqual(svc._clock.interval(),750)
            for stamp,elapsed,left in [(501.01,"2:01","3s"),(502.01,"2:02","2s"),
                                       (503.01,"2:03","1s"),(504.01,"2:04",""),(512.01,"2:12","")]:
                wall.return_value=stamp
                svc._clock.stop()
                svc._clock.timeout.emit()
                self.assertTrue(svc._clock.isActive())
                self.assertEqual(label.property("text"),elapsed)
                self.assertTrue(zone.property("alt").endswith(elapsed))
                if left:
                    self.assertIn(left,zone.property("alt"))
                else:
                    self.assertNotIn("等待重试",zone.property("alt"))
            read.assert_not_called()
            quota.assert_not_called()
            finished=example(500)
            finished[0].update(count=0,jobs=[dict(rows[0]["jobs"][0],outcome="completed",seconds=132)])
            svc._accept(svc._generation,(finished,False))
            self.assertFalse(svc._clock.isActive())
            wall.return_value=520
            svc._tick()
            self.assertEqual(label.property("text"),"2:12")
            svc._accept(svc._generation,(rows,False))
            self.assertTrue(svc._clock.isActive())
            svc.close()
            self.assertFalse(svc._clock.isActive())

    def test_local_poll_accounts_for_read_time_and_skips_overruns(self):
        import threading
        svc=self.controller.insights
        stop=threading.Event()
        clock=[100.]
        delays=[]
        def read(*args):
            clock[0]+=(.24 if len(delays)==0 else 1.24)
            return dict(ok=True,count=1)
        def wait(seconds):
            delays.append(seconds)
            clock[0]+=seconds
            if len(delays)==2:
                stop.set()
            return False
        wake=threading.Event()
        with TemporaryDirectory() as temp:
            root=Path(temp)
            (root/"one").mkdir()
            (root/"one"/"state_5.sqlite").touch()
            with patch("bar_insights._HOMES",("one",)),patch("bar_insights.Path.home",return_value=root), \
                    patch("bar_insights.local_status",side_effect=read), \
                    patch("bar_insights.time.monotonic",side_effect=lambda:clock[0]), \
                    patch.object(wake,"wait",side_effect=wait), \
                    patch("bar_insights.threading.Thread") as thread:
                thread.return_value.is_alive.return_value=False
                svc._watch(svc._generation,stop,threading.Event(),wake)
                self.assertEqual(thread.call_count,1)
        self.assertAlmostEqual(delays[0],.76)
        self.assertAlmostEqual(delays[1],1.)

    def test_hover_leave_pin_switch_and_refresh(self):
        q=fixture.QTest
        q.mouseMove(self.window,fixture.QPoint(-10,-10))
        q.mouseMove(self.window,self.point(self.window,"codexTitleZone"))
        for _ in range(50):
            q.qWait(20)
            if self.manager._panel:
                break
        self.assertTrue(self.manager._panel,self.manager._errors)
        w=self.manager._panel["window"]
        self.assertIn("one@",self.find(w,"codexIdentity").property("text"))
        self.assertFalse(self.manager._panel["pinned"])
        self.manager.leave()
        self.manager.enter_panel()
        q.qWait(290)
        self.assertIsNotNone(self.manager._panel)
        self.manager.leave()
        q.qWait(320)
        self.assertIsNone(self.manager._panel)
        self.click(self.window,"codexZone_1")
        self.assertTrue(self.manager._panel["pinned"])
        w=self.manager._panel["window"]
        self.assertIn("two@",self.find(w,"codexIdentity").property("text"))
        self.click(w,"codexTab_0")
        self.assertIn("one@",self.find(w,"codexIdentity").property("text"))
        self.assertEqual(self.find(w,"codexDuration").property("text"),"2:00")
        self.click(w,"codexNextJob")
        self.assertEqual(self.find(w,"codexDuration").property("text"),"4:00")
        svc=self.controller.insights
        svc._value=dict(ai=dict(project(svc._rows,self.now+5),enabled=True),power={})
        svc.changed.emit()
        self.controller.rows[0]["value"]="88%"
        self.manager.update_rows()
        q.qWait(100)
        self.assertEqual(self.find(w,"codexDuration").property("text"),"4:05")
        self.click(w,"codexClose")
        self.assertIsNone(self.manager._panel)

    def test_codex_readable_over_fully_transparent_strip_in_both_themes(self):
        def luminance(color):
            def linear(channel):
                c = channel / 255
                return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
            return sum(linear(c) * weight for c, weight in
                       zip(color.getRgb()[:3], (.2126, .7152, .0722)))

        for theme, pinned in (("light", True), ("dark", False)):
            with self.subTest(theme=theme, pinned=pinned):
                conf = fixture.config()
                conf.update(theme=theme, skin="frost", glass_transparency=100)
                conf["top_bar"]["ai_status"] = True
                self.manager.apply(conf)
                host = self.manager.hosts["DISPLAY1"]
                host.state._native_material = True
                host.state._detail_coating = True
                host.state.materialChanged.emit()
                self.manager._show_panel(host, "__codex_0__", pinned)
                fixture.QTest.qWait(100)
                win = self.manager._panel["window"]
                panel = self.find(win, "codexDetailPanel")
                self.assertTrue(host.state.detailCoatingTranslucent)
                self.assertEqual(host.state.config["glass_transparency"], 100)
                self.assertEqual(panel.property("dark"), theme == "dark")
                surface = self.find(win, "codexPanelBackground").property("color")
                self.assertEqual(surface.alpha(), 255)
                image = win.grabWindow()
                self.assertFalse(image.isNull())
                scale = image.devicePixelRatio()
                for y in (90, 182, 312):
                    pixel = image.pixelColor(round(9 * scale), round(y * scale))
                    self.assertEqual(pixel.getRgb(), surface.getRgb())
                for field in ("ink", "muted", "accent", "good", "bad", "warn"):
                    a, b = sorted((luminance(surface), luminance(panel.property(field))))
                    self.assertGreaterEqual((b + .05) / (a + .05), 4.5, field)
                self.manager._show_panel(host, "b_0", False)
                fixture.QTest.qWait(60)
                details = self.manager._panel["window"]
                self.assertTrue(self.find(details, "topBarDetailsMaterialSurface").isVisible())

    def test_details_can_reuse_window_across_hardware_and_account(self):
        host=self.manager.hosts["DISPLAY1"]
        self.manager._show_panel(host,"b_0",False)
        fixture.QTest.qWait(100)
        self.manager._show_panel(host,"__codex_0__",False)
        fixture.QTest.qWait(120)
        self.assertEqual(self.manager._panel["window"].width(),432)
        self.manager._show_panel(host,"b_0",False)
        fixture.QTest.qWait(120)
        self.assertEqual(self.manager._panel["window"].width(),336)
