"""Windows açılışında başlatma (yalnızca kullanıcı açıkça etkinleştirirse).

Kullanıcı düzeyindeki `HKCU\\...\\Run` anahtarı kullanılır; yönetici izni
gerekmez. Uygulama `--minimized` ile, pencere açmadan tepside başlar.
"""

from __future__ import annotations

import sys
from pathlib import Path

import config

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = config.APP_ID


def is_supported() -> bool:
    return sys.platform == "win32"


def launch_command() -> str:
    if getattr(sys, "frozen", False):  # PyInstaller ile paketlenmiş EXE
        return f'"{sys.executable}" --minimized'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")  # konsol penceresi açılmasın
    interpreter = pythonw if pythonw.exists() else exe
    return f'"{interpreter}" "{config.BASE_DIR / "main.py"}" --minimized'


def _winreg():
    import winreg  # yalnızca Windows'ta bulunur

    return winreg


def is_enabled(reg=None) -> bool:
    if reg is None and not is_supported():
        return False
    reg = reg or _winreg()
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_READ) as key:
            reg.QueryValueEx(key, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False


def set_enabled(enabled: bool, reg=None) -> None:
    if reg is None and not is_supported():
        raise RuntimeError("Windows ile başlatma yalnızca Windows'ta desteklenir.")
    reg = reg or _winreg()
    with reg.CreateKey(reg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            reg.SetValueEx(key, VALUE_NAME, 0, reg.REG_SZ, launch_command())
        else:
            try:
                reg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass
