import pytest
import requests

from app.collectors.http_client import (
    AccessBlockedError, HttpError, PoliteHttpClient, RobotsDisallowedError,
)


class FakeResp:
    def __init__(self, status=200, text="", headers=None):
        self.status_code = status
        self.text = text
        self.headers = headers or {"Content-Type": "text/html"}
        self.encoding = "utf-8"
        self.apparent_encoding = "utf-8"
        self.url = ""

    def iter_content(self, chunk_size=65536):
        data = self.text.encode()
        for i in range(0, len(data), chunk_size):
            yield data[i:i + chunk_size]

    def close(self):
        pass


class FakeSession:
    def __init__(self, routes):
        self.routes = routes  # url -> list[FakeResp] (sırayla) veya FakeResp veya Exception
        self.headers = {}
        self.calls = []

    def get(self, url, **kw):
        self.calls.append(url)
        r = self.routes.get(url, FakeResp(404))
        if isinstance(r, list):
            r = r.pop(0) if len(r) > 1 else r[0]
        if isinstance(r, Exception):
            raise r
        r.url = url
        return r


def _client(routes, **kw):
    sleeps = []
    c = PoliteHttpClient(session=FakeSession(routes), sleep=sleeps.append, requests_per_minute=6000, **kw)
    return c, sleeps


def test_robots_disallow_respected():
    c, _ = _client({"https://a.com/robots.txt": FakeResp(200, "User-agent: *\nDisallow: /gizli/"),
                    "https://a.com/acik": FakeResp(200, "ok")})
    assert c.get("https://a.com/acik").text == "ok"
    with pytest.raises(RobotsDisallowedError):
        c.get("https://a.com/gizli/sayfa")


def test_robots_404_allows_and_5xx_disallows():
    c, _ = _client({"https://a.com/x": FakeResp(200, "ok")})  # robots 404
    assert c.get("https://a.com/x").text == "ok"
    c2, _ = _client({"https://b.com/robots.txt": FakeResp(503), "https://b.com/x": FakeResp(200, "ok")})
    with pytest.raises(RobotsDisallowedError):
        c2.get("https://b.com/x")


def test_retry_with_exponential_backoff():
    c, sleeps = _client({"https://a.com/x": [FakeResp(503), FakeResp(503), FakeResp(200, "tamam")]},
                        backoff_base=2.0)
    assert c.get("https://a.com/x").text == "tamam"
    backoffs = [s for s in sleeps if s >= 1]
    assert backoffs == [2.0, 4.0]


def test_retry_after_header_and_giving_up():
    c, sleeps = _client({"https://a.com/x": [FakeResp(429, headers={"Retry-After": "7"})]}, max_retries=2)
    with pytest.raises(HttpError):
        c.get("https://a.com/x")
    assert [s for s in sleeps if s >= 1] == [7.0, 7.0]


def test_connection_error_retried_then_reported():
    c, _ = _client({"https://a.com/x": requests.ConnectionError("bağlantı yok")}, max_retries=1)
    with pytest.raises(HttpError) as e:
        c.get("https://a.com/x")
    assert "Bağlantı kurulamadı" in str(e.value)


def test_blocked_and_captcha_not_bypassed():
    c, _ = _client({"https://a.com/x": FakeResp(403, "yasak")})
    with pytest.raises(AccessBlockedError):
        c.get("https://a.com/x")
    page = "<html><form>Please complete the CAPTCHA</form></html>"
    c2, _ = _client({"https://a.com/y": FakeResp(200, page)})
    with pytest.raises(AccessBlockedError):
        c2.get("https://a.com/y")


def test_size_limit(monkeypatch):
    import app.collectors.http_client as hc

    monkeypatch.setattr(hc, "MAX_BYTES", 100)
    c, _ = _client({"https://a.com/x": FakeResp(200, "x" * 1000)})
    with pytest.raises(HttpError):
        c.get("https://a.com/x")


def test_rate_limit_waits_between_requests():
    c = PoliteHttpClient(session=FakeSession({"https://a.com/x": FakeResp(200, "ok")}),
                         sleep=lambda s: waits.append(s), requests_per_minute=30, respect_robots=False)
    waits = []
    c.get("https://a.com/x")
    c.get("https://a.com/x")
    assert waits and 1.5 < waits[0] <= 2.0
