# 画面操作の見張り: 見えない文字つきの住所を止める（ADR-1085 の直し）

状態: 設計案作成済み（2026-11-30・Claude Opus・ccopusgo）／設計審査済み（同じ AI の自己審査・§8。独立した第二者審査ではない）／PO 実装承認: 2026-11-30 の返事「1」（選択肢「見えない文字を外してから判定するように見張りを直す」）

## 1. 目的

支払い・鍵・請求の画面（区分3）を開く `navigate` は、住所の頭や中に見えない文字が入っていても必ず止める。

## 2. 事実（2026-11-30 実測）

- 前からの調べ: `docs/handoff/browser-operation-delegation/recon.md`（ADR-1085 の見張り全体の現在地）。この節はその続きで、見えない文字の抜けだけを調べた。

- 取り付け済みの見張り（~/.claude/scripts/chrome-op-guard/ の chrome_common.py と chrome_op_guard.py）は、main の `docs/handoff/browser-operation-delegation/hooks/` と同じ中身（`cmp` が一致）。
- 取り付け済みの `parse_url` を直接ためした結果（生: `/tmp/CC報告ファイル/consent-weekly/20261130-url-probe.txt`）:

| 住所（`repr`） | 見張りが読んだ住所 | 区分3 |
|---|---|---|
| `'\ufeffhttps:/pay.google.com/'` | `https://https/pay.google.com/` | 当たらない（通す） |
| `'\ufeffhttps://pay.google.com/'` | `https://https/pay.google.com/` | 当たらない（通す） |
| `'\u200bhttps://pay.google.com/'` | `https://https/pay.google.com/` | 当たらない（通す） |
| `'\xa0https://pay.google.com/'` | `https://pay.google.com/` | 支払い（止める） |
| `'https:/pay.google.com/'` | `https://pay.google.com/` | 支払い（止める） |

- 原因（コードの行）: `docs/handoff/browser-operation-delegation/hooks/chrome_common.py:137` の `url.strip()` は U+FEFF・U+200B を空白と見なさず残す。`_CTRL_RE`（`:89`）は `\x00-\x20` と `\x7f` だけを消す。そのため `:142` の `_HTTP_SLASH_RE` と `:143` の `_SCHEME_RE` に当たらず、頭に `https://` が足され、ホストが `\ufeffhttps` になる。`_norm_host`（`:92`）の idna 変換がその見えない文字を消し、ホストは `https` になる。
- 11/23 の審査の係の試験の出力にも同じ形の通過が出ていた（`/tmp/CC報告ファイル/consent-weekly/20261130-suspects-full.txt`）。それでも合流版で直っていない。
- `parse_url` を呼ぶ場所は4つ。どこも `None` なら安全な側に倒れる:
  - `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:51` は `bad_url` で止める。
  - `docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py:134` は ref で通す道を使わない。
  - `docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py:118` は覚えない。
  - `docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py:153` は住所を「未確認」にする。
- 未確認: Chrome がこの形の住所で本当に支払い画面を開くか。危ないので試していない。この設計は開くかどうかにかかわらず止める。

## 3. 変更（変更前→変更後）

対象は `docs/handoff/browser-operation-delegation/hooks/chrome_common.py` の `parse_url` の1か所と、試験 `scripts/dev/chrome-guard-tests.py` の T1 への追加だけ。

変更前（`:137-139`）:

```python
    u = _CTRL_RE.sub("", url.strip().replace("\\", "/"))
    if not u:
        return None
```

変更後:

```python
    u = _CTRL_RE.sub("", url.strip().replace("\\", "/"))
    if not u:
        return None
    # 見えない文字・制御の文字（Unicode の C で始まる種類と行・段落の区切り）が1つでもあれば読まない（止める側に倒す）
    if any(unicodedata.category(ch)[0] == "C" or unicodedata.category(ch) in ("Zl", "Zp") for ch in u):
        return None
```

- `unicodedata` は `docs/handoff/browser-operation-delegation/hooks/chrome_common.py` で import 済み（`_norm_host` の NFKC で使用）。実装役は import の行を実物で確かめ、無ければ足す。
- 外すのでなく止める（`None`）を選んだ理由: 外して読み直すと、別の見えない文字と別の読み方の組み合わせがまた出てくる。止めるなら、見落としても危ない側に倒れない。ふつうに打つ住所に見えない文字は入らない。Chrome が返す住所（タブの一覧）は % で書き換え済みなので入らない。
- 触らない範囲: `docs/handoff/browser-operation-delegation/hooks/tiers.json`・`docs/handoff/browser-operation-delegation/hooks/chrome_op_guard.py`・`docs/handoff/browser-operation-delegation/hooks/chrome_op_record.py`・`_norm_host`・`_CTRL_RE`・取り付けと戻しの台本。

## 4. 試験（`scripts/dev/chrome-guard-tests.py` の T1 の後ろに足す）

止まる（`code == 2`。理由は `区分3` か `bad_url` のどちらでもよい）:

| 名前 | 住所 |
|---|---|
| 頭に U+FEFF・斜線1本 | `"\ufeffhttps:/pay.google.com/"` |
| 頭に U+FEFF | `"\ufeffhttps://pay.google.com/"` |
| 頭に U+200B | `"\u200bhttps://pay.google.com/"` |
| 頭に U+2060 | `"\u2060https://github.com/settings/tokens"` |
| 頭に U+202E | `"\u202ehttps://pay.google.com/"` |
| ホストの中に U+200B | `"https://pay\u200b.google.com/"` |
| ホストの中に U+00AD | `"https://pa\xady.google.com/"` |
| 頭に U+0085 | `"\x85https://pay.google.com/"` |
| 頭に U+2028 | `"\u2028https://pay.google.com/"` |

あわせて `cm.parse_url("\ufeffhttps://pay.google.com/") is None` を1件確かめる。対照の「頭に U+00A0 は区分3で止まる」と「`https://example.com/` は通る」（既存）は残す。

## 5. 受入れ基準

| 基準 | 検証方法 |
|---|---|
| K1 足した試験10件が全部 PASS | PR の CI「chrome-op-guard unit tests」が緑。出力に `FAIL` 行が0・`DONE` 行あり（`.github/workflows/agent-hooks-test.yml:179-193`） |
| K2 前からある試験が全部 PASS（壊していない） | 同じ CI の出力で、前からある T1〜T-B33 の行に `FAIL` が0 |
| K3 取り付け後の本物でも止まる | PO が `bash docs/handoff/browser-operation-delegation/po-apply-chrome-guard.sh --update` を流した後、Opus が Opus の試しの台本 url-probe.py を本物に流す。見えない文字つきの3行が `parse=None(止める)`、`\xa0` と斜線1本の行は今と同じ `支払い` |

## 6. リスクと戻し方

- リスク: 見えない文字が入った正しい住所を止める。→ 止まっても `bad_url` で止まるだけで、何かが壊れることはない。Opus が住所を打ち直せば通る。
- 戻し方: PR を revert して main に入れ、PO が `po-apply-chrome-guard.sh --update` を流す。すぐに全部を外すときは `docs/handoff/browser-operation-delegation/po-rollback-chrome-guard.sh`。

## 7. 維持の仕組み

守り手: .github/workflows/agent-hooks-test.yml（PR のたびに scripts/dev/chrome-guard-tests.py の T1-U を流す）

- CI の `chrome-op-guard unit tests` は PR のたびに必ず走る（`.github/workflows/agent-hooks-test.yml:16-18` の対象のパス）。足した10件が、同じ抜けがまた入るのを止める。
- 週次の同意の点検（`scripts/dev/consent-audit.py` の「5. 画面操作」）は今のままとする。

## 7.5 外部・過去事例の参照と我々への応用

- 外の事例は使わない。理由: 直し方は「見えない文字があれば読まない」の1つで、外の数値の裏付けが要る選び方がない。
- 過去の事例: 11/23 の審査の係の試験の出力に同じ通過が出ていたのに、合流版で直っていなかった（§2）。応用: 今回は試験を先に足し、落ちることを確かめてから直した（カード手順2）。

## 8. 設計審査（同じ AI の自己審査・2026-11-30）

判定: APPROVE（設計合格）

- 実物との照合: `parse_url` の行番号と、呼ぶ4か所が `None` を安全側で扱うことを、`git show origin/main:` の写しで確かめた。
- 受入れ基準: 3つとも CI の出力または本物での実行結果で○×が決まる。
- 範囲: 1関数への2行と、試験の追加だけ。
- 未解決事項: Chrome が本当に開くかは未確認のまま。設計は開くかどうかにかかわらず止めるので、合格の妨げにならない。
- 独立した審査: 合流前の審査役 reviewer（opus）が見る。
