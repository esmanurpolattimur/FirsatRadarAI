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
    assert win.nav.count() == 14  # plandaki 14 ekran
    for i in range(win.nav.count()):
        win.nav.setCurrentRow(i)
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
    assert page.model.rowCount() == 4
    assert page.proxy.rowCount() == 4
    page.search.setText("staj")
    assert page.proxy.rowCount() == 1
    win.navigate_to("internships")
    assert win.pages["internships"].model.rowCount() == 1

    hack = next(r for r in page.model.rows if "Hackathon" in r.title)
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
    assert page.model.rowCount() == 4 and page.proxy.rowCount() == 3
    win.close()
