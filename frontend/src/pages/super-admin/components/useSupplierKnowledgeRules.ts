/**
 * useSupplierKnowledgeRules — 仕入元別の Knowledge ルールの状態と読み書き
 *
 * 画面: SupplierExtractionRulesPage
 */
import { useCallback, useState, type MutableRefObject } from "react";
import { api } from "../../../lib/api";

export interface KnowledgeRule {
  id: number;
  category: string;
  pattern_type: string;
  pattern: string;
  normalized_to: string | null;
  description: string | null;
  is_active: boolean;
}

export interface KnowledgeLink {
  id: number;
  supplier_id: number;
  knowledge_rule_id: number;
  category: string;
  pattern: string;
  normalized_to: string | null;
  description: string | null;
  is_active: boolean;
}

export type SelectedSupplier = { supplier_id: number; name: string };
export type WriteErrorPlace = "save" | "block_delimiter" | "status_keyword" | "left";
export type KnowledgeCategory = "block_delimiter" | "status_keyword";
export type LoadState = "loading" | "ready" | "failed";

interface UseSupplierKnowledgeRulesArgs {
  openSupplierRef: MutableRefObject<SelectedSupplier | null>;
  refreshList: () => void;
  clearWriteError: (place: WriteErrorPlace) => void;
  writeErrorText: (err: unknown, notDone: boolean, action: "save" | "add" | "delete" | "create") => string;
  reportWriteError: (supplier: SelectedSupplier, place: Exclude<WriteErrorPlace, "left">, message: string) => void;
}

export function useSupplierKnowledgeRules({
  openSupplierRef,
  refreshList,
  clearWriteError,
  writeErrorText,
  reportWriteError,
}: UseSupplierKnowledgeRulesArgs) {
  // Knowledge links state
  const [knowledgeLinks, setKnowledgeLinks] = useState<KnowledgeLink[]>([]);
  const [allKnowledgeRules, setAllKnowledgeRules] = useState<Record<string, KnowledgeRule[]>>({});
  const [knowledgeAddMode, setKnowledgeAddMode] = useState<Record<string, "none" | "select" | "create">>(
    { block_delimiter: "none", status_keyword: "none" }
  );
  const [knowledgeSelectValue, setKnowledgeSelectValue] = useState<Record<string, string>>(
    { block_delimiter: "", status_keyword: "" }
  );
  const [knowledgeNewPattern, setKnowledgeNewPattern] = useState<Record<string, string>>(
    { block_delimiter: "", status_keyword: "" }
  );
  const [knowledgeNewNormalizedTo, setKnowledgeNewNormalizedTo] = useState<Record<string, string>>(
    { block_delimiter: "", status_keyword: "" }
  );
  const [knowledgeBusy, setKnowledgeBusy] = useState(false);
  const [knowledgeLinksState, setKnowledgeLinksState] = useState<LoadState>("loading");
  const [knowledgeRulesFailed, setKnowledgeRulesFailed] = useState<Partial<Record<KnowledgeCategory, boolean>>>({});

  const fetchKnowledgeLinks = useCallback(async (supplier: SelectedSupplier) => {
    try {
      const data = await api.get<KnowledgeLink[]>(
        `/super-admin/suppliers/${supplier.supplier_id}/knowledge-links`
      );
      if (openSupplierRef.current !== supplier) return;
      setKnowledgeLinks(data);
      setKnowledgeLinksState("ready");
    } catch {
      if (openSupplierRef.current !== supplier) return;
      setKnowledgeLinks([]);
      setKnowledgeLinksState("failed");
    }
  }, [openSupplierRef]);

  const fetchAllKnowledgeRules = useCallback(async (supplier: SelectedSupplier) => {
    const categories = ["block_delimiter", "status_keyword"] as const;
    const results: Record<string, KnowledgeRule[]> = {};
    const failed: Partial<Record<KnowledgeCategory, boolean>> = {};
    await Promise.all(
      categories.map(async (cat) => {
        try {
          const data = await api.get<KnowledgeRule[]>(
            `/super-admin/knowledge-rules?category=${cat}`
          );
          results[cat] = data;
        } catch {
          results[cat] = [];
          failed[cat] = true;
        }
      })
    );
    if (openSupplierRef.current !== supplier) return;
    setAllKnowledgeRules(results);
    setKnowledgeRulesFailed(failed);
  }, [openSupplierRef]);

  const openKnowledge = useCallback(
    (supplier: SelectedSupplier) => {
      setKnowledgeLinks([]);
      setKnowledgeAddMode({ block_delimiter: "none", status_keyword: "none" });
      setKnowledgeLinksState("loading");
      setKnowledgeRulesFailed({});
      void fetchKnowledgeLinks(supplier);
      void fetchAllKnowledgeRules(supplier);
    },
    [fetchKnowledgeLinks, fetchAllKnowledgeRules]
  );

  const resetKnowledge = useCallback(() => {
    setKnowledgeLinks([]);
    setKnowledgeAddMode({ block_delimiter: "none", status_keyword: "none" });
    setKnowledgeLinksState("loading");
    setKnowledgeRulesFailed({});
  }, []);

  // 失敗のあとの読み直し。読めない時は今の表示を残して null
  const reloadKnowledgeLinks = useCallback(
    async (supplier: SelectedSupplier): Promise<KnowledgeLink[] | null> => {
      try {
        const data = await api.get<KnowledgeLink[]>(
          `/super-admin/suppliers/${supplier.supplier_id}/knowledge-links`
        );
        if (openSupplierRef.current === supplier) setKnowledgeLinks(data);
        return data;
      } catch {
        return null;
      }
    },
    [openSupplierRef]
  );

  const reloadKnowledgeRules = useCallback(
    async (category: KnowledgeCategory): Promise<KnowledgeRule[] | null> => {
      try {
        const data = await api.get<KnowledgeRule[]>(
          `/super-admin/knowledge-rules?category=${category}`
        );
        setAllKnowledgeRules((prev) => ({ ...prev, [category]: data }));
        setKnowledgeRulesFailed((prev) => ({ ...prev, [category]: false }));
        return data;
      } catch {
        return null;
      }
    },
    []
  );

  const linkRule = useCallback(
    async (supplier: SelectedSupplier, category: KnowledgeCategory, ruleId: number): Promise<boolean> => {
      try {
        const newLink = await api.post<KnowledgeLink>(
          `/super-admin/suppliers/${supplier.supplier_id}/knowledge-links`,
          { knowledge_rule_id: ruleId }
        );
        if (openSupplierRef.current === supplier) setKnowledgeLinks((prev) => [...prev, newLink]);
        return true;
      } catch (err) {
        const links = await reloadKnowledgeLinks(supplier);
        if (links?.some((l) => l.knowledge_rule_id === ruleId)) return true;
        reportWriteError(supplier, category, writeErrorText(err, links !== null, "add"));
        return false;
      }
    },
    [openSupplierRef, reloadKnowledgeLinks, reportWriteError, writeErrorText]
  );

  const handleDeleteKnowledgeLink = useCallback(
    async (supplier: SelectedSupplier, category: KnowledgeCategory, linkId: number) => {
      clearWriteError(category);
      setKnowledgeBusy(true);
      try {
        await api.delete(`/super-admin/suppliers/${supplier.supplier_id}/knowledge-links/${linkId}`);
        if (openSupplierRef.current === supplier) {
          setKnowledgeLinks((prev) => prev.filter((l) => l.id !== linkId));
        }
      } catch (err) {
        const links = await reloadKnowledgeLinks(supplier);
        // 読み直して無ければ、外せている
        if (!links || links.some((l) => l.id === linkId)) {
          reportWriteError(supplier, category, writeErrorText(err, links !== null, "delete"));
        }
      } finally {
        refreshList();
        setKnowledgeBusy(false);
      }
    },
    [clearWriteError, openSupplierRef, reloadKnowledgeLinks, reportWriteError, writeErrorText, refreshList]
  );

  const handleAddKnowledgeLink = useCallback(
    async (supplier: SelectedSupplier, category: KnowledgeCategory) => {
      const ruleId = parseInt(knowledgeSelectValue[category], 10);
      if (!ruleId) return;
      clearWriteError(category);
      setKnowledgeBusy(true);
      try {
        const linked = await linkRule(supplier, category, ruleId);
        if (linked && openSupplierRef.current === supplier) {
          setKnowledgeSelectValue((prev) => ({ ...prev, [category]: "" }));
          setKnowledgeAddMode((prev) => ({ ...prev, [category]: "none" }));
        }
      } finally {
        refreshList();
        setKnowledgeBusy(false);
      }
    },
    [knowledgeSelectValue, clearWriteError, linkRule, openSupplierRef, refreshList]
  );

  const handleCreateAndLinkKnowledgeRule = useCallback(
    async (supplier: SelectedSupplier, category: KnowledgeCategory) => {
      const pattern = knowledgeNewPattern[category].trim();
      if (!pattern) return;
      const normalizedTo = knowledgeNewNormalizedTo[category].trim() || null;
      const findSame = (list: KnowledgeRule[]) =>
        list.find((r) => r.pattern === pattern && (r.normalized_to || null) === normalizedTo);
      clearWriteError(category);
      setKnowledgeBusy(true);
      try {
        const current = await reloadKnowledgeRules(category);
        if (!current) {
          // まだ何も書いていない
          reportWriteError(supplier, category, writeErrorText(null, true, "create"));
          return;
        }
        let rule = findSame(current);
        if (!rule) {
          try {
            const newRule = await api.post<KnowledgeRule>("/super-admin/knowledge-rules", {
              category,
              pattern,
              normalized_to: normalizedTo,
            });
            // allKnowledgeRules を更新
            setAllKnowledgeRules((prev) => ({
              ...prev,
              [category]: [...(prev[category] ?? []), newRule],
            }));
            rule = newRule;
          } catch (err) {
            const rules = await reloadKnowledgeRules(category);
            rule = rules ? findSame(rules) : undefined;
            if (!rule) {
              reportWriteError(supplier, category, writeErrorText(err, rules !== null, "create"));
              return;
            }
          }
        }
        // リンクを作成
        const ruleId = rule.id;
        const linked = await linkRule(supplier, category, ruleId);
        if (openSupplierRef.current !== supplier) return;
        setKnowledgeNewPattern((prev) => ({ ...prev, [category]: "" }));
        setKnowledgeNewNormalizedTo((prev) => ({ ...prev, [category]: "" }));
        if (linked) {
          setKnowledgeAddMode((prev) => ({ ...prev, [category]: "none" }));
        } else {
          setKnowledgeSelectValue((prev) => ({ ...prev, [category]: String(ruleId) }));
          setKnowledgeAddMode((prev) => ({ ...prev, [category]: "select" }));
        }
      } finally {
        refreshList();
        setKnowledgeBusy(false);
      }
    },
    [
      knowledgeNewPattern,
      knowledgeNewNormalizedTo,
      clearWriteError,
      reloadKnowledgeRules,
      reportWriteError,
      writeErrorText,
      linkRule,
      openSupplierRef,
      refreshList,
    ]
  );

  return {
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
    openKnowledge,
    resetKnowledge,
    handleDeleteKnowledgeLink,
    handleAddKnowledgeLink,
    handleCreateAndLinkKnowledgeRule,
  };
}
