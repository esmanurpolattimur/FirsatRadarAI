"""Arka plan zamanlayıcısı (APScheduler).

Zamanlama durumu veritabanında tutulur: bir kaynağın taranma zamanı
`sources.last_success_at + scan_interval_hours` ile hesaplanır. Bu yüzden
uygulama yeniden başlatıldığında zamanlanmış taramalar kaybolmaz; kaçırılan
taramalar ilk kontrolde yapılır.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.collectors.source_manager import SourceManager
from app.core.logger import get_logger

log = get_logger("scheduler")

CHECK_INTERVAL_MINUTES = 15
FIRST_CHECK_DELAY_SECONDS = 30


class SchedulerManager:
    def __init__(self, source_manager: SourceManager, notifications=None, predictions=None) -> None:
        self.sources = source_manager
        self.notifications = notifications  # NotificationManager (isteğe bağlı)
        self.predictions = predictions      # PredictionEngine (isteğe bağlı)
        self.scheduler = BackgroundScheduler(timezone="UTC", job_defaults={"coalesce": True, "max_instances": 1,
                                                                           "misfire_grace_time": 3600})

    def start(self) -> None:
        if self.scheduler.running:
            return
        first = datetime.now(timezone.utc) + timedelta(seconds=FIRST_CHECK_DELAY_SECONDS)
        # Tetikleyici nesne olarak verilir: adla verilen tetikleyiciler paket meta verisinden (entry point)
        # çözülür ve PyInstaller ile paketlenmiş EXE'de bulunamayabilir.
        self.scheduler.add_job(self.check_due_sources, IntervalTrigger(minutes=CHECK_INTERVAL_MINUTES),
                               next_run_time=first, id="scan_due_sources", replace_existing=True)
        if self.notifications is not None:
            self.scheduler.add_job(self.notification_tick, IntervalTrigger(minutes=1),
                                   next_run_time=datetime.now(timezone.utc) + timedelta(seconds=10),
                                   id="notifications", replace_existing=True)
        if self.predictions is not None:
            self.scheduler.add_job(self.prediction_refresh, IntervalTrigger(hours=6),
                                   next_run_time=datetime.now(timezone.utc) + timedelta(minutes=2),
                                   id="predictions", replace_existing=True)
        self.scheduler.start()
        log.info("Zamanlayıcı başladı: %d dakikada bir vadesi gelen kaynaklar taranacak.", CHECK_INTERVAL_MINUTES)

    def check_due_sources(self) -> None:
        try:
            for summary in self.sources.run_due():
                log.info("Zamanlanmış tarama: %s", summary.message)
        except Exception:  # noqa: BLE001 - zamanlayıcı iş parçacığı ölmemeli
            log.exception("Zamanlanmış tarama hatası")

    def prediction_refresh(self) -> None:
        """Arşivi haftada bir (kaynak sıklığına göre) tarar; tahminleri her çalışmada günceller."""
        try:
            from app.ai.prediction import ARCHIVE_SOURCE_KEY

            with self.sources.db.session() as s:
                from app.database.repository import SourceRepository

                src = SourceRepository(s).get_by_key(ARCHIVE_SOURCE_KEY)
                due = src is None or src.last_success_at is None or \
                    datetime.now(timezone.utc) - src.last_success_at >= timedelta(hours=src.scan_interval_hours)
            if due:
                self.predictions.refresh_history(self.sources.client)
            self.predictions.predict_all()
        except Exception:  # noqa: BLE001
            log.exception("Tahmin güncellemesi hatası")

    def notification_tick(self) -> None:
        try:
            self.notifications.tick()
        except Exception:  # noqa: BLE001
            log.exception("Bildirim kontrolü hatası")

    def shutdown(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
