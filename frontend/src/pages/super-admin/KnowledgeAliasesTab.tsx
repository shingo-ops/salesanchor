/**
 * 解析ルールの画面（section=knowledge-aliases）— 正規化ルールのタブ。
 *
 * - 正規化ルール: 一致方法(pattern_type)は日本語ラベル。最左チェックボックス + 一括削除、
 *   編集/新規はポップアップ。検索窓は広め。
 * - その下に、仕入元ごとの読み方と商品の呼び名の登録先（仕入元別ルール・商品マスタ）の案内。
 */
import { useEffect, useRef, useState, FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { Callout } from "../../components/Callout";
import { Modal } from "../../components/Modal";
import { Checkbox } from "../../components/Checkbox";
import { CheckboxControl } from "../../components/CheckboxControl";
import { Button } from "../../components/Button";
import { SelectControl } from "../../components/Select";
import ConfirmModal from "../../components/ConfirmModal";
import { TextFieldControl } from "../../components/TextField";
import { Badge } from "../../components/Badge";
import { LoadingBlock } from "../../components/loading";

interface RuleCategory {
  value: string;
  normalized_to_required: boolean;
  used_in_analysis: boolean;
}

interface KnowledgeRule {
  id: number;
  category: string;
  pattern_type: string;
  pattern: string;
  normalized_to: string | null;
  priority: number;
  language: string;
  is_active: boolean;
  created_at: string;
}

// パーサ実装 + DB CHECK 制約と一致する値のみ（部分一致 = substring）。
const PATTERN_TYPES = ["exact", "prefix", "substring", "regex"];

// 言語コード（日本語/英語ラベルは i18n の langs.* で表示）。
const LANGS = ["ja", "en", "ko", "zh"];

const emptyRule = {
  category: "",
  pattern_type: "substring",
  pattern: "",
  normalized_to: "",
  priority: 100,
  language: "ja",
  is_active: true,
};

// 検索窓は従来の約 2 倍幅（ユーザー要望）。
const SEARCH_WIDTH = "30rem";

interface KnowledgeAliasesTabProps {
  onNavigate: (key: string) => void;
}

export default function KnowledgeAliasesTab({ onNavigate }: KnowledgeAliasesTabProps) {
  const { t } = useTranslation();

  // ---- 正規化ルール ----
  // 一覧の null は「まだ読んでいない」か「読み込みに失敗した」。0件（[]）とは分ける。
  const [rules, setRules] = useState<KnowledgeRule[] | null>(null);
  const [ruleLoadError, setRuleLoadError] = useState("");
  const [ruleCategories, setRuleCategories] = useState<RuleCategory[]>([]);
  const [ruleCategoriesError, setRuleCategoriesError] = useState("");
  const [ruleSearch, setRuleSearch] = useState("");
  const [ruleError, setRuleError] = useState("");
  const [ruleSelected, setRuleSelected] = useState<Set<number>>(new Set());
  const [ruleConfirmDelete, setRuleConfirmDelete] = useState(false);
  const [showRuleForm, setShowRuleForm] = useState(false);
  const [ruleForm, setRuleForm] = useState(emptyRule);
  const [ruleEditId, setRuleEditId] = useState<number | null>(null);
  // 編集を始めた時の種類（新規は空）。使われない種類でも選択肢に残す。
  const [ruleStartCategory, setRuleStartCategory] = useState("");
  // 読み込みの番号。最後に頼んだ読み込みの返事だけを使う。
  const rulesGeneration = useRef(0);

  const loadRuleCategories = async () => {
    try {
      const data = await api.get<RuleCategory[]>("/super-admin/knowledge/categories");
      setRuleCategories(data);
      setRuleCategoriesError("");
    } catch {
      setRuleCategoriesError(t("superAdmin.knowledge.loadError.categories"));
    }
  };

  const loadRules = async (q?: string) => {
    const current = ++rulesGeneration.current;
    setRuleLoadError("");
    try {
      const data = await api.get<KnowledgeRule[]>(
        `/super-admin/knowledge?per_page=500${q ? `&q=${encodeURIComponent(q)}` : ""}`,
      );
      if (current !== rulesGeneration.current) return;
      setRules(data);
      setRuleLoadError("");
      // 見えなくなった行は選択から外す。
      const ids = new Set(data.map((r) => r.id));
      setRuleSelected((prev) => new Set(Array.from(prev).filter((id) => ids.has(id))));
    } catch {
      if (current !== rulesGeneration.current) return;
      setRuleLoadError(t("superAdmin.knowledge.loadError.rules"));
      setRules(null);
      setRuleSelected(new Set());
    }
  };

  useEffect(() => {
    loadRuleCategories();
    loadRules();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---- 正規化ルール: 作成/編集（ポップアップ） ----
  // 新しく選べるのは今の解析で使う種類だけ。編集を始めた時の種類は落とさない。
  const categoryOptions = ruleCategories.filter((c) => c.used_in_analysis).map((c) => c.value);
  if (ruleStartCategory && !categoryOptions.includes(ruleStartCategory)) categoryOptions.push(ruleStartCategory);
  const isUnusedCategory = (category: string) =>
    ruleCategories.find((c) => c.value === category)?.used_in_analysis === false;
  const normalizedToRequired =
    ruleCategories.find((c) => c.value === ruleForm.category)?.normalized_to_required ?? false;
  const closeRuleForm = () => {
    setShowRuleForm(false);
    setRuleError("");
  };
  const openCreateRule = () => {
    setRuleEditId(null);
    setRuleForm(emptyRule);
    setRuleStartCategory("");
    setRuleError("");
    setShowRuleForm(true);
  };
  const openEditRule = (r: KnowledgeRule) => {
    setRuleEditId(r.id);
    setRuleForm({
      category: r.category,
      pattern_type: r.pattern_type,
      pattern: r.pattern,
      normalized_to: r.normalized_to ?? "",
      priority: r.priority,
      language: r.language,
      is_active: r.is_active,
    });
    setRuleStartCategory(r.category);
    setRuleError("");
    setShowRuleForm(true);
  };
  const submitRule = async (e: FormEvent) => {
    e.preventDefault();
    setRuleError("");
    const payload = {
      ...ruleForm,
      normalized_to: ruleForm.normalized_to.trim() === "" ? null : ruleForm.normalized_to,
    };
    try {
      if (ruleEditId !== null) {
        await api.patch(`/super-admin/knowledge/${ruleEditId}`, payload);
      } else {
        await api.post("/super-admin/knowledge", payload);
      }
      setShowRuleForm(false);
      setRuleForm(emptyRule);
      setRuleEditId(null);
      await loadRules(ruleSearch);
    } catch (err) {
      setRuleError(err instanceof Error ? err.message : t("common.saveError"));
    }
  };
  const toggleRule = (id: number) => {
    setRuleSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };
  const bulkDeleteRules = async () => {
    setRuleConfirmDelete(false);
    setRuleError("");
    const results = await Promise.allSettled(
      Array.from(ruleSelected).map((id) => api.delete(`/super-admin/knowledge/${id}`)),
    );
    if (results.some((r) => r.status === "rejected")) {
      setRuleError(t("common.deleteError"));
    }
    setRuleSelected(new Set());
    await loadRules(ruleSearch);
  };

  const f = "superAdmin.knowledge.fields";

  return (
    <div className="super-admin-knowledge-tab">

      {/* ============ 正規化ルール ============ */}
      <section style={{ marginBottom: "var(--space-8)" }}>
        <h3>{t("superAdmin.knowledge.rulesSection")}</h3>
        <p style={{ color: "var(--text-secondary)", fontSize: "var(--font-sm)" }}>
          {t("superAdmin.knowledge.rulesHelp")}
        </p>
        {ruleError && !showRuleForm && <div className="error-message" role="alert">{ruleError}</div>}
        {ruleLoadError && <div className="error-message" role="alert">{ruleLoadError}</div>}
        <div style={{ display: "flex", gap: "var(--space-2)", margin: "0.5rem 0", alignItems: "center", flexWrap: "wrap" }}>
          <TextFieldControl
            placeholder={t("common.search")}
            value={ruleSearch}
            data-testid="rules-search"
            onChange={(e) => setRuleSearch(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") loadRules(ruleSearch); }}
            style={{ width: SEARCH_WIDTH, maxWidth: "100%" }}
          />
          <Button onClick={() => loadRules(ruleSearch)} variant="secondary" size="sm" data-testid="rules-search-btn">
            {t("common.search")}
          </Button>
          <Button variant="primary" size="sm" layoutClassName="comp-btn-layout--ml-auto" onClick={openCreateRule} data-testid="rules-new">
            {t("superAdmin.knowledge.newRule")}
          </Button>
          <Button variant="danger" size="sm"
            onClick={() => setRuleConfirmDelete(true)}

            disabled={ruleSelected.size === 0}
            data-testid="rules-bulk-delete"
          >
            {t("common.delete")}
          </Button>
        </div>

        <table className="data-table">
          <thead>
            <tr>
              <th style={{ width: "var(--col-width-checkbox)", textAlign: "center" }} aria-label={t("common.select")}></th>
              <th>{t(`${f}.category`)}</th>
              <th>{t(`${f}.patternType`)}</th>
              <th>{t(`${f}.pattern`)}</th>
              <th>{t(`${f}.normalizedTo`)}</th>
              <th>{t(`${f}.priority`)}</th>
              <th>{t(`${f}.language`)}</th>
              <th>{t("common.status")}</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {ruleLoadError ? null : rules === null ? (
              <tr><td colSpan={9}><LoadingBlock /></td></tr>
            ) : rules.length === 0 ? (
              <tr><td colSpan={9} className="empty">{t("common.noData")}</td></tr>
            ) : (
              rules.map((r) => (
                <tr key={r.id} data-testid={`rule-row-${r.id}`}>
                  <td style={{ textAlign: "center" }}>
                    <CheckboxControl
                      checked={ruleSelected.has(r.id)}
                      onChange={() => toggleRule(r.id)}
                      aria-label={r.pattern}
                      data-testid={`rule-select-${r.id}`}
                    />
                  </td>
                  <td>
                    {t(`superAdmin.knowledge.categories.${r.category}`, { defaultValue: r.category })}
                    {isUnusedCategory(r.category) && (
                      <>
                        <br />
                        <small style={{ color: "var(--text-muted)", fontSize: "var(--font-xs)" }}>{t("supplierExtractionRules.usage.unused")}</small>
                      </>
                    )}
                  </td>
                  <td>{t(`superAdmin.knowledge.patternTypes.${r.pattern_type}`, { defaultValue: r.pattern_type })}</td>
                  <td><code>{r.pattern}</code></td>
                  <td>{r.normalized_to ? <code>{r.normalized_to}</code> : "—"}</td>
                  <td>{r.priority}</td>
                  <td>{t(`superAdmin.knowledge.langs.${r.language}`, { defaultValue: r.language })}</td>
                  <td>
                    <Badge variant={r.is_active ? "success" : "neutral"}>
                      {r.is_active ? t("common.active") : t("common.inactive")}
                    </Badge>
                  </td>
                  <td style={{ textAlign: "right" }}>
                    <Button variant="secondary" size="sm" onClick={() => openEditRule(r)} data-testid={`rule-edit-${r.id}`}>
                      {t("common.edit")}
                    </Button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>

      {/* ============ 仕入元ごとの読み方・商品の呼び名の登録先 ============ */}
      <Callout variant="info" title={t("superAdmin.knowledge.whereToRegister.title")}>
        <p>{t("superAdmin.knowledge.whereToRegister.body")}</p>
        <div style={{ display: "flex", gap: "var(--space-2)", marginTop: "var(--space-2)", flexWrap: "wrap" }}>
          <Button variant="secondary" size="sm" onClick={() => onNavigate("extraction-rules")} data-testid="open-extraction-rules">
            {t("analysisRules.lineWorkflowGuide.actions.openExtractionRules")}
          </Button>
          <Button variant="secondary" size="sm" onClick={() => onNavigate("product-master")} data-testid="open-product-master">
            {t("analysisRules.lineWorkflowGuide.actions.openProductMaster")}
          </Button>
        </div>
      </Callout>

      {/* ============ 正規化ルール 編集/新規 ポップアップ ============ */}
      <Modal
        open={showRuleForm}
        onClose={closeRuleForm}
        title={ruleEditId !== null ? t("common.edit") : t("superAdmin.knowledge.newRule")}
        size="md"
      >
        <form onSubmit={submitRule}>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-3) var(--space-4)" }}>
                <div className="form-group"><label>{t(`${f}.category`)} *</label>
                  <SelectControl fullWidth required value={ruleForm.category} onChange={(e) => setRuleForm({ ...ruleForm, category: e.target.value })}>
                    {ruleForm.category === "" && <option value="" disabled>{t("common.pleaseSelect")}</option>}
                    {categoryOptions.map((cat) => (
                      <option key={cat} value={cat}>{t(`superAdmin.knowledge.categories.${cat}`, { defaultValue: cat })}</option>
                    ))}
                  </SelectControl>
                  {isUnusedCategory(ruleForm.category) && (
                    <>
                      <small style={{ color: "var(--text-muted)", fontSize: "var(--font-xs)" }}>{t("supplierExtractionRules.usage.unused")}</small>
                      <br />
                    </>
                  )}
                  <small style={{ color: "var(--text-muted)", fontSize: "var(--font-xs)" }}>{t("superAdmin.knowledge.categoryHelp")}</small>
                  {ruleCategoriesError && <div className="error-message" role="alert">{ruleCategoriesError}</div>}
                </div>
                <div className="form-group"><label>{t(`${f}.patternType`)}</label>
                  <SelectControl fullWidth value={ruleForm.pattern_type} onChange={(e) => setRuleForm({ ...ruleForm, pattern_type: e.target.value })}>
                    {PATTERN_TYPES.map((pt) => (
                      <option key={pt} value={pt}>{t(`superAdmin.knowledge.patternTypes.${pt}`)}</option>
                    ))}
                  </SelectControl>
                  <small style={{ color: "var(--text-muted)", fontSize: "var(--font-xs)" }}>{t("superAdmin.knowledge.patternTypeHelp")}</small>
                </div>
                <div className="form-group"><label>{t(`${f}.pattern`)} *</label>
                  <TextFieldControl required value={ruleForm.pattern} onChange={(e) => setRuleForm({ ...ruleForm, pattern: e.target.value })} />
                </div>
                <div className="form-group"><label>{t(`${f}.normalizedTo`)}{normalizedToRequired ? " *" : ""}</label>
                  <TextFieldControl required={normalizedToRequired} value={ruleForm.normalized_to} onChange={(e) => setRuleForm({ ...ruleForm, normalized_to: e.target.value })} />
                </div>
                <div className="form-group"><label>{t(`${f}.priority`)}</label>
                  <TextFieldControl type="number" min="0" value={ruleForm.priority} onChange={(e) => setRuleForm({ ...ruleForm, priority: Number(e.target.value) || 0 })} />
                </div>
                <div className="form-group"><label>{t(`${f}.language`)}</label>
                  <SelectControl fullWidth value={ruleForm.language} onChange={(e) => setRuleForm({ ...ruleForm, language: e.target.value })}>
                    {LANGS.map((l) => (
                      <option key={l} value={l}>{t(`superAdmin.knowledge.langs.${l}`, { defaultValue: l })}</option>
                    ))}
                  </SelectControl>
                </div>
                <Checkbox
                  label={t(`${f}.isActive`)}
                  checked={ruleForm.is_active}
                  onChange={(e) => setRuleForm({ ...ruleForm, is_active: e.target.checked })}
                />
              </div>
              {ruleError && <div className="error-message" role="alert">{ruleError}</div>}
              <div className="form-actions">
                <Button type="button" variant="secondary" size="md" onClick={closeRuleForm}>{t("common.cancel")}</Button>
                <Button type="submit" variant="primary" size="md" data-testid="rule-save">{ruleEditId !== null ? t("common.update") : t("common.create")}</Button>
              </div>
        </form>
      </Modal>

      <ConfirmModal
        open={ruleConfirmDelete}
        title={t("common.delete")}
        message={t("superAdmin.knowledge.bulkDeleteConfirm", { count: ruleSelected.size })}
        confirmLabel={t("common.delete")}
        danger
        onConfirm={() => void bulkDeleteRules()}
        onCancel={() => setRuleConfirmDelete(false)}
      />
    </div>
  );
}
