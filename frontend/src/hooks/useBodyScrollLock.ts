/**
 * useBodyScrollLock — ポップアップを開いている間、背面のスクロールを止める共通フック
 *
 * 背景: Android Chrome では `#root { min-height: 100vh }`（index.css）と
 * `.mobile-shell { min-height: 100dvh }`（mobile-shell.css）により、ツールバー表示中は
 * 書類がツールバー分だけ縦に余り、ページ全体がドラッグで動いてしまう。
 * Sheet 金型（components/Sheet.tsx）にはこれを止める処理が無かったため、ここに1本化する。
 *
 * なぜ参照カウントが要るか:
 *   同じ画面に Sheet が複数同時に存在しうる（例: 受信箱の会話ヘッダー InboxThreadHeaderMobile.tsx
 *   と一覧の絞り込みシート）。それぞれが素朴に `document.body.style.overflow` を
 *   直接書き換えると、片方を閉じたときにもう片方がまだ開いているのに
 *   ロックが解けてしまう（後から閉じた側が先に書いた "hidden" を消す）。
 *   そこで「何個のロックが有効か」をモジュールスコープの参照カウントで数え、
 *   0→1 になった最初の1回だけ元の値を保存して "hidden" にし、1→0 に戻った
 *   最後の1回だけ元の値に戻す。これなら何個重なっても正しく解ける。
 *
 * なぜスクロールバーの幅ぶんの右余白を足すか（docs/handoff/modal-drawer-scroll-lock/design.md）:
 *   `.app-shell` の外（`/login`・`/viewer/`）では書類自体が縦スクロールしうる画面がある。
 *   そこへ `body { overflow: hidden }` を当てると縦スクロールバーが消え、消えた幅ぶん
 *   中身が右へ詰まってずれる（外部でよく知られた事故）。ずれを起こさないよう、ロック中だけ
 *   スクロールバーの幅（`window.innerWidth - document.documentElement.clientWidth`）を
 *   `body` の右余白として足して埋め、解放時に元へ戻す。スマホ・`.app-shell` の内側では
 *   差が0なので何も起きない。
 *   `document.documentElement.clientWidth > 0` の条件が要る理由: jsdom（単体テスト環境）は
 *   実際のレイアウトを計算せず `clientWidth` が常に 0 を返す。この条件が無いと、差が
 *   窓幅そのものになってしまい、試験環境でだけ大きな余白が誤って入ってしまう。
 */
import { useEffect } from "react";

let lockCount = 0;
let originalOverflow = "";
let originalPaddingRight = "";

function acquire(): void {
  if (lockCount === 0) {
    originalOverflow = document.body.style.overflow;
    originalPaddingRight = document.body.style.paddingRight;

    /* 測るのは hidden にする「前」でなければならない。clientWidth の読み取りは
       レイアウトの計算を強制するため、先に hidden にするとその時点でスクロールバーが
       消え、差が常に0になって補正が一度も効かなくなる（単体テストは jsdom に
       レイアウトが無いため、この順番の誤りを捕まえられない）。 */
    const clientWidth = document.documentElement.clientWidth;
    const gutter = window.innerWidth - clientWidth;

    document.body.style.overflow = "hidden";
    if (clientWidth > 0 && gutter > 0) {
      document.body.style.paddingRight = `${gutter}px`;
    }
  }
  lockCount += 1;
}

function release(): void {
  lockCount = Math.max(0, lockCount - 1);
  if (lockCount === 0) {
    document.body.style.overflow = originalOverflow;
    document.body.style.paddingRight = originalPaddingRight;
  }
}

/**
 * `locked` が true の間、背面（document.body）のスクロールを止める。
 * アンマウント時・`locked` が false に変わったときは必ず解放する。
 */
export function useBodyScrollLock(locked: boolean): void {
  useEffect(() => {
    if (!locked) return;
    acquire();
    return () => release();
  }, [locked]);
}

/** テスト用: モジュールスコープの参照カウントと元の値を初期状態へ戻す */
export function __resetBodyScrollLockForTest(): void {
  lockCount = 0;
  originalOverflow = "";
  originalPaddingRight = "";
}
