"""Otomatik güncelleme: GitHub sürüm sayfasından yeni sürümü bulur, indirir, doğrular ve kurar.

Akış
1. `check_for_update` GitHub REST API'den son yayınlanmış sürümü okur (taslak ve ön sürümler hariç)
   ve `config.APP_VERSION` ile karşılaştırır.
2. `download_update` paketi indirir; sürüm sayfasındaki `.sha256` dosyasıyla SHA-256 özetini
   doğrular. Özet dosyası yoksa ya da uyuşmazsa paket kurulmaz.
3. `prepare_install` paketi geçici klasöre açar (zip-slip korumalı) ve küçük bir Windows betiği
   yazar. `launch_installer` betiği başlatır; uygulama kapanınca betik yeni dosyaları kurulum
   klasörüne kopyalar ve uygulamayı yeniden açar.

Kullanıcı verisi (%APPDATA%\\FirsatRadarAI) kurulum klasörünün dışında olduğu için güncellemeden
etkilenmez. Kendi kendine kurulum yalnızca paketlenmiş Windows sürümünde yapılır; kaynak koddan
çalışırken kullanıcıya `git pull` önerilir.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

import requests

import config
from app.core.logger import get_logger

log = get_logger("updater")

API_URL = f"https://api.github.com/repos/{config.UPDATE_REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{config.UPDATE_REPO}/releases/latest"
ASSET_NAME = f"{config.APP_ID}-windows.zip"
CHECKSUM_NAME = f"{ASSET_NAME}.sha256"
# İndirme yalnızca GitHub'ın kendi adreslerinden yapılır (yönlendirmeler dahil).
_ALLOWED_HOSTS = {"github.com", "api.github.com", "objects.githubusercontent.com",
                  "release-assets.githubusercontent.com"}
MAX_PACKAGE_BYTES = 600_000_000
TIMEOUT = 20


class UpdateError(Exception):
    """Güncelleme yapılamadı (kullanıcıya gösterilebilir Türkçe mesaj)."""


@dataclass
class UpdateInfo:
    version: str
    tag: str
    notes: str
    page_url: str
    asset_url: str | None = None
    checksum_url: str | None = None
    size: int | None = None


def parse_version(text: str) -> tuple[int, ...]:
    """'v1.2.0', '1.2', '1.10.3-beta' → (1, 2, 0), (1, 2, 0), (1, 10, 3). Sayı yoksa (0,)."""
    nums = re.findall(r"\d+", (text or "").split("-")[0].split("+")[0])
    parts = [int(n) for n in nums[:4]] or [0]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer(candidate: str, current: str = config.APP_VERSION) -> bool:
    return parse_version(candidate) > parse_version(current)


def can_self_update() -> bool:
    """Kendi kendine kurulum yalnızca paketlenmiş (PyInstaller) Windows sürümünde mümkündür."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def install_dir() -> Path:
    return Path(sys.executable).resolve().parent


def _check_host(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or (parts.hostname or "") not in _ALLOWED_HOSTS:
        raise UpdateError(f"Güvenilmeyen indirme adresi: {parts.hostname or url}")


def _session(session: requests.Session | None) -> requests.Session:
    s = session or requests.Session()
    s.headers.update({"User-Agent": f"{config.APP_ID}/{config.APP_VERSION} (updater)",
                      "Accept": "application/vnd.github+json"})
    return s


def check_for_update(session: requests.Session | None = None,
                     current: str = config.APP_VERSION) -> UpdateInfo | None:
    """Yeni sürüm varsa bilgisini, yoksa None döner. Ağ hatasında UpdateError fırlatır."""
    s = _session(session)
    try:
        r = s.get(API_URL, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise UpdateError(f"Güncelleme sunucusuna ulaşılamadı: {e.__class__.__name__}") from e
    if r.status_code == 404:
        return None  # henüz yayınlanmış sürüm yok
    if r.status_code != 200:
        raise UpdateError(f"Güncelleme denetlenemedi (HTTP {r.status_code}).")
    data = r.json()
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = str(data.get("tag_name") or "")
    if not tag or not is_newer(tag, current):
        return None
    info = UpdateInfo(version=".".join(map(str, parse_version(tag))), tag=tag,
                      notes=str(data.get("body") or "").strip(),
                      page_url=str(data.get("html_url") or RELEASES_PAGE))
    for asset in data.get("assets") or []:
        name, url = asset.get("name"), asset.get("browser_download_url")
        if name == ASSET_NAME:
            info.asset_url, info.size = url, asset.get("size")
        elif name == CHECKSUM_NAME:
            info.checksum_url = url
    log.info("Yeni sürüm bulundu: %s (şu an %s).", info.version, current)
    return info


def _expected_sha256(s: requests.Session, info: UpdateInfo) -> str:
    if not info.checksum_url:
        raise UpdateError("Bu sürümde doğrulama dosyası (SHA-256) yok; güvenlik için otomatik kurulmadı. "
                          "Sürüm sayfasından elle indirebilirsin.")
    _check_host(info.checksum_url)
    try:
        r = s.get(info.checksum_url, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise UpdateError("Doğrulama dosyası indirilemedi.") from e
    m = re.search(r"\b[0-9a-fA-F]{64}\b", r.text or "")
    if r.status_code != 200 or not m:
        raise UpdateError("Doğrulama dosyası okunamadı.")
    return m.group(0).lower()


def download_update(info: UpdateInfo, dest_dir: Path | None = None, session: requests.Session | None = None,
                    progress: Callable[[int, int | None], None] | None = None) -> Path:
    """Paketi indirir ve SHA-256 ile doğrular. Doğrulanmış zip dosyasının yolunu döner."""
    if not info.asset_url:
        raise UpdateError("Bu sürümde Windows paketi bulunamadı.")
    _check_host(info.asset_url)
    s = _session(session)
    expected = _expected_sha256(s, info)
    dest_dir = Path(dest_dir or tempfile.mkdtemp(prefix=f"{config.APP_ID}-update-"))
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / ASSET_NAME
    digest = hashlib.sha256()
    done = 0
    try:
        with s.get(info.asset_url, stream=True, timeout=TIMEOUT) as r:
            _check_host(r.url)
            if r.status_code != 200:
                raise UpdateError(f"Paket indirilemedi (HTTP {r.status_code}).")
            total = int(r.headers.get("Content-Length") or info.size or 0) or None
            with open(target, "wb") as f:
                for chunk in r.iter_content(chunk_size=256 * 1024):
                    if not chunk:
                        continue
                    done += len(chunk)
                    if done > MAX_PACKAGE_BYTES:
                        raise UpdateError("Paket beklenenden büyük; indirme durduruldu.")
                    f.write(chunk)
                    digest.update(chunk)
                    if progress:
                        progress(done, total)
    except requests.RequestException as e:
        raise UpdateError(f"Paket indirilemedi: {e.__class__.__name__}") from e
    if digest.hexdigest() != expected:
        target.unlink(missing_ok=True)
        raise UpdateError("İndirilen paket doğrulanamadı (SHA-256 uyuşmuyor); kurulmadı.")
    log.info("Güncelleme paketi indirildi ve doğrulandı: %s", target)
    return target


def extract_package(zip_path: Path, staging: Path) -> Path:
    """Zip'i açar ve uygulama klasörünü (içinde FirsatRadarAI.exe olan) döner."""
    staging.mkdir(parents=True, exist_ok=True)
    root = staging.resolve()
    try:
        with zipfile.ZipFile(zip_path) as z:
            for member in z.infolist():
                out = (root / member.filename).resolve()
                if out != root and root not in out.parents:
                    raise UpdateError("Paket güvenli değil (klasör dışına dosya yazmaya çalışıyor).")
            z.extractall(root)
    except zipfile.BadZipFile as e:
        raise UpdateError("Paket bozuk.") from e
    exe = f"{config.APP_ID}.exe"
    for candidate in (root / config.APP_ID, root):
        if (candidate / exe).is_file():
            return candidate
    raise UpdateError("Pakette uygulama dosyası bulunamadı.")


def _writable(folder: Path) -> bool:
    try:
        with tempfile.NamedTemporaryFile(dir=folder, prefix=".yazma-denemesi-"):
            return True
    except OSError:
        return False


def build_script(new_dir: Path, target_dir: Path, pid: int, exe_name: str, cleanup: Path) -> str:
    """Uygulama kapandıktan sonra dosyaları kopyalayıp uygulamayı yeniden açan Windows betiği."""
    return "\r\n".join([
        "@echo off",
        "chcp 65001 >nul",
        "setlocal",
        f'set "NEW={new_dir}"',
        f'set "TARGET={target_dir}"',
        ":wait",
        f'tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul',
        "if not errorlevel 1 (",
        "  timeout /t 1 /nobreak >nul",
        "  goto wait",
        ")",
        'robocopy "%NEW%" "%TARGET%" /E /R:10 /W:1 /NFL /NDL /NJH /NJS /NP >nul',
        "if errorlevel 8 (",
        '  start "" explorer "%NEW%"',
        "  exit /b 1",
        ")",
        f'start "" "%TARGET%\\{exe_name}"',
        f'rmdir /s /q "{cleanup}" >nul 2>&1',
        "endlocal",
        "",
    ])


def prepare_install(zip_path: Path) -> Path:
    """Paketi açar ve kurulum betiğini yazar; betiğin yolunu döner."""
    if not can_self_update():
        raise UpdateError("Otomatik kurulum yalnızca Windows paketinde yapılabilir.")
    target = install_dir()
    if not _writable(target):
        raise UpdateError(f"Kurulum klasörüne yazılamıyor ({target}). Uygulamayı yönetici izni gerektirmeyen "
                          "bir klasöre taşı ya da yeni sürümü elle indir.")
    work = zip_path.parent
    new_dir = extract_package(zip_path, work / "yeni")
    script = work / "guncelle.cmd"
    script.write_text(build_script(new_dir, target, os.getpid(), Path(sys.executable).name, work),
                      encoding="utf-8")
    return script


def launch_installer(script: Path) -> None:
    """Betiği uygulamadan bağımsız ve pencere açmadan başlatır. Ardından uygulama kapanmalıdır."""
    # CREATE_NO_WINDOW: betik ve çağırdığı tasklist/robocopy gizli bir konsolda çalışır (pencere yanıp sönmez).
    flags = 0
    for name in ("CREATE_NEW_PROCESS_GROUP", "CREATE_NO_WINDOW"):
        flags |= getattr(subprocess, name, 0)
    subprocess.Popen(["cmd.exe", "/c", str(script)], creationflags=flags, close_fds=True,
                     cwd=str(script.parent))
    log.info("Güncelleme betiği başlatıldı: %s", script)
