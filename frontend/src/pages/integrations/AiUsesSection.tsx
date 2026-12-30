/**
 * AI の使い所の表（docs/handoff/ai-tenant-choice/design.md §5）。
 * どの使い所で、どの AI が、どのアカウントで動くかを出し、会社の管理者は翻訳と秘書の AI を選べる。
 * 値はすべてサーバーの uses から出す（AI・モデルの一覧を画面に持たない）。
 * uses が無い答え（配備の途中の古いサーバー）では、今の翻訳の1行だけを出す。
 * 文言を持たない使い所（古いサーバーが返す物）は描く前に除く。
 * ChatGPT の選択肢は、ログインで使える AI の一覧が取れた時はそれに替える（chatgpt-model-select の design.md §5）。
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
import { LoadingBlock } from "../../components/loading";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { SectionCard } from "../../components/SectionCard";
import { Select } from "../../components/Select";

type AiAccounts = components["schemas"]["AiAccountsOut"];
type AiUse = components["schemas"]["AiUseOut"];
type AiChoice = components["schemas"]["AiUseChoiceOut"];
type ChatgptModels = components["schemas"]["AiChatgptModelsOut"];

/** ChatGPT の使える AI の一覧の状態。off は取りに行かない（権限が無い・ログインが使えない） */
export type ModelsView =
  | { status: "off" }
  | { status: "loading" }
  | { status: "unavailable" }
  | { status: "ready"; data: ChatgptModels };

/** 選択欄の1件。name と verified は一覧から来た ChatGPT の AI だけが持つ */
type Choice = {
  provider: string;
  model: string;
  name?: string;
  verified?: boolean;
  reason: AiChoice["reason"] | "model_unavailable";
};

// サーバーは順番待ちと試しで最大80秒かかる
const SWITCH_TIMEOUT_MS = 100_000;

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

const CHOICE_REASON_KEYS: Record<NonNullable<Choice["reason"]>, string> = {
  codex_not_allowed: "aiAccounts.reasonCodexNotAllowed",
  key_missing: "aiAccounts.reasonKeyMissing",
  not_ready: "aiAccounts.reasonNotReady",
  model_unavailable: "aiAccounts.reasonModelUnavailable",
};

/** 保存の失敗の合図 → 次にすることを出す文言キー */
const SAVE_ERROR_KEYS: Record<string, string> = {
  codex_not_allowed: "aiAccounts.useErrorCodexNotAllowed",
  key_missing: "aiAccounts.useErrorKeyMissing",
  not_ready: "aiAccounts.useErrorNotReady",
  choice_mismatch: "aiAccounts.useErrorChoiceMismatch",
  secretary_not_enabled: "aiAccounts.useErrorSecretaryNotEnabled",
  model_test_failed: "aiAccounts.useErrorModelTestFailed",
  busy: "aiAccounts.useErrorBusy",
};

const choiceValue = (c: { provider: string; model: string }) => `${c.provider}|${c.model}`;

function saveErrorKeyOf(err: unknown): string {
  // 画面側の時間切れは、裏で切り替わったかが分からない
  if (err instanceof Error && err.name === "AbortError") return "aiAccounts.useErrorTimeout";
  const code = err instanceof ApiError ? (err.responseDetail as { code?: unknown } | null | undefined)?.code : null;
  return typeof code === "string" && code in SAVE_ERROR_KEYS ? SAVE_ERROR_KEYS[code] : "aiAccounts.useErrorSave";
}

const listedOf = (use: AiUse, models: ModelsView) =>
  models.status === "ready" ? models.data.uses.find((u) => u.use_key === use.use_key)?.choices : undefined;

/** ChatGPT を今選べる使い所か（選べない理由があるものは画面の答えのまま出す） */
const codexUsable = (use: AiUse) => use.choices.some((c) => c.provider === "codex" && c.reason === null);

/** 選択欄の中身。一覧が取れた時は、ChatGPT の分を一覧に替える */
function choicesOf(use: AiUse, models: ModelsView): Choice[] {
  const list = listedOf(use, models);
  if (!list || !codexUsable(use)) return use.choices;
  const now = use.provider === "codex" ? use.model : null;
  // 理由つきの行は、今の担当の時だけ出す（切り替えた後に前の担当の行が写しに残るため）
  const codex: Choice[] = list
    .filter((c) => c.reason === null || c.model === now)
    .map((c) => ({ provider: "codex", model: c.model, name: c.name, verified: c.verified, reason: c.reason }));
  if (now && !codex.some((c) => c.model === now)) codex.unshift({ provider: "codex", model: now, reason: null });
  const others: Choice[] = use.choices.filter((c) => c.provider !== "codex");
  others.splice(use.choices.findIndex((c) => c.provider === "codex"), 0, ...codex);
  return others;
}

export default function AiUsesSection({ data, models }: { data: AiAccounts; models: ModelsView }) {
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
  const choiceName = (c: Choice) => {
    const name = aiName({ provider: c.provider, model: c.name ?? c.model });
    return c.verified === false ? t("aiAccounts.modelUnverified", { ai: name }) : name;
  };
  const missingNow = (use: AiUse) =>
    use.provider === "codex" &&
    !!listedOf(use, models)?.some((c) => c.model === use.model && c.reason === "model_unavailable");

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
  const choices = current ? choicesOf(current, models) : [];
  const target = choices.find((c) => choiceValue(c) === selected) ?? null;
  const changed = target !== null && selected !== currentValue;

  const save = async () => {
    if (!current || !target) return;
    setSaving(true);
    setErrorKey(null);
    try {
      await api.put(
        `/integrations/ai/uses/${current.use_key}`,
        { provider: target.provider, model: target.model },
        SWITCH_TIMEOUT_MS,
      );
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
          {missingNow(row) && <div className="form-hint">{t("aiAccounts.modelMissingNow")}</div>}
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
      {saved && (
        <div className="form-actions">
          <p className="success-message">{t("aiAccounts.useSaved")}</p>
        </div>
      )}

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
            options={choices.map((c) => ({
              value: choiceValue(c),
              label: c.reason
                ? t("aiAccounts.choiceDisabled", { ai: choiceName(c), reason: t(CHOICE_REASON_KEYS[c.reason]) })
                : choiceName(c),
              disabled: c.reason !== null,
            }))}
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
            disabled={saving}
            fullWidth
          />
        )}
        {current && codexUsable(current) && models.status === "loading" && (
          <LoadingBlock inline size="sm" label={t("aiAccounts.chatgptModelsLoading")} />
        )}
        {current && codexUsable(current) && models.status === "unavailable" && (
          <p className="form-hint">{t("aiAccounts.chatgptModelsUnavailable")}</p>
        )}
        {current && target && changed && (
          <p>{t("aiAccounts.changeConfirm", { from: aiName(current), to: choiceName(target) })}</p>
        )}
        {saving && target?.provider === "codex" && <p className="form-hint">{t("aiAccounts.useTesting")}</p>}
        {errorKey && <p className="error-message">{t(errorKey)}</p>}
      </Modal>
    </SectionCard>
  );
}
