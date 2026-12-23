# Opus 審査記録: 受信箱スマホ版の絞り込みシート

対象: docs/handoff/inbox-mobile-filter-ui/design.md（起点 origin/main ac5532eb6）
審査者: Claude Opus 5（設計担当）
日時: 2026-12-23

## 判定

APPROVE

## 確かめたこと（一次情報）

1. frontend/src/components/Sheet.tsx を全文（136行）読み、背面スクロールを止める処理が
   無いことを確認した。`useInertWhenClosed` の実体（frontend/src/hooks/useFocusTrap.ts:117-127）は
   `el.inert = !open` のみでスクロールに関与しない。
2. `grep -rniE "scroll-?lock|overflow\s*=\s*.hidden|body\.style"` で
   frontend/src/pages/inbox/useInboxState.ts:344,348,353 の直書きを見つけた。
   `document.body.style.overflow` の書き手が2か所に分かれる状態になることを確認した。
   frontend/src/pages/inbox/InboxThreadHeaderMobile.tsx も Sheet を使うため、
   カルテパネルと Sheet が同じ画面に同時に存在しうる＝取り合いが起きうる。
3. frontend/src/index.css:449-451 と frontend/src/mobile-shell.css:9-13 がどちらも
   min-height であることを確認した。
4. 実機スクショ（1080x2340・dpr=3）を PIL で測り、チップ 44.0 CSS px・
   プルダウン 44.0 CSS px を得た。目視ではなく画素で測った値である。
5. frontend/tests-e2e/visual-language/ の 44px 前提の箇所を grep し、
   assert しているのは inbox-single-column.spec.ts:204 と :1182 の2か所だけで、
   inbox-baseline.spec.ts:107 は記録のみ・絞り込みシートを開かないことを確認した。
6. frontend/src/components/FormField.css の variant 群（例 tabbar は :242 で height を指定）を読み、
   「variant が寸法を変える」のが既存の作法であることを確認した。`filter` の追加はこの型に沿う。

## 指摘して設計に反映させた点

- 当初案は Sheet にだけ背面固定を入れるものだったが、useInboxState.ts の直書きを
  残すと Sheet を閉じたときにカルテパネルのロックが消える。参照カウント付きの
  共通フックに一本化することを必須とした（design §2-3）。
- 選択肢の CSS クラスは送信先言語のシートと共有されている。金型に寄せる以上
  そちらも 36px になることを PO に明示したうえで、正本を割らない方を選んだ。

## 残した穴（意図的・射程外）

- Modal / Drawer にも背面固定は無い。別便で PO に諮る。
- 36px は社内の 44px 基準（WCAG 2.5.5）を下回る。PO 決定（2026-12-23）であり、
  トレードオフを提示したうえでの選択である。コードと PR 本文に記録した。
- Playwright はこの端末で実行できないため、E2E spec の更新は未実行のまま出す。
- 実機の目視確認は ADB が使えず未実施。PO の最終確認に委ねる。
