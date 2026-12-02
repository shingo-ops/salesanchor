# 実装の審査記録: 「1」なしの名前を63に広げる（ADR-1085 便M1）

土台: origin/main e845f3de7cdadfb3f46536c877905a55434d3e83。カード: 枝 release/chrome-default-no-consent-m1 の dc77a131e。すべて生出力。

## 1. tiers.json の差分と button_names の確かめ
```
 docs/handoff/browser-operation-delegation/hooks/tiers.json | 2 +-
 1 file changed, 1 insertion(+), 1 deletion(-)
button_names 件数: 63 重なり: 0 設計の塊と同じ並び: True
deny_words を含む名前: 0 []
```

## 2. deny_words を含む名前（chrome_op_guard.py の _deny_norm と同じ整え方）
```
deny_words を含む名前: 0 []
```

## 3. chrome-allowlist-usage.py
512cd5884 の frontend/src で作った控え:
```
names 63 paths 282 empty []
```
土台の main の frontend/src で控えと比べた結果:
```
# 一覧の名前の使い所

- 名前の数: 63・使い所のパスの数（延べ）: 282
増えた使い所 0
```

## 4. 直す前の tiers.json（土台の物）で、T-M だけ足した試験
```
FAIL T-M13 一覧の名前「確認画面へ →」の ref 左押しは通る code=2 d={'ts': '2026-11-23T01:01:44Z', 's
FAIL T-M13 一覧の名前「AND（全部一致）」の ref 左押しは通る code=2 d={'ts': '2026-11-23T01:01:44Z', 
FAIL T-M14 設計の一覧と tiers.json の button_names が数も中身も並びも一致（63件） design=63 tiers=5
DONE pass=275 fail=3
```
（FAIL の行の後ろの診断は省略。T-M13 は2件とも code=2、T-M14 は design=63 tiers=5。）

## 5. 直した後の試験の最後の15行
```
PASS T-M2 名前「English」の ref 左押しは同意へ（ref_check=not_listed）
PASS T-M3 名前「基本情報」の ref 左押しは同意へ（ref_check=not_listed）
PASS T-M4 名前「パスワードを表示」の ref 左押しは同意へ（ref_check=not_listed）
PASS T-M5 名前「 次へ」の ref 左押しは同意へ（ref_check=not_listed）
PASS T-M6 名前「詳細フィルタ (3)」の ref 左押しは同意へ（ref_check=not_listed）
PASS T-M7 名前「AND(全部一致)」の ref 左押しは同意へ（ref_check=not_listed）
PASS T-M8 自社アプリの computer:type は同意へ
PASS T-M9 自社アプリの form_input は同意へ
PASS T-M10 自社アプリの computer:key（space・Tab・Down・Tab space）は4回とも同意へ
PASS T-M11 一覧の名前を覚えた後でも coordinate だけの左押しは同意へ
PASS T-M12 外のサイトで一覧の名前の ref 左押しは同意へ
PASS T-M13 一覧の名前「確認画面へ →」の ref 左押しは通る
PASS T-M13 一覧の名前「AND（全部一致）」の ref 左押しは通る
PASS T-M14 設計の一覧と tiers.json の button_names が数も中身も並びも一致（63件）
DONE pass=278 fail=0
```
T-M5 は名前に前の半角空白を残せた（覚えの中の名前は空白つきのまま）ので、`button " 次へ"` をそのまま使った。ref_check=not_listed。

## 6. chrome-op-log-count.py を偽の記録（試験用に別に作った5行）に流した表3と合計の行
```
## 表3: 「1」なしで通した物（ref_allow）

| site | ref_role | 名前 | 数 |
|---|---|---|---|
| app.salesanchor.jp | button | 次へ | 2 |
| app.salesanchor.jp | link | /crm/leads | 1 |
| app.salesanchor.jp | tab | (タブ) | 1 |

自社アプリのボタンを「1」で通した数: 1
自社アプリのボタンを一覧で通した数: 2

```
