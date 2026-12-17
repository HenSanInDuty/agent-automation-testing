"use client";

import { useRef, useState, type RefObject } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/spinner";
import { Notice } from "../../components/agent-ui";
import { HintedCheckbox } from "./hinted-checkbox";
import { dialogKeyboardAction, initialDialogFocus } from "../../components/confirm-dialog-model";
import { useFocusReturn } from "../../checklist-focus";
import { aboutMinutes, findWords, minutesForPlanning, planDialogWords } from "../../checklist-review-model";

/** The per-request acknowledgement before the rows go to Claude, with the box for the automatic search (spec 3.8). */
export function PlanDialog({ open, rowCount, model, targetUrl, becomesAuthor, secondPerson, busy, onCancel, onConfirm }: {
  open: boolean; rowCount: number; model: string; targetUrl: string; becomesAuthor: boolean; secondPerson: boolean; busy: boolean; onCancel: () => void; onConfirm: (findAfterPlan: boolean) => void;
}) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  const focus = useFocusReturn();
  return <Dialog open={open} onOpenChange={(next) => { if (!next && !busy) onCancel(); }}>
    <DialogContent
      showCloseButton={false}
      className="sm:max-w-lg"
      onCloseAutoFocus={focus.onCloseAutoFocus}
      onOpenAutoFocus={(event) => { focus.onOpenAutoFocus(); event.preventDefault(); cancelRef.current?.focus(); }}
      onEscapeKeyDown={(event) => { if (dialogKeyboardAction(event.key, busy) !== "cancel") event.preventDefault(); }}
      onInteractOutside={(event) => event.preventDefault()}
    >
      <PlanBody cancelRef={cancelRef} rowCount={rowCount} model={model} targetUrl={targetUrl} becomesAuthor={becomesAuthor} secondPerson={secondPerson} busy={busy} onCancel={onCancel} onConfirm={onConfirm} />
    </DialogContent>
  </Dialog>;
}

/** Mounted only while the dialog is open, so the box starts unticked every time. */
function PlanBody({ cancelRef, rowCount, model, targetUrl, becomesAuthor, secondPerson, busy, onCancel, onConfirm }: {
  cancelRef: RefObject<HTMLButtonElement | null>; rowCount: number; model: string; targetUrl: string; becomesAuthor: boolean; secondPerson: boolean; busy: boolean; onCancel: () => void; onConfirm: (findAfterPlan: boolean) => void;
}) {
  const [find, setFind] = useState(false);
  return <>
    <DialogHeader>
      <DialogTitle>{planDialogWords.title}</DialogTitle>
      <DialogDescription>{planDialogWords.text(rowCount, model, aboutMinutes(minutesForPlanning(rowCount)), secondPerson)}</DialogDescription>
    </DialogHeader>
    {becomesAuthor && <Notice tone="warning">{planDialogWords.becomesAuthor}</Notice>}
    <HintedCheckbox checked={find} onCheckedChange={setFind} disabled={busy} label={findWords.box} hint={findWords.boxHint(targetUrl)} />
    <DialogFooter>
      <Button ref={cancelRef} data-initial-focus={initialDialogFocus} type="button" variant="outline" onClick={onCancel} disabled={busy}>{planDialogWords.cancel}</Button>
      <Button type="button" onClick={() => onConfirm(find)} disabled={busy}>{busy && <Spinner />}{planDialogWords.confirm}</Button>
    </DialogFooter>
  </>;
}
