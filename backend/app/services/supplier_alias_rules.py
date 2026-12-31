"""仕入元個別ルール（public.supplier_aliases）の許される値と、CSV の1行の点検。

表の決まり（migrations/057）と同じことは試験で見張る。
"""
from __future__ import annotations

ALIAS_LANGUAGES = ("ja", "en", "ko", "zh")
ALIAS_SOURCES = ("manual", "discord_inbound", "csv_import", "llm_suggested")
DEFAULT_SOURCE = "manual"
CSV_IMPORT_SOURCE = "csv_import"
ALIAS_TEXT_MAX_LENGTH = 500
_INT4_MAX = 2147483647


def _require_id(name: str, value: int) -> int:
    if not 1 <= value <= _INT4_MAX:
        raise ValueError(f"{name} 不正: {value}")
    return value


def parse_import_row(raw: dict) -> dict:
    """CSV の1行を書き込む形にして返す。入れられない行は ValueError(理由)。DB には触らない。"""
    supplier_id_raw = (raw.get("supplier_id") or "").strip()
    alias_text = (raw.get("alias_text") or "").strip()
    if not supplier_id_raw or not alias_text:
        raise ValueError("必須列が空")

    language = (raw.get("language") or "ja").strip()[:2] or "ja"
    if language not in ALIAS_LANGUAGES:
        raise ValueError(f"language 不正: {language}")
    source = (raw.get("source") or "").strip() or CSV_IMPORT_SOURCE
    if source not in ALIAS_SOURCES:
        raise ValueError(f"source 不正: {source}")

    supplier_id = _require_id("supplier_id", int(supplier_id_raw))
    product_id = (
        _require_id("product_id", int(raw["product_id"])) if raw.get("product_id") else None
    )
    confidence = float(raw["confidence"]) if raw.get("confidence") else None
    # NaN はどの比較も偽になるので、ここで落ちる
    if confidence is not None and not 0 <= confidence <= 1:
        raise ValueError(f"confidence 不正: {confidence}")
    if len(alias_text) > ALIAS_TEXT_MAX_LENGTH:
        raise ValueError(f"alias_text 不正: {len(alias_text)} 文字")

    return {
        "supplier_id": supplier_id,
        "alias_text": alias_text,
        "language": language,
        "product_id": product_id,
        "confidence": confidence,
        "source": source,
    }
