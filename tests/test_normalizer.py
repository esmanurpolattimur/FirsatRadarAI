from app.processors.normalizer import dedup_key, normalize_text, normalize_url


def test_turkish_normalization():
    assert normalize_text("Yapay Zekâ İLE Görüntü İşleme!") == "yapay zeka ile goruntu isleme"
    assert normalize_text("ŞIĞÜÖÇ şığüöç") == "siguoc siguoc"


def test_url_normalization():
    assert normalize_url("HTTPS://WWW.Example.com/a/?utm_source=x&b=2&a=1#frag") == "https://example.com/a?a=1&b=2"


def test_dedup_key_period_sensitive():
    assert dedup_key("Hackathon", "X", "2025") != dedup_key("Hackathon", "X", "2026")
    assert dedup_key("Hackathon!", "x ", "2026") == dedup_key("hackathon", "X", "2026")
