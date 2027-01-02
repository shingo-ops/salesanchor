/**
 * ADR-110: 送信下訳プレビューモーダル。
 *
 * フロー:
 *   1. 日本語下書き → 「英訳プレビュー」ボタンで API 呼び出し
 *   2. 下訳 + 低確信度ハイライト + 編集フィールドを表示
 *   3. 「確認して送信」で confirm → 親コンポーネントが実際の送信を行う
 *
 * 「確認して送信」以外に送信経路は存在しない（ADR-110 受け入れ条件 3）。
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import type { OutboundPreviewResponse } from "../../lib/messages";
import { confirmOutboundDraft, requestOutboundPreview } from "../../lib/messages";
import { TextareaControl } from "../../components/Textarea";
import { Button } from "../../components/Button";
import { Callout } from "../../components/Callout";
import { Modal } from "../../components/Modal";
import TermFormModal from "../translation-terms/TermFormModal";
import { COMPANY_TARGET } from "../translation-terms/terms";
import { getTranslationErrorKey } from "./translationError";
import { TranslationFlaggedTerms } from "./TranslationFlaggedTerms";

interface Props {
  leadId: number | null;
  draftText: string;
  onConfirmedSend: (finalText: string, draftId: number) => void;
  onClose: () => void;
  disabled: boolean;
  /** ADR-142: 送信ガード Phase A — 翻訳先言語（省略時 "en"） */
  targetLanguage?: string;
}

export function OutboundTranslationPreview({
  leadId,
  draftText,
  onConfirmedSend,
  onClose,
  disabled: _disabled, // kept for API compat; button removed (auto-generate via useEffect)
  targetLanguage = "en",
}: Props) {
  const { t } = useTranslation();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<OutboundPreviewResponse | null>(null);
  const [editedText, setEditedText] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [termFormOpen, setTermFormOpen] = useState(false);
  const [termProposed, setTermProposed] = useState(false);
  const hasRequestedRef = useRef(false);

  const edited = editedText.trim();
  const canProposeTerm = !!preview && edited !== "" && edited !== preview.draft_text.trim();
  const missing = preview?.number_mismatch.missing ?? [];
  const extra = preview?.number_mismatch.extra ?? [];

  const handlePreview = useCallback(async () => {
    if (!draftText.trim()) return;
    setLoading(true);
    setError(null);
    setPreview(null);
    try {
      const result = await requestOutboundPreview(draftText, leadId, targetLanguage);
      setPreview(result);
      setEditedText(result.draft_text);
    } catch (err: unknown) {
      setError(t(getTranslationErrorKey(err, draftText)));
    } finally {
      setLoading(false);
    }
  }, [draftText, leadId, targetLanguage, t]);

  useEffect(() => {
    if (hasRequestedRef.current) return;
    if (!draftText || draftText.trim() === "") return;
    hasRequestedRef.current = true;
    handlePreview();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const handleConfirmSend = useCallback(async () => {
    if (!preview || !editedText.trim()) return;
    setConfirming(true);
    setError(null);
    try {
      await confirmOutboundDraft(preview.draft_id, editedText.trim());
      onConfirmedSend(editedText.trim(), preview.draft_id);
    } catch {
      setError(t("translation.outbound.confirmError"));
      setConfirming(false);
    }
  }, [preview, editedText, onConfirmedSend, t]);

  return (
    <>
    {/* 用語の入力を開いている間は閉じておく。重ねると1回の Esc で両方閉じ、直した文が消える */}
    <Modal
      open={!termFormOpen}
      onClose={onClose}
      title={t("translation.outbound.title")}
      size="md"
      dismissOnOverlay={false}
    >
      {/* 原文（日本語下書き） */}
      <div className="outbound-translation-section">
        <div className="outbound-translation-label">{t("translation.outbound.originalLabel")}</div>
        <div className="outbound-translation-original">{draftText}</div>
      </div>

      {/* 生成中ローディング表示（useEffectで自動実行） */}
      {!preview && loading && (
        <div className="outbound-translation-generating" aria-live="polite">
          {t("translation.outbound.generating")}
        </div>
      )}

      {/* エラー */}
      {error && (
        <div className="outbound-translation-error" role="alert">
          {error}
        </div>
      )}

      {/* 下訳プレビュー */}
      {preview && (
        <>
          <div className="outbound-translation-section">
            <div className="outbound-translation-label">
              {t("translation.outbound.draftLabel")}
              {preview.is_low_confidence && (
                <span className="outbound-translation-low-conf-badge">
                  {t("translation.outbound.lowConfidence")}
                </span>
              )}
            </div>

            {/* 低確信度フラグ一覧 */}
            <TranslationFlaggedTerms terms={preview.flagged_terms} />

            {/* 数の食い違いの印。送信は止めない */}
            {(missing.length > 0 || extra.length > 0) && (
              <Callout variant="warning" title={t("translation.outbound.numberMismatchTitle")}>
                {missing.length > 0 && (
                  <div>
                    {t("translation.outbound.numberMissing", {
                      numbers: missing.join(t("translationTerms.listSeparator")),
                    })}
                  </div>
                )}
                {extra.length > 0 && (
                  <div>
                    {t("translation.outbound.numberExtra", {
                      numbers: extra.join(t("translationTerms.listSeparator")),
                    })}
                  </div>
                )}
                <div>{t("translation.outbound.numberNote")}</div>
              </Callout>
            )}

            {/* 編集可能テキストエリア */}
            <TextareaControl
              value={editedText}
              onChange={(e) => setEditedText(e.target.value)}
              rows={4}
              disabled={confirming}
              aria-label={t("translation.outbound.editAriaLabel")}
            />
            {canProposeTerm && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={confirming}
                onClick={() => {
                  setTermProposed(false);
                  setTermFormOpen(true);
                }}
              >
                {t("translation.outbound.proposeTerm")}
              </Button>
            )}
            {termProposed && (
              <Callout variant="info" title={t("translation.outbound.proposedTitle")}>
                {t("translation.outbound.proposedBody")}
              </Callout>
            )}
            <div className="outbound-translation-meta">
              {t("translation.outbound.modelLabel")}: {preview.model}
              {" · "}
              {t("translation.outbound.confidenceLabel")}: {Math.round(preview.confidence * 100)}%
            </div>
          </div>

          {/* アクションボタン */}
          <div className="outbound-translation-actions">
            <button
              type="button"
              className="outbound-translation-back-btn"
              onClick={onClose}
              disabled={confirming}
            >
              {t("translation.outbound.back")}
            </button>
            <Button
              type="button"
              variant="primary"
              size="md"
              loading={confirming}
              onClick={handleConfirmSend}
              disabled={confirming || !editedText.trim()}
            >
              {t("translation.outbound.confirmSend")}
            </Button>
          </div>
        </>
      )}
    </Modal>
    {termFormOpen && (
      <TermFormModal
        target={COMPANY_TARGET}
        card={null}
        reference={{ original: draftText, edited }}
        onClose={() => setTermFormOpen(false)}
        onSaved={() => {
          setTermFormOpen(false);
          setTermProposed(true);
        }}
        // 失敗の文は TermFormModal が自分で出す
        onFailed={() => undefined}
      />
    )}
    </>
  );
}
