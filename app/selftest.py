"""Kurulu uygulamanın kendi kendini sınaması: `FirsatRadarAI.exe --self-test rapor.json`.

Windows'ta paketlenmiş EXE'nin gerçekten çalıştığını doğrulamak için CI'da (GitHub Actions,
Windows) ve kullanıcının kendi bilgisayarında kullanılır. Her adım bağımsızdır; sonuçlar JSON
olarak yazılır. Kritik adımlardan biri başarısızsa çıkış kodu 1'dir. Kullanıcı verisine dokunmaz:
geçici bir veri klasörü kullanır, kayıt defteri değişikliklerini geri alır.
"""

from __future__ import annotations

import json
import os
import platform
import sys
import tempfile
import time
import traceback
from pathlib import Path

CRITICAL = {"timezone", "database", "matching", "scheduler", "window", "pages", "calendar_file", "ssl_request"}


def run_self_test(report_path: str, network: bool = True) -> int:
    results: dict[str, dict] = {}
    tmp = Path(tempfile.mkdtemp(prefix="firsatradar-selftest-"))
    os.environ["FIRSATRADAR_DATA_DIR"] = str(tmp)

    def step(name: str, fn) -> None:
        t = time.time()
        try:
            detail = fn()
            results[name] = {"ok": True, "detail": detail, "seconds": round(time.time() - t, 2)}
        except Exception as e:  # noqa: BLE001
            results[name] = {"ok": False, "error": f"{type(e).__name__}: {e}",
                             "trace": traceback.format_exc()[-1500:], "seconds": round(time.time() - t, 2)}

    import importlib

    import config

    importlib.reload(config)  # veri klasörü ortam değişkeninden yeniden okunsun

    def tz():
        from datetime import datetime
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("Europe/Istanbul")).isoformat()

    step("timezone", tz)

    ctx_holder = {}

    def database():
        from app.core.application import bootstrap
        from app.database.repository import SourceRepository, UserRepository

        ctx = bootstrap(services=False)
        ctx_holder["ctx"] = ctx
        with ctx.db.session() as s:
            u = UserRepository(s).primary()
            return {"path": str(ctx.db.path), "user": u.university, "sources": len(SourceRepository(s).list())}

    step("database", database)

    def matching():
        from app.ai.matcher import MatchingEngine
        from app.database.dto import OpportunityData
        from app.database.models import OpportunityCategory
        from app.database.repository import OpportunityRepository

        db = ctx_holder["ctx"].db
        with db.session() as s:
            OpportunityRepository(s).upsert(OpportunityData(
                title="Öz test: Yapay Zekâ Hackathonu", source_url="https://example.org/selftest",
                category=OpportunityCategory.COMPETITION, description="Machine learning, computer vision, LLM.",
                is_demo=True))
        return {"scored": MatchingEngine(db).match()}

    step("matching", matching)

    def scheduler():
        from app.collectors.source_manager import SourceManager
        from app.scheduler.scheduler_manager import SchedulerManager

        sm = SchedulerManager(SourceManager(ctx_holder["ctx"].db))
        sm.start()
        jobs = [j.id for j in sm.scheduler.get_jobs()]
        sm.shutdown()
        return {"jobs": jobs}

    step("scheduler", scheduler)

    app_holder = {}

    def window():
        from app.ui.app import create_qt_app
        from app.ui.data import UIData
        from app.ui.main_window import MainWindow

        app = create_qt_app(["firsatradar-selftest"])
        w = MainWindow(UIData(ctx_holder["ctx"].db))
        w.show()
        app.processEvents()
        app_holder.update(app=app, win=w)
        return {"platform": app.platformName(), "size": [w.width(), w.height()]}

    step("window", window)

    def pages():
        w, app = app_holder["win"], app_holder["app"]
        for key in w.pages:
            w.navigate_to(key)
            app.processEvents()
        return {"pages": len(w.pages)}

    step("pages", pages)

    def tray():
        from PySide6.QtWidgets import QSystemTrayIcon

        return {"available": QSystemTrayIcon.isSystemTrayAvailable(),
                "created": app_holder["win"].tray is not None}

    step("tray", tray)

    def calendar_file():
        from datetime import date

        from app.notifications.calendar_export import write_ics

        p = write_ics(1, "Öz test — Yapay Zekâ Yarışması", date(2027, 1, 15), "https://example.org")
        return {"path": str(p), "bytes": p.stat().st_size}

    step("calendar_file", calendar_file)

    def notification():
        from app.core.windows_integration import register_app_id
        from app.notifications.windows_toast import Toast, choose_notifier

        icon = tmp / "icon.png"
        from app.ui.components.icons import app_icon

        app_icon().pixmap(128, 128).save(str(icon))
        registered = register_app_id(icon)
        notifier = choose_notifier(app_holder["win"].tray, icon_path=icon)
        notifier.show(Toast("FırsatRadar AI öz test", "Bu bildirim kurulum testidir.", "low"))
        return {"notifier": notifier.name, "app_id_registered": registered}

    step("notification", notification)

    def autostart():
        from app.core import autostart as a

        if not a.is_supported():
            return {"supported": False}
        before = a.is_enabled()
        a.set_enabled(True)
        on = a.is_enabled()
        if not before:
            a.set_enabled(False)
        return {"supported": True, "roundtrip": on and a.is_enabled() == before, "command": a.launch_command()}

    step("autostart", autostart)

    if network:
        def ssl_request():
            from app.collectors.http_client import PoliteHttpClient

            r = PoliteHttpClient().get("https://devpost.com/api/hackathons", params={"page": 1},
                                       accept="application/json")
            return {"status": r.status, "hackathons": len(r.json().get("hackathons", []))}

        step("ssl_request", ssl_request)

    if "app" in app_holder:
        app_holder["win"].close()
    ok = all(results.get(k, {}).get("ok", False) for k in CRITICAL if k in results)
    report = {"ok": ok, "frozen": bool(getattr(sys, "frozen", False)), "python": sys.version,
              "os": platform.platform(), "data_dir": str(tmp), "results": results}
    Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if ok else 1
