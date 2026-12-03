# 実装の審査記録: Chrome の見張りの記録の欄（ADR-1085 便L1）

- 枝: release/chrome-op-log-impl（origin/main 起点）。指示書: card-op-log.md（a738764b6）。設計: design-op-log.md 第3版。
- 行番号は指示書の行番号（origin/main cc594d044）と作業場所の実物が合うことを確かめた（`ref_allow_check` は :117〜:186）。

## 1. `return False` の全部の行と付けた名（生出力）

```
94:        return False
96:        return False
123:            return False, "agent"
126:            return False, "shape"
129:            return False, "shape"
133:            return False, "tab"
136:            return False, "tab"
140:            return False, "no_map"
143:            return False, "url_changed"
146:            return False, "too_old"
148:            return False, "epoch"
151:            return False, "order"
154:            return False, "stale"
158:            return False, "not_in_map"
161:            return False, "not_in_map"
167:                return False, "deny_word"
172:                return False, "not_listed"
176:                return False, "not_listed"
180:                return False, "not_listed"
183:            return False, "not_listed"
186:        return False, "error"
```

- :94・:96 は別の関数（`ref_allow_check` の外）で、触っていない。
- 対応: :123 agent／:126・:129 shape／:133・:136 tab／:140 no_map／:143 url_changed／:146 too_old／:148 epoch／:151 order／:154 stale／:158・:161 not_in_map／:167 deny_word／:172・:176・:180・:183 not_listed／:186 error。

## 2. `ref_allow_check` の使われ方（生出力）

```
117:def ref_allow_check(hi, t, ti, st, sid, tab_id, tiers, now):
352:                    ref_ok, ref_info = ref_allow_check(hi, t, ti, st, sid, tab_id, tiers, now)
```

- 定義（:117）のほかに戻り値を使う所は :352 の1か所だけ。ここは `ref_ok` が真のときだけ `rec.update(ref_info)` を呼ぶ（今のまま）。

## 3. 試験の生出力の最後の10行

```
PASS T-L9 _log_detail が例外: log_detail_error=true・欄なし・ref_check あり・判定は T-L1 と同じ
PASS T-L10b tabId 無しの左押し・同意あり: tab_id=null・tab_status=none・site=null
PASS T-L11 一覧の外の link は ref_href を残さず ref_href_listed=false・生の記録に宛先も検索語も無い
PASS T-L12 数えの台本: 終了コード0
PASS T-L12 K1a 欠け 1
PASS T-L12 K1b サイト不明 1（tab_status=none 1）
PASS T-L12 危ない操作の候補 2行
PASS T-L12 読めない行 1
PASS T-L12 偽の記録ファイルの中身が流す前と同じ
DONE pass=263 fail=0
```

## 4. 直す前のコードで T-L の試験が落ちること（直す前の hooks を一時の場所に写して T-L 入りの試験を流した生出力）

```
FAIL T-L1 確かめ済み自社アプリの場所の左押し・同意なし code=2 d={'ts': '2026-11-23T01:01
FAIL T-L2 同意ありは consent_pass で同じ欄 code=0 d={'ts': '2026-11-23T01:01:41Z', 'session': 's1', '
FAIL T-L3 一覧の外のボタンを番号で押す: 名前が残り ref_check=deny_word code=2 d={'ts': '202
FAIL T-L4 61秒前の覚えの番号は ref_check=too_old・名前あり code=2 d={'ts': '2026-11-23T01:02:44Z
FAIL T-L5 覚えに無い番号は ref_check=not_in_map・名前なし code=2 d={'ts': '2026-11-23T01:01:44Z',
FAIL T-L6 developers.google.com は site のみ・site_path なし d={'ts': '2026-11-23T01:01:41Z', 'session':
FAIL T-L7 通した後に確かめ直し無しの次は tab_unverified・tab_status=unknown・site=null code1=
FAIL T-L8 カード番号の形の名前は ref_name_masked=true・名前なし d={'ts': '2026-11-23T01:01:44Z
259:AttributeError: module 'chrome_op_guard' has no attribute '_log_detail'
```

- 直す前は T-L9 が `guard._log_detail` を差し替える所で AttributeError になり、そこで試験が止まった。そのため T-L10b・T-L11・T-L12 は直す前では流れていない（落ちた T-L1〜T-L8 の行は上のとおり。行は先頭110字で切ってある）。
