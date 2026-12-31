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

未実行。本番へ書く前に、対象の1行・件数・戻し方を PO に示して合意を得る。合意の記録と実行の結果は、この下に書き足す。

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
