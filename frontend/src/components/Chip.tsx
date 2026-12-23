/**
 * Chip — 選択切り替えピル型ボタン金型（ADR-144 §4 の手順で新設）
 *
 * 用途: 押すと選択が切り替わる丸いピル型のボタン（絞り込みの選択肢・言語の選択肢）。
 * もとは `frontend/src/pages/inbox/InboxPage.css` の `.inbox-filter-sheet-option` 系
 * （ページ側の独自実装）だった見た目をここへ移管する（ADR-144 §4・正本1つ）。
 *
 * 高さは PO 決定（2026-12-23）で 36px（`--field-h-md`）にする。
 * 実機スクショの計測では既存の見た目はちょうど 44px（社内の WCAG 2.5.5 基準どおり）
 * だったが、PO が見た目・押せる範囲ともに 36px に縮めると決定したため、
 * 意図的にこの基準を下回る（Chip.css のコメントも参照）。
 *
 * Button.tsx と同じ書き方（forwardRef・クラス組み立て）に合わせる。
 */
import { forwardRef } from "react";
import type { ButtonHTMLAttributes } from "react";
import "./Chip.css";

export interface ChipProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** 選択中かどうか。aria-pressed に反映し、comp-chip--active クラスを付ける */
  active?: boolean;
}

export const Chip = forwardRef<HTMLButtonElement, ChipProps>(function Chip({
  active = false,
  className,
  type = "button",
  children,
  ...rest
}, ref) {
  const classes = ["comp-chip", active ? "comp-chip--active" : "", className ?? ""]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      ref={ref}
      type={type}
      className={classes}
      aria-pressed={active}
      {...rest}
    >
      {children}
    </button>
  );
});
