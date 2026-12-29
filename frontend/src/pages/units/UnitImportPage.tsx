import { LoadingBlock } from "../../components/loading";
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../lib/api";
import { usePermissions } from "../../hooks/usePermissions";
import { PageLayout } from "../../components/PageLayout";
import { ContentToolbar } from "../../components/ContentToolbar";
import { HeaderButton } from "../../components/HeaderButton";
import { TextField } from "../../components/TextField";
import { sharedWordConflictMessage, sharedWordText, type SharedWordConflict } from "./unitSharedWord";

interface PreviewResponse {
  digest: string;
  total: number;
  inserts: number;
  updates: number;
  errors: string[];
  conflicts: SharedWordConflict[];
  skipped_shared: number;
}

interface CommitResponse {
  inserted: number;
  updated: number;
  errors: string[];
  skipped_shared: number;
}

function UnitImportPanel({ onDone }: { onDone: () => void }) {
  const { t } = useTranslation();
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
    if (!next.name.toLowerCase().endsWith(".csv")) { setError(t("unitCsv.invalidFormat")); return; }
    if (next.size === 0) { setError(t("unitCsv.invalidFormat")); return; }
    if (next.size > 2 * 1024 * 1024) { setError(t("unitCsv.fileTooLarge")); return; }
    setFile(next);
  }

  async function doPreview() {
    if (!file || lock.current || result) return;
    lock.current = true; setBusy(true); setError(""); setPreview(null);
    const form = new FormData(); form.append("file", file);
    try {
      setPreview(await api.postForm<PreviewResponse>("/units/import/preview", form));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("unitCsv.commitFail"));
    } finally { lock.current = false; setBusy(false); }
  }

  async function doCommit() {
    if (!file || !preview || lock.current || result || preview.errors.length > 0 || preview.conflicts.length > 0) return;
    lock.current = true; setBusy(true); setError("");
    const form = new FormData(); form.append("file", file); form.append("digest", preview.digest);
    try {
      setResult(await api.postForm<CommitResponse>("/units/import/commit", form));
      setPreview(null);
    } catch (e) {
      const sharedWord = sharedWordConflictMessage(e, t);
      if (sharedWord) {
        setPreview(null); setFile(null); setError(sharedWord);
      } else if (e instanceof ApiError && e.status === 409) {
        setPreview(null); setFile(null); setError(t("unitCsv.digestMismatch"));
      } else {
        setError(t("unitCsv.commitFail"));
      }
    } finally { lock.current = false; setBusy(false); }
  }

  if (result) {
    return (
      <section aria-label={t("unitCsv.commitSuccess")}>
        <p role="status">{t("unitCsv.commitSuccess")}</p>
        <p>{t("unitCsv.inserts")}: {result.inserted} / {t("unitCsv.updates")}: {result.updated}</p>
        {result.skipped_shared > 0 && <p>{t("unitSharedWord.skippedShared", { count: result.skipped_shared })}</p>}
        <ContentToolbar right={<HeaderButton variant="primary" onClick={onDone}>{t("unitCsv.backToList")}</HeaderButton>} />
      </section>
    );
  }

  if (preview) {
    const errorCount = preview.errors.length + preview.conflicts.length;
    const hasErrors = errorCount > 0;
    return (
      <section aria-label={t("unitCsv.preview")}>
        <p>{t("unitCsv.total")}: {preview.total} / {t("unitCsv.inserts")}: {preview.inserts} / {t("unitCsv.updates")}: {preview.updates} / {t("unitCsv.errors")}: {errorCount}</p>
        {preview.skipped_shared > 0 && <p>{t("unitSharedWord.skippedShared", { count: preview.skipped_shared })}</p>}
        {hasErrors ? (
          <div role="alert">
            {preview.errors.map((msg, i) => <p key={i}>{msg}</p>)}
            {preview.conflicts.map((c) => <p key={c.line}>{sharedWordText(c, t)}</p>)}
          </div>
        ) : (
          <p>{t("unitCsv.noErrors")}</p>
        )}
        <ContentToolbar
          left={<HeaderButton variant="secondary" onClick={() => { if (!lock.current) { setPreview(null); setFile(null); setError(""); } }} disabled={busy}>{t("unitCsv.cancel")}</HeaderButton>}
          right={<HeaderButton loading={busy} variant="primary" onClick={() => void doCommit()} disabled={busy || hasErrors}>{t("unitCsv.commit")}</HeaderButton>}
        />
      </section>
    );
  }

  return (
    <>
      {error && <p role="alert">{error}</p>}
      <section
        aria-label={t("unitCsv.selectFile")}
        onDragOver={e => e.preventDefault()}
        onDrop={e => {
          e.preventDefault();
          if (lock.current || result) return;
          if (e.dataTransfer.files.length !== 1) { setFile(null); setPreview(null); setError(t("productCsv.oneFile")); return; }
          select(e.dataTransfer.files[0]);
        }}
      >
        <TextField type="file" accept=".csv,text/csv" label={t("unitCsv.selectFile")} disabled={busy} onChange={e => select(e.target.files?.[0] ?? null)} />
        {file && <p>{file.name}</p>}
      </section>
      <ContentToolbar
        left={<HeaderButton variant="secondary" onClick={onDone} disabled={busy}>{t("unitCsv.backToList")}</HeaderButton>}
        right={<HeaderButton loading={busy} variant="primary" onClick={() => void doPreview()} disabled={!file || busy}>{t("unitCsv.preview")}</HeaderButton>}
      />
    </>
  );
}

export default function UnitImportTenantPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { hasPermission, loading } = usePermissions();
  const canImport = hasPermission("suppliers.view");
  return (
    <PageLayout titleText={t("unitCsv.importTitle")} subtitleKey="unitCsv.importSubtitle">
      {loading ? <LoadingBlock />
       : !canImport ? <p role="alert">{t("productCsv.denied")}</p>
       : <UnitImportPanel onDone={() => navigate("/management-center/units")} />}
      {!loading && !canImport && (
        <HeaderButton variant="secondary" onClick={() => navigate("/management-center/units")}>
          {t("unitCsv.backToList")}
        </HeaderButton>
      )}
    </PageLayout>
  );
}
