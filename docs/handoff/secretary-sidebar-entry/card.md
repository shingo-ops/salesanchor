# カード — 秘書の印を PC のサイドメニューの左下へ移す

この文書は、秘書の印の置き場を変える実装の手順です。

- 枝: `release/secretary-sidebar-entry`
- 設計: `docs/handoff/secretary-sidebar-entry/design.md`（親）
- 目的: PC の画面の右下に秘書の印を出さず、サイドメニューの一番下から秘書の窓を開けるようにする
- 状態: PO 実装承認済み（2026-12-25 チャット「サイドメニューの左下に移動させてくれ」「PRマージ、デプロイまで完走させてくれ。」）
- 担当: クラウドの Sonnet（実装）。Opus は審査・PR 作成・マージ判断

読んだ節（docs/handoff/design-partner-card-ops/guards/）: 00-common.md・04-worktree.md・10-executor.md。
照合結果: 命令は cd で始める・1手順の命令は1つずつ流す・作業場所は公式の道具で作る・push は -u を付ける。どれもこのカードと依頼文に入れた。
「作業場所」は、依頼文の手順で作った場所のフルパスに置き換える。

## 1. 直してよいファイル（これ以外は触らない）

1. `frontend/src/features/secretary/useSecretaryWindow.ts`（新規）
2. `frontend/src/features/secretary/useSecretaryWindow.test.tsx`（新規）
3. `frontend/src/features/secretary/SecretaryChat.tsx`
4. `frontend/src/features/secretary/SecretaryChat.test.tsx`
5. `frontend/src/App.tsx`
6. `frontend/src/components/DesktopShell.tsx`
7. `frontend/src/components/DesktopShell.test.tsx`
8. `frontend/src/sidebar.css`
9. `frontend/tests-e2e/visual-language/secretary-entry.spec.ts`（新規。§7 の直しで追加）

`frontend/tests-e2e/desktop-shell.spec.ts` と `frontend/tests-e2e/mobile-shell.spec.ts` は §7 で変更前の中身に戻す。

## 2. 変更

### 2-1. useSecretaryWindow.ts（新規）

    /**
     * 秘書の窓の開閉と、出してよいかの 1 か所。
     * ShellSwitch（App.tsx）が 1 回だけ呼び、サイドメニューの項目と SecretaryChat の両方へ渡す。
     */
    import { useCallback, useEffect, useState } from "react";
    import { useSecretaryAccess } from "./useSecretaryAccess";

    export interface SecretaryWindow {
      visible: boolean;
      open: boolean;
      openWindow: () => void;
      closeWindow: () => void;
      forbid: () => void;
    }

    export function useSecretaryWindow(): SecretaryWindow {
      const { allowed } = useSecretaryAccess();
      const [forbidden, setForbidden] = useState(false);
      const [open, setOpen] = useState(false);
      const visible = allowed && !forbidden;

      // 出せなくなったら閉じに戻す（また出せるようになった時に、窓が勝手に開かないため）
      useEffect(() => {
        if (!visible) setOpen(false);
      }, [visible]);

      const openWindow = useCallback(() => setOpen(true), []);
      const closeWindow = useCallback(() => setOpen(false), []);
      const forbid = useCallback(() => setForbidden(true), []);
      return { visible, open, openWindow, closeWindow, forbid };
    }

### 2-2. SecretaryChat.tsx

- 冒頭の説明の「画面の右下の印から開くチャットの窓」を「チャットの窓。PC はサイドメニューの左下、スマホは右下の印から開く」にする。
- `InnerProps` を `{ isMobile: boolean; secretary: SecretaryWindow }` にする。`const [open, setOpen] = useState(false);` を消し、`const { open, openWindow, closeWindow, forbid } = secretary;` にする。
- `close` の中の `setOpen(false)` を `closeWindow()` に、`onForbidden()` の2か所を `forbid()` にする。
- 印は `{isMobile && (<FloatingActionButton icon={<LeadChatIcon />} label={t("secretary.open")} aboveTabbar onClick={openWindow} />)}` にする。
- 末尾の `SecretaryChat` は次の形にする。`useSecretaryAccess` の import は消す。

      export function SecretaryChat({ isMobile, secretary }: InnerProps) {
        if (!secretary.visible) return null;
        return <SecretaryChatInner isMobile={isMobile} secretary={secretary} />;
      }

### 2-3. App.tsx（ShellSwitch だけ）

    const secretary = useSecretaryWindow();
    …
    {isMobile ? (
      <MobileShell />
    ) : (
      <DesktopShell onOpenSecretary={secretary.visible ? secretary.openWindow : undefined} />
    )}
    <SecretaryChat isMobile={isMobile} secretary={secretary} />

### 2-4. DesktopShell.tsx

- `export default function DesktopShell({ onOpenSecretary }: { onOpenSecretary?: () => void })` にする。
- `</nav>` の直後、`</aside>` の前に足す。`LeadChatIcon` と `ICON` は今ある import を使う。

      {/* 下の欄: 項目が多くて nav が巻いても、いつも左下に見える */}
      {onOpenSecretary && (
        <div className="sidebar-footer">
          <div className="sidebar-divider" />
          <button
            type="button"
            className="sidebar-item"
            onClick={() => {
              handleSidebarNavClick();
              onOpenSecretary();
            }}
          >
            <span className="sidebar-icon"><LeadChatIcon size={ICON.base} /></span>
            <span className="sidebar-label">{t("secretary.open")}</span>
          </button>
        </div>
      )}

- 受信箱の項目の `sidebar-icon`・`sidebar-label` の書き方と違う所があれば、受信箱の書き方に合わせて報告に書く。

### 2-5. sidebar.css（`.sidebar-nav-items` のスクロールバーの指定の後）

    /* 下の欄（nav の外。縮まないので、いつも一番下に見える） */
    .sidebar-footer {
      flex-shrink: 0;
      padding-bottom: var(--space-2);
    }

色の直値・新しいトークン・新しい文言・新しい印は足さない。

## 3. 試験（今ある試験は消さない・弱めない）

SecretaryChat.test.tsx
- 試験用の包み `Harness({ isMobile })` を作る。`useSecretaryWindow()` を呼び、PC の時だけ `secretary.visible` なら `t("secretary.open")` の名前の button（押すと openWindow）を描き、`<SecretaryChat isMobile={isMobile} secretary={secretary} />` を並べる。`renderChat` と661行付近の isMobile の試験はこの包みを使う。ほかの期待は変えない。
- (a) PC では `.comp-fab` が 0 個、スマホでは 1 個。

useSecretaryWindow.test.tsx
- (b) 条件を満たす→開く→条件を外す→また満たす、で open が false のまま。
- (c) forbid の後は visible が false。

DesktopShell.test.tsx
- (d) `onOpenSecretary` を渡すと `.sidebar-footer` の中に名前の合う button が1つあり、`nav` の中には無い。押すと1回呼ばれ、`sidebar-expanded` が外れる。
- (e) 渡さないと `.sidebar-footer` が無い。

desktop-shell.spec.ts（実ブラウザ）。`/me/permissions` の模擬に `is_super_admin: true`、`enabled_features: ["secretary_chat"]`、`invoices.create` を足した describe を新しく作る。
- (f) 1280×800 と 1280×400 で、項目が見え、左端が 0〜54px の中から始まり、下端と画面の下端の差が 0〜24px。`.comp-fab` は 0 個。1280×400 では nav の scrollHeight が clientHeight より大きいことも確かめる。
- (g) 押すと秘書の窓が1つ見え、サイドメニューから `sidebar-expanded` が外れる。閉じると項目に選択（focus）が戻る。
- (h) 今ある模擬（秘書の条件なし）では `.sidebar-footer` が 0 個。

mobile-shell.spec.ts（実ブラウザ）。同じ条件の模擬で
- (i) 390×844 で `.comp-fab` が 1 個、`.sidebar-footer` が 0 個。押すと秘書の窓が見える。

(d)(f)(g) は、直す前のコードで落ちることも流して記録する。

## 4. 停止条件と禁止

- このカードに無い変更が要る・行の中身がカードと合わない時は、直さずに `NEEDS_DECISION:` で終える。行番号のずれは記録して続ける。
- PR を作らない。マージしない。本番に接続しない。台帳（active-work.d）と docs を変えない。基準画像（snapshots）を作り直さない。
- Bash に psql の語を書かない。commit 文は Write でファイルに書いて `git commit -F` で流す。git は1命令ずつ流す。
- 1つの発言は600文字以内にし、長い報告は番号付きに分ける。

## 5. 手順

手順1 §2 と §3 を作る。

手順2 検査と試験
    cd 作業場所/frontend && npm ci
    cd 作業場所/frontend && npx tsc --noEmit
    cd 作業場所/frontend && npm run check:all
    cd 作業場所/frontend && npx vitest run src/features/secretary src/components src/pages/inventory
    期待する出力: どれも exit 0。

手順3 実ブラウザの試験
    cd 作業場所/frontend && npx playwright test desktop-shell.spec.ts mobile-shell.spec.ts --project=chromium
    期待する出力: exit 0、全部 passed。ブラウザを用意できない時は飛ばさず、理由の原文を報告に書いて手順4へ進む（CI で確かめる）。

手順4 commit と push
    git add で §1 のファイルだけを足し、`git commit -F` で commit する（1行目 `feat: move secretary entry to the bottom of the desktop sidebar`、末尾 `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`）。
    cd 作業場所 && git diff origin/main --numstat
    cd 作業場所 && git push -u origin release/secretary-sidebar-entry
    cd 作業場所 && git ls-remote origin release/secretary-sidebar-entry
    期待する出力: §1 のファイルと設計の docs だけ。push した番号が手元の commit と同じ。

## 6. 報告

- 受領確認: 最初に「カードを受領」と1行書く。
- 完了報告に手順2〜4 の結果の行、直す前・直した後の試験の結果、(a)〜(i) と試験の名前の対応を書く。
- 止まった時は、手順の番号・最後のコマンド・止まった理由の原文を書く。
- 最後の行は `DONE`、`BLOCKED: 理由`、`NEEDS_DECISION: 内容` のどれか。

## 7. 追補（2026-12-25）実ブラウザの試験を CI で流れる場所へ移す

§3 の (f)〜(i) と §5 の手順3・手順4 は、この節で置き換える。画面のコードは変えない。

理由: `frontend/tests-e2e/desktop-shell.spec.ts` と `frontend/tests-e2e/mobile-shell.spec.ts` を流す job は止まっている（`.github/workflows/e2e.yml:298`）。PR で流れるのは `visual-language/` の3幅だけ。

1. 次の2つを設計 commit の中身に戻す。
   `git checkout 11c088c9c1e1b057185adc4dd4b74834996275df -- frontend/tests-e2e/desktop-shell.spec.ts frontend/tests-e2e/mobile-shell.spec.ts`
2. `frontend/tests-e2e/visual-language/secretary-entry.spec.ts` を新しく作る。模擬は `../utils/` の今ある部品を使い、(f)〜(i) と同じ秘書の条件を足す。
3. 幅は project のものを使う（`page.viewportSize()` で読む）。768 以上を PC、767 以下をスマホとして `test.skip` で分ける。`playwright.config.ts` は変えない。
   - (f) PC: 高さ 800 と 400。幅は project のまま高さだけ `setViewportSize` で変える。見る中身は §3 の (f) と同じ。
   - (g)(h) PC: §3 と同じ。
   - (i) スマホ: §3 と同じ。
4. 流す: `npx playwright test visual-language/secretary-entry.spec.ts --project=vl-mobile-390 --project=vl-tablet-768 --project=vl-desktop-1280`
   期待する出力: exit 0、failed 0。
5. `npx tsc --noEmit` と `npm run check:all` が exit 0。
6. commit する（1行目 `test: move secretary entry browser tests to the CI screen check`、末尾は手順4 と同じ）。push する。
7. 直したファイルは上の3つだけ。

END OF CARD
