"""Uygulama önyüklemesi: klasörler, loglama, veritabanı ve başlangıç verisi.

Arayüz (Aşama 2) ve zamanlayıcı bu nesneyi kullanarak başlatılır.
"""

from __future__ import annotations

from dataclasses import dataclass

import config
from app.core.logger import get_logger, setup_logging
from app.database.connection import Database
from app.seed.initial_data import seed_initial_data, sync_sources

log = get_logger("application")


@dataclass
class AppContext:
    db: Database
    matcher: object | None = None          # app.ai.matcher.MatchingEngine
    matching_service: object | None = None  # olaylarla otomatik yeniden puanlama
    notifications: object | None = None     # app.notifications.notification_manager.NotificationManager


def bootstrap(database_url: str | None = None, seed: bool = True, services: bool = True) -> AppContext:
    config.ensure_dirs()
    setup_logging(config.LOGS_DIR)
    db = Database(database_url or config.database_url())
    db.create_schema()
    if seed:
        with db.session() as s:
            seed_initial_data(s)
            sync_sources(s)
        # Adaptörü olan kaynaklar "doğrulanmış" görünür; ağ isteği yapılmaz.
        from app.collectors.registry import COLLECTORS
        from app.database.repository import SourceRepository

        with db.session() as s:
            for src in SourceRepository(s).list():
                if src.key not in ("manual", "tubitak_archive"):  # bunlar ilan toplayıcısı değildir
                    src.integration_verified = src.key in COLLECTORS
    ctx = AppContext(db=db)
    if services:
        from app.ai.matcher import MatchingEngine, MatchingService

        ctx.matcher = MatchingEngine(db)
        ctx.matching_service = MatchingService(ctx.matcher)
        ctx.matching_service.attach()
        from app.notifications.notification_manager import NotificationManager

        ctx.notifications = NotificationManager(db)
        ctx.notifications.attach()
    log.info("%s %s başlatıldı. Veri klasörü: %s", config.APP_NAME, config.APP_VERSION, config.DATA_DIR)
    return ctx
