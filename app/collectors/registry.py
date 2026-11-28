"""Kayıtlı kaynak adaptörleri.

Burada bulunan her adaptör gerçek kaynak verisiyle test edilmiştir; ilgili
kaynak `integration_verified=True` olarak işaretlenir. Adaptörü olmayan
kaynaklar "Bekliyor" görünür ve taranmaz.
"""

from __future__ import annotations

from app.collectors.base_collector import BaseCollector
from app.collectors.event_sources.devpost import DevpostCollector
from app.collectors.official_sources.teknofest import TeknofestCollector
from app.collectors.official_sources.tubitak import TubitakCollector

COLLECTORS: dict[str, type[BaseCollector]] = {
    c.key: c for c in (DevpostCollector, TubitakCollector, TeknofestCollector)
}
