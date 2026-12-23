"use client";
import { AlertCircle, FileSpreadsheet } from "lucide-react";
import Link from "next/link";
import { type ChangeEvent, FormEvent, useEffect, useId, useRef, useState } from "react";
import { toast } from "sonner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Spinner } from "@/components/ui/spinner";
import { useFocusReturn } from "../../checklist-focus";
import { Notice } from "../../components/agent-ui";
import { HintedCheckbox } from "./hinted-checkbox";
import { createChecklist, deleteChecklistUpload, listChecklists, requestAnalysis, uploadChecklist } from "../../checklist-api";
import {
  columnProblems, columnRoles, duplicateUploadId, duplicateView, errorView, findWords, isTooLarge, originOf, suggestColumns, suggestedTarget, targetProblem,
  targetProblemText, toColumnMap, toastLong, tooLargeView, uploadWords, type ColumnDraft, type ErrorView,
} from "../../checklist-model";
import { analysisReadiness, analysisTarget, pageReadWords, stateView } from "../../checklist-review-model";
import { rememberFindAfterPlan } from "../../checklist-storage";
import type { ChecklistSummary, ColumnRole, UploadPreview } from "../../checklist-types";
import { getPolicy, getVisionPolicy, getVisionProviders } from "../../generation-api";
import { MapColumns } from "./map-columns";

type Reads = { origins: string[] | null; policy: Awaited<ReturnType<typeof getVisionPolicy>> | null; providers: Awaited<ReturnType<typeof getVisionProviders>>["items"] | null };
const unknownReads: Reads = { origins: null, policy: null, providers: null };
const statusLabel = (state: Parameters<typeof stateView>[0]) => stateView(state).label;

async function orNull<T>(read: () => Promise<T>): Promise<T | null> {
  try { return await read(); } catch { return null; }
}

/** Pick a file, pick a sheet, confirm the column map and the page address. The control plane reads the workbook, not the browser. */
export function UploadDialog({ apiUrl, projectId, projectName, existing, secondPerson, lastTarget, open, onOpenChange, onCreated }: {
  apiUrl: string;
  projectId: string;
  projectName: string;
  existing: ChecklistSummary[] | null;
  lastTarget: string | null;
  /** Is a second person needed to approve (D16)? Only changes two sentences. */
  secondPerson: boolean;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (checklistId: string) => void;
}) {
  const id = useId();
  const focus = useFocusReturn();
  const [preview, setPreview] = useState<UploadPreview | null>(null);
  const [sheetName, setSheetName] = useState("");
  const [draft, setDraft] = useState<ColumnDraft | null>(null);
  const [reads, setReads] = useState<Reads>(unknownReads);
  const [targetUrl, setTargetUrl] = useState("");
  const [planNow, setPlanNow] = useState(false);
  const [findAfter, setFindAfter] = useState(false);
  const [readPage, setReadPage] = useState(true);
  const [busy, setBusy] = useState<"upload" | "create" | null>(null);
  const [error, setError] = useState<ErrorView | null>(null);
  const [duplicate, setDuplicate] = useState<{ uploadId: string | null } | null>(null);
  const [freshList, setFreshList] = useState<ChecklistSummary[] | null>(null);
  const [attempted, setAttempted] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const keptFile = useRef<File | null>(null);
  const touched = useRef(false);
  // A late answer for a file the person already replaced or closed must not overwrite the form.
  const generation = useRef(0);
  const sheet = preview?.sheets.find((entry) => entry.name === sheetName);
  const origins = reads.origins;
  const readiness = analysisReadiness(reads.policy, reads.providers);
  const blocked = readiness.ready === false;
  const planning = planNow && !blocked;

  // The three reads when the dialog opens. A failure means "unknown"; a late answer after closing is ignored.
  useEffect(() => {
    if (!open) return;
    let disposed = false;
    setReads(unknownReads);
    void Promise.all([
      orNull(() => getPolicy(apiUrl, projectId)),
      orNull(() => getVisionPolicy(apiUrl)),
      orNull(() => getVisionProviders(apiUrl)),
    ]).then(([policy, vision, providers]) => {
      if (!disposed) setReads({ origins: policy?.allowed_origins ?? null, policy: vision, providers: providers?.items ?? null });
    });
    return () => { disposed = true; };
  }, [open, apiUrl, projectId]);

  // The page address starts as the best guess, for as long as the person has not touched the field.
  useEffect(() => {
    if (open && !touched.current) setTargetUrl(suggestedTarget(origins, lastTarget));
  }, [open, origins, lastTarget]);

  function discardUpload(uploadId: string | undefined) {
    if (uploadId) void deleteChecklistUpload(apiUrl, uploadId).catch(() => undefined);
  }

  function clearChoices() {
    setPlanNow(false); setFindAfter(false); setReadPage(true);
  }

  function reset(keepUpload = false) {
    generation.current += 1;
    if (!keepUpload) discardUpload(preview?.upload_id);
    touched.current = false;
    keptFile.current = null;
    setPreview(null); setSheetName(""); setDraft(null); setTargetUrl(suggestedTarget(origins, lastTarget)); setBusy(null); setError(null); setDuplicate(null); setFreshList(null); setAttempted(false);
    clearChoices();
    if (fileInput.current) fileInput.current.value = "";
  }

  function close(next: boolean) {
    if (!next && busy === "create") return;
    if (!next) reset();
    onOpenChange(next);
  }

  function chooseSheet(name: string, from: UploadPreview) {
    setSheetName(name);
    setDraft(suggestColumns(from.sheets.find((entry) => entry.name === name)?.header ?? []));
    setAttempted(false);
    clearChoices();
  }

  async function readFile(file: File) {
    const mine = ++generation.current;
    setError(null); setDuplicate(null); setFreshList(null);
    keptFile.current = null;
    // Refused here, before any request: the file is never sent. The server keeps its own 413.
    if (isTooLarge(file)) { setError(tooLargeView); if (fileInput.current) fileInput.current.value = ""; return; }
    setBusy("upload");
    try {
      const next = await uploadChecklist(apiUrl, projectId, file);
      if (mine !== generation.current) { discardUpload(next.upload_id); return; }
      setPreview(next);
      const first = next.sheets.find((entry) => !entry.hidden) ?? next.sheets[0];
      if (first) chooseSheet(first.name, next);
    } catch (caught) {
      if (mine !== generation.current) return;
      const view = errorView(caught);
      if (view.title === uploadWords.duplicateTitle) { keptFile.current = file; setDuplicate({ uploadId: duplicateUploadId(caught) }); }
      else setError(view);
    } finally {
      if (mine === generation.current) setBusy(null);
    }
  }

  async function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    discardUpload(preview?.upload_id);
    setPreview(null); setSheetName(""); setDraft(null); setError(null); setDuplicate(null); setFreshList(null);
    clearChoices();
    keptFile.current = null;
    if (!file) { generation.current += 1; return; }
    await readFile(file);
  }

  /** "Use this file again": read the list anew, delete only when no checklist uses the upload, then upload the kept file. */
  async function useAgain() {
    const file = keptFile.current;
    const uploadId = duplicate?.uploadId ?? null;
    if (!file || !uploadId) return;
    setBusy("upload"); setError(null);
    let fresh: ChecklistSummary[];
    try {
      fresh = (await listChecklists(apiUrl, projectId)).items;
    } catch (caught) {
      setError(errorView(caught)); setBusy(null);
      return;
    }
    setFreshList(fresh);
    if (!duplicateView(uploadId, fresh, statusLabel).canReuse) { setBusy(null); return; }
    try {
      await deleteChecklistUpload(apiUrl, uploadId);
    } catch (caught) {
      setError(errorView(caught)); setBusy(null);
      return;
    }
    await readFile(file);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!preview || !sheet || !draft) return;
    setAttempted(true);
    const columnMap = toColumnMap(draft, sheet.header_row);
    if (targetProblem(targetUrl, origins) !== null) { document.getElementById(`${id}-url`)?.focus(); return; }
    if (!columnMap) return;
    setError(null);
    setBusy("create");
    try {
      const created = await createChecklist(apiUrl, { upload_id: preview.upload_id, sheet_name: sheet.name, column_map: columnMap, target_url: targetUrl.trim() });
      if (created.row_count < sheet.row_count) toast.message(uploadWords.skippedRows(created.row_count, sheet.row_count), toastLong);
      if (planning) {
        try {
          const answer = await requestAnalysis(apiUrl, created.id, readPage);
          if (findAfter) rememberFindAfterPlan(created.id, answer.requested_by ?? null);
        } catch {
          toast.warning(uploadWords.planNotStarted, toastLong);
        }
      }
      reset(true);
      onOpenChange(false);
      onCreated(created.id);
    } catch (caught) {
      const view = errorView(caught);
      if (view.title === uploadWords.duplicateTitle) { keptFile.current = null; setDuplicate({ uploadId: duplicateUploadId(caught) }); }
      else setError(view);
      setBusy(null);
    }
  }

  const problems = draft ? columnProblems(draft) : [];
  const emptySheet = sheet !== undefined && sheet.header_row === null;
  const urlProblem = attempted ? targetProblem(targetUrl, origins) : null;
  const noSite = origins !== null && origins.length === 0;
  const sites = origins !== null && origins.length >= 2 && !origins.includes("*") ? origins.map((entry) => originOf(entry) ?? entry.replace(/\/+$/, "")) : [];
  const missingLabels = draft ? columnRoles.filter(({ key, required }) => required && draft[key] === "").map(({ label }) => label) : [];
  const dupView = duplicate ? duplicateView(duplicate.uploadId, freshList ?? existing, statusLabel) : null;
  const urlHintId = `${id}-url-hint`;

  return <Dialog open={open} onOpenChange={close}>
    <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-2xl" onOpenAutoFocus={focus.onOpenAutoFocus} onCloseAutoFocus={focus.onCloseAutoFocus} onInteractOutside={(event) => { if (preview) event.preventDefault(); }}>
      <DialogHeader>
        <DialogTitle>{uploadWords.title}</DialogTitle>
        <DialogDescription>{uploadWords.description(secondPerson)}</DialogDescription>
      </DialogHeader>
      <form className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-5" onSubmit={submit} noValidate>
        <p className="text-sm font-medium" data-testid="upload-project">{uploadWords.project(projectName)}</p>

        {noSite && <Notice tone="warning" role="alert">
          <p className="font-medium">{uploadWords.noSiteTitle}</p>
          <p>{uploadWords.noSiteText}</p>
          <Link href={uploadWords.noSiteHref} className="underline underline-offset-4">{uploadWords.noSiteLink}</Link>
        </Notice>}

        <div className="space-y-1.5">
          <Label htmlFor={`${id}-url`}>{uploadWords.targetLabel}</Label>
          <Input id={`${id}-url`} type="url" inputMode="url" value={targetUrl} placeholder={uploadWords.targetPlaceholder} aria-required aria-invalid={urlProblem ? true : undefined} aria-describedby={urlProblem ? `${urlHintId} ${id}-url-problem` : urlHintId}
            onChange={(event) => { touched.current = true; setTargetUrl(event.target.value); }} />
          <p id={urlHintId} className="text-xs text-muted-foreground">{uploadWords.targetHint(origins)}</p>
          {sites.length >= 2 && <div className="flex flex-wrap gap-2">
            {sites.map((site) => <Button key={site} type="button" variant="outline" size="sm" aria-label={uploadWords.useSite(site)} onClick={() => { touched.current = true; setTargetUrl(`${site}/`); }}>{site}</Button>)}
          </div>}
          {urlProblem && <p id={`${id}-url-problem`} className="text-xs text-destructive" role="alert">{targetProblemText(urlProblem, targetUrl, origins)}</p>}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${id}-file`}>{uploadWords.fileLabel}</Label>
          <Input id={`${id}-file`} ref={fileInput} type="file" accept=".xlsx,.csv" disabled={busy !== null || noSite} aria-describedby={`${id}-file-hint`} onChange={(event) => void chooseFile(event)} />
          {!preview && <p id={`${id}-file-hint`} className="text-xs text-muted-foreground">{uploadWords.fileHint}</p>}
          {busy === "upload" && <p className="flex items-center gap-2 text-sm text-muted-foreground" aria-live="polite"><Spinner />{uploadWords.reading}</p>}
          {preview && <p className="flex min-w-0 items-center gap-2 text-sm text-muted-foreground"><FileSpreadsheet className="size-4 shrink-0" /><span className="min-w-0 truncate" title={preview.filename}>{preview.filename}</span></p>}
        </div>

        {error && <Alert variant="destructive" role="alert">
          <AlertCircle />
          <AlertTitle className="line-clamp-none">{error.title}</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>}

        {dupView && <Alert variant="destructive" role="alert">
          <AlertCircle />
          <AlertTitle className="line-clamp-none">{dupView.title}</AlertTitle>
          <AlertDescription>
            <p>{dupView.message}</p>
            {dupView.links.length > 0 && <ul className="mt-1 grid gap-1">
              {dupView.links.map((link) => <li key={link.href}><Link href={link.href} className="underline underline-offset-4">{link.label}</Link></li>)}
            </ul>}
            {dupView.canReuse && <Button type="button" variant="outline" size="sm" className="mt-2" disabled={busy !== null} onClick={() => void useAgain()}>{uploadWords.useAgain}</Button>}
          </AlertDescription>
        </Alert>}

        {preview && sheet && draft && <>
          <div className="space-y-1.5 [&_[data-slot=native-select-wrapper]]:w-full">
            <Label htmlFor={`${id}-sheet`}>{uploadWords.sheetLabel}</Label>
            <NativeSelect id={`${id}-sheet`} value={sheetName} onChange={(event) => chooseSheet(event.target.value, preview)}>
              {preview.sheets.map((entry) => <NativeSelectOption key={entry.name} value={entry.name}>{uploadWords.sheetOption(entry.name, entry.hidden, entry.row_count)}</NativeSelectOption>)}
            </NativeSelect>
          </div>
          {emptySheet
            ? <Alert role="alert"><AlertCircle /><AlertDescription>{uploadWords.emptySheet}</AlertDescription></Alert>
            : <>
              <p className="text-sm text-muted-foreground">{missingLabels.length === 0 ? uploadWords.columnsMatched : uploadWords.columnsMissing(missingLabels)}</p>
              <MapColumns header={sheet.header} draft={draft} showMissing={attempted} idPrefix={id} onChange={(role: ColumnRole, value) => setDraft({ ...draft, [role]: value })} />
              <p className="text-xs text-muted-foreground">{uploadWords.rowRule}</p>
              {attempted && problems.length > 0 && <p className="text-sm text-destructive" role="alert">{uploadWords.fixColumns}</p>}
              <HintedCheckbox checked={planning} disabled={blocked} onCheckedChange={(next) => { setPlanNow(next); if (!next) setFindAfter(false); }}
                label={uploadWords.planNow} hint={blocked ? uploadWords.planNowBlocked(readiness.text) : uploadWords.planNowHint(analysisTarget.model, secondPerson)} />
              {planning && <HintedCheckbox checked={readPage} onCheckedChange={setReadPage} label={pageReadWords.box} hint={pageReadWords.boxHint(targetUrl)} />}
              {planning && <HintedCheckbox checked={findAfter} onCheckedChange={setFindAfter} label={findWords.box} hint={findWords.boxHint(targetUrl)} />}
            </>}
        </>}

        {attempted && preview && urlProblem && <p className="text-sm text-destructive" role="alert">{uploadWords.fixAddress}</p>}

        <DialogFooter className="sticky -bottom-6 z-10 -mx-6 -mb-6 gap-2 border-t bg-background px-6 py-4">
          <Button type="button" variant="outline" disabled={busy === "create"} onClick={() => close(false)}>{uploadWords.cancel}</Button>
          <Button type="submit" disabled={!preview || !sheet || emptySheet || busy !== null}>{busy === "create" && <Spinner />}{planning ? uploadWords.createAndPlan : uploadWords.create}</Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>;
}
