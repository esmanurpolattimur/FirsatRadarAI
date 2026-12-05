"""Otomatik güncelleme: sürüm karşılaştırma, GitHub yanıtı, indirme doğrulaması, paket açma."""

import hashlib
import io
import os
import zipfile

import pytest

import config
from app.core import updater
from app.core.updater import UpdateError, UpdateInfo


class FakeResponse:
    def __init__(self, status=200, json_data=None, text="", content=b"", url="https://github.com/x"):
        self.status_code, self._json, self.text, self.content, self.url = status, json_data, text, content, url
        self.headers = {"Content-Length": str(len(content))} if content else {}

    def json(self):
        return self._json

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self.content), chunk_size):
            yield self.content[i:i + chunk_size]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeSession:
    def __init__(self, routes):
        self.routes, self.headers, self.calls = routes, {}, []

    def get(self, url, **kw):
        self.calls.append(url)
        r = self.routes[url]
        if isinstance(r, Exception):
            raise r
        return r


def _release(tag="v9.0.0", assets=True, **extra):
    data = {"tag_name": tag, "body": "## Yenilikler\n- Kişisel veri kaldırıldı", "html_url": "https://github.com/r/v",
            "draft": False, "prerelease": False, "assets": []}
    if assets:
        data["assets"] = [
            {"name": updater.ASSET_NAME, "browser_download_url": "https://github.com/r/pkg.zip", "size": 10},
            {"name": updater.CHECKSUM_NAME, "browser_download_url": "https://github.com/r/pkg.zip.sha256"},
        ]
    data.update(extra)
    return data


@pytest.mark.parametrize("a,b,newer", [("v1.2.0", "1.1.0", True), ("1.10.0", "1.9.9", True), ("1.2", "1.2.0", False),
                                       ("v1.1.0", "1.2.0", False), ("2.0.0-beta", "1.9", True)])
def test_version_compare(a, b, newer):
    assert updater.is_newer(a, b) is newer


def test_check_finds_newer_release():
    s = FakeSession({updater.API_URL: FakeResponse(json_data=_release())})
    info = updater.check_for_update(s, current="1.2.0")
    assert info.version == "9.0.0" and info.asset_url.endswith("pkg.zip") and info.checksum_url
    assert "Kişisel veri" in info.notes


@pytest.mark.parametrize("resp", [
    FakeResponse(json_data=_release(tag="v1.2.0")), FakeResponse(json_data=_release(prerelease=True)),
    FakeResponse(json_data=_release(draft=True)), FakeResponse(status=404),
])
def test_check_returns_none_when_nothing_new(resp):
    assert updater.check_for_update(FakeSession({updater.API_URL: resp}), current="1.2.0") is None


def test_check_network_error_is_friendly():
    import requests

    s = FakeSession({updater.API_URL: requests.ConnectionError("x")})
    with pytest.raises(UpdateError):
        updater.check_for_update(s)
    with pytest.raises(UpdateError):
        updater.check_for_update(FakeSession({updater.API_URL: FakeResponse(status=403)}))


def _zip_bytes(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def _info():
    return UpdateInfo("9.0.0", "v9.0.0", "", "https://github.com/r/v", "https://github.com/r/pkg.zip",
                      "https://github.com/r/pkg.zip.sha256")


def test_download_verifies_checksum(tmp_path):
    pkg = _zip_bytes({f"{config.APP_ID}/{config.APP_ID}.exe": b"exe"})
    good = hashlib.sha256(pkg).hexdigest()
    seen = []
    s = FakeSession({"https://github.com/r/pkg.zip.sha256": FakeResponse(text=f"{good}  pkg.zip"),
                     "https://github.com/r/pkg.zip": FakeResponse(content=pkg)})
    path = updater.download_update(_info(), tmp_path, s, progress=lambda d, t: seen.append((d, t)))
    assert path.read_bytes() == pkg and seen[-1] == (len(pkg), len(pkg))

    s.routes["https://github.com/r/pkg.zip.sha256"] = FakeResponse(text="0" * 64)
    with pytest.raises(UpdateError, match="SHA-256"):
        updater.download_update(_info(), tmp_path / "b", s)
    assert not (tmp_path / "b" / updater.ASSET_NAME).exists()


def test_download_refuses_without_checksum_or_foreign_host(tmp_path):
    info = _info()
    info.checksum_url = None
    with pytest.raises(UpdateError, match="doğrulama"):
        updater.download_update(info, tmp_path, FakeSession({}))
    info = _info()
    info.asset_url = "https://evil.example.com/pkg.zip"
    with pytest.raises(UpdateError, match="Güvenilmeyen"):
        updater.download_update(info, tmp_path, FakeSession({}))


def test_extract_finds_app_and_blocks_zip_slip(tmp_path):
    ok = tmp_path / "ok.zip"
    ok.write_bytes(_zip_bytes({f"{config.APP_ID}/{config.APP_ID}.exe": b"x", f"{config.APP_ID}/_internal/a": b"y"}))
    assert updater.extract_package(ok, tmp_path / "s1").name == config.APP_ID
    bad = tmp_path / "bad.zip"
    bad.write_bytes(_zip_bytes({"../../evil.txt": b"x"}))
    with pytest.raises(UpdateError, match="güvenli değil"):
        updater.extract_package(bad, tmp_path / "s2")
    empty = tmp_path / "empty.zip"
    empty.write_bytes(_zip_bytes({"readme.txt": b"x"}))
    with pytest.raises(UpdateError):
        updater.extract_package(empty, tmp_path / "s3")


def test_install_script_waits_copies_and_restarts(tmp_path):
    script = updater.build_script(tmp_path / "new", tmp_path / "app", 4242, "FirsatRadarAI.exe", tmp_path)
    assert 'PID eq 4242' in script and "robocopy" in script and "FirsatRadarAI.exe" in script
    assert script.index("robocopy") < script.index('start "" "%TARGET%')
    assert "\r\n" in script  # Windows satır sonları


def test_self_install_only_in_packaged_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "can_self_update", lambda: False)
    with pytest.raises(UpdateError):
        updater.prepare_install(tmp_path / "x.zip")


@pytest.fixture(scope="module")
def qt():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from app.ui.app import create_qt_app

    return create_qt_app(["test"])


def test_update_dialog_buttons(qt):
    from app.ui.pages.update_dialog import SKIPPED, UpdateDialog

    skipped = []
    dlg = UpdateDialog(_info(), self_update=True, on_skip=skipped.append, quit_app=lambda: None)
    assert not dlg.install_btn.isHidden()
    dlg._skip()
    assert dlg.choice == SKIPPED and skipped == ["9.0.0"]
    dlg = UpdateDialog(_info(), self_update=False)
    assert dlg.install_btn.isHidden()      # kaynak koddan çalışırken yalnızca sürüm sayfası
    dlg._on_failed("İndirilen paket doğrulanamadı")
    assert "doğrulanamadı" in dlg.status.text() and dlg.install_btn.text() == "Tekrar dene"


def test_window_skips_skipped_version_and_respects_setting(qt, db, monkeypatch):
    from app.database.repository import SettingsRepository
    from app.ui.data import UIData
    from app.ui.main_window import MainWindow

    win = MainWindow(UIData(db))
    shown = []
    monkeypatch.setattr(win, "show_update", lambda info: shown.append(info.version))
    monkeypatch.setattr(updater, "check_for_update", lambda: _info())

    def run(manual):
        msgs = []
        win.check_for_updates(manual=manual, done=msgs.append if manual else None)
        if getattr(win, "_update_task", None):
            win._update_task.wait(5000)
        qt.processEvents()
        return msgs

    with db.session() as s:
        SettingsRepository(s).set("update.skipped_version", "9.0.0")
    run(False)
    assert shown == []                       # atlanan sürüm otomatik denetimde sorulmaz
    assert run(True) == ["Yeni sürüm bulundu: 9.0.0."] and shown == ["9.0.0"]
    with db.session() as s:
        SettingsRepository(s).set("update.skipped_version", None)
        SettingsRepository(s).set("app.auto_update_check", False)
    win._update_task = None
    run(False)
    assert shown == ["9.0.0"]                # ayar kapalı: otomatik denetim yok
