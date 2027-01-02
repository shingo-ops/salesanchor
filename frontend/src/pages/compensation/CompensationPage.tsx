/**
 * 管理センターの「報酬」。「報酬」と「報酬設定」の2つのタブ（設定は compensation.manage の人だけ）。
 * 設計: docs/handoff/compensation-page/design.md §4-6
 */
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import { LoadingBlock } from "../../components/loading";
import { PageLayout } from "../../components/PageLayout";
import { Stack } from "../../components/Stack";
import { Tabs } from "../../components/Tabs";
import { usePermissions } from "../../hooks/usePermissions";
import { MonthlyTab } from "./MonthlyTab";
import { SettingsTab } from "./SettingsTab";
import { MANAGE_PERMISSION } from "./types";

type TabKey = "report" | "settings";

export default function CompensationPage() {
  const { t } = useTranslation();
  const { hasPermission, loading } = usePermissions();
  const [params, setParams] = useSearchParams();
  const manage = hasPermission(MANAGE_PERMISSION);
  const tab: TabKey = manage && params.get("tab") === "settings" ? "settings" : "report";

  const changeTab = (key: TabKey) => {
    const next = new URLSearchParams(params);
    if (key === "settings") next.set("tab", key);
    else next.delete("tab");
    setParams(next);
  };

  return (
    <PageLayout navKey="nav.compensation" subtitleKey="compensation.subtitle">
      {loading ? (
        <LoadingBlock />
      ) : (
        <Stack gap="4">
          <Tabs<TabKey>
            items={[
              { key: "report", label: t("compensation.tabReport") },
              ...(manage ? [{ key: "settings" as const, label: t("compensation.tabSettings") }] : []),
            ]}
            activeKey={tab}
            onChange={changeTab}
          />
          {tab === "settings" ? (
            <SettingsTab />
          ) : (
            <MonthlyTab manage={manage} onOpenSettings={() => changeTab("settings")} />
          )}
        </Stack>
      )}
    </PageLayout>
  );
}
