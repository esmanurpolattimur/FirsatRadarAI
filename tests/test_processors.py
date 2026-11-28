from datetime import date

import pytest

from app.database.dto import DateEvidence, OpportunityData
from app.database.models import Confidence, DateType, OpportunityCategory as C
from app.processors.classifier import classify
from app.processors.date_extractor import choose, classify_dates, find_dates
from app.processors.validator import validate


@pytest.mark.parametrize("text,expected", [
    ("13 Ocak 2027", [date(2027, 1, 13)]),
    ("13 Oca 2027", [date(2027, 1, 13)]),
    ("13.01.2027 ve 2027-02-03", [date(2027, 1, 13), date(2027, 2, 3)]),
    ("13-15 Ocak 2027", [date(2027, 1, 13), date(2027, 1, 15)]),
    ("28 Şubat - 3 Mart 2027", [date(2027, 2, 28), date(2027, 3, 3)]),
    ("Oct 30 - Dec 04, 2026", [date(2026, 10, 30), date(2026, 12, 4)]),
    ("Dec 01 - 03, 2026", [date(2026, 12, 1), date(2026, 12, 3)]),
    ("Nov 15, 2026 - Jan 10, 2027", [date(2026, 11, 15), date(2027, 1, 10)]),
    ("31 Şubat 2027", []),  # geçersiz tarih uydurulmaz
    ("Sürüm 1.2.2027 değil 12 maddelik", [date(2027, 2, 1)]),
])
def test_find_dates(text, expected):
    assert [d for d, _, _ in find_dates(text)] == expected


def test_classify_date_kinds():
    text = ("Başvurular 1 Aralık 2026 tarihinden itibaren alınacaktır. Son başvuru tarihi: 15 Ocak 2027. "
            "Yarışma 20-22 Mart 2027 tarihlerinde düzenlenecek.")
    kinds = {c.value: c.date_type for c in classify_dates(text)}
    assert kinds[date(2026, 12, 1)] == DateType.APPLICATION_START
    assert kinds[date(2027, 1, 15)] == DateType.APPLICATION_DEADLINE
    assert kinds[date(2027, 3, 20)] == DateType.EVENT_START


def test_choose_marks_ambiguity():
    one = choose(classify_dates("Son başvuru: 15 Ocak 2027."), DateType.APPLICATION_DEADLINE)
    assert one.confidence == Confidence.MEDIUM and not one.ambiguous
    two = choose(classify_dates("Son tarih 15 Ocak 2027. Son tarih 30 Haziran 2027."), DateType.APPLICATION_DEADLINE)
    assert two.ambiguous and two.confidence == Confidence.LOW
    assert choose(classify_dates("Toplantı 5 Mayıs 2027."), DateType.APPLICATION_DEADLINE) is None


@pytest.mark.parametrize("title,cat,sub", [
    ("Yapay Zekâ Hackathonu 2027", C.COMPETITION, "Hackathon"),
    ("Sağlık Datathon'u", C.COMPETITION, "Datathon"),
    ("ASELSAN Uzun Dönem Staj Programı", C.INTERNSHIP, "Staj"),
    ("2205 Lisans Burs Programı", C.SCHOLARSHIP, "Burs"),
    ("BİGG Bireysel Genç Girişim", C.ENTREPRENEURSHIP, "Hızlandırma"),
    ("1001 Destekleme Programı Çağrısı", C.RESEARCH_GRANT, "Destek çağrısı"),
    ("Veri Bilimi Bootcamp", C.EDUCATION, "Eğitim"),
    ("Kış Okulu Duyurusu", C.OTHER, None),
])
def test_classifier(title, cat, sub):
    assert classify(title) == (cat, sub)


def test_validator_drops_absurd_dates_and_flags_inverted():
    item = OpportunityData(title="Test çağrı", source_url="https://a.b", dates=[
        DateEvidence(DateType.APPLICATION_DEADLINE, date(2026, 12, 1), True),
        DateEvidence(DateType.APPLICATION_START, date(2027, 1, 1), True),
        DateEvidence(DateType.EVENT_START, date(2040, 1, 1), True),
    ])
    report = validate(item, date(2026, 11, 28))
    assert report.ok and len(item.dates) == 2 and report.suspicious
    assert not validate(OpportunityData(title="ab", source_url="https://a.b"), date(2026, 11, 28)).ok
