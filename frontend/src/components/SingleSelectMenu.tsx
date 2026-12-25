/**
 * SingleSelectMenu — 「1つだけ選ぶ」一覧の金型
 *
 * ボタンを押すと下に小さな一覧が開き、1つ押すとすぐ onSelect を呼んで閉じる。
 * ボタンの形は MultiSelect（popover）と同じ（Button secondary/sm ＋ Popover）。
 * ボタンの文字は選んでも変えない（label のまま）。options が空のときは emptyLabel を描く。
 * 文言は金型に書かず、呼び出し側が t() で渡す。
 *
 * testid: ボタン `${testId}-button`、各行 `${testId}-option-${value}`、空のとき `${testId}-empty`
 */
import { useState } from "react";
import { Button } from "./Button";
import { Popover } from "./Popover";
import "./SingleSelectMenu.css";

export interface SingleSelectMenuOption {
  value: string;
  label: string;
}

export interface SingleSelectMenuProps {
  /** ボタンの文字 */
  label: string;
  options: SingleSelectMenuOption[];
  /** 行を押したときに呼ばれる */
  onSelect: (value: string) => void;
  /** options が空のときに一覧の代わりに出す文言 */
  emptyLabel: string;
  testId?: string;
}

export function SingleSelectMenu({ label, options, onSelect, emptyLabel, testId }: SingleSelectMenuProps) {
  const [open, setOpen] = useState(false);
  const tid = (suffix: string): string | undefined => (testId ? `${testId}-${suffix}` : undefined);

  const menu = (
    <div className="comp-singleselect__menu" role="menu">
      {options.length === 0 ? (
        <div className="comp-singleselect__empty" data-testid={tid("empty")}>{emptyLabel}</div>
      ) : options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="menuitem"
          className="comp-singleselect__option"
          data-testid={tid(`option-${o.value}`)}
          onClick={() => { onSelect(o.value); setOpen(false); }}
        >
          {o.label}
        </button>
      ))}
    </div>
  );

  return (
    <Popover content={menu} open={open} onOpenChange={setOpen}>
      <Button variant="secondary" size="sm" type="button" aria-haspopup="menu" aria-expanded={open} data-testid={tid("button")}>
        {label}
      </Button>
    </Popover>
  );
}
