"""Kurallara uyan HTTP istemcisi.

- Her istekten önce robots.txt kontrol edilir (RFC 9309: 4xx → serbest,
  5xx/erişilemez → tamamen yasak sayılır).
- Alan adı başına hız sınırı uygulanır.
- 429/5xx ve bağlantı hatalarında üstel geri çekilme (exponential backoff).
- CAPTCHA, oturum duvarı veya erişim engeli aşılmaya çalışılmaz; ayrı bir
  hata olarak raporlanır.
- Yanıt boyutu sınırlıdır; sayfa içeriği güvenilmeyen veri olarak ele alınır.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests

import config
from app.core.logger import get_logger

log = get_logger("http")

USER_AGENT = f"Mozilla/5.0 (compatible; {config.APP_ID}/{config.APP_VERSION}; kisisel firsat asistani)"
MAX_BYTES = 5_000_000
TIMEOUT = 25
RETRY_STATUSES = {429, 500, 502, 503, 504}
_BLOCK_MARKERS = ("captcha", "cf-challenge", "are you a robot", "robot olmadığınızı", "access denied")


class CollectorError(Exception):
    """Kaynaktan veri alınamadı (kullanıcıya gösterilebilir Türkçe mesaj)."""


class RobotsDisallowedError(CollectorError):
    pass


class AccessBlockedError(CollectorError):
    """CAPTCHA, oturum duvarı veya erişim engeli. Aşılmaya çalışılmaz."""


class HttpError(CollectorError):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class Response:
    url: str
    status: int
    text: str
    content_type: str

    def json(self):
        import json

        return json.loads(self.text)


class PoliteHttpClient:
    def __init__(self, *, requests_per_minute: int = 20, max_retries: int = 3, backoff_base: float = 2.0,
                 session: requests.Session | None = None, sleep: Callable[[float], None] = time.sleep,
                 respect_robots: bool = True) -> None:
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT,
                                     "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"})
        self.min_interval = 60.0 / max(1, requests_per_minute)
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.sleep = sleep
        self.respect_robots = respect_robots
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}
        self._lock = threading.Lock()
        self.request_count = 0

    # ------------------------------------------------------------------ #
    def _throttle(self, host: str) -> None:
        with self._lock:
            last = self._last_request.get(host)
            now = time.monotonic()
            wait = 0.0 if last is None else self.min_interval - (now - last)
            self._last_request[host] = now + max(0.0, wait)
        if wait > 0:
            self.sleep(wait)

    def _robots_for(self, scheme: str, host: str) -> RobotFileParser | None:
        """None → her şey serbest. Kural dosyası erişilemezse her şey yasak sayılır."""
        key = f"{scheme}://{host}"
        if key in self._robots:
            return self._robots[key]
        rp = RobotFileParser()
        robots_url = f"{key}/robots.txt"
        try:
            self._throttle(host)
            r = self.session.get(robots_url, timeout=TIMEOUT)
            self.request_count += 1
            if 400 <= r.status_code < 500:
                parser = None
            elif r.status_code >= 500:
                rp.parse(["User-agent: *", "Disallow: /"])
                parser = rp
            else:
                rp.parse(r.text.splitlines())
                parser = rp
        except requests.RequestException as e:
            log.warning("robots.txt alınamadı (%s): %s — kaynak bu tarama için yasak sayıldı.", robots_url, e)
            rp.parse(["User-agent: *", "Disallow: /"])
            parser = rp
        self._robots[key] = parser
        return parser

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlsplit(url)
        rp = self._robots_for(parts.scheme, parts.netloc)
        # robots.txt ürün adına göre eşleşir; tam User-Agent'ın ilk parçası "Mozilla" olduğu için
        # bu uygulamaya özel kurallar ("User-agent: FirsatRadarAI") ancak ürün adıyla uygulanır.
        return True if rp is None else rp.can_fetch(config.APP_ID, url)

    # ------------------------------------------------------------------ #
    def get(self, url: str, params: dict | None = None, *, accept: str | None = None) -> Response:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            raise CollectorError(f"Desteklenmeyen adres: {url}")
        if not self.allowed(url):
            raise RobotsDisallowedError(f"robots.txt bu sayfanın taranmasına izin vermiyor: {url}")

        headers = {"Accept": accept} if accept else {}
        attempt = 0
        while True:
            attempt += 1
            self._throttle(parts.netloc)
            try:
                r = self.session.get(url, params=params, headers=headers, timeout=TIMEOUT, stream=True)
                self.request_count += 1
                body = self._read_limited(r)
            except requests.RequestException as e:
                if attempt <= self.max_retries:
                    self._backoff(attempt, url, str(e))
                    continue
                raise HttpError(f"Bağlantı kurulamadı: {_short(e)}") from e

            if r.status_code in RETRY_STATUSES and attempt <= self.max_retries:
                retry_after = _retry_after(r)
                self._backoff(attempt, url, f"HTTP {r.status_code}", retry_after)
                continue
            if r.status_code in (401, 403) or _looks_blocked(r.status_code, body):
                raise AccessBlockedError(
                    f"Kaynak erişimi engelledi (HTTP {r.status_code}). Oturum duvarı veya CAPTCHA aşılmaz; "
                    "kaynağı manuel takip edin.")
            if r.status_code >= 400:
                raise HttpError(f"HTTP {r.status_code}: {url}", r.status_code)
            return Response(r.url, r.status_code, body, r.headers.get("Content-Type", ""))

    def _read_limited(self, r: requests.Response) -> str:
        chunks, total = [], 0
        for chunk in r.iter_content(chunk_size=65536):
            total += len(chunk)
            if total > MAX_BYTES:
                r.close()
                raise HttpError(f"Yanıt çok büyük (> {MAX_BYTES // 1_000_000} MB).")
            chunks.append(chunk)
        raw = b"".join(chunks)
        encoding = r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1" else None
        if encoding is None:
            encoding = r.apparent_encoding or "utf-8"
        return raw.decode(encoding, errors="replace")

    def _backoff(self, attempt: int, url: str, reason: str, retry_after: float | None = None) -> None:
        delay = retry_after if retry_after is not None else self.backoff_base ** attempt
        delay = min(delay, 120.0)
        log.info("Tekrar denenecek (%s, %d. deneme, %.0f sn): %s", reason, attempt, delay, url)
        self.sleep(delay)


def _retry_after(r: requests.Response) -> float | None:
    value = r.headers.get("Retry-After")
    try:
        return float(value) if value else None
    except ValueError:
        return None


def _looks_blocked(status: int, body: str) -> bool:
    if status not in (200, 403, 429, 503):
        return False
    head = body[:20000].lower()
    return len(body) < 60000 and any(m in head for m in _BLOCK_MARKERS) and "<form" in head


def _short(e: Exception) -> str:
    s = str(e)
    return s if len(s) < 200 else s[:200] + "…"
