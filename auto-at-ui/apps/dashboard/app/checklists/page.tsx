"use client";
import { ListChecks, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { DataTable, type DataColumn } from "../components/data-table";
import { PageHeader } from "../components/page-header";
import { EmptyState, ErrorState, LoadingState } from "../components/states";
import { StatusBadge } from "../components/status-badge";
import { listChecklists } from "../checklist-api";
import { errorView, listWords, secondPersonNeeded, type ErrorView } from "../checklist-model";
import { listNextStep, stateView } from "../checklist-review-model";
import { readLastProject, writeLastProject } from "../checklist-storage";
import type { ChecklistSummary } from "../checklist-types";
import { projects, type Project } from "../run-api";
import { UploadDialog } from "./_components/upload-dialog";

type Load<T> = { kind: "loading" } | { kind: "error"; error: ErrorView } | { kind: "ready"; value: T };

/** `secondPerson` (D16) only changes the words of the Next step cell. */
const columnsFor = (secondPerson: boolean): DataColumn<ChecklistSummary>[] => [
  { key: "sheet", header: listWords.columns.checklist, render: (row) => <div className="min-w-0 max-w-44">
    <Link href={`/checklists/${row.id}`} className="block truncate font-medium text-primary underline-offset-4 hover:underline" title={row.sheet_name}>{row.sheet_name}</Link>
    {row.filename ? <span data-testid="checklist-filename" className="block truncate text-xs text-muted-foreground" title={row.filename}>{row.filename}</span> : null}
  </div> },
  { key: "state", header: listWords.columns.status, render: (row) => {
    const view = stateView(row.state);
    return <StatusBadge status={view.live ? "running" : row.state} tone={view.tone} className="normal-case">{view.label}</StatusBadge>;
  } },
  { key: "next", header: listWords.columns.next, className: "max-sm:max-w-none min-w-36 max-w-48 whitespace-normal", render: (row) => listNextStep(row.state, secondPerson) },
  { key: "rows", header: listWords.columns.rows, className: "tabular-nums", render: (row) => row.row_count },
  { key: "target", header: listWords.columns.target, render: (row) => <span className="block max-w-64 truncate text-muted-foreground" title={row.target_url}>{row.target_url}</span> },
  { key: "created", header: listWords.columns.created, render: (row) => <time dateTime={row.created_at} className="whitespace-nowrap text-muted-foreground">{new Date(row.created_at).toLocaleString()}</time> },
];

export default function ChecklistsPage() {
  const apiUrl = process.env.NEXT_PUBLIC_CONTROL_PLANE_URL ?? "";
  const router = useRouter();
  const selectId = useId();
  const [catalog, setCatalog] = useState<Load<Project[]>>({ kind: "loading" });
  const [projectId, setProjectId] = useState("");
  const [list, setList] = useState<Load<ChecklistSummary[]>>({ kind: "loading" });
  const [dialogOpen, setDialogOpen] = useState(false);
  // What the list answer said about the approver (D16). Until a list has arrived, and when it says nothing, a second person is needed.
  const [secondPersonRequired, setSecondPersonRequired] = useState<boolean | undefined>(undefined);
  const secondPerson = secondPersonNeeded(secondPersonRequired);

  useEffect(() => {
    let disposed = false;
    projects(apiUrl)
      .then((items) => {
        if (disposed) return;
        setCatalog({ kind: "ready", value: items });
        const remembered = readLastProject();
        const chosen = items.find((item) => item.id === remembered) ?? items[0];
        if (chosen) setProjectId(chosen.id);
      })
      .catch((error) => { if (!disposed) setCatalog({ kind: "error", error: errorView(error) }); });
    return () => { disposed = true; };
  }, [apiUrl]);

  useEffect(() => {
    if (!projectId) return;
    let disposed = false;
    setList({ kind: "loading" });
    listChecklists(apiUrl, projectId)
      .then((page) => { if (!disposed) setSecondPersonRequired(page.second_person_required); setList({ kind: "ready", value: page.items }); })
      .catch((error) => { if (!disposed) setList({ kind: "error", error: errorView(error) }); });
    return () => { disposed = true; };
  }, [apiUrl, projectId]);

  function chooseProject(id: string) {
    setProjectId(id);
    writeLastProject(id);
  }

  const existing = list.kind === "ready" ? list.value : null;
  const lastTarget = existing?.[0]?.target_url ?? null;
  const projectName = catalog.kind === "ready" ? (catalog.value.find((item) => item.id === projectId)?.name ?? "") : "";

  const upload = <Button type="button" onClick={() => setDialogOpen(true)} disabled={!projectId}><Upload />{listWords.upload}</Button>;

  function body() {
    if (catalog.kind === "loading") return <LoadingState title={listWords.loadingProjects} />;
    if (catalog.kind === "error") return <ErrorState title={catalog.error.title}>{catalog.error.message}</ErrorState>;
    if (!catalog.value.length) return <EmptyState title={listWords.noProjectTitle} action={<Button asChild variant="outline"><Link href="/projects">{listWords.goToProjects}</Link></Button>}>{listWords.noProject}</EmptyState>;
    if (list.kind === "loading") return <LoadingState title={listWords.loadingChecklists} />;
    if (list.kind === "error") return <ErrorState title={list.error.title}>{list.error.message}</ErrorState>;
    return <DataTable
      stacked
      caption={listWords.caption}
      columns={columnsFor(secondPerson)}
      rows={list.value}
      empty={<EmptyState title={listWords.emptyTitle} icon={<ListChecks />} action={<Button type="button" variant="secondary" onClick={() => setDialogOpen(true)} disabled={!projectId}>{listWords.firstUpload}</Button>}>{listWords.empty(secondPerson)}</EmptyState>}
    />;
  }

  return <>
    <PageHeader eyebrow={listWords.eyebrow} title={listWords.title} description={listWords.description(secondPerson)} actions={upload} />
    {catalog.kind === "ready" && catalog.value.length > 0 && <div className="mb-4 flex flex-wrap items-center gap-2">
      <Label htmlFor={selectId} className="text-sm text-muted-foreground">{listWords.projectLabel}</Label>
      <NativeSelect id={selectId} value={projectId} onChange={(event) => chooseProject(event.target.value)}>
        {catalog.value.map((item) => <NativeSelectOption key={item.id} value={item.id}>{item.name}</NativeSelectOption>)}
      </NativeSelect>
    </div>}
    {body()}
    {projectId && <UploadDialog apiUrl={apiUrl} projectId={projectId} projectName={projectName} existing={existing} secondPerson={secondPerson} lastTarget={lastTarget} open={dialogOpen} onOpenChange={setDialogOpen} onCreated={(id) => router.push(`/checklists/${id}`)} />}
  </>;
}
