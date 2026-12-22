/**
 * MultiSelect — 複数選択ドロップダウン金型
 *
 * layout="popover"（既定）: Popover を土台に「ボタン＋メニュー」を描く。メニュー先頭に
 * 「選択をクリア」、その下にチェックの一覧。
 * layout="inline": Popover も開閉ボタンも使わず、その場に見出し・選択の要約・チェックの
 * 一覧をそのまま描く（浮かせられない場所＝Drawer の中で使う。design.md 4-1）。
 * layout="row"（便2・design.md 4-2）: 押せる1行。左にラベル／右に現在値／右端に「>」。
 * 選択はこの layout では行わない。押すと onOpen を呼ぶだけ（選択画面への入口）。
 * layout="picker"（settings-ui-redesign design §3-2 A）: 閉じていれば1行（見出し・件数・開くボタン）と
 * 外せる札（RemovableChips）。開くと検索欄・件数の注記・チェックの一覧・決定ボタン。
 * 選んだ物を先に並べる（並びは開くたびに作り直し、開いている間は動かさない）。
 * testid: 開く `${testId}-open`、検索 `${testId}-search`、決定 `${testId}-done`、行 `${testId}-option`
 *
 * ボタンの表示（popover）: 0件「{label}: {allLabel}」／1件 その選択肢の label／2件以上 countLabel(n)
 * 要約の表示（inline・row の現在値）: 0件 allLabel／1件以上 選んだ label をカンマ+半角スペースでつなぐ
 * （countLabel は使わない）。名前の解決は常に `allOptions ?? options` から行う（検索で options を
 * 絞っても選択済みの名前が生の値に化けないため。design.md 4-2・審査指摘6）。
 * options が空のときは一覧の代わりに emptyLabel を描く（design.md 4-2・審査指摘7）。
 * emptyLabel を渡さないときは何も描かない（origin/main の既定どおり。アプリ側の既存呼び出し元
 * ＝InventoryToolbar/InventoryFilterPanel が emptyLabel を渡していないため、ここで波及が止まる。
 * docs/handoff/viewer-filter-subscreen/review-opus.md 修正2）。
 * 文言は金型に書かず、呼び出し側が t() で渡す。
 *
 * testid: ボタン `${testId}-button`（inline/row では出さない）、行 `${testId}-row`（layout="row" のみ）、
 * 各選択肢 `${testId}-option-${value}`、クリア `${testId}-clear`
 */
import { useState } from "react";
import { Button } from "./Button";
import { Popover } from "./Popover";
import { CheckboxControl } from "./CheckboxControl";
import { TextFieldControl } from "./TextField";
import { RemovableChips } from "./RemovableChips";
import { ChevronRight, MagnifyingGlass } from "../constants/icons-base";
import { ICON } from "../constants/iconSizes";
import "./MultiSelect.css";

export interface MultiSelectOption {
  value: string;
  label: string;
}

export interface MultiSelectProps {
  /** 項目名（ボタンの「{label}: {allLabel}」・row の左側ラベルに使う） */
  label: string;
  options: MultiSelectOption[];
  /** 選んだ名前を引くための全件。省略時は options。検索で options を絞っても
   *  選択済みの名前を正しく解決するために使う（design.md 4-2・審査指摘6） */
  allOptions?: MultiSelectOption[];
  /** 選択中の value */
  selected: string[];
  onChange: (next: string[]) => void;
  /** 「選択をクリア」ボタンの文言 */
  clearLabel: string;
  /** 0件のときの文言（例: すべて） */
  allLabel: string;
  /** 2件以上のときの文言を返す（layout="inline"・"row" では使わない） */
  countLabel: (n: number) => string;
  /** options が空のときに一覧の代わりに出す文言（design.md 4-2・審査指摘7）。
   *  省略時は何も描かない（review-opus.md 修正2） */
  emptyLabel?: string;
  testId?: string;
  /** 選択肢の出し方。既定 "popover"（ボタンを押すと浮かぶ＝今までどおり）。
   *  "inline" は浮かせず、その場にチェックボックスを並べる（浮かせられない場所＝Drawer の中で使う）。
   *  "row" は押せる1行（選択画面への入口。design.md 4-2） */
  layout?: "popover" | "inline" | "row" | "picker";
  /** layout="row" で行を押したときに呼ばれる */
  onOpen?: () => void;
  /* 以下は layout="picker" だけが使う。文字は呼び出し側が t() で渡す */
  searchPlaceholder?: string;
  searchAriaLabel?: string;
  openLabel?: string;
  doneLabel?: string;
  selectedLabel?: (n: number) => string;
  noteLabel?: (total: number, shown: number) => string;
  noMatchLabel?: string;
  chipRemoveLabel?: (name: string) => string;
  moreLabel?: (n: number) => string;
}

export function MultiSelect({
  label,
  options,
  allOptions,
  selected,
  onChange,
  clearLabel,
  allLabel,
  countLabel,
  emptyLabel,
  testId,
  layout = "popover",
  onOpen,
  searchPlaceholder,
  searchAriaLabel,
  openLabel,
  doneLabel,
  selectedLabel,
  noteLabel,
  noMatchLabel,
  chipRemoveLabel,
  moreLabel,
}: MultiSelectProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  // picker を開いた時点で選ばれていた値。開いている間の並びはこれで固定する
  const [pinned, setPinned] = useState<string[] | null>(null);
  const tid = (suffix: string): string | undefined => (testId ? `${testId}-${suffix}` : undefined);
  const namesByValue = allOptions ?? options;
  const resolveLabel = (v: string): string => namesByValue.find((o) => o.value === v)?.label ?? v;
  const selectedSummary = selected.length === 0 ? allLabel : selected.map(resolveLabel).join(", ");

  function toggle(value: string) {
    onChange(selected.includes(value) ? selected.filter((v) => v !== value) : [...selected, value]);
  }

  const menuCls = `comp-multiselect__menu${layout === "popover" ? " comp-multiselect__menu--popover" : ""}`;
  const listCls = `comp-multiselect__list${layout === "popover" ? " comp-multiselect__list--popover" : ""}${layout === "inline" ? " comp-multiselect__list--inline" : ""}`;

  // emptyLabel 未指定なら何も描かない（design.md 4-2・審査指摘7の修正。既存のアプリ側呼び出し元は
  // emptyLabel を渡していないため、ここで origin/main と同じ「空なら何も出ない」に保つ）
  const optionRows = options.length === 0 ? (
    emptyLabel != null ? <div className="comp-multiselect__empty">{emptyLabel}</div> : null
  ) : options.map((o) => (
    <label
      key={o.value}
      className={`comp-multiselect__option${layout === "inline" ? " comp-multiselect__option--inline" : ""}`}
    >
      {layout === "inline" ? (
        <>
          <span className="comp-multiselect__check-col">
            <CheckboxControl
              checked={selected.includes(o.value)}
              onChange={() => toggle(o.value)}
              data-testid={tid(`option-${o.value}`)}
            />
          </span>
          <span className="comp-multiselect__option-text">{o.label}</span>
        </>
      ) : (
        <>
          <CheckboxControl
            checked={selected.includes(o.value)}
            onChange={() => toggle(o.value)}
            data-testid={tid(`option-${o.value}`)}
          />
          {o.label}
        </>
      )}
    </label>
  ));

  if (layout === "picker") {
    const isOpen = pinned !== null;
    const openPicker = () => { setQuery(""); setPinned(selected); };
    const needle = query.trim().toLowerCase();
    const ordered = isOpen
      ? [...options.filter((o) => pinned.includes(o.value)), ...options.filter((o) => !pinned.includes(o.value))]
      : [];
    const shown = needle ? ordered.filter((o) => o.label.toLowerCase().includes(needle)) : ordered;
    return (
      <div className="comp-multiselect__picker">
        <div className="comp-multiselect__picker-head">
          <span className="comp-multiselect__inline-label">{label}</span>
          <span className="comp-multiselect__picker-count">
            {selected.length > 0 ? selectedLabel?.(selected.length) : null}
          </span>
          {!isOpen && (
            <Button variant="secondary" size="sm" type="button" aria-expanded={false} onClick={openPicker} data-testid={tid("open")}>
              {openLabel}
            </Button>
          )}
        </div>
        {isOpen ? (
          <div className="comp-multiselect__picker-panel">
            <div className="comp-multiselect__picker-search">
              <MagnifyingGlass size={ICON.sm} aria-hidden="true" />
              <TextFieldControl
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder={searchPlaceholder}
                aria-label={searchAriaLabel ?? searchPlaceholder}
                data-testid={tid("search")}
              />
            </div>
            <div className="comp-multiselect__picker-note">{noteLabel?.(options.length, shown.length)}</div>
            <div className="comp-multiselect__picker-list">
              {shown.length === 0 ? (
                <div className="comp-multiselect__empty">{options.length === 0 ? emptyLabel ?? noMatchLabel : noMatchLabel}</div>
              ) : shown.map((o) => (
                <label key={o.value} className="comp-multiselect__option" data-testid={tid("option")}>
                  <CheckboxControl
                    checked={selected.includes(o.value)}
                    onChange={() => toggle(o.value)}
                    data-testid={tid(`option-${o.value}`)}
                  />
                  <span className="comp-multiselect__option-text">{o.label}</span>
                </label>
              ))}
            </div>
            <Button variant="secondary" size="sm" type="button" onClick={() => setPinned(null)} data-testid={tid("done")}>
              {doneLabel}
            </Button>
          </div>
        ) : (
          <RemovableChips
            items={selected.map((value) => ({ value, label: resolveLabel(value) }))}
            onRemove={toggle}
            removeLabel={(name) => chipRemoveLabel?.(name) ?? name}
            moreLabel={(n) => moreLabel?.(n) ?? String(n)}
            testId={tid("chips")}
          />
        )}
      </div>
    );
  }

  if (layout === "row") {
    return (
      <button
        type="button"
        className="comp-multiselect__row"
        onClick={onOpen}
        data-testid={tid("row")}
      >
        <span className="comp-multiselect__row-label">{label}</span>
        <span className="comp-multiselect__row-value">{selectedSummary}</span>
        <ChevronRight size={18} aria-hidden="true" className="comp-multiselect__row-chevron" />
      </button>
    );
  }

  if (layout === "inline") {
    return (
      <div className={menuCls}>
        <div className="comp-multiselect__inline-head">
          <span className="comp-multiselect__inline-label">{label}</span>
          {selected.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              type="button"
              onClick={() => onChange([])}
              data-testid={tid("clear")}
            >
              {clearLabel}
            </Button>
          )}
        </div>
        <div className="comp-multiselect__inline-summary">
          {selectedSummary}
        </div>
        <div className={listCls}>{optionRows}</div>
      </div>
    );
  }

  let buttonText: string;
  if (selected.length === 0) {
    buttonText = `${label}: ${allLabel}`;
  } else if (selected.length === 1) {
    buttonText = resolveLabel(selected[0]);
  } else {
    buttonText = countLabel(selected.length);
  }

  const menu = (
    <div className={menuCls}>
      <Button
        variant="ghost"
        size="sm"
        type="button"
        onClick={() => onChange([])}
        data-testid={tid("clear")}
      >
        {clearLabel}
      </Button>
      <div className={listCls}>{optionRows}</div>
    </div>
  );

  return (
    <Popover content={menu} open={open} onOpenChange={setOpen}>
      <Button variant="secondary" size="sm" type="button" aria-haspopup="dialog" aria-expanded={open} data-testid={tid("button")}>
        {buttonText}
      </Button>
    </Popover>
  );
}
