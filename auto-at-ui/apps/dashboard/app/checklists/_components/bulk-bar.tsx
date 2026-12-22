"use client";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Hint, Notice } from "../../components/agent-ui";
import { TriCheckbox } from "./tri-checkbox";
import { bulkChangedCount, bulkSetAgent, bulkSetManual, discardDrafts, manualReasonOptions, planWords, rowClassLabels, toastPlace, toasts, type Drafts } from "../../checklist-review-model";
import type { ChecklistRow } from "../../checklist-types";

type Target = "manual" | "agent";

/**
 * Change several rows at once. Apply only makes unsaved changes: nothing is sent. Sits outside the table.
 * `rows` is the whole list (the model looks the plan up by row number); `shown` is what the person sees and can select.
 */
export function BulkBar({ idPrefix, rows, shown, drafts, selected, onSelectedChange, onDraftsChange }: {
  idPrefix: string;
  rows: ChecklistRow[];
  shown: ChecklistRow[];
  drafts: Drafts;
  selected: ReadonlySet<number>;
  onSelectedChange: (next: Set<number>) => void;
  onDraftsChange: (next: Drafts) => void;
}) {
  const [target, setTarget] = useState<Target>("manual");
  const [reason, setReason] = useState<string>(manualReasonOptions.find((option) => option.value === "other")?.value ?? manualReasonOptions[0]?.value ?? "other");
  const [skipped, setSkipped] = useState<number[]>([]);
  const shownNos = shown.map((row) => row.row_no);
  const chosen = shownNos.filter((rowNo) => selected.has(rowNo));
  const all = shownNos.length > 0 && chosen.length === shownNos.length;
  const hasDraft = chosen.some((rowNo) => drafts[rowNo] !== undefined);
  const apply = () => {
    if (chosen.length === 0) return;
    if (target === "manual") {
      const next = bulkSetManual(rows, drafts, chosen, reason);
      onDraftsChange(next);
      setSkipped([]);
      const changed = bulkChangedCount(drafts, next, chosen);
      if (changed > 0) toast.message(toasts.bulkApplied(changed, rowClassLabels.manual), toastPlace);
      return;
    }
    const result = bulkSetAgent(rows, drafts, chosen);
    onDraftsChange(result.drafts);
    setSkipped(result.skipped);
    const changed = bulkChangedCount(drafts, result.drafts, chosen);
    if (changed > 0) toast.message(toasts.bulkApplied(changed, rowClassLabels.agent), toastPlace);
  };
  return <div className="mb-3 space-y-3 rounded-lg border bg-muted/30 p-3">
    <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
      <div className="flex h-8 items-center gap-2">
        <TriCheckbox
          id={`${idPrefix}-select-all`}
          checked={all ? true : chosen.length > 0 ? "indeterminate" : false}
          disabled={shownNos.length === 0}
          onCheckedChange={() => onSelectedChange(all ? new Set() : new Set(shownNos))}
        />
        <Label htmlFor={`${idPrefix}-select-all`} className="text-sm font-normal">{planWords.selectAll(shownNos.length)}</Label>
      </div>
      {chosen.length === 0 && <Hint className="pb-1.5">{planWords.bulkHint}</Hint>}
      {chosen.length > 0 && <>
        <p className="pb-1.5 text-sm font-medium" aria-live="polite">{planWords.selected(chosen.length)}</p>
        <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-bulk-to`} className="text-xs text-muted-foreground">{planWords.changeTo}</Label>
          <NativeSelect id={`${idPrefix}-bulk-to`} size="sm" value={target} onChange={(event) => setTarget(event.target.value as Target)}>
            <NativeSelectOption value="manual">{rowClassLabels.manual}</NativeSelectOption>
            <NativeSelectOption value="agent">{rowClassLabels.agent}</NativeSelectOption>
          </NativeSelect>
        </div>
        {target === "manual" && <div className="space-y-1.5">
          <Label htmlFor={`${idPrefix}-bulk-reason`} className="text-xs text-muted-foreground">{planWords.reason}</Label>
          <NativeSelect id={`${idPrefix}-bulk-reason`} size="sm" value={reason} onChange={(event) => setReason(event.target.value)}>
            {manualReasonOptions.map((option) => <NativeSelectOption key={option.value} value={option.value}>{option.label}</NativeSelectOption>)}
          </NativeSelect>
        </div>}
        <Button type="button" size="sm" onClick={apply}>{planWords.apply(chosen.length)}</Button>
        {hasDraft && <Button type="button" variant="ghost" size="sm" onClick={() => onDraftsChange(discardDrafts(drafts, chosen))}>{planWords.undo}</Button>}
        <Button type="button" variant="ghost" size="sm" onClick={() => { onSelectedChange(new Set()); setSkipped([]); }}>{planWords.clearSelection}</Button>
      </>}
    </div>
    {chosen.length > 0 && <div className="space-y-1">
      {target === "agent" && <Hint>{planWords.bulkAgentHint}</Hint>}
      <Hint>{planWords.bulkCheckHint}</Hint>
    </div>}
    {skipped.length > 0 && <Notice tone="warning" role="status">{planWords.bulkSkipped(skipped)}</Notice>}
  </div>;
}
