# recon — secretary-sidebar-entry（秘書の印を左下へ移す件の現状）

この文書は、チャット秘書の印が今どこでどう出ているかを、コードの行で確かめた記録です。

**仕事名**: secretary-sidebar-entry
**日付**: 2026-12-25
**対象ADR**: ADR-1056、ADR-137、ADR-144、ADR-067、ADR-027
**基準**: origin/main 8d76caa19
**親**: [docs/specs/secretary-chat/README.md](../../specs/secretary-chat/README.md)

## ADR 検索の結果

- `docs/adr/FEATURE-INDEX.md:84` … チャット秘書は ADR-1056 が芯。印の場所を定める決定は無く、Scope に「右下の印」と書いてあるだけ。
- ADR-137 … 768px 以上は DesktopShell、767px 以下は MobileShell に組み立てごと切り替える。
- ADR-144・ADR-067・ADR-027 … 金型・デザイントークン・文言は t() を守る。

## file:line 引用表

| 引用先 `path:line` | 確認内容 |
|---|---|
| `frontend/src/App.tsx:156` | ShellSwitch が、PC とスマホの殻の隣に SecretaryChat を1つだけ置く。画面幅が変わっても会話が残る |
| `frontend/src/features/secretary/SecretaryChat.tsx:64` | 窓の開閉（open）は SecretaryChat の中だけの状態 |
| `frontend/src/features/secretary/SecretaryChat.tsx:474` | 右下の印（FloatingActionButton）を PC とスマホの両方で描く |
| `frontend/src/features/secretary/SecretaryChat.tsx:258` | サーバーが 403 を返すと印も窓も消す（352行も同じ） |
| `frontend/src/features/secretary/SecretaryChat.tsx:547` | 出す条件の判定。403 の記録もここ |
| `frontend/src/features/secretary/useSecretaryAccess.ts:10` | 出す条件の正本（会社の設定・super admin・権限2つ） |
| `frontend/src/hooks/useFeatures.ts:26` | 呼ぶたびに `/me/permissions` を取る。条件の判定を2か所に増やすと通信も増える |
| `frontend/src/components/DesktopShell.tsx:211` | PC のサイドメニュー（aside）。中はロゴと nav だけで、下の欄は無い |
| `frontend/src/components/DesktopShell.tsx:163` | メニューを押した後にたたむ処理 |
| `frontend/src/components/DesktopShell.tsx:75` | button に sidebar-item を付ける先例 |
| `frontend/src/sidebar.css:18` | サイドメニューは画面の左に固定・高さは画面いっぱい・縦並び |
| `frontend/src/sidebar.css:118` | nav が残りの高さを全部使い、多いと中で巻く。nav の後ろに置いた物はいつも一番下に見える |
| `frontend/src/sidebar.css:132` | 項目の見た目。button でも同じ形になる（枠なし・幅100%） |
| `frontend/src/sidebar.css:258` | 区切り線の部品（sidebar-divider） |
| `frontend/src/tokens.css:125` | 重なりの順。窓とその幕はサイドメニューより前に出る |
| `frontend/src/components/Drawer.tsx:1` | 窓の金型。閉じると、開く前に選んでいた物へ選択が戻る |
| `frontend/src/components/AppUpdateNotice.css:7` | 新しい版の知らせは右上。左下とは重ならない |
| `frontend/src/locales/ja.json:6596` | 印の名前「秘書に頼む」。en.json にも同じ鍵がある |
| `frontend/tests-e2e/utils/common-mocks.ts:42` | 画面の試験の共通の模擬は秘書の条件を満たさない。今ある基準画像に秘書は出ない |
| `.github/workflows/e2e.yml:298` | 全体の実ブラウザ試験の job は 2026-06-01 から `if: false` で止まっている。`frontend/tests-e2e/desktop-shell.spec.ts` と `frontend/tests-e2e/mobile-shell.spec.ts` は PR で流れない（初めは「流れる」と書いていた誤りを 2026-12-25 に直した） |
| `.github/workflows/e2e.yml:179` | PR で流れる実ブラウザの試験は `visual-language/` の3幅だけ |

## 分かったこと

- FloatingActionButton を製品の中で使うのは SecretaryChat だけ（frontend/src を検索）。
- スマホの殻にはサイドメニューが常に出ていない（引き出しを開いた時だけ）。
- 画面の左下に固定される物は、PC 側には見つからなかった。
- DB と API は、印の場所に関係しない。

## 不明点リスト

- なし。
