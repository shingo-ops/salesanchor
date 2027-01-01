# 権限の一覧に「翻訳の用語を管理」を1行足す（1回だけのデータ変更）

親: `docs/specs/inbox/translation-glossary/design.md` §2-2・§8／決定: ADR-1101・ADR-1007（権限の行は migration に書かない）。
手本: `docs/handoff/permission-keys-conditions-categories/data-change-1/README.md`。

## 目的

用語カードを認める・直す・外す・提案する人を分けるための権限 `translation.terms.manage` を、`public.permissions` に足す。
用語カードの受け口が本番に出る前に足す。逆の順番だと、誰も認められない時間ができる。
所有者と管理者には、一覧からの計算で届く（`backend/app/auth/system_roles.py`）。役割ごとの行は足さない。

## 足す行

| key | resource | action | description | category |
|---|---|---|---|---|
| `translation.terms.manage` | `translation` | `terms_manage` | 翻訳の用語を認める・直す・外す・全社共通に提案する | メッセージ |

## 状態

実行済み（2027-01-02）。戻しは流していない。

| 項目 | 記録 |
|---|---|
| PO の合意 | 2027-01-02 01:39 ごろ JST に「1」（「1. 足してよい」）。流す操作は同意票（ADR-1033）の2行で示し、別に「1」を受けた |
| 1回目の票（01:45 JST） | 予行演習は動かなかった。自動の確かめが保留し、票の1行だけが使用済みになった。本番への変更なし |
| 事前確認（01:46 JST・読み取り専用の鍵） | 一覧 138 件、resource が translation の行 0 件 |
| DRY-RUN（2回目の票） | `INSERT 0 1`・件数ガード通過・1行を表示・ROLLBACK・`DRYRUN_OK` |
| 本実行 | `INSERT 0 1`・件数ガード通過・`COMMIT_NEXT`・COMMIT・`COMMIT_DONE` |
| 事後確認（01:57 JST・読み取り専用の鍵） | 一覧 139 件、足した行 1 件 |
| 流した中身（shasum） | `01_dryrun.sql` 5816194b075136ca65368fe87f4e063f1b206896、`01_apply.sql` 9956091ceec469cabb11377c418b7736471e5b45。前後で同じ |

## 順序

| 段 | ファイル | 流す人 | 鍵 |
|---|---|---|---|
| 1 事前確認 | `00_precheck_read.sql` | Opus | 読み取り専用の鍵 |
| 2 DRY-RUN（最後に巻き戻す） | `01_dryrun.sql` | Opus | 書き込みの鍵。PO の合意の後だけ |
| 3 本実行 | `01_apply.sql` | Opus | 同上 |
| 4 事後確認 | `02_verify_read.sql` | Opus | 読み取り専用の鍵 |
| 戻し | `09_rollback_dryrun.sql` → `09_rollback_apply.sql` | Opus | 書き込みの鍵。PO の合意の後だけ |

流す命令の形は手本の README と同じ。流す前後で shasum を取り、コミットの中身と同じことを記録する。
戻しを流してよいのは、用語カードの受け口が本番に無い時だけ。受け口がある時は、先に受け口を戻す。

## 想定

| 項目 | 事前（2027-01-01 実測） | 事後 |
|---|---|---|
| 一覧の件数 | 138 | 139 |
| resource が translation の行 | 0 | 1 |

違えば、書き込みに進まずに止める。
