"""FırsatRadar AI giriş noktası.

Kullanım:
    python main.py                  # masaüstü uygulamasını aç
    python main.py summary          # komut satırında özet
    python main.py backup           # veritabanını yedekle
    python main.py restore DOSYA    # yedekten geri yükle
    python main.py demo [--remove]  # DEMO kayıtları ekle/sil (gerçek ilan değildir)
    python main.py scan [kaynak]    # kaynakları tara (ör. scan tubitak); --due: yalnızca vadesi gelenler
    python main.py add-link URL     # bir ilan bağlantısını elle ekle
    python main.py match [-n 5]     # uygunluk puanlarını hesapla, en uygun fırsatları göster
    python main.py predict --refresh  # TÜBİTAK arşivinden geçmişi topla ve tahmin üret (--accuracy, --all)
    python main.py notify           # hatırlatmaları kontrol et (--test: deneme, --history N: geçmiş)
    python main.py --minimized      # pencere açmadan tepside başla (Windows açılışı için)
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import config
from app.database.models import Confidence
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


def _print_matches(ctx, n: int, show_all: bool) -> None:
    from sqlalchemy import select

    from app.ai.recommendation import format_match
    from app.database.models import Opportunity, OpportunityMatch, OpportunityStatus, Project
    from app.database.repository import SettingsRepository

    print(f"{ctx.matcher.match()} fırsat puanlandı.\n")
    with ctx.db.session() as s:
        tz = SettingsRepository(s).get("timezone")
        names = dict(s.execute(select(Project.id, Project.name)).all())
        q = (select(OpportunityMatch, Opportunity).join(Opportunity)
             .where(OpportunityMatch.project_id.is_(None)).order_by(OpportunityMatch.score.desc()))
        shown = 0
        for m, o in s.execute(q):
            if not show_all and (m.hard_blockers or o.status in (OpportunityStatus.CLOSED, OpportunityStatus.CANCELLED)):
                continue
            print(format_match(o, m, names, tz))
            print("\n" + "-" * 72 + "\n")
            shown += 1
            if shown >= n:
                break


def _predict(ctx, args) -> None:
    from app.ai.prediction import PredictionEngine, list_predictions
    from app.collectors.http_client import PoliteHttpClient
    from app.ui import labels as L

    pe = PredictionEngine(ctx.db)
    if args.refresh:
        print("TÜBİTAK duyuru arşivi taranıyor (ilk seferde birkaç dakika sürebilir)…")
        r = pe.refresh_history(PoliteHttpClient(requests_per_minute=40))
        print(f"{r['pages']} sayfa, {r['records']} açılış duyurusu, {r['added']} yeni geçmiş kaydı. En eski: {r['oldest']}")
    print(pe.predict_all())
    if args.accuracy:
        acc = pe.accuracy()
        print(f"Geriye dönük test: {acc['backtest_count']} tahmin, ortalama hata {acc['backtest_mae']} gün, "
              f"pencere isabeti %{acc['backtest_within']}")
        for conf, (n, pct) in acc["by_confidence"].items():
            print(f"  {L.CONFIDENCE[Confidence(conf)]:6} güven: {n} tahmin, %{pct} isabet")
    for v in list_predictions(ctx.db, relevant_only=not args.all):
        print(f"[TAHMİN] {v.start:%d.%m.%Y}–{v.end:%d.%m.%Y} · güven {L.CONFIDENCE[v.confidence]} · "
              f"{v.history_count} geçmiş dönem · uygunluk {v.relevance:.0f} · {v.program_name[:80]}")


def _notify(ctx, args) -> None:
    from sqlalchemy import select

    from app.database.models import Notification
    from app.ui_text import fmt_datetime

    nm = ctx.notifications
    if args.test:
        print("Deneme bildirimi gönderildi." if nm.send_test() else "Deneme bildirimi gönderilemedi.")
        return
    if args.history:
        with ctx.db.session() as s:
            from app.notifications.notification_rules import GROUPED_MARKER

            q = (select(Notification).where((Notification.suppressed_reason.is_(None))
                                            | (Notification.suppressed_reason != GROUPED_MARKER))
                 .order_by(Notification.created_at.desc()).limit(args.history))
            for n in s.scalars(q):
                state = ("teslim edildi" if n.delivered_at else
                         f"bastırıldı: {n.suppressed_reason}" if n.suppressed_reason else
                         f"hata: {n.delivery_error}" if n.delivery_error else "bekliyor")
                print(f"{fmt_datetime(n.created_at)} [{n.priority.value}] {n.title} — {state}")
        return
    print(f"{nm.tick()} bildirim teslim edildi.")


def _console_utf8() -> None:
    """Windows konsolu (cp1254/cp857) Türkçe çıktıda UnicodeEncodeError vermesin; pencereli
    paketlenmiş uygulamada konsol yoksa print çıktısı yok sayılır."""
    import io
    import os

    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        if stream is None:
            setattr(sys, name, io.TextIOWrapper(open(os.devnull, "wb"), encoding="utf-8"))
        elif hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def main(argv: list[str] | None = None) -> int:
    _console_utf8()
    parser = argparse.ArgumentParser(prog="firsatradar")
    parser.add_argument("--minimized", action="store_true", help="Pencere açmadan sistem tepsisinde başla")
    parser.add_argument("--self-test", metavar="RAPOR.json",
                        help="Kurulumu sına (pencere, veritabanı, bildirim, ağ) ve sonucu JSON olarak yaz")
    parser.add_argument("--no-network", action="store_true", help="Öz testte ağ isteği yapma")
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
    mt = sub.add_parser("match", help="Uygunluk puanlarını hesapla ve en uygun fırsatları göster")
    mt.add_argument("-n", type=int, default=5, help="Gösterilecek fırsat sayısı")
    mt.add_argument("--all", action="store_true", help="Kapanmış ve engelli fırsatları da göster")
    pr = sub.add_parser("predict", help="Geçmiş dönemlere dayalı çağrı tahminleri")
    pr.add_argument("--refresh", action="store_true", help="Önce TÜBİTAK duyuru arşivini tara")
    pr.add_argument("--all", action="store_true", help="Uygunluğa bakmadan bütün tahminleri göster")
    pr.add_argument("--accuracy", action="store_true", help="Geriye dönük test sonuçlarını göster")
    nt = sub.add_parser("notify", help="Hatırlatmaları kontrol et ve bekleyen bildirimleri göster")
    nt.add_argument("--test", action="store_true", help="Deneme bildirimi gönder")
    nt.add_argument("--history", type=int, metavar="N", help="Son N bildirimi listele")
    args = parser.parse_args(argv)

    if args.self_test:
        from app.selftest import run_self_test

        return run_self_test(args.self_test, network=not args.no_network)

    ctx = bootstrap()
    try:
        if args.cmd is None:
            from app.ui.app import run_gui

            return run_gui(ctx, minimized=args.minimized)
        if args.cmd == "summary":
            _summary(ctx)
        elif args.cmd == "backup":
            print(ctx.db.backup(config.BACKUP_DIR))
        elif args.cmd == "restore":
            ctx.db.restore(args.file, pre_restore_dir=config.BACKUP_DIR / "geri_yukleme_oncesi")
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
            if ctx.matching_service:
                ctx.matching_service.flush_now()  # çıkmadan önce yeni ilanları puanla
        elif args.cmd == "match":
            _print_matches(ctx, args.n, args.all)
        elif args.cmd == "notify":
            _notify(ctx, args)
        elif args.cmd == "predict":
            _predict(ctx, args)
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
