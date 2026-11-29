"""端末（Termux LINE取込）の定期点検（heartbeat）が止まっていないかの外形監視。

既存の public.import_jobs.created_at / public.line_import_devices.last_used_at は
「新規メッセージが0件のときサーバーへ一切送らない」運用のため、静かな夜と端末が寝ている
空白を区別できない。端末が15分おきに送る合図（last_heartbeat_at）だけが、取り込みの
有無に関係なく「生きている」ことを示す。

URL名 /api/health/line-import を変えないこと: backend/app/middleware/rate_limit.py と
backend/app/middleware/session_guard.py の _SKIP_PATHS が "/api/health" を startswith で
拾うため、1分おきの監視でもレート制限・セッションハイジャック検知に当たらない。別名にすると
その保護が外れ、監視自体が制限に引っかかる。
"""
import logging
import os
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.line_import_devices import newest_heartbeat

router = APIRouter(prefix='/health')
logger = logging.getLogger(__name__)

DEFAULT_STALE_MINUTES = 120


def _stale_minutes() -> int:
    """LINE_IMPORT_HEARTBEAT_STALE_MINUTES（既定120分）。

    合図は15分周期。Doze（省電力）による遅れを見込んで8回分の余裕を取った値が既定。
    数値でない/0以下なら既定にフォールバックする（落ちないこと）。
    """
    raw = os.getenv('LINE_IMPORT_HEARTBEAT_STALE_MINUTES', '').strip()
    if not raw:
        return DEFAULT_STALE_MINUTES
    try:
        value = int(raw)
    except ValueError:
        logger.warning("LINE_IMPORT_HEARTBEAT_STALE_MINUTES を読めない（既定%d分を使う）", DEFAULT_STALE_MINUTES)
        return DEFAULT_STALE_MINUTES
    return value if value > 0 else DEFAULT_STALE_MINUTES


def _iso(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return value.isoformat()


@router.get('/line-import')
async def line_import_freshness(db: AsyncSession = Depends(get_db)):
    """監視スクリプトは応答コードしか見ないため、状態はHTTPコードで表す。

    unknown(合図が一度も無い)=200・ok=200・stale(しきい値超過)=503・error(DB失敗)=503。
    unknown を200にするのは意図的: サーバーを先に出しても端末更新までの間に赤が出ない
    （出すと「本当の赤」が埋もれる）。端末更新後に手で200/okを確認する。
    認証なし。返すのは時刻と経過分だけで、顧客データは含めない
    （既存 /api/health が稼働状態を公開済みなのと同じ水準）。
    """
    threshold_minutes = _stale_minutes()
    try:
        last_heartbeat_at = await newest_heartbeat(db)
    except Exception as e:
        logger.error("LINE取込 heartbeat 鮮度チェック失敗 - %s", e)
        return JSONResponse(status_code=503, content={'status': 'error'})

    if last_heartbeat_at is None:
        return {'status': 'unknown', 'last_heartbeat_at': None, 'gap_minutes': None,
                'threshold_minutes': threshold_minutes}

    gap_minutes = int((datetime.now(timezone.utc) - last_heartbeat_at).total_seconds() // 60)
    body = {'last_heartbeat_at': _iso(last_heartbeat_at), 'gap_minutes': gap_minutes,
            'threshold_minutes': threshold_minutes}
    if gap_minutes > threshold_minutes:
        return JSONResponse(status_code=503, content={'status': 'stale', **body})
    return {'status': 'ok', **body}
