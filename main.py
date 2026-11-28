"""FırsatRadar AI giriş noktası.

Kullanım:
    python main.py                  # masaüstü uygulamasını aç
    python main.py summary          # komut satırında özet
    python main.py backup           # veritabanını yedekle
    python main.py restore DOSYA    # yedekten geri yükle
    python main.py demo [--remove]  # DEMO kayıtları ekle/sil (gerçek ilan değildir)
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import config
from app.core.application import bootstrap
from app.database.repository import OpportunityRepository, SourceRepository, UserRepository


def _summary(ctx) -> None:
    with ctx.db.session() as s:
        user = UserRepository(s).primary()
        sources = SourceRepository(s).list()
        counts = OpportunityRepository(s).count_by_status()
        print(f"{config.APP_NAME} {config.APP_VERSION}")
        print(f"Veritabanı: {ctx.db.path}")
        if user:
            print(f"Profil: {user.university} / {user.department} / {user.grade}. sınıf")
            print(f"  {len(user.skills)} beceri, {len(user.interests)} ilgi alanı, {len(user.projects)} proje")
        active = sum(1 for x in sources if x.is_active)
        verified = sum(1 for x in sources if x.integration_verified)
        print(f"Kaynaklar: {len(sources)} kayıtlı, {active} aktif, {verified} entegrasyonu doğrulanmış")
        print(f"Fırsatlar: {sum(counts.values())}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="firsatradar")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("summary")
    sub.add_parser("backup")
    r = sub.add_parser("restore")
    r.add_argument("file", type=Path)
    d = sub.add_parser("demo")
    d.add_argument("--remove", action="store_true")
    args = parser.parse_args(argv)

    ctx = bootstrap()
    try:
        if args.cmd is None:
            from app.ui.app import run_gui

            return run_gui(ctx)
        if args.cmd == "summary":
            _summary(ctx)
        elif args.cmd == "backup":
            print(ctx.db.backup(config.BACKUP_DIR))
        elif args.cmd == "restore":
            ctx.db.restore(args.file)
            print("Geri yüklendi.")
        elif args.cmd == "demo":
            from app.seed.demo_data import load_demo, remove_demo

            with ctx.db.session() as s:
                if args.remove:
                    print(f"{remove_demo(s)} DEMO kayıt silindi.")
                else:
                    today = datetime.now(ZoneInfo(config.DEFAULT_TIMEZONE)).date()
                    print(f"{load_demo(s, today)} DEMO kayıt eklendi (gerçek ilan değildir).")
        return 0
    finally:
        ctx.db.dispose()


if __name__ == "__main__":
    sys.exit(main())
