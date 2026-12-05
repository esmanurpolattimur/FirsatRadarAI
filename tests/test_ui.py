"""Arayüz duman testleri (ekransız Qt ile)."""

import os
from datetime import date

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtWidgets")

from app.database.models import OpportunityStatus  # noqa: E402
from app.seed.demo_data import load_demo, remove_demo  # noqa: E402
from app.ui.app import create_qt_app  # noqa: E402
from app.ui.data import UIData  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.pages.opportunity_detail import OpportunityDetailDialog  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return create_qt_app(["test"])


def test_all_pages_render_empty(qapp, db):
    win = MainWindow(UIData(db))
    assert win.nav.count() == 9  # tasarımdaki 8 ekran + Hazırlık Merkezi
    for i in range(win.nav.count()):
        win.nav.setCurrentRow(i)
    # Tema değiştirme arayüzü yeniden kurar; bütün ekranlar koyu temada da açılmalı.
    win.navigate_to("settings")
    win.set_theme("dark")
    assert win.nav.currentRow() == 8
    for i in range(win.nav.count()):
        win.nav.setCurrentRow(i)
    win.set_theme("light")
    win.close()


def test_dashboard_and_lists_with_demo(qapp, db):
    with db.session() as s:
        assert load_demo(s, date.today()) == 4
    data = UIData(db)
    d = data.dashboard()
    assert d.demo_count == 4 and d.new_today == 4
    assert len(d.upcoming_deadlines) == 3
    assert d.sources_total == 16 and d.sources_verified == 0

    win = MainWindow(data)
    win.navigate_to("discover")
    page = win.pages["discover"]
    assert len(page.rows) == 4 and len(page.filtered()) == 4
    page.set_query("staj")
    assert len(page.filtered()) == 1
    page.set_query("")
    page.category.setCurrentIndex(page.category.findText("Staj ve kariyer"))
    assert len(page.filtered()) == 1
    win.search.setText("hackathon")
    win._search()
    assert len(page.filtered()) == 0  # staj filtresi hâlâ açık
    page.category.setCurrentIndex(0)
    assert len(page.filtered()) >= 1

    hack = next(r for r in page.rows if "Hackathon" in r.title)
    row = data.opportunity_detail(hack.id)
    assert row.source_urls and row.dates
    OpportunityDetailDialog(row, "Europe/Istanbul", win).close()
    win.close()

    with db.session() as s:
        assert remove_demo(s) == 4
    assert UIData(db).dashboard().demo_count == 0


def test_closed_hidden_by_default(qapp, db):
    with db.session() as s:
        load_demo(s, date.today())
        from app.database.models import Opportunity
        o = s.query(Opportunity).first()
        o.status = OpportunityStatus.CLOSED
    win = MainWindow(UIData(db))
    win.navigate_to("discover")
    page = win.pages["discover"]
    assert len(page.rows) == 4 and len(page.filtered()) == 3
    win.close()


def test_profile_tab_edit_and_validation(qapp, db):
    from app.portfolio.profile_manager import ProfileManager

    win = MainWindow(UIData(db))
    win.navigate_to("profile")
    page = win.pages["settings"]
    assert win.stack.currentWidget() is page
    tab = page.profile_tab
    assert tab.f["university"].text() == "Anadolu Örnek Üniversitesi"
    tab.f["grade"].setValue(4)
    tab.f["english_level"].setCurrentText("B2")
    tab.save()
    assert ProfileManager(db).load().profile.grade == 4
    assert "kaydedildi" in tab.status.text()

    tab.f["department"].setText("")
    tab.save()
    assert "boş" in tab.status.text()
    assert ProfileManager(db).load().profile.department  # değişmedi
    win.close()


def test_portfolio_project_cards_create_edit_delete(qapp, db, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from app.portfolio.project_manager import ProjectManager
    from app.ui.pages.portfolio import ProjectCard

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    win = MainWindow(UIData(db))
    win.navigate_to("portfolio")
    page = win.pages["portfolio"]
    cards = lambda: [page.list.itemAt(i).widget() for i in range(page.list.count())]  # noqa: E731
    assert len(page.projects) == 7 and all(isinstance(c, ProjectCard) for c in cards())

    dlg = page.dialog(None)
    ed = dlg.editor
    ed.f["name"].setText("Yeni Proje")
    ed.f["technologies"].setText("Python, PyTorch")
    ed.f["github_url"].setText("github.com/x/y")
    assert ed.is_dirty()
    dlg.save()
    assert dlg.saved_id and not ed.is_dirty()
    saved = ProjectManager(db).get(dlg.saved_id)
    assert saved.technologies == ["Python", "PyTorch"] and saved.github_url == "https://github.com/x/y"
    page.refresh()
    assert len(page.projects) == 8

    dlg = page.dialog(saved)
    dlg.editor.f["demo_url"].setText("geçersiz adres")
    dlg.save()
    assert "Geçerli bir web adresi" in dlg.status.text() and dlg.saved_id is None
    dlg.delete_project()
    assert dlg.deleted
    page.refresh()
    assert len(page.projects) == 7
    win.close()


def test_skills_tab_add_interest(qapp, db):
    win = MainWindow(UIData(db))
    win.navigate_to("settings")
    tab = win.pages["settings"].skills_tab
    assert tab.table.rowCount() == 17 and tab.interest_list.count() == 16
    tab.interest_name.setText("Uzay teknolojileri")
    tab.add_interest()
    assert tab.interest_list.count() == 17
    tab.interest_name.setText("UZAY TEKNOLOJİLERİ")
    tab.add_interest()
    assert tab.interest_list.count() == 17 and "zaten" in tab.interest_status.text()
    win.close()


def test_sources_page_scan_button_runs_in_background(qapp, db):
    from datetime import date as _date

    from app.collectors.base_collector import BaseCollector, CollectResult
    from app.collectors.source_manager import SourceManager
    from app.database.dto import OpportunityData

    class Stub(BaseCollector):
        key = "tubitak"

        def collect(self):
            return CollectResult(items=[OpportunityData(title="Test çağrısı", source_url="https://tubitak.gov.tr/t",
                                                        organization="TÜBİTAK", is_official_source=True)])

    with db.session() as s:
        from app.database.repository import SourceRepository
        for src in SourceRepository(s).list():
            src.integration_verified = src.key == "tubitak"
    sm = SourceManager(db, client=object(), collectors={"tubitak": Stub}, today=lambda: _date(2026, 11, 28))
    win = MainWindow(UIData(db), sm)
    win.navigate_to("sources")
    assert win.stack.currentWidget() is win.pages["settings"]
    page = win.pages["settings"].sources
    page._scan_all()
    page._thread.wait(10000)
    for _ in range(5):
        qapp.processEvents()
    assert "1 yeni" in page.status.text()
    assert page.scan_all.isEnabled()
    assert "1 yeni" in win.statusBar().currentMessage()
    win.close()


def test_for_you_page_and_detail_show_match(qapp, db):
    from app.ai.matcher import MatchingEngine

    with db.session() as s:
        load_demo(s, date.today())
    MatchingEngine(db).match()
    data = UIData(db)
    win = MainWindow(data)
    win.navigate_to("for_you")
    page = win.pages["for_you"]
    page.min_score.setValue(0)
    page.include_inactive.setChecked(True)
    assert "fırsat" in page.count.text() and not page.count.text().startswith("0")
    row = data.for_you(include_inactive=True)[0]
    assert row.match is not None and row.match.breakdown
    detail = data.opportunity_detail(row.id)
    assert detail.match.score == row.match_score
    OpportunityDetailDialog(detail, "Europe/Istanbul", win).close()
    assert data.dashboard().top_matches is not None
    win.close()


def test_notifications_page_and_settings(qapp, db):
    from datetime import datetime, timezone

    from app.database.repository import SettingsRepository
    from app.notifications.notification_manager import NotificationManager
    from app.notifications.windows_toast import LogNotifier

    nm = NotificationManager(db, LogNotifier(), now=lambda: datetime(2026, 11, 28, 12, tzinfo=timezone.utc))
    assert nm.send_test()
    win = MainWindow(UIData(db), notifications=nm)
    win.navigate_to("notifications")
    page = win.pages["notifications"]
    assert len(page.rows) == 1 and page.rows[0]["state"][0] == "Gönderildi"
    from app.ui.main_window import NAV_ITEMS

    idx = list(win.pages).index("notifications")
    base = dict(NAV_ITEMS)["notifications"]
    assert win.nav.item(idx).text() == base + "  (1)" and win.bell_btn.text().strip() == "1"
    page._mark_all()
    win._on_notifications_changed()
    assert win.nav.item(idx).text() == base and page.rows[0]["read"]

    win.navigate_to("settings")
    sp = win.pages["settings"]
    sp.daily_limit.setValue(3)
    sp.categories["internship"].setChecked(False)
    sp.save()
    with db.session() as s:
        repo = SettingsRepository(s)
        assert repo.get("notifications.daily_limit") == 3
        assert repo.get("notifications.categories")["internship"] is False
    assert "kaydedildi" in sp.status.text()
    win.close()


def test_track_from_detail_and_application_page_flow(qapp, db, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from app.database.models import ApplicationStatus

    with db.session() as s:
        load_demo(s, date.today())
    data = UIData(db)
    win = MainWindow(data)
    row = data.opportunities()[0]
    dlg = OpportunityDetailDialog(data.opportunity_detail(row.id), "Europe/Istanbul", win, win.app_manager,
                                  win.open_application)
    dlg._track()
    page = win.pages["applications"]
    assert win.stack.currentWidget() is page and page.current.opportunity_id == row.id
    assert page.current.tasks

    # "Başvuru yapıldı" onay ister: reddedilirse durum değişmez.
    page.status_combo.setCurrentIndex(page.status_combo.findData(ApplicationStatus.SUBMITTED))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    page._apply_status()
    assert win.app_manager.get(page.current.id).status == ApplicationStatus.DISCOVERED
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    page.status_combo.setCurrentIndex(page.status_combo.findData(ApplicationStatus.SUBMITTED))
    page._apply_status()
    assert win.app_manager.get(page.current.id).status == ApplicationStatus.SUBMITTED

    page._toggle(page.current.tasks[0].id, True)
    assert page.current.tasks[0].is_done

    win.navigate_to("calendar")
    cal = win.pages["calendar"]
    assert cal.events  # demo son tarihleri ve görevler
    win.navigate_to("dashboard")
    win.close()


def test_preparation_page_shows_predictions(qapp, db):
    from datetime import date as _d

    from app.ai.prediction import PredictionEngine
    from app.collectors.official_sources.tubitak_archive import HistoryRecord

    pe = PredictionEngine(db)
    t = "2205-Lisans Burs Programı {y} Yılı Yapay Zeka Öğrencileri Çağrısı Açıldı"
    y0 = _d.today().year
    pe.store_history([HistoryRecord("tubitak-2205", t.format(y=y), str(y), _d(y, 12, 20),
                                    f"https://tubitak.gov.tr/{y}") for y in range(y0 - 3, y0)])
    pe.predict_all()
    win = MainWindow(UIData(db))
    win.navigate_to("preparation")
    page = win.pages["preparation"]
    page.relevant.setChecked(False)
    assert page.status.text().startswith("1 tahmin")
    assert "geriye dönük" in page.summary.text().lower()
    win.close()
