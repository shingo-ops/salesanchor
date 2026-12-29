/**
 * SupplierKnowledgeRulesSection — 仕入元別 抽出ルール設定の Knowledge ルールの節
 *
 * ADR-027: 全UI文字列は t("key") 経由。
 * ADR-144: 金型コンポーネントのみ使用。
 */
import { useTranslation } from "react-i18next";
import { Badge } from "../../../components/Badge";
import { TextField } from "../../../components/TextField";
import { SelectControl } from "../../../components/Select";
import { Button } from "../../../components/Button";
import { LoadingBlock } from "../../../components/loading";
import { SCHEDULE_SETTINGS_ICONS } from "../../../constants/icons";
import { ICON } from "../../../constants/iconSizes";
import type { useSupplierKnowledgeRules, SelectedSupplier, WriteErrorPlace } from "./useSupplierKnowledgeRules";

interface SupplierKnowledgeRulesSectionProps {
  knowledge: ReturnType<typeof useSupplierKnowledgeRules>;
  supplier: SelectedSupplier;
  usageHelper: (ruleKey: string, baseHelper?: string) => string | undefined;
  writeErrors: Partial<Record<WriteErrorPlace, string>>;
  clearWriteError: (place: WriteErrorPlace) => void;
}

export function SupplierKnowledgeRulesSection({
  knowledge,
  supplier,
  usageHelper,
  writeErrors,
  clearWriteError,
}: SupplierKnowledgeRulesSectionProps) {
  const { t } = useTranslation();
  const {
    knowledgeLinks,
    allKnowledgeRules,
    knowledgeAddMode,
    setKnowledgeAddMode,
    knowledgeSelectValue,
    setKnowledgeSelectValue,
    knowledgeNewPattern,
    setKnowledgeNewPattern,
    knowledgeNewNormalizedTo,
    setKnowledgeNewNormalizedTo,
    knowledgeBusy,
    knowledgeLinksState,
    knowledgeRulesFailed,
    handleDeleteKnowledgeLink,
    handleAddKnowledgeLink,
    handleCreateAndLinkKnowledgeRule,
  } = knowledge;
  // 付いているルールを読めていない間は書かせない
  const locked = knowledgeBusy || knowledgeLinksState !== "ready";

  return (
    <div style={{ marginBottom: "var(--space-4)" }}>
      <label style={{ display: "block", fontSize: "var(--font-sm)", fontWeight: 600, marginBottom: "var(--space-3)" }}>
        {t("supplierExtractionRules.knowledgeSection")}
      </label>
      {(["block_delimiter", "status_keyword"] as const).map((category) => {
        const labelKey = category === "block_delimiter"
          ? "knowledgeBlockDelimiters"
          : "knowledgeStatusKeywords";
        const helperKey = (labelKey + "Helper") as `${typeof labelKey}Helper`;
        const linkedItems = knowledgeLinks.filter((l) => l.category === category);
        const linkedIds = new Set(linkedItems.map((l) => l.knowledge_rule_id));
        const availableRules = (allKnowledgeRules[category] ?? []).filter((r) => !linkedIds.has(r.id));
        const addMode = knowledgeAddMode[category];

        return (
          <div key={category} style={{ marginBottom: "var(--space-4)", paddingBottom: "var(--space-3)", borderBottom: "1px solid var(--border)" }}>
            <div style={{ fontSize: "var(--font-xs)", fontWeight: 600, color: "var(--text-secondary)", marginBottom: "var(--space-1)" }}>
              {t(`supplierExtractionRules.${labelKey}`)}
            </div>
            <div style={{ fontSize: "var(--font-xs)", color: "var(--text-secondary)", marginBottom: "var(--space-2)" }}>
              {usageHelper(category, t(`supplierExtractionRules.${helperKey}`))}
            </div>

            {/* リンク済みバッジ */}
            <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)", marginBottom: "var(--space-2)" }}>
              {knowledgeLinksState === "loading" ? (
                <LoadingBlock inline size="sm" />
              ) : knowledgeLinksState === "failed" ? (
                <div className="error-message" role="alert">{t("supplierExtractionRules.loadError.links")}</div>
              ) : linkedItems.length === 0 ? (
                <span style={{ fontSize: "var(--font-xs)", color: "var(--text-secondary)" }}>
                  {t("supplierExtractionRules.noRulesLinked")}
                </span>
              ) : (
                linkedItems.map((link) => (
                  <div key={link.id} style={{ display: "flex", alignItems: "center", gap: "var(--space-1)" }}>
                    <Badge variant="info">{link.pattern}</Badge>
                    <Button
                      variant="ghost"
                      size="sm"
                      iconOnly
                      aria-label={t("common.delete")}
                      onClick={() => void handleDeleteKnowledgeLink(supplier, category, link.id)}
                      disabled={locked}
                    >
                      {(() => { const CloseIcon = SCHEDULE_SETTINGS_ICONS.close; return <CloseIcon size={ICON.sm} />; })()}
                    </Button>
                  </div>
                ))
              )}
            </div>

            {knowledgeLinksState === "ready" && knowledgeRulesFailed[category] && (
              <div className="error-message" role="alert">{t("supplierExtractionRules.loadError.rules")}</div>
            )}

            {writeErrors[category] && (
              <div className="error-message" role="alert">{writeErrors[category]}</div>
            )}

            {/* 追加/新規ボタンと入力 */}
            {addMode === "none" && (
              <div style={{ display: "flex", gap: "var(--space-2)" }}>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setKnowledgeAddMode((prev) => ({ ...prev, [category]: "select" }))}
                  disabled={availableRules.length === 0 || locked}
                >
                  + {t("supplierExtractionRules.addRule")}
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setKnowledgeAddMode((prev) => ({ ...prev, [category]: "create" }))}
                  disabled={locked}
                >
                  + {t("supplierExtractionRules.createNewRule")}
                </Button>
              </div>
            )}

            {addMode === "select" && (
              <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)" }}>
                <SelectControl
                  value={knowledgeSelectValue[category]}
                  onChange={(e) =>
                    setKnowledgeSelectValue((prev) => ({ ...prev, [category]: e.target.value }))
                  }
                  options={[
                    { value: "", label: "---" },
                    ...availableRules.map((r) => ({ value: String(r.id), label: r.pattern })),
                  ]}
                  size="sm"
                />
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => void handleAddKnowledgeLink(supplier, category)}
                  disabled={!knowledgeSelectValue[category] || locked}
                >
                  {t("supplierExtractionRules.addRule")}
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    clearWriteError(category);
                    setKnowledgeAddMode((prev) => ({ ...prev, [category]: "none" }));
                  }}
                  disabled={knowledgeBusy}
                >
                  {t("common.cancel")}
                </Button>
              </div>
            )}

            {addMode === "create" && (
              <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-2)" }}>
                <div style={{ display: "flex", gap: "var(--space-2)", alignItems: "flex-end" }}>
                  <TextField
                    label={t("supplierExtractionRules.newRulePattern")}
                    value={knowledgeNewPattern[category]}
                    onChange={(e) =>
                      setKnowledgeNewPattern((prev) => ({ ...prev, [category]: e.target.value }))
                    }
                  />
                  {category === "status_keyword" && (
                    <TextField
                      label={t("supplierExtractionRules.newRuleNormalizedTo")}
                      value={knowledgeNewNormalizedTo[category]}
                      onChange={(e) =>
                        setKnowledgeNewNormalizedTo((prev) => ({ ...prev, [category]: e.target.value }))
                      }
                    />
                  )}
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() => void handleCreateAndLinkKnowledgeRule(supplier, category)}
                    disabled={!knowledgeNewPattern[category].trim() || locked}
                  >
                    {t("supplierExtractionRules.createNewRule")}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      clearWriteError(category);
                      setKnowledgeAddMode((prev) => ({ ...prev, [category]: "none" }));
                    }}
                    disabled={knowledgeBusy}
                  >
                    {t("common.cancel")}
                  </Button>
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
