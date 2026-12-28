/**
 * AI の使い所の表（docs/handoff/ai-tenant-choice/design.md §5）。
 * どの使い所で、どの AI が、どのアカウントで動くかを出し、会社の管理者は翻訳と秘書の AI を選べる。
 * 値はすべてサーバーの uses から出す（AI・モデルの一覧を画面に持たない）。
 * uses が無い答え（配備の途中の古いサーバー）では、今の翻訳の1行だけを出す。
 * 文言を持たない使い所（古いサーバーが返す物）は描く前に除く。
 */

import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { useInvalidateApi } from "../../lib/query/apiQuery";
import type { components } from "../../api/generated/schema";
import { Badge } from "../../components/Badge";
import type { BadgeProps } from "../../components/Badge";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { SectionCard } from "../../components/SectionCard";
import { Select } from "../../components/Select";

type AiAccounts = components["schemas"]["AiAccountsOut"];
type AiUse = components["schemas"]["AiUseOut"];
type AiChoice = components["schemas"]["AiUseChoiceOut"];

/** AI の provider → 表示名の文言キー */
const PROVIDER_LABEL_KEYS: Record<string, string> = {
  gemini: "aiAccounts.providerGemini",
  codex: "aiAccounts.providerCodex",
  openai: "aiAccounts.providerOpenai",
  claude: "aiAccounts.providerClaude",
  google: "aiAccounts.providerGoogle",
};

const USE_TEXT: Record<AiUse["use_key"], { name: string; hint: string }> = {
  translation: { name: "aiAccounts.useTranslation", hint: "aiAccounts.useTranslationHint" },
  secretary: { name: "aiAccounts.useSecretary", hint: "aiAccounts.useSecretaryHint" },
  secretary_voice: { name: "aiAccounts.useVoice", hint: "aiAccounts.useVoiceHint" },
};

/** 変えられない使い所の理由の文 */
const FIXED_REASON_KEYS: Partial<Record<AiUse["use_key"], string>> = {
  secretary_voice: "aiAccounts.useVoiceFixed",
};

const ACCOUNT_STATES: Record<AiUse["account"], { key: string; variant: BadgeProps["variant"] }> = {
  own: { key: "aiAccounts.accountOwn", variant: "success" },
  own_unready: { key: "aiAccounts.accountOwnUnready", variant: "warning" },
  shared: { key: "aiAccounts.accountShared", variant: "neutral" },
  none: { key: "aiAccounts.accountNone", variant: "warning" },
  unknown: { key: "aiAccounts.accountUnknown", variant: "warning" },
};

const CHOICE_REASON_KEYS: Record<NonNullable<AiChoice["reason"]>, string> = {
  codex_not_allowed: "aiAccounts.reasonCodexNotAllowed",
  key_missing: "aiAccounts.reasonKeyMissing",
  not_ready: "aiAccounts.reasonNotReady",
};

/** 保存の失敗の合図 → 次にすることを出す文言キー */
const SAVE_ERROR_KEYS: Record<string, string> = {
  codex_not_allowed: "aiAccounts.useErrorCodexNotAllowed",
  key_missing: "aiAccounts.useErrorKeyMissing",
  not_ready: "aiAccounts.useErrorNotReady",
  choice_mismatch: "aiAccounts.useErrorChoiceMismatch",
  secretary_not_enabled: "aiAccounts.useErrorSecretaryNotEnabled",
};

const choiceValue = (c: { provider: string; model: string }) => `${c.provider}|${c.model}`;

function saveErrorKeyOf(err: unknown): string {
  const code = err instanceof ApiError ? (err.responseDetail as { code?: unknown } | null | undefined)?.code : null;
  return typeof code === "string" && code in SAVE_ERROR_KEYS ? SAVE_ERROR_KEYS[code] : "aiAccounts.useErrorSave";
}

export default function AiUsesSection({ data }: { data: AiAccounts }) {
  const { t } = useTranslation();
  const invalidate = useInvalidateApi();
  const [editing, setEditing] = useState<AiUse["use_key"] | null>(null);
  const [selected, setSelected] = useState("");
  const [saving, setSaving] = useState(false);
  const [errorKey, setErrorKey] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const providerName = (provider: string) =>
    PROVIDER_LABEL_KEYS[provider] ? t(PROVIDER_LABEL_KEYS[provider]) : provider;
  const aiName = (ai: { provider: string; model: string | null }) =>
    ai.model
      ? t("aiAccounts.useAi", { provider: providerName(ai.provider), model: ai.model })
      : providerName(ai.provider);

  if (!data.uses) {
    return (
      <Card>
        <p>
          {t("aiAccounts.translationNow", {
            provider: providerName(data.translation.provider),
            model: data.translation.model,
          })}
        </p>
      </Card>
    );
  }

  const uses = data.uses.filter((u) => u.use_key in USE_TEXT);

  const open = (use: AiUse) => {
    setEditing(use.use_key);
    setSelected(choiceValue({ provider: use.provider, model: use.model ?? "" }));
    setErrorKey(null);
    setSaved(false);
  };

  const close = () => {
    if (saving) return;
    setEditing(null);
  };

  const current = uses.find((u) => u.use_key === editing) ?? null;
  const currentValue = current ? choiceValue({ provider: current.provider, model: current.model ?? "" }) : "";
  const target = current?.choices.find((c) => choiceValue(c) === selected) ?? null;
  const changed = target !== null && selected !== currentValue;

  const save = async () => {
    if (!current || !target) return;
    setSaving(true);
    setErrorKey(null);
    try {
      await api.put(`/integrations/ai/uses/${current.use_key}`, { provider: target.provider, model: target.model });
      setEditing(null);
      setSaved(true);
    } catch (e) {
      setErrorKey(saveErrorKeyOf(e));
    } finally {
      // 成否にかかわらず読み直す（画面と実物がずれないように）
      await invalidate(["integrations", "ai"]);
      setSaving(false);
    }
  };

  const columns: DataTableColumn<AiUse>[] = [
    {
      key: "use_key",
      header: t("aiAccounts.colUse"),
      renderCell: (row) => (
        <>
          <strong>{t(USE_TEXT[row.use_key].name)}</strong>
          <div className="form-hint">{t(USE_TEXT[row.use_key].hint)}</div>
        </>
      ),
    },
    {
      key: "provider",
      header: t("aiAccounts.colAi"),
      renderCell: (row) => (
        <>
          {aiName(row)}
          {row.changeable && row.uses_default && <div className="form-hint">{t("aiAccounts.usesDefault")}</div>}
        </>
      ),
    },
    {
      key: "account",
      header: t("aiAccounts.colAccount"),
      renderCell: (row) => (
        <Badge variant={ACCOUNT_STATES[row.account].variant} size="sm">
          {t(ACCOUNT_STATES[row.account].key)}
        </Badge>
      ),
    },
    {
      key: "changeable",
      header: t("aiAccounts.colChange"),
      align: "right",
      renderCell: (row) => {
        if (!row.changeable) {
          const reason = FIXED_REASON_KEYS[row.use_key];
          return <span className="form-hint">{reason ? t(reason) : null}</span>;
        }
        return data.can_manage ? (
          <Button variant="secondary" size="sm" onClick={() => open(row)}>
            {t("aiAccounts.change")}
          </Button>
        ) : (
          <span className="form-hint">{t("aiAccounts.changeAdminOnly")}</span>
        );
      },
    },
  ];

  return (
    <SectionCard title={t("aiAccounts.usesTitle")}>
      <DataTable columns={columns} data={uses} rowKey={(row) => row.use_key} mobileCards />
      {saved && <p className="success-message">{t("aiAccounts.useSaved")}</p>}

      <Modal
        open={current !== null}
        onClose={close}
        title={current ? t("aiAccounts.changeTitle", { use: t(USE_TEXT[current.use_key].name) }) : ""}
        footer={
          <>
            <Button variant="secondary" onClick={close} disabled={saving}>
              {t("common.cancel")}
            </Button>
            <Button variant="primary" onClick={save} loading={saving} disabled={saving || !changed}>
              {t("aiAccounts.change")}
            </Button>
          </>
        }
      >
        {current && (
          <Select
            label={t("aiAccounts.selectAi")}
            options={current.choices.map((c) => ({
              value: choiceValue(c),
              label: c.reason
                ? t("aiAccounts.choiceDisabled", { ai: aiName(c), reason: t(CHOICE_REASON_KEYS[c.reason]) })
                : aiName(c),
              disabled: c.reason !== null,
            }))}
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
            disabled={saving}
            fullWidth
          />
        )}
        {current && target && changed && (
          <p>{t("aiAccounts.changeConfirm", { from: aiName(current), to: aiName(target) })}</p>
        )}
        {errorKey && <p className="error-message">{t(errorKey)}</p>}
      </Modal>
    </SectionCard>
  );
}
