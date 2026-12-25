/**
 * API連携 > AI アカウント（ADR-1096・docs/handoff/ai-tenant-accounts/design.md §6-1。鍵のカードは Gemini と OpenAI API）。
 *
 * 会社の鍵を登録・確かめ・削除する。Gemini は鍵が無い会社は全社共通の鍵で動く。OpenAI API に共通の鍵は無い。
 * 鍵の値はサーバーから返らない（末尾4字だけ）。権限の無い人には読むだけで出す。
 */

import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { useApiQuery, useInvalidateApi } from "../../lib/query/apiQuery";
import type { components } from "../../api/generated/schema";
import { PageLayout } from "../../components/PageLayout";
import { Badge } from "../../components/Badge";
import { Button } from "../../components/Button";
import ConfirmModal from "../../components/ConfirmModal";
import { TextFieldControl } from "../../components/TextField";
import { LoadingBlock } from "../../components/loading";

type AiAccounts = components["schemas"]["AiAccountsOut"];
type KeyStatus = components["schemas"]["AiKeyStatusOut"];
type Action = "save" | "test" | "delete";

const PATH = "/integrations/ai";

/** 翻訳の担当の provider → 表示名の文言キー */
const PROVIDER_LABEL_KEYS: Record<string, string> = {
  gemini: "aiAccounts.providerGemini",
  codex: "aiAccounts.providerCodex",
  openai: "aiAccounts.providerOpenai",
};

/** サーバーの合図（detail.code）→ 文言キー */
const ERROR_KEYS: Record<string, string> = {
  key_rejected: "aiAccounts.errorKeyRejected",
  model_unavailable: "aiAccounts.errorModelUnavailable",
  verify_unreachable: "aiAccounts.errorUnreachable",
  invalid_key_format: "aiAccounts.errorKeyFormat",
  rate_limited: "aiAccounts.errorRateLimited",
  key_missing: "aiAccounts.errorKeyMissing",
  key_in_use: "aiAccounts.errorKeyInUse",
};

/** AI ごとのカードの違い（文言キーと id） */
const CARDS = {
  gemini: {
    titleKey: "aiAccounts.geminiTitle",
    hintKey: "aiAccounts.hint",
    keyLabelKey: "aiAccounts.keyLabel",
    inputId: "ai-gemini-key",
    deleteTitleKey: "aiAccounts.deleteTitle",
    deleteMessageKey: "aiAccounts.deleteMessage",
    deletedKey: "aiAccounts.deleted",
  },
  openai: {
    titleKey: "aiAccounts.openaiTitle",
    hintKey: "aiAccounts.openaiHint",
    keyLabelKey: "aiAccounts.openaiKeyLabel",
    inputId: "ai-openai-key",
    deleteTitleKey: "aiAccounts.openaiDeleteTitle",
    deleteMessageKey: "aiAccounts.openaiDeleteMessage",
    deletedKey: "aiAccounts.openaiDeleted",
  },
} as const;

function errorKeyOf(err: unknown): string {
  if (err instanceof Error && err.name === "AbortError") return "aiAccounts.errorUnreachable";
  if (err instanceof ApiError) {
    const code = (err.responseDetail as { code?: unknown } | null | undefined)?.code;
    if (typeof code === "string" && code in ERROR_KEYS) return ERROR_KEYS[code];
  }
  return "common.operationError";
}

function KeyCard({
  provider,
  status,
  canManage,
}: {
  provider: keyof typeof CARDS;
  status: KeyStatus;
  canManage: boolean;
}) {
  const { t } = useTranslation();
  const invalidate = useInvalidateApi();
  const [apiKey, setApiKey] = useState("");
  const [busy, setBusy] = useState<Action | null>(null);
  const [errorKey, setErrorKey] = useState<string | null>(null);
  const [noticeKey, setNoticeKey] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const card = CARDS[provider];
  const keyPath = `${PATH}/keys/${provider}`;
  const own = status.source === "own";

  const run = async (action: Action, call: () => Promise<unknown>, doneKey: string) => {
    setBusy(action);
    setErrorKey(null);
    setNoticeKey(null);
    try {
      await call();
      if (action === "save") setApiKey("");
      setNoticeKey(doneKey);
    } catch (e) {
      setErrorKey(errorKeyOf(e));
    } finally {
      // 失敗しても読み直す（途中で応答が切れた時に画面と実物がずれないように）
      await invalidate(["integrations", "ai"]);
      setBusy(null);
    }
  };

  return (
    <section className="card">
      <h3>{t(card.titleKey)}</h3>
      <p>
        <Badge variant={own ? (status.hint ? "success" : "warning") : "neutral"}>
          {own
            ? status.hint
              ? t("aiAccounts.statusOwn", { hint: status.hint })
              : t("aiAccounts.statusOwnUnreadable")
            : status.source === "none"
              ? t("aiAccounts.statusNone")
              : t("aiAccounts.statusShared")}
        </Badge>
      </p>
      <p className="form-hint">{t(card.hintKey)}</p>
      <p className="form-hint">{t("aiAccounts.dataHandling")}</p>

      {canManage ? (
        <>
          <div className="form-group">
            <label htmlFor={card.inputId}>{t(card.keyLabelKey)}</label>
            <TextFieldControl
              id={card.inputId}
              type="password"
              value={apiKey}
              autoComplete="new-password"
              onChange={(e) => setApiKey(e.target.value)}
            />
          </div>
          <div className="form-actions">
            {own && (
              <>
                <Button variant="secondary" size="md" disabled={busy !== null} onClick={() => setConfirming(true)}>
                  {t("aiAccounts.delete")}
                </Button>
                <Button
                  variant="secondary"
                  size="md"
                  loading={busy === "test"}
                  disabled={busy !== null}
                  onClick={() => run("test", () => api.post(`${keyPath}/test`, {}), "aiAccounts.tested")}
                >
                  {t("aiAccounts.test")}
                </Button>
              </>
            )}
            <Button
              variant="primary"
              size="md"
              loading={busy === "save"}
              disabled={busy !== null || apiKey.trim() === ""}
              onClick={() => run("save", () => api.put(keyPath, { api_key: apiKey }), "aiAccounts.saved")}
            >
              {t("aiAccounts.save")}
            </Button>
          </div>
        </>
      ) : (
        <p className="form-hint">{t("aiAccounts.readOnly")}</p>
      )}

      {noticeKey && <p className="success-message">{t(noticeKey)}</p>}
      {errorKey && <p className="error-message">{t(errorKey)}</p>}

      <ConfirmModal
        open={confirming}
        title={t(card.deleteTitleKey)}
        message={t(card.deleteMessageKey)}
        confirmLabel={t("aiAccounts.delete")}
        danger
        onCancel={() => setConfirming(false)}
        onConfirm={() => {
          setConfirming(false);
          void run("delete", () => api.delete(keyPath), card.deletedKey);
        }}
      />
    </section>
  );
}

export default function AiAccountsPage() {
  const { t } = useTranslation();
  const query = useApiQuery<AiAccounts>(PATH);
  const data = query.data;

  return (
    <PageLayout navKey="nav.integrationAi" subtitleKey="aiAccounts.subtitle">
      {query.isError && !data && <p className="error-message">{t("aiAccounts.loadError")}</p>}
      {query.isPending && !query.isError && <LoadingBlock />}

      {data && data.gemini && (
        <>
          <section className="card">
            <p>
              {t("aiAccounts.translationNow", {
                provider: PROVIDER_LABEL_KEYS[data.translation.provider]
                  ? t(PROVIDER_LABEL_KEYS[data.translation.provider])
                  : data.translation.provider,
                model: data.translation.model,
              })}
            </p>
          </section>

          <KeyCard provider="gemini" status={data.gemini} canManage={data.can_manage} />
          {/* 古いサーバーの答えには openai の欄が無い（配備の途中） */}
          {data.openai && <KeyCard provider="openai" status={data.openai} canManage={data.can_manage} />}
        </>
      )}
    </PageLayout>
  );
}
