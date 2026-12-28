/**
 * /management-center/own-inventory/import — 自社在庫の CSV 取り込み（選ぶ・下見・確定・結果）。
 * 流れは ConditionImportPage と同じ。数は置き換わる。CSV に無い在庫は残る。
 */
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { useInvalidateApi } from "../../lib/query/apiQuery";
import type { components } from "../../api/generated/schema";
import { usePermissions } from "../../hooks/usePermissions";
import { PageLayout } from "../../components/PageLayout";
import { ContentToolbar } from "../../components/ContentToolbar";
import { HeaderButton } from "../../components/HeaderButton";
import { TextField } from "../../components/TextField";
import { DataTable } from "../../components/DataTable";
import type { DataTableColumn } from "../../components/DataTable";
import { LoadingBlock } from "../../components/loading";

type PreviewResponse = components["schemas"]["OwnInventoryImportPreview"];
type CommitResponse = components["schemas"]["OwnInventoryImportResult"];
type ImportError = components["schemas"]["OwnInventoryImportError"] & { key: string };

const MAX_BYTES = 2 * 1024 * 1024;
const LIST_PATH = "/management-center/own-inventory";
const ERROR_CODES = new Set([
  "missing_columns",
  "too_many_rows",
  "product_required",
  "product_not_found",
  "product_mismatch",
  "condition_required",
  "condition_unknown",
  "unit_unknown",
  "bundle_size_invalid",
  "unit_column_required",
  "qty_invalid",
  "price_invalid",
  "status_invalid",
  "duplicate_row",
  "qty_below_reserved",
  "text_too_long",
]);

function OwnInventoryImportPanel({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
  const invalidate = useInvalidateApi();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const [result, setResult] = useState<CommitResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);

  function select(next: File | null) {
    if (lock.current || result) return;
    setPreview(null); setFile(null); setError("");
    if (!next) return;
    if (!next.name.toLowerCase().endsWith(".csv") || next.size === 0) {
      setError(t("ownInventoryCsv.invalidFormat"));
      return;
    }
    if (next.size > MAX_BYTES) { setError(t("ownInventoryCsv.fileTooLarge")); return; }
    setFile(next);
  }

  async function doPreview() {
    if (!file || lock.current || result) return;
    lock.current = true; setBusy(true); setError(""); setPreview(null);
    const form = new FormData(); form.append("file", file);
    try {
      setPreview(await api.postForm<PreviewResponse>("/own-inventory/import/preview", form));
    } catch (e) {
      setError(e instanceof Error ? e.message : t("ownInventoryCsv.previewFail"));
    } finally { lock.current = false; setBusy(false); }
  }

  async function doCommit() {
    if (!file || !preview || lock.current || result || preview.errors.length > 0) return;
    lock.current = true; setBusy(true); setError("");
    const form = new FormData(); form.append("file", file); form.append("digest", preview.digest);
    try {
      setResult(await api.postForm<CommitResponse>("/own-inventory/import/commit", form));
      setPreview(null);
      void invalidate(["own-inventory"]);
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0;
      const detail = e instanceof ApiError ? e.responseDetail : undefined;
      if (status === 409 && detail === "own_inventory_csv_changed") {
        setPreview(null); setFile(null); setError(t("ownInventoryCsv.changed"));
      } else if (status === 409 && detail === "duplicate:own_inventory") {
        setPreview(null); setError(t("ownInventoryCsv.duplicate"));
      } else {
        if (status === 422) setPreview(null);
        setError(e instanceof Error ? e.message : t("ownInventoryCsv.commitFail"));
      }
    } finally { lock.current = false; setBusy(false); }
  }

  const notice = <p>{t("ownInventoryCsv.replaceNotice")}</p>;

  if (result) {
    return (
      <section aria-label={t("ownInventoryCsv.commitSuccess")}>
        <p role="status">{t("ownInventoryCsv.commitSuccess")}</p>
        <p>
          {t("ownInventoryCsv.inserts")}: {result.inserted} / {t("ownInventoryCsv.updates")}: {result.updated} / {t("ownInventoryCsv.unchanged")}: {result.unchanged}
        </p>
        <ContentToolbar right={<HeaderButton variant="primary" onClick={onDone}>{t("ownInventoryCsv.backToList")}</HeaderButton>} />
      </section>
    );
  }

  if (preview) {
    const hasErrors = preview.errors.length > 0;
    const rows: ImportError[] = preview.errors.map((item, i) => ({ ...item, key: String(i) }));
    const columns: DataTableColumn<ImportError>[] = [
      { key: "row", header: t("ownInventoryCsv.col.row"), renderCell: (e) => e.row },
      { key: "column", header: t("ownInventoryCsv.col.column"), renderCell: (e) => e.column },
      {
        key: "code",
        header: t("ownInventoryCsv.col.reason"),
        renderCell: (e) => ERROR_CODES.has(e.code)
          ? t(`ownInventoryCsv.error.${e.code}`)
          : t("ownInventoryCsv.error.unknown", { code: e.code }),
      },
      { key: "value", header: t("ownInventoryCsv.col.value"), renderCell: (e) => e.value },
    ];
    return (
      <section aria-label={t("ownInventoryCsv.preview")}>
        {error && <p role="alert">{error}</p>}
        {notice}
        <p>
          {t("ownInventoryCsv.inserts")}: {preview.inserts} / {t("ownInventoryCsv.updates")}: {preview.updates} / {t("ownInventoryCsv.unchanged")}: {preview.unchanged} / {t("ownInventoryCsv.errors")}: {preview.errors.length}
        </p>
        {hasErrors ? (
          <DataTable<ImportError> columns={columns} data={rows} rowKey={(e) => e.key} />
        ) : (
          <p>{t("ownInventoryCsv.noErrors")}</p>
        )}
        <ContentToolbar
          left={<HeaderButton variant="secondary" onClick={() => { if (!lock.current) { setPreview(null); setFile(null); setError(""); } }} disabled={busy}>{t("common.cancel")}</HeaderButton>}
          right={<HeaderButton loading={busy} variant="primary" onClick={() => void doCommit()} disabled={busy || hasErrors}>{t("ownInventoryCsv.commit")}</HeaderButton>}
        />
      </section>
    );
  }

  return (
    <>
      {error && <p role="alert">{error}</p>}
      {notice}
      <section
        aria-label={t("ownInventoryCsv.selectFile")}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          if (lock.current || result) return;
          if (e.dataTransfer.files.length !== 1) { setFile(null); setPreview(null); setError(t("productCsv.oneFile")); return; }
          select(e.dataTransfer.files[0]);
        }}
      >
        <TextField type="file" accept=".csv,text/csv" label={t("ownInventoryCsv.selectFile")} disabled={busy} onChange={(e) => select(e.target.files?.[0] ?? null)} />
        {file && <p>{file.name}</p>}
      </section>
      <ContentToolbar
        left={<HeaderButton variant="secondary" onClick={onDone} disabled={busy}>{t("ownInventoryCsv.backToList")}</HeaderButton>}
        right={<HeaderButton loading={busy} variant="primary" onClick={() => void doPreview()} disabled={!file || busy}>{t("ownInventoryCsv.preview")}</HeaderButton>}
      />
    </>
  );
}

export default function OwnInventoryImportPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { hasPermission, loading } = usePermissions();
  const canImport = hasPermission("products.create") && hasPermission("products.update");
  return (
    <PageLayout titleText={t("ownInventoryCsv.importTitle")} subtitleKey="ownInventoryCsv.importSubtitle">
      {loading ? <LoadingBlock />
       : !canImport ? <p role="alert">{t("ownInventoryCsv.denied")}</p>
       : <OwnInventoryImportPanel onDone={() => navigate(LIST_PATH)} />}
      {!loading && !canImport && (
        <HeaderButton variant="secondary" onClick={() => navigate(LIST_PATH)}>
          {t("ownInventoryCsv.backToList")}
        </HeaderButton>
      )}
    </PageLayout>
  );
}
