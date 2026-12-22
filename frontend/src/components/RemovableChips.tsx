/**
 * RemovableChips — 外せる札を横に並べる金型（ADR-144・settings-ui-redesign design §3-2 B）
 *
 * items を先頭から maxVisible（既定3）件だけ札にし、残りは moreLabel(n) の文字にまとめる。
 * 札の × は Button iconOnly。読み上げ名は removeLabel(label)。文字は呼び出し側が t() で渡す。
 * items が空なら何も描かない。
 *
 * testid: 全体 `${testId}`、札 `${testId}-chip`、残りの文字 `${testId}-more`
 */
import { Button } from "./Button";
import { X } from "../constants/icons-base";
import { ICON } from "../constants/iconSizes";
import "./RemovableChips.css";

export interface RemovableChipItem {
  value: string;
  label: string;
}

export interface RemovableChipsProps {
  items: RemovableChipItem[];
  maxVisible?: number;
  onRemove: (value: string) => void;
  removeLabel: (label: string) => string;
  moreLabel: (n: number) => string;
  testId?: string;
}

export function RemovableChips({ items, maxVisible = 3, onRemove, removeLabel, moreLabel, testId }: RemovableChipsProps) {
  if (items.length === 0) return null;
  const visible = items.slice(0, maxVisible);
  const rest = items.length - visible.length;
  return (
    <div className="comp-removable-chips" data-testid={testId}>
      {visible.map((item) => (
        <span key={item.value} className="comp-removable-chips__chip" data-testid={testId ? `${testId}-chip` : undefined}>
          <span className="comp-removable-chips__label">{item.label}</span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            iconOnly
            aria-label={removeLabel(item.label)}
            onClick={() => onRemove(item.value)}
          >
            <X size={ICON.sm} aria-hidden="true" />
          </Button>
        </span>
      ))}
      {rest > 0 && (
        <span className="comp-removable-chips__more" data-testid={testId ? `${testId}-more` : undefined}>
          {moreLabel(rest)}
        </span>
      )}
    </div>
  );
}
