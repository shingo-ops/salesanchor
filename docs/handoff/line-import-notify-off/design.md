# 設計: 端末通知オフを正本（リポジトリ）へ移す

recon: `docs/handoff/line-import-notify-off/recon.md`
対象ADR: ADR-1090（端末通知の廃止に言及。本便は ADR の決定内容を変えず、記述どおりの実装を正本へ入れる）
PO決定: 2026-11-29「正本を直してから配る」（配布順の二択に対する回答）

## なぜ今これをやるか

PR #5833 の残作業は「端末へ `tools/termux-line-import/client.py` を配布」である。しかし正本のリポジトリ版には 2026-11-26 の
端末通知オフが入っていないため、素直な上書きで配ると通知が復活する。復活すると、廃止の理由そのもの
（Termux:API 無応答で 2844 回連続失敗・1回ごとに約10秒を消費・孫プロセス `termux-api` の取り残し）が
再発する。したがって「正本を直す→配る」の順にする。これは PO 恒久ルール「データの正本1つ」に沿う。

## 何を入れるか（端末の実物からの移植。新規設計はしない）

1. `tools/termux-line-import/client.py` の定数ブロック（`JOB_ID = 4201` の直後）に、端末の実物と**同じ文面**で
   コメント1行と `NOTIFY_ENABLED = False` を置く。
2. 同ファイルの `Outbox._notify` の冒頭に、端末の実物と**同じ文面**の経緯コメント6行と
   `if not NOTIFY_ENABLED:` / `return` を置く。

移植後の受け入れ基準は機械で測れる形にする＝**端末の実物とリポジトリ版の差分が heartbeat 由来の追加だけになること**。

## テストの方針（通知の経路は殺さず、既定オフを固定する）

通知コードは「再開するときは定数を True に戻す」運用のため残る。よって既存9本（下調べでは8本と見ていたが、実装中に `test_enqueue_send_setup_failure_is_notified_and_recorded` の1本が追加で判明した）を消さず、
`NOTIFY_ENABLED` を True に差し替えた状態で走らせて、通知経路の振る舞いを**今後も検査し続ける**。
加えて「既定（False）では通知が出ない」ことを assert する試験を新しく足す。

- 既存9本（recon の表）: `unittest.mock.patch.object(<client モジュール>, 'NOTIFY_ENABLED', True)` を掛けるだけ。
  assert は1文字も変えない（変えると「通知経路が壊れた」を検知できなくなる）。
- 新規（既定オフの固定）: 次の3本を足す。
  1. 送信が accepted のとき `notifier.calls == []`、かつ events 台帳に `stage='sent'` の記録は残る
     （＝記録は残り通知だけ出ない、という廃止時の約束の確認）。
  2. 詰まり（stall）のしきい値超えで `NOTIFY_STALL` の通知が出ない。events の記録は残る。
  3. 取り込み無し（no_import）のしきい値超えで `NOTIFY_NO_IMPORT` の通知が出ない。events の記録は残る。
- `_notify` が早期 return するため、既定では `record('notify','failed')` も発生しない。
  これは意図どおり（通知を出さないのだから失敗も無い）。新規1本目でこれも確認する。

## 対象外（触らない）

- 通知を出している13か所の呼び出し自体（残す。定数1つで止める作りを維持）。
- `termux_notify` の実装・`timeout=10`。
- ADR-1090 の本文。106行の記述は本便で初めて現物と一致するので、修正は不要（recon に経緯を残す）。
- heartbeat の実装（PR #5833 で入った部分）。
- 端末への配布そのもの（本便マージ後の運用作業）。

## 受入条件と検証方法

| # | 基準 | 検証方法（一次情報） |
|---|------|--------------------|
| 1 | 既定で端末通知が出ない | 新規3本（上記）が通る |
| 2 | 通知経路は True に戻せば従来どおり動く | 既存9本が `patch.object(..., True)` 付きで通る（assert 無改変） |
| 3 | 既存の「通知が出ないこと」の4本が無改変で通る | 478-482 / 484-489 / 522-526 / 528-539 |
| 4 | 既存51本＋新規3本＝54本が全部通る | `cd tools/termux-line-import && python3 -m pytest test_android_import.py -q` の件数を報告に載せる |
| 5 | 正本と端末の実物の差が heartbeat 由来だけになる | `diff -u /data/data/com.termux/files/home/line-import/lib/client.py tools/termux-line-import/client.py` の出力に `NOTIFY_ENABLED` が現れないこと |
| 6 | 手元の関所が緑 | pre-commit（husky）と `LOCAL_PRECHECK=1 node scripts/check-process-artifacts.js` |

## 外部・過去事例の参照と我々への応用

- 社内の過去事例（一次情報）: 2026-09〜10 の `tools/line-auto-export/`（毎時の自動書き出し）は、端末上のスクリプトがリポジトリに未登録のまま運用され、
  「端末の実物だけが正しい」状態が続いた。その結果、セッションをまたぐと何が動いているのか現物を読むまで分からず、
  復旧のたびに実機の調査からやり直すことになった。今回の `client.py` の食い違いは同じ病の再発である（端末が先・正本が後）。
  我々への応用: 端末で直した時点で同じ内容を正本へ戻す。本便はその後追いであり、以後は配布を「正本の上書き」だけに限定する。
- 業界の一般則の参照: 設定で機能を止める作り（feature flag / kill switch）は、止めた経路のテストを消すと
  再開時に壊れていることに気づけない、というのが知られた失敗である（Martin Fowler "Feature Toggles" の
  「トグルの両方の経路を試験する」という指針）。
  我々への応用: 既存9本の assert を1文字も変えず、フラグを True に差し替えて走らせ続ける。
  併せて「既定（False）では通知が出ない」を固定する3本を足し、両方の経路を同時に守る。
- 直前の自分たちの失敗の参照: ADR-1090:106 は「`NOTIFY_ENABLED = False` として実装済み」と書いていたが、
  リポジトリの現物にその定数は無かった（recon の引用表）。文書が実装を保証しないという実例であり、
  本便の受入条件5（端末の実物と正本の差分が heartbeat 由来だけ）のように、**機械で測れる形**に落とすことで代える。

## 維持の仕組み

守り手: 人手で守る（理由＝このテストは CI で走らない。`.github/workflows/test.yml:225` が `working-directory: backend`、`backend/pyproject.toml:54` が `testpaths = ["tests"]` のため pytest の対象は `backend/tests` だけで、`tools/**` は push トリガーのパスにも無い）

- 人手の守り方（運用の決め事）: `tools/termux-line-import/` を触る便では、PR 本文に
  `cd tools/termux-line-import && python3 -m pytest test_android_import.py -q` の**実行コマンドと件数**を必ず載せる。
  本便の PR 本文がその最初の実例になる。
- 守りを機械化する案（本便の範囲外）: `tools/**` を対象にしたワークフローを1本足せばこのテストを CI で走らせられる。
  ただし `.github/workflows/` は保護ファイルで GO が要るため、別便として起票する判断を PO に委ねる。

## 弊害・トレードオフ

- 既定オフのまま通知コードを残すので、死んだ経路を抱える。放置せず定数1つで切り替わる形に閉じ込め、
  経緯コメントを現物に残すことで「なぜ残っているか」を読めるようにする。
- このテストは CI で走らない（recon「検査の盲点」）。したがって本便以降も、端末クライアントを触る便では
  手元実行の件数を PR 本文に載せる運用を続ける必要がある。

## 残作業（本便マージ後の運用）

1. 端末へ `tools/termux-line-import/client.py` を配布（配布前に `line-import/backup-...` へ退避）。
2. `monitoring/scripts/register_kuma_monitors.py --apply` を本番 Uptime Kuma に対して実行。
3. `GET /api/health/line-import` が `unknown` から `ok` に変わることを人が確認。
