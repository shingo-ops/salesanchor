"""役割（ロール）を書き換える試験を1つずつにする札（設計 docs/handoff/ci-test-shared-collisions/design.md §18-2）。

役割の表はクラスタ全体で1つなので、使い捨て DB を分けても同時に書き換えるとぶつかる。

決めごと:
- 札の間に入れるのは、役割を作る・変える文と、役割の移行だけ。DB の作成と表の準備は入れない（ほかの試験を長く待たせないため）。
- 札は入れ子にしない。毎回新しい接続で札を取るので、入れ子にすると自分を待って止まる。
- 札の中で、ほかの札（tenant_schema_lock・public_bootstrap_lock・ops_control_lock）を取る関数を呼ばない。
  ほかの札の中でもこの札を取らない。
"""
from __future__ import annotations

import os
from contextlib import contextmanager

_LOCK_KEY = 1024001  # 役割の表の札。ほかの札（1012002・20260623・2147483647）と重ねない


@contextmanager
def role_catalog_lock():
    import psycopg2

    url = os.getenv("RLS_ADMIN_DATABASE_URL") or os.getenv("TEST_PG_URL")
    if not url:
        raise RuntimeError("role_catalog_lock には RLS_ADMIN_DATABASE_URL か TEST_PG_URL が要る")
    conn = psycopg2.connect(url.replace("postgresql+asyncpg://", "postgresql://", 1))
    try:
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute("SELECT pg_advisory_lock(%s)", (_LOCK_KEY,))
        try:
            yield
        finally:
            cur.execute("SELECT pg_advisory_unlock(%s)", (_LOCK_KEY,))
    finally:
        conn.close()
