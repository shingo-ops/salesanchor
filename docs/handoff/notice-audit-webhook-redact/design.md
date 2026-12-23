# 設計 — 知らせの送り先を変えたときの監査記録から Webhook の鍵を除く

状態: 設計審査済み。PO の実装・合流・本番反映の承認は 2026-12-24 の「離席するので…PRマージ、デプロイまで完走させてくれ」（この件の選択肢1「直し方を設計し、しんごさんに見せます」を選んだ直後の指示）。現在地は [recon.md](recon.md)（docs/handoff/notice-audit-webhook-redact/recon.md）。関連: ADR-129（監査記録では鍵の列を除く・docs/adr/ADR-129-audit-log-coverage-medium.md）・ADR-1095（Webhook の token を記録に入れない・docs/adr/ADR-1095-notice-room-name-sync.md）。

## 1. 目的

- 画面で Webhook の URL を付け替えても、監査記録に鍵（URL の後ろ半分）が残らないようにする。
- 「誰が・いつ・どの送り先の URL を変えたか」は、今と同じく追えるようにする。

## 2. 対象と対象外

- 対象: `backend/app/routers/notifications.py` の送り先を変える API（PATCH）が書く監査記録 1 か所と、その試験。
- 対象外: 作る道・消す道（鍵が入らないことを recon §2-2 で確認済み）。ゲートウェイの記録（K9・別に確かめる）。ほかの Discord の API の監査記録。DB の形・API の形・画面。
- 本番の監査記録の掃除は要らない（recon §2-3: 鍵を含む行は 0 行）。

## 3. 変更前と変更後

変更前（`backend/app/routers/notifications.py:242-244`）:

```python
    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="update", table_name="notification_channels",
                           record_id=channel_id, new_data=update_data)
```

変更後:

```python
    await record_audit_log(db=db, tenant_id=tenant_id, user_id=current_user.id,
                           action="update", table_name="notification_channels",
                           record_id=channel_id, new_data=_audit_new_data(update_data))
```

同じファイルに小さな関数を 1 つ足す（`_channel_response` の近く）:

```python
def _audit_new_data(update_data: dict) -> dict:
    """監査記録用。Webhook の URL は鍵を含むので入れず、変えたことと webhook の番号だけ残す（ADR-129・ADR-1095）。"""
    data = {k: v for k, v in update_data.items() if k != "webhook_url"}
    if "webhook_url" in update_data:
        data["webhook_url_changed"] = True
        data["webhook_id"] = parse_webhook_id(update_data["webhook_url"])
    return data
```

- `parse_webhook_id` は既にこのファイルで使っている（`backend/app/routers/notifications.py:161`）。新しい import は要らない。
- webhook の番号だけでは知らせを送れない（送るには後ろ半分の鍵が要る）。番号は、どの Webhook に替えたかを後から追うために残す。
- 形が違う URL のときは `webhook_id` が `None` になる。それでも `webhook_url_changed: true` は残る。
- UPDATE に使う `update_data` は変えない。DB に入る値は今と同じ。

## 4. 影響の範囲

- 呼び出し元: `_audit_new_data` は上の 1 か所だけから呼ぶ。
- 監査記録の `new_data` の形が変わるのは、URL を変えたときだけ（`webhook_url` の代わりに `webhook_url_changed` と `webhook_id`）。名前だけ・種類だけの変更は今と同じ形。
- 監査記録の `new_data` の `webhook_url` を読んでいる処理: 無い（2026-12-24 `git grep -n "new_data" -- backend/app frontend/src | grep -i webhook` が 0 件）。

## 5. 代替案

| 案 | 中身 | 採らない理由 |
|---|---|---|
| A（採用） | この API の呼び出し側で URL を除く | 変更 1 か所で済み、ほかの監査記録に影響しない |
| B | `record_audit_log` の中で、鍵らしい値を全部伏せる | 50 ファイルの監査記録すべての形が変わりうる。影響を全部調べる必要があり、今回の目的に対して大きすぎる |
| C | URL の鍵の部分だけ `***` に置き換えて残す | 置き換えの正規表現を 1 つ増やすことになる。番号だけ残す A で追える量は同じ |

## 6. リスクと対処

- URL の形が想定外で、番号が取れない → `webhook_id: null` でも `webhook_url_changed: true` は残る。誰がいつ変えたかは追える。
- 将来ほかの鍵の列が PATCH で変えられるようになる → 今回は対象外。そのときは ADR-129 に従い、その API の設計で除く。

## 7. 受け入れの条件

| 基準 | 検証方法 |
|---|---|
| K1: URL を変える PATCH の監査記録に、鍵の文字列が 0 回出る | 試験: `backend/tests/test_notice_room_sync.py` に新しい試験を足す。`record_audit_log` を差し替え、`json.dumps(new_data)` に `_TOKEN_B` と `/api/webhooks/` が含まれないことを確かめる |
| K2: 同じ監査記録に `webhook_url_changed: true` と `webhook_id`（`_HOOK_B`）が入る | 同じ試験で値を確かめる |
| K3: 名前だけの PATCH の監査記録は今と同じ形（`channel_name`・`id`・`tenant_id`） | 試験で `new_data` のキーを確かめる |
| K4: DB に入る URL は今と同じ（新しい URL がそのまま入る） | 既存の試験 `test_patch_url_only_stores_new_room_name` が通る。新しい試験で DB の `webhook_url` も確かめる |
| K5: 本番で、付け替え後も監査記録に `/api/webhooks/` を含む行が 0 行 | 反映後、読み取り専用の鍵で 5 テナントの監査記録を数える（recon §2-3 と同じ SQL） |
| K6: CI がすべて緑 | PR の CI |

## 8. 外部・過去事例

- 外部事例は使わない。理由: 監査記録から鍵を除く決まりは、社内の ADR-129 で既に決まっている。今回はその決まりへの寄せ直しで、新しい判断が無い。
- 社内の手本: `backend/tests/test_discord_notice_rooms.py:416`（監査記録に token が出ないことを確かめる試験）。

## 9. 維持の仕組み

- 新しい試験（K1〜K3）が CI で毎回走る。URL を監査記録に戻す変更が入れば、その試験が落ちる。
- 守り手: `backend/tests/test_notice_room_sync.py`（CI で毎回）・Discord の送り先の API を直すときの設計担当（Claude Opus）

## 10. 設計審査（Architect・同じ AI の自己審査）

- 判定: APPROVE（設計合格）。PO 承認・実装開始の承認は兼ねない。
- 既存の決まりとの整合: ADR-129 §21・§23（鍵の列は除く）と ADR-1095 §22（token を記録に入れない）にそろう。DB・API・権限の正本は変えない。
- 根拠: 鍵が入る道（recon §2-1）と入らない道（§2-2）を行番号で確かめた。本番の 0 行も読み取りで数えた。
- 検証のしかた: K1〜K4 は試験で ○× が出る。K5 は本番の数で ○× が出る。
- 実装の範囲: 1 ファイルの 1 行の差し替え・関数 1 つ・試験 1〜2 本。
- 残っていること: 無し（§4 の読み手の有無は確認済み）。
