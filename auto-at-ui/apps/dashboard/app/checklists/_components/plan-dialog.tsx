"use client";

import { useRef, useState, type RefObject } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/spinner";
import { Notice } from "../../components/agent-ui";
import { HintedCheckbox } from "./hinted-checkbox";
import { dialogKeyboardAction, initialDialogFocus } from "../../components/confirm-dialog-model";
import { useFocusReturn } from "../../checklist-focus";
import { aboutMinutes, findWords, minutesForPlanning, pageReadWords, planDialogWords, replanWords } from "../../checklist-review-model";

/** What "Plan again" tells that the first planning does not: rows sent to Claude and rows kept as a person left them. */
export type ReplanInfo = { send: number; keep: number };

/**
 * The per-request acknowledgement before the rows go to Claude, with the box for the automatic search (spec 3.8).
 * With `replan` set it is the same dialog (same acknowledgement, same box) with the extra explanation of planning again;
 * `rowCount` is then the number of rows that go to Claude.
 */
export function PlanDialog({ open, rowCount, replan = null, model, targetUrl, becomesAuthor, secondPerson, busy, onCancel, onConfirm }: {
  open: boolean; rowCount: number; replan?: ReplanInfo | null; model: string; targetUrl: string; becomesAuthor: boolean; secondPerson: boolean; busy: boolean; onCancel: () => void; onConfirm: (findAfterPlan: boolean, readPage: boolean) => void;
}) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  const focus = useFocusReturn();
  return <Dialog open={open} onOpenChange={(next) => { if (!next && !busy) onCancel(); }}>
    <DialogContent
      showCloseButton={false}
      className="max-h-[90svh] overflow-y-auto sm:max-w-lg"
      onCloseAutoFocus={focus.onCloseAutoFocus}
      onOpenAutoFocus={(event) => { focus.onOpenAutoFocus(); event.preventDefault(); cancelRef.current?.focus(); }}
      onEscapeKeyDown={(event) => { if (dialogKeyboardAction(event.key, busy) !== "cancel") event.preventDefault(); }}
      onInteractOutside={(event) => event.preventDefault()}
    >
      <PlanBody cancelRef={cancelRef} rowCount={rowCount} replan={replan} model={model} targetUrl={targetUrl} becomesAuthor={becomesAuthor} secondPerson={secondPerson} busy={busy} onCancel={onCancel} onConfirm={onConfirm} />
    </DialogContent>
  </Dialog>;
}

/** Mounted only while the dialog is open, so the box starts unticked every time. */
function PlanBody({ cancelRef, rowCount, replan, model, targetUrl, becomesAuthor, secondPerson, busy, onCancel, onConfirm }: {
  cancelRef: RefObject<HTMLButtonElement | null>; rowCount: number; replan: ReplanInfo | null; model: string; targetUrl: string; becomesAuthor: boolean; secondPerson: boolean; busy: boolean; onCancel: () => void; onConfirm: (findAfterPlan: boolean, readPage: boolean) => void;
}) {
  const [find, setFind] = useState(false);
  const [readPage, setReadPage] = useState(true);
  return <>
    <DialogHeader>
      <DialogTitle>{replan ? replanWords.title : planDialogWords.title}</DialogTitle>
      <DialogDescription>{planDialogWords.text(rowCount, model, aboutMinutes(minutesForPlanning(rowCount)), secondPerson)}</DialogDescription>
    </DialogHeader>
    {replan && <Notice tone="neutral" data-testid="replan-explain">
      <p className="font-medium">{replanWords.counts(replan.send, replan.keep)}</p>
      <ul className="mt-1 list-disc space-y-1 pl-5">{replanWords.explain.map((line) => <li key={line}>{line}</li>)}</ul>
    </Notice>}
    {becomesAuthor && <Notice tone="warning">{planDialogWords.becomesAuthor}</Notice>}
    <HintedCheckbox checked={readPage} onCheckedChange={setReadPage} disabled={busy} label={pageReadWords.box} hint={pageReadWords.boxHint(targetUrl)} />
    <HintedCheckbox checked={find} onCheckedChange={setFind} disabled={busy} label={findWords.box} hint={findWords.boxHint(targetUrl)} />
    <DialogFooter>
      <Button ref={cancelRef} data-initial-focus={initialDialogFocus} type="button" variant="outline" onClick={onCancel} disabled={busy}>{planDialogWords.cancel}</Button>
      <Button type="button" onClick={() => onConfirm(find, readPage)} disabled={busy}>{busy && <Spinner />}{replan ? replanWords.confirm : planDialogWords.confirm}</Button>
    </DialogFooter>
  </>;
}
