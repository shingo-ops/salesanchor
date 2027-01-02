/**
 * TranslationTermsPage — 翻訳の用語（会社用・管理センター内）。
 *
 * ADR-1101: 案を出し、認める権限のある人が認める・断る・直す・外す・全社共通に提案する。
 * 画面の中身は TermCardsView（運営用と共通）。ここは会社の相手先と権限を渡すだけ。
 */
import { usePermissions } from "../../hooks/usePermissions";
import OutboundStatsTable from "./OutboundStatsTable";
import TermCardsView from "./TermCardsView";
import { COMPANY_TARGET } from "./terms";

export default function TranslationTermsPage() {
  const { hasPermission } = usePermissions();
  return (
    <TermCardsView
      target={COMPANY_TARGET}
      navKey="nav.translationTerms"
      canSend={hasPermission("messaging.send")}
      canManage={hasPermission("translation.terms.manage")}
      belowList={<OutboundStatsTable />}
    />
  );
}
