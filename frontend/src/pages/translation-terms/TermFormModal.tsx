/**
 * TermFormModal — 用語の案を出す・直す入力（ADR-1101）。
 * マスタにつないだ用語は正式な語を送らない。名前はマスタから読むので、写さない。
 */
import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { useApiQuery } from "../../lib/query/apiQuery";
import { AsyncCombobox } from "../../components/AsyncCombobox";
import { Button } from "../../components/Button";
import { Modal } from "../../components/Modal";
import { SelectControl } from "../../components/Select";
import { TextField } from "../../components/TextField";
import {
  KINDS,
  LANGS,
  MAX_WORDS,
  isLinked,
  masterLabel,
  officialWord,
  type MasterOption,
  type TermCard,
  type TermKind,
  type TermLang,
  type TermsTarget,
} from "./terms";

interface AliasRow {
  key: number;
  lang: TermLang;
  word: string;
}

interface Props {
  target: TermsTarget;
  /** null は新しい案。カードがあれば直す */
  card: TermCard | null;
  onClose: () => void;
  onSaved: (saved: TermCard) => void;
  /** 保存に失敗した時（一覧の取り直しに使う） */
  onFailed: () => void;
  /** 入力の上に出す参考の文。送らない・保存しない */
  reference?: { original: string; edited: string };
}

const FIELDS = { display: "grid", gap: "var(--space-3)" } as const;
const ROW = { display: "flex", gap: "var(--space-2)", alignItems: "center" } as const;

function initialLink(card: TermCard | null): MasterOption | null {
  if (!card || !isLinked(card)) return null;
  const id = card.condition_definition_id ?? card.product_id;
  if (id === null) return null;
  return { id, name_ja: card.master_ja ?? "", name_en: card.master_en };
}

export default function TermFormModal({ target, card, onClose, onSaved, onFailed, reference }: Props) {
  const { t } = useTranslation();
  const nextKey = useRef(0);
  const productsRef = useRef(new Map<string, MasterOption>());

  const [kind, setKind] = useState<TermKind>(card?.kind ?? "name");
  const [link, setLink] = useState<MasterOption | null>(() => initialLink(card));
  const [officialJa, setOfficialJa] = useState(card && !isLinked(card) ? officialWord(card, "ja") : "");
  const [officialEn, setOfficialEn] = useState(card && !isLinked(card) ? officialWord(card, "en") : "");
  const [aliases, setAliases] = useState<AliasRow[]>(() =>
    (card?.words ?? [])
      .filter((w) => w.role === "alias")
      .map((w) => ({ key: (nextKey.current += 1), lang: w.lang, word: w.word })),
  );
  const [note, setNote] = useState(card?.note ?? "");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  const conditionsQ = useApiQuery<{ items: MasterOption[] }>(`${target.path}/master-options?type=condition`, {
    enabled: kind === "state",
  });
  const conditions = conditionsQ.data?.items ?? [];
  // 今つないでいる相手が候補に無くても（停止中など）、選んだ物として出す
  const conditionOptions = link && !conditions.some((c) => c.id === link.id) ? [link, ...conditions] : conditions;

  const linkStopped = !!card?.master_inactive && link !== null && link.id === initialLink(card)?.id;
  const officialCount = link ? 0 : [officialJa, officialEn].filter((w) => w.trim()).length;
  const full = officialCount + aliases.length >= MAX_WORDS;

  const loadProducts = async (query: string) => {
    const res = await api.get<{ items: MasterOption[] }>(
      `${target.path}/master-options?type=product&q=${encodeURIComponent(query)}`,
    );
    return res.items.map((item) => {
      productsRef.current.set(String(item.id), item);
      return { value: String(item.id), label: masterLabel(item) };
    });
  };

  const changeKind = (next: TermKind) => {
    setKind(next);
    setLink(null);
  };

  const updateAlias = (key: number, patch: Partial<AliasRow>) =>
    setAliases((rows) => rows.map((row) => (row.key === key ? { ...row, ...patch } : row)));

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (sending) return;
    const aliasWords = aliases
      .filter((row) => row.word.trim())
      .map((row) => ({ lang: row.lang, role: "alias" as const, word: row.word.trim() }));
    const officialWords = link
      ? []
      : (
          [
            ["ja", officialJa],
            ["en", officialEn],
          ] as const
        )
          .filter(([, word]) => word.trim())
          .map(([lang, word]) => ({ lang, role: "official" as const, word: word.trim() }));
    const words = [...officialWords, ...aliasWords];
    if (link && aliasWords.length === 0) return setError(t("translationTerms.aliasRequired"));
    if (words.length === 0) return setError(t("translationTerms.wordRequired"));
    if (words.length > MAX_WORDS) return setError(t("translationTerms.tooManyWords", { max: MAX_WORDS }));

    const body = {
      kind,
      ...(link ? (kind === "state" ? { condition_definition_id: link.id } : { product_id: link.id }) : {}),
      note: note.trim() || null,
      words,
    };
    setSending(true);
    setError("");
    try {
      const path = card ? `${target.path}/${card.id}/replace` : target.path;
      onSaved(await api.post<TermCard>(path, body));
    } catch (e) {
      setError(e instanceof Error ? e.message : t("common.saveError"));
      setSending(false);
      onFailed();
    }
  };

  return (
    <Modal
      open
      onClose={onClose}
      title={t(card ? "translationTerms.editTitle" : "translationTerms.createTitle")}
      size="md"
      dismissOnOverlay={false}
    >
      <form onSubmit={(e) => void submit(e)} style={FIELDS} noValidate>
        <p>{t(target.editableScope === "shared" ? "translationTerms.sharedUsageNote" : "translationTerms.usageNote")}</p>
        {reference && (
          <div data-testid="term-form-reference">
            <div>{`${t("translationTerms.referenceOriginal")}: ${reference.original}`}</div>
            <div>{`${t("translationTerms.referenceEdited")}: ${reference.edited}`}</div>
          </div>
        )}
        {error &&<div className="error-message" role="alert">{error}</div>}

        <div className="form-group">
          <label className="field-label" htmlFor="term-form-kind">{t("translationTerms.columns.kind")}</label>
          <SelectControl
            id="term-form-kind"
            fullWidth
            value={kind}
            onChange={(e) => changeKind(e.target.value as TermKind)}
            options={KINDS.map((k) => ({ value: k, label: t(`translationTerms.kind.${k}`) }))}
          />
        </div>

        <div className="form-group">
          {kind === "state" ? (
            <>
              <label className="field-label" htmlFor="term-form-condition">{t("translationTerms.linkCondition")}</label>
              <SelectControl
                id="term-form-condition"
                fullWidth
                value={link ? String(link.id) : ""}
                onChange={(e) => setLink(conditionOptions.find((c) => String(c.id) === e.target.value) ?? null)}
                options={[
                  { value: "", label: t("translationTerms.noLink") },
                  ...conditionOptions.map((c) => ({ value: String(c.id), label: masterLabel(c) })),
                ]}
              />
            </>
          ) : (
            <>
              <label className="field-label" htmlFor="term-form-product">{t("translationTerms.linkProduct")}</label>
              <AsyncCombobox
                id="term-form-product"
                ariaLabel={t("translationTerms.linkProduct")}
                value={link ? masterLabel(link) : ""}
                placeholder={t("translationTerms.productPlaceholder")}
                loadOptions={loadProducts}
                onSelect={(option) => setLink(productsRef.current.get(option.value) ?? null)}
                noResultsText={t("translationTerms.productNoResults")}
                loadingText={t("common.loading")}
                errorText={t("common.fetchError")}
              />
            </>
          )}
          {link && (
            <Button type="button" variant="secondary" size="sm" onClick={() => setLink(null)}>
              {t("translationTerms.unlink")}
            </Button>
          )}
          {linkStopped && <div className="error-message">{t("translationTerms.linkStopped")}</div>}
        </div>

        {link ? (
          <div data-testid="term-form-master-names">
            <div>{`${t("translationTerms.columns.ja")}: ${link.name_ja}`}</div>
            <div>{`${t("translationTerms.columns.en")}: ${link.name_en ?? ""}`}</div>
          </div>
        ) : (
          <>
            <TextField
              label={t("translationTerms.officialJa")}
              value={officialJa}
              maxLength={100}
              onChange={(e) => setOfficialJa(e.target.value)}
            />
            <TextField
              label={t("translationTerms.officialEn")}
              value={officialEn}
              maxLength={100}
              helperText={t("translationTerms.bothNeeded")}
              onChange={(e) => setOfficialEn(e.target.value)}
            />
          </>
        )}

        <div className="form-group">
          <span className="field-label">{t("translationTerms.columns.aliases")}</span>
          {aliases.map((row, index) => (
            <div key={row.key} style={ROW}>
              <SelectControl
                aria-label={t("translationTerms.aliasLang", { number: index + 1 })}
                value={row.lang}
                onChange={(e) => updateAlias(row.key, { lang: e.target.value as TermLang })}
                options={LANGS.map((l) => ({ value: l, label: t(`translationTerms.lang.${l}`) }))}
              />
              <TextField
                aria-label={t("translationTerms.aliasWord", { number: index + 1 })}
                value={row.word}
                maxLength={100}
                onChange={(e) => updateAlias(row.key, { word: e.target.value })}
              />
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => setAliases((rows) => rows.filter((r) => r.key !== row.key))}
              >
                {t("common.remove")}
              </Button>
            </div>
          ))}
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={full}
            onClick={() => setAliases((rows) => [...rows, { key: (nextKey.current += 1), lang: "ja", word: "" }])}
          >
            {t("translationTerms.addAlias")}
          </Button>
        </div>

        <TextField
          label={t("translationTerms.note")}
          value={note}
          maxLength={200}
          onChange={(e) => setNote(e.target.value)}
        />

        <div className="form-actions">
          <Button type="button" variant="secondary" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button type="submit" variant="primary" loading={sending}>
            {t(card ? "common.update" : "translationTerms.propose")}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
