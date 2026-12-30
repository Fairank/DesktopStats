"""Desktop Stats: standalone native Windows software, without a browser runtime."""

import argparse
import ctypes as c
import json
import logging
import os
import sys
from logging.handlers import RotatingFileHandler


def main():
    parser = argparse.ArgumentParser(description="Desktop Stats native Windows widgets")
    parser.add_argument("--background", action="store_true", help="Open widgets and tray only")
    parser.add_argument("--headless", action="store_true", help="Collect sensors without windows")
    parser.add_argument("--install", action="store_true", help="Install for the current user")
    parser.add_argument("--install-no-launch", action="store_true", help="Install without starting widgets")
    parser.add_argument("--supervised", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--uninstall", action="store_true", help="Uninstall; keep preferences")
    parser.add_argument("--quit", action="store_true", help="Close the running app")
    parser.add_argument("--codex", action="store_true", help="Open the Codex page in Desktop Stats")
    parser.add_argument("--overview", action="store_true", help="Open the live overview in Desktop Stats")
    parser.add_argument("--status", action="store_true", help="Report the running native instance")
    parser.add_argument("--diagnose", metavar="JSON", help="Save private native-render diagnostics")
    parser.add_argument("--storage-read", metavar="JSON", help=argparse.SUPPRESS)
    parser.add_argument(
        "--self-check", metavar="JSON", help="Check an isolated bundle without desktop activity"
    )
    args = parser.parse_args()
    if args.storage_read is not None:
        from storage_sensor import worker_main

        return worker_main(args.storage_read)
    if args.self_check is not None:
        from native_selfcheck import run

        return run(args.self_check)
    from profile_paths import recover_installed_profile, resolve_profile_paths

    recovered_profile = recover_installed_profile()
    if args.install_no_launch:
        from PySide6.QtCore import QCoreApplication

        from installer import install

        application = QCoreApplication(sys.argv[:1])
        install(launch=False)
        return
    desktop = os.name == "nt" and not (args.headless or args.install or args.uninstall)
    if desktop:
        from recovery import dispatch, stop_recovery, supervisor_stopped

        profile = resolve_profile_paths()
        result = dispatch(profile, args)
        if result is not None:
            return result
    from stats_config import ASSETS, BASE

    handler = RotatingFileHandler(
        BASE / "app.log", maxBytes=512000, backupCount=2, encoding="utf-8"
    )
    logging.basicConfig(handlers=[handler], level=logging.WARNING)
    if recovered_profile:
        logging.warning("Recovered installed profile pointer from the identity-matched stable directory")
    os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
    # Python-painted cards share the GUI thread. Retain D3D composition without
    # a render-thread/GIL lock inversion when Windows exposes a new window.
    os.environ["QSG_RENDER_LOOP"] = "basic"
    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtWidgets import QApplication

    from native_ipc import send

    QQuickWindow.setDefaultAlphaBuffer(True)
    application = QApplication(sys.argv[:1])
    # Bound Qt's generic background pool independently of the sensor channels.
    from PySide6.QtCore import QThreadPool
    pool = QThreadPool.globalInstance()
    pool.setMaxThreadCount(min(4, pool.maxThreadCount()))
    pool.setExpiryTimeout(10000)
    application.setApplicationName("Desktop Stats")
    application.setOrganizationName("Fairank")
    application.setQuitOnLastWindowClosed(False)
    from native_card import ui_font
    from stats_config import load

    application.setFont(QFont(ui_font(load()["language"]), 10))
    application.setWindowIcon(QIcon(str(ASSETS / "assets/icon.ico")))
    if args.install:
        from installer import install

        install()
        return
    if args.uninstall:
        from installer import close_existing, remove_registration

        close_existing()
        remove_registration()
        return
    command = {
        "command": "status"
        if args.status or args.background or args.headless
        else "quit"
        if args.quit
        else "diagnose"
        if args.diagnose
        else "show"
    }
    if args.diagnose:
        command["path"] = args.diagnose
    if command["command"] == "show" and (args.codex or args.overview):
        command["page"] = "codex" if args.codex else "overview"
    existing = send(command, timeout=600)
    if args.status or args.quit or args.diagnose:
        print(json.dumps(existing or {"ok": False, "running": False}))
        return
    if existing or (desktop and not args.supervised):
        return
    from native_runtime import LocalServer, Runtime

    server = LocalServer(application)
    if not server.start():
        send(command)
        return
    runtime = pid_file = None
    try:
        from legacy_migration import migrate

        migrate()
        direct = command.get("page")
        if desktop:
            # Connect before Runtime.shutdown so a native teardown fault cannot undo a quit.
            def disarm_on_quit():
                if runtime is not None and not runtime.hibernating:
                    stop_recovery(profile)

            application.aboutToQuit.connect(disarm_on_quit)
        runtime = Runtime(application, background=args.background or bool(direct), headless=args.headless,
                          supervised=desktop and args.supervised)
        server.runtime = runtime
        if desktop and supervisor_stopped(profile):
            return
        if direct:
            runtime.show_settings("__" + direct + "__")
        if desktop and args.supervised:
            from watchdog import attach_watchdog

            runtime.watchdog = attach_watchdog(runtime)
        pid_file = BASE / "app.pid"
        pid_file.write_text(str(os.getpid()), encoding="ascii")
        return application.exec()
    finally:
        try:
            if runtime is not None and not runtime.shutting_down:
                runtime.shutdown()
        finally:
            try:
                server.close()
            finally:
                if (pid_file is not None and pid_file.exists()
                        and pid_file.read_text(encoding="ascii") == str(os.getpid())):
                    pid_file.unlink()


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except Exception:
        if not logging.getLogger().handlers:
            try:
                from pathlib import Path

                fallback = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DesktopStats"
                fallback.mkdir(parents=True, exist_ok=True)
                fallback_handler = RotatingFileHandler(
                    fallback / "app.log", maxBytes=512000, backupCount=2, encoding="utf-8")
                logging.basicConfig(handlers=[fallback_handler], level=logging.WARNING)
            except Exception:
                pass
        logging.exception("Application failed")
        if any(
            arg in ("--self-check", "--storage-read", "--supervised", "--install-no-launch")
            or arg.startswith(("--self-check=", "--storage-read="))
            for arg in sys.argv
        ):
            sys.exit(1)
        else:
            c.windll.user32.MessageBoxW(
                None,
                "Desktop Stats 启动失败。详细信息已保存在本机 app.log。",
                "Desktop Stats",
                0x10,
            )
