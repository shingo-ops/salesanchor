# recon: 道具の一覧が2か所にある（電話秘書 便A）

調査日: 2026-11-29 / 調査: Claude Opus 5（設計担当が一次情報を直読み）
基準: `origin/main` = `c299e9f71`（PR #5837 マージ後）

## いま道具の一覧はどこにあるか

| 置き場 | 中身 | 出どころ |
|---|---|---|
| 受付 | 道具3本の定義（名前・題・英語の説明・引数の形・読み取り専用の印）をコードに直接書いている | `backend/app/ops/phone_secretary/server.py:131`（`TOOL_MISSED_CALLS`）・`:166`（`TOOL_CALL_BACK`）・`:203`（`TOOL_LABEL_CALLER`） |
| 受付 | その3つを並べた一覧 | `backend/app/ops/phone_secretary/server.py:247`（`TOOL_DEFS`） |
| 受付 | 脳に見せる `tools/list` はこの一覧から作る（権限で絞る） | `backend/app/ops/phone_secretary/server.py:1064-1072` |
| 受付 | 道具ごとに要る権限の表 | `backend/app/ops/phone_secretary/oauth.py` の `TOOL_REQUIRED_SCOPE`（`backend/app/ops/phone_secretary/server.py:1067` から参照） |
| 端末 | 3本の実行本体（ローカル窓口と受付からの仕事票の両方が同じコードを通る） | `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/ToolExecutor.java:37` 以降 |

→ **宣言（受付）と実装（端末）が別の場所にある**。片方だけ増やしても検査は何も言わないので、
静かに食い違う。PO の決まり「データの正本を分散させない」に反する。

## 端末が受付と話す経路（既にあるもの・便Aで流用する）

- 取りに行く: `POST /<prefix>/device/pull`（`backend/app/ops/phone_secretary/server.py:294`・最大25秒待つ）
- 結果を返す: `POST /<prefix>/device/result`（同 `:295`）
- 承認の返事: `POST /<prefix>/device/approve`（同 `:296`）
- 端末の認証: `Authorization: Bearer <端末の鍵>`（環境変数 `SECRETARY_DEVICE_TOKEN`）
- 仕事票を端末向けに仕上げる1か所: `backend/app/ops/phone_secretary/server.py:531`（`_prepare_job_for_device`）
- 端末側の見張り: `tools/phone-secretary-app/src/java/jp/salesanchor/phonesecretary/CloudLinkWorker.java:141`
  （`kind == "approval"` と道具の仕事票で分岐）

## 受付の状態の置き場

- `SECRETARY_DATA_DIR`（既定 `/data`）配下の1か所にまとめる作法（`backend/app/ops/phone_secretary/server.py:62`）。
  既にある置き場のファイル: path.txt / calls.jsonl / access.jsonl（同 `:63-67`）、passphrase.hash /
  tokens.json / authz-lockout.json / auth.jsonl（`backend/app/ops/phone_secretary/oauth.py:57-69`）。
  （置き場のファイル名はリポジトリ内のパスではないので、関所に実在を調べられないよう囲まない）
  いずれも環境変数で場所を変えられる（決め打ちしていない）。

## 脳（AI）の付け替えについて確認したこと

- 接続の受け入れは **RFC 7591 の動的登録**で、相手を限定する許可リストが**無い**
  （`backend/app/ops/phone_secretary/oauth.py:413`）。
- 戻り先の制限は**方式だけ**（https、または localhost の http）で、会社名・ドメインで絞っていない
  （同 `:395-404`）。
- 受付のコード内の「ChatGPT」「OpenAI」の記述は**すべてコメント**で、動きを変えている箇所は0件
  （`grep -nriE "chatgpt|openai" backend/app/ops/phone_secretary/*.py` の結果はコメント行のみ）。

→ 受付を変えずに別の脳（Claude / Gemini / Grok など標準の道具呼び出しに対応するもの）を繋げられる。
ただし実際に繋いで確かめたのは ChatGPT 1社だけ（2026-11-28 に `tools/call` 200 を実測）。

## 既にある自動試験

- `backend/tests/ops/test_phone_secretary.py`：12本（`device/pull` と二段構えの承認・鍵違い・
  承認の期限が設定どおりかを見るものを含む）。便Aで形を変えるので、ここに追加・修正が入る。
