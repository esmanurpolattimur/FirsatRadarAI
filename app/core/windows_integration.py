"""Windows'a özgü tümleştirmeler (yalnızca Windows'ta etkilidir, başka sistemlerde no-op).

- AppUserModelID: görev çubuğunda Python yerine uygulamanın kendi simgesi; bildirimlerde
  uygulamanın adı. Kurulumsuz (unpackaged) uygulamaların Windows bildirimi gösterebilmesi için
  kimliğin `HKCU\\Software\\Classes\\AppUserModelId\\<id>` altında görünen ad ve simgeyle kayıtlı
  olması gerekir (Microsoft'un önerdiği yöntem; yönetici izni gerekmez).
"""

from __future__ import annotations

import sys
from pathlib import Path

import config
from app.core.logger import get_logger

log = get_logger("windows")

AUMID = config.APP_ID
AUMID_KEY = rf"Software\Classes\AppUserModelId\{AUMID}"


def is_windows() -> bool:
    return sys.platform == "win32"


def set_process_app_id() -> None:
    if not is_windows():
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(AUMID)
    except Exception as e:  # noqa: BLE001
        log.warning("AppUserModelID ayarlanamadı: %s", e)


def register_app_id(icon_path: Path | None, reg=None) -> bool:
    """Bildirimler için uygulama kimliğini kullanıcı kayıt defterine yazar. Başarılıysa True."""
    if reg is None:
        if not is_windows():
            return False
        import winreg as reg  # noqa: PLW0127
    try:
        with reg.CreateKey(reg.HKEY_CURRENT_USER, AUMID_KEY) as key:
            reg.SetValueEx(key, "DisplayName", 0, reg.REG_SZ, config.APP_NAME)
            if icon_path is not None and Path(icon_path).exists():
                reg.SetValueEx(key, "IconUri", 0, reg.REG_SZ, str(Path(icon_path).resolve()))
        return True
    except OSError as e:
        log.warning("Bildirim kimliği kaydedilemedi: %s", e)
        return False
