"""Profil ve portföy girişleri için ortak doğrulama yardımcıları."""

from __future__ import annotations

from urllib.parse import urlsplit

from app.processors.normalizer import normalize_text


class ValidationError(ValueError):
    """Kullanıcıya gösterilecek Türkçe doğrulama hatası."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


def clean_str(value: str | None, *, max_len: int | None = None, field: str = "") -> str | None:
    if value is None:
        return None
    v = value.strip()
    if not v:
        return None
    if max_len and len(v) > max_len:
        raise ValidationError(field, f"En fazla {max_len} karakter olabilir.")
    return v


def require_str(value: str | None, field: str, label: str, max_len: int | None = None) -> str:
    v = clean_str(value, max_len=max_len, field=field)
    if not v:
        raise ValidationError(field, f"{label} boş bırakılamaz.")
    return v


def clean_url(value: str | None, field: str) -> str | None:
    v = clean_str(value, max_len=500, field=field)
    if v is None:
        return None
    if "://" not in v:
        v = "https://" + v
    parts = urlsplit(v)
    if parts.scheme not in ("http", "https") or "." not in parts.netloc:
        raise ValidationError(field, "Geçerli bir web adresi girin (ör. https://github.com/kullanici/proje).")
    return v


def clean_list(values: list[str] | str | None) -> list[str]:
    """Virgül/satır ile ayrılmış metni ya da listeyi tekrarsız, sıralı listeye çevirir."""
    if values is None:
        return []
    if isinstance(values, str):
        values = values.replace("\n", ",").split(",")
    seen: set[str] = set()
    out: list[str] = []
    for item in values:
        s = item.strip()
        key = normalize_text(s)
        if s and key not in seen:
            seen.add(key)
            out.append(s)
    return out


def same_name(a: str | None, b: str | None) -> bool:
    """Türkçe karakter ve büyük/küçük harf farkını yok sayarak karşılaştırır."""
    return normalize_text(a) == normalize_text(b)
