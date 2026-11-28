"""FırsatRadar AI giriş noktası.

Kullanım:
    python main.py                  # masaüstü uygulamasını aç
    python main.py summary          # komut satırında özet
    python main.py backup           # veritabanını yedekle
    python main.py restore DOSYA    # yedekten geri yükle
    python main.py demo [--remove]  # DEMO kayıtları ekle/sil (gerçek ilan değildir)
    python main.py scan [kaynak]    # kaynakları tara (ör. scan tubitak); --due: yalnızca vadesi gelenler
    python main.py add-link URL     # bir ilan bağlantısını elle ekle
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
        sources = [x for x in SourceRepository(s).list() if x.key != "manual"]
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
    sc = sub.add_parser("scan", help="Kaynakları tara")
    sc.add_argument("source", nargs="?", help="Kaynak anahtarı (ör. tubitak). Boşsa bütün aktif kaynaklar.")
    sc.add_argument("--due", action="store_true", help="Yalnızca vadesi gelen kaynaklar")
    al = sub.add_parser("add-link", help="Bir ilan bağlantısını elle ekle")
    al.add_argument("url")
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
        elif args.cmd in ("scan", "add-link"):
            from app.collectors.source_manager import SourceManager

            sm = SourceManager(ctx.db)
            if args.cmd == "add-link":
                results = [sm.add_manual_link(args.url)]
            elif args.source:
                results = [sm.run_source(args.source, force=True)]
            else:
                results = sm.run_due() if args.due else sm.run_all()
            for r in results:
                print(r.message)
                for e in r.errors[:5]:
                    print("   -", e)
            if not results:
                print("Taranacak kaynak yok.")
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
