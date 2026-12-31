## なぜ

`docs/handoff/codex-solo-dev/design.md` に、表の列崩れと実物確認結果に合わない説明があるため。

## 何を変えたか

- K9/M2 の検証コマンドを、表を壊さず実行できる `-e` 2指定（`gpt-5.6-terra\|gpt-reserve` 相当）に修正
- §27-2 の試験説明を、`test_install_check.py:30-56` と `85-97` が実物を読み、読んだ値から期待値を作る事実に修正
- §27-4 で示したモデル確認手順を §11 の維持の仕組みに1行追加

## 変更規模

小（2ファイル）

## 概要

設計書と、今回明示的に許可されたPR本文の記録ファイルだけを修正しました。コード、試験、台本、本番設定は変更していません。

## チェックリスト

### リリース PR（develop→main）の相乗り確認（ADR-135）

書類のみのため対象外。

### 標準ワークフロー確認

- [x] 免除（自律クラフト：書類のみの小さな修正）
- recon: docs/handoff/codex-solo-dev/recon.md
- 設計: docs/handoff/codex-solo-dev/design.md
- 対象ADR: ADR-1003
- 対象ADR: ADR-1015
- 対象ADR: ADR-1029
- 対象ADR: ADR-1033
- 設計仕様書（あるべき姿）: 対象外（既存設計書の書類修正）
- 触るファイル: docs/handoff/codex-solo-dev/design.md, docs/handoff/codex-solo-dev/review-opus.md, .claude-pipeline/codex-design-review-fixes-pr-body.md
- 削除するファイル: docs/handoff/codex-solo-dev/design.md
（ファイル自体は削除せず、差分で削除・変更した行があるファイルを列挙）
- 区分: B-3
- PO承認: 不要（B）
- Opus 審査記録: docs/handoff/codex-solo-dev/review-opus.md
- 変更の中身: K9/M2 の検証コマンドを表を壊さず実行できる `-e` 2指定（`gpt-5.6-terra\|gpt-reserve` 相当）に修正。§27-2 の説明を `tools/codex-cli/tests/test_install_check.py:30-56`・`85-97` の実物確認結果に一致させ、§11 にモデル確認手順を追加。審査記録を追加し、PR本文をテンプレートの見出しと必須欄に合わせた。

### 共通
- [ ] テストを追加・更新した（書類のみ）
- [x] `ja.json` / `en.json` のキー数が一致している（UI テキスト変更なし）

### セキュリティ
- [x] ハードコードされたシークレットがない
- [x] ユーザー入力を適切にバリデーションしている（対象外）

## 検査結果

- `git diff --check`: 成功
- `bash scripts/dev/check-before-submit.sh`: 成功（終了コード0、落ちた検査0件）
- push時の提出前検査: 成功（終了コード0、落ちた検査0件）
