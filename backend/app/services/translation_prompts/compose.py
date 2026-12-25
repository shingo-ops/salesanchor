"""指示文の差し込み（Python 版）。secretary-codex/server.mjs の composeTranslation と1文字も違えない（ADR-1096・A17）。

同じ入力と期待の出力の表 compose-cases.json を両方の試験が読む。
差し込みは指示文のファイルに対して1回だけ（差し込んだ値の中の {{…}} はそのまま残る）。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).resolve().parent
_MARK_RE = re.compile(r"\{\{glossary\}\}\n|\{\{customer_messages\}\}")
_PROMPT_FILES = {
    ("inbound", "ja"): "translate-in-ja.txt",
    ("inbound", "en"): "translate-in-en.txt",
    ("outbound", "ja"): "translate-out-ja.txt",
    ("outbound", "en"): "translate-out-en.txt",
}


@lru_cache(maxsize=None)
def _read(name: str) -> str:
    # 改行を変換しないで読む（Node の readFileSync と同じ）
    return (_DIR / name).read_bytes().decode("utf-8")


def answer_schema() -> dict:
    """答えの形（JSON Schema）。"""
    return json.loads(_read("translate-schema.json"))


def compose_translation(
    *,
    direction: str,
    target_language: str,
    text: str,
    glossary: str,
    customer_messages: list[str],
) -> str:
    def _fill(match: re.Match[str]) -> str:
        if match.group(0) == "{{customer_messages}}":
            # JSON.stringify と同じ形（空白を入れない・日本語はそのまま）
            return json.dumps(customer_messages, ensure_ascii=False, separators=(",", ":"))
        return "" if glossary == "" else f"\n{glossary}\n\n"

    return _MARK_RE.sub(_fill, _read(_PROMPT_FILES[(direction, target_language)])) + text


__all__ = ["answer_schema", "compose_translation"]
