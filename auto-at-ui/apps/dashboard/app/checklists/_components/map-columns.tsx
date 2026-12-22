"use client";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { columnProblems, columnRoles, problemText, uploadWords, type ColumnDraft } from "../../checklist-model";
import type { ColumnRole } from "../../checklist-types";

/** One select per role. Options are the sheet's own headings; the value is the 0-based column index. */
export function MapColumns({ header, draft, onChange, showMissing, idPrefix }: {
  header: readonly string[];
  draft: ColumnDraft;
  onChange: (role: ColumnRole, value: string) => void;
  /** Missing roles are only called out after a first submit; a clash is shown at once. */
  showMissing: boolean;
  idPrefix: string;
}) {
  const problems = columnProblems(draft);
  return <fieldset className="grid min-w-0 gap-4 sm:grid-cols-2">
    <legend className="sr-only">{uploadWords.legend}</legend>
    {columnRoles.map(({ key, label, required, hint }) => {
      const problem = problems.find((entry) => entry.role === key && (showMissing || entry.kind === "duplicate"));
      const id = `${idPrefix}-${key}`;
      return <div key={key} className="min-w-0 space-y-1.5 [&_[data-slot=native-select-wrapper]]:w-full">
        <Label htmlFor={id}>{label}{!required && <span className="font-normal text-muted-foreground">{uploadWords.optional}</span>}</Label>
        <NativeSelect id={id} value={draft[key]} onChange={(event) => onChange(key, event.target.value)} aria-invalid={problem ? true : undefined} aria-describedby={`${id}-hint`} aria-required={required}>
          <NativeSelectOption value="">{required ? uploadWords.chooseColumn : uploadWords.notUsed}</NativeSelectOption>
          {header.map((heading, index) => <NativeSelectOption key={index} value={String(index)}>{uploadWords.columnOption(index + 1, heading || uploadWords.emptyHeading)}</NativeSelectOption>)}
        </NativeSelect>
        <p id={`${id}-hint`} className={problem ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>{problem ? problemText(problem) : hint}</p>
      </div>;
    })}
  </fieldset>;
}
