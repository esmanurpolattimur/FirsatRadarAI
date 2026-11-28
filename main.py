"""FırsatRadar AI giriş noktası.

Aşama 1 durumu: masaüstü arayüzü henüz yok (Aşama 2). Şimdilik komut satırı
veritabanını kurar, başlangıç verisini yükler ve özet gösterir.

Kullanım:
    python main.py              # veritabanını kur ve özet göster
    python main.py backup       # veritabanını yedekle
    python main.py restore DOSYA
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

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
    sub.add_parser("backup")
    r = sub.add_parser("restore")
    r.add_argument("file", type=Path)
    args = parser.parse_args(argv)

    ctx = bootstrap()
    if args.cmd == "backup":
        print(ctx.db.backup(config.BACKUP_DIR))
    elif args.cmd == "restore":
        ctx.db.restore(args.file)
        print("Geri yüklendi.")
    else:
        _summary(ctx)
    ctx.db.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
