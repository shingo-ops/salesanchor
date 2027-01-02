/**
 * TermDetailModal — 用語カード1枚の中身と操作（ADR-1101・card-5a §3-4）。
 * 認める時は、ここに見せている中身の updated_at を送る。
 * 操作を出すのは相手先の scope のカードだけ（会社の画面では全社共通のカードは見るだけ）。
 * 画面で隠すのは見やすさのためで、止めるのはサーバー。
 */
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { ApiError, api } from "../../lib/api";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import ConfirmModal from "../../components/ConfirmModal";
import { Modal } from "../../components/Modal";
import { SelectControl } from "../../components/Select";
import { TextField } from "../../components/TextField";
import {
  LANGS,
  ROLES,
  STALE_CODES,
  STATUS_VARIANTS,
  isLinked,
  shareKey,
  termName,
  type TermCard,
  type TermLang,
  type TermRole,
  type TermsTarget,
} from "./terms";

type Confirming = "reject" | "remove" | "propose";

interface Props {
  target: TermsTarget;
  card: TermCard;
  canSend: boolean;
  canManage: boolean;
  onClose: () => void;
  onEdit: () => void;
  onChanged: (next: TermCard) => void;
  onStale: (message: string) => void;
}

const ROW = { display: "flex", gap: "var(--space-2)", alignItems: "center", flexWrap: "wrap" } as const;

export default function TermDetailModal(props: Props) {
  const { target, card, canSend, canManage, onClose, onEdit, onChanged, onStale } = props;
  const { t, i18n } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const [lang, setLang] = useState<TermLang>("ja");
  const [role, setRole] = useState<TermRole>("alias");
  const [word, setWord] = useState("");

  const own = card.scope === target.editableScope;
  const editWords = own && canSend && card.status === "candidate";
  const decide = own && canManage && card.status === "candidate";
  const manageApproved = own && canManage && card.status === "approved";
  const canShare = target.showsSharing && manageApproved;
  const canPropose = canShare && (card.share_status === "none" || card.share_status === "rejected");
  const canWithdraw = canShare && card.share_status === "requested";
  const share = shareKey(card);
  const roles: TermRole[] = isLinked(card) ? ["alias"] : ROLES;
  const base = `${target.path}/${card.id}`;
  const confirmMessageKey =
    confirming === "remove" && target.editableScope === "shared" ? "removeShared" : (confirming ?? "reject");

  const run = async (call: () => Promise<TermCard>, done?: () => void) => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const next = await call();
      done?.();
      onChanged(next);
    } catch (e) {
      const message = e instanceof Error ? e.message : t("common.operationError");
      if (e instanceof ApiError && typeof e.responseDetail === "string" && STALE_CODES.has(e.responseDetail)) {
        onStale(message);
        return;
      }
      setError(message);
    } finally {
      setBusy(false);
    }
  };

  const act = (move: "approve" | "reject" | "remove" | "propose" | "withdraw") =>
    run(() =>
      api.post<TermCard>(`${base}/${move}`, move === "approve" ? { expected_updated_at: card.updated_at } : {}),
    );

  const addWord = (event: FormEvent) => {
    event.preventDefault();
    if (!word.trim()) return;
    void run(
      () => api.post<TermCard>(`${base}/words`, { lang, role: isLinked(card) ? "alias" : role, word: word.trim() }),
      () => setWord(""),
    );
  };

  // api.delete の型は void だが、この受け口はカード1枚を返す
  const deleteWord = (wordId: number) =>
    void run(async () => (await api.delete(`${base}/words/${wordId}`)) as unknown as TermCard);

  const date = (value: string) => new Date(value).toLocaleString(i18n.language);

  const fields: [string, string][] = [
    ["translationTerms.columns.ja", termName(card, "ja")],
    ["translationTerms.columns.en", termName(card, "en")],
    ["translationTerms.columns.kind", t(`translationTerms.kind.${card.kind}`)],
    ...(target.showsSharing ? [["translationTerms.columns.share", share ? t(share) : ""] as [string, string]] : []),
    ["translationTerms.note", card.note ?? ""],
    ["translationTerms.createdAt", date(card.created_at)],
    ["translationTerms.decidedAt", card.decided_at ? date(card.decided_at) : ""],
  ];

  return (
    <>
      <Modal
        open
        // 確かめの窓が開いている間の Esc は、確かめの窓だけを閉じる
        onClose={() => {
          if (!confirming) onClose();
        }}
        title={t("translationTerms.detailTitle")}
        size="md"
      >
        {error && <div className="error-message" role="alert">{error}</div>}
        <div style={ROW}>
          <Badge variant={STATUS_VARIANTS[card.status]}>{t(`translationTerms.status.${card.status}`)}</Badge>
          {card.master_inactive && <Badge variant="warning">{t("translationTerms.masterInactive")}</Badge>}
        </div>
        <dl>
          {fields.map(([key, value]) => (
            <div key={key} style={ROW}>
              <dt>{t(key)}</dt>
              <dd>{value || "—"}</dd>
            </div>
          ))}
        </dl>

        <h3>{t("translationTerms.words")}</h3>
        <ul>
          {card.words.map((w) => (
            <li key={w.id} style={ROW}>
              <span>{`${t(`translationTerms.role.${w.role}`)} / ${t(`translationTerms.lang.${w.lang}`)}`}</span>
              <span>{w.word}</span>
              {editWords && (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={busy}
                  aria-label={t("translationTerms.deleteWordLabel", { word: w.word })}
                  onClick={() => deleteWord(w.id)}
                >
                  {t("translationTerms.deleteWord")}
                </Button>
              )}
            </li>
          ))}
        </ul>

        {editWords && (
          <form onSubmit={addWord} style={ROW}>
            <SelectControl
              aria-label={t("translationTerms.newWordRole")}
              value={isLinked(card) ? "alias" : role}
              onChange={(e) => setRole(e.target.value as TermRole)}
              options={roles.map((r) => ({ value: r, label: t(`translationTerms.role.${r}`) }))}
            />
            <SelectControl
              aria-label={t("translationTerms.newWordLang")}
              value={lang}
              onChange={(e) => setLang(e.target.value as TermLang)}
              options={LANGS.map((l) => ({ value: l, label: t(`translationTerms.lang.${l}`) }))}
            />
            <TextField
              aria-label={t("translationTerms.newWord")}
              value={word}
              maxLength={100}
              onChange={(e) => setWord(e.target.value)}
            />
            <Button type="submit" variant="secondary" size="sm" disabled={busy || !word.trim()}>
              {t("translationTerms.addWord")}
            </Button>
          </form>
        )}

        {(decide || manageApproved) && (
          <div className="form-actions">
            {decide && (
              <>
                <Button variant="secondary" disabled={busy} onClick={() => setConfirming("reject")}>
                  {t("translationTerms.reject")}
                </Button>
                <Button variant="primary" disabled={busy} onClick={() => void act("approve")}>
                  {t("translationTerms.approve")}
                </Button>
              </>
            )}
            {manageApproved && (
              <>
                <Button variant="secondary" disabled={busy} onClick={onEdit}>
                  {t("translationTerms.edit")}
                </Button>
                <Button variant="danger" disabled={busy} onClick={() => setConfirming("remove")}>
                  {t("translationTerms.removeTerm")}
                </Button>
              </>
            )}
            {canPropose && (
              <Button variant="secondary" disabled={busy} onClick={() => setConfirming("propose")}>
                {t("translationTerms.proposeShared")}
              </Button>
            )}
            {canWithdraw && (
              <Button variant="secondary" disabled={busy} onClick={() => void act("withdraw")}>
                {t("translationTerms.withdraw")}
              </Button>
            )}
          </div>
        )}
      </Modal>

      <ConfirmModal
        open={confirming !== null}
        title={t(`translationTerms.confirm.${confirming ?? "reject"}Title`)}
        message={t(`translationTerms.confirm.${confirmMessageKey}Message`)}
        confirmLabel={t(`translationTerms.confirm.${confirming ?? "reject"}Button`)}
        danger={confirming === "remove"}
        onConfirm={() => {
          const move = confirming;
          setConfirming(null);
          if (move) void act(move);
        }}
        onCancel={() => setConfirming(null)}
      />
    </>
  );
}
