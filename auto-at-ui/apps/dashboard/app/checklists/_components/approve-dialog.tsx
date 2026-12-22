"use client";

import { useRef, useState, type RefObject } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/spinner";
import { CheckboxField, Hint, Notice } from "../../components/agent-ui";
import { dialogKeyboardAction, initialDialogFocus } from "../../components/confirm-dialog-model";
import { useFocusReturn } from "../../checklist-focus";
import { approveWords, type UnmatchedItem } from "../../checklist-review-model";

type Props = {
  open: boolean;
  targetUrl: string;
  lines: string[];
  unmatched: UnmatchedItem[];
  listChanged: boolean;
  canRun: boolean;
  mayEdit: boolean;
  /** Is a second person needed to approve (D16)? Without it, editing a row does not cost the right to approve. */
  secondPerson: boolean;
  busy: boolean;
  onCancel: () => void;
  onOpenRow: (rowNo: number) => void;
  onApprove: (acceptUnresolved: number[], thenRun: boolean) => void;
};

/** The approval question with what will run and the rows that were not found (spec 3.10). */
export function ApproveDialog({ open, busy, onCancel, ...rest }: Props) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  const focus = useFocusReturn();
  return <Dialog open={open} onOpenChange={(next) => { if (!next && !busy) onCancel(); }}>
    <DialogContent
      showCloseButton={false}
      className="max-h-[90vh] overflow-y-auto sm:max-w-xl"
      onCloseAutoFocus={focus.onCloseAutoFocus}
      onOpenAutoFocus={(event) => { focus.onOpenAutoFocus(); event.preventDefault(); cancelRef.current?.focus({ preventScroll: true }); }}
      onEscapeKeyDown={(event) => { if (dialogKeyboardAction(event.key, busy) !== "cancel") event.preventDefault(); }}
      onInteractOutside={(event) => event.preventDefault()}
    >
      <ApproveBody cancelRef={cancelRef} busy={busy} onCancel={onCancel} {...rest} />
    </DialogContent>
  </Dialog>;
}

function Group({ testId, heading, items, text, onOpenRow }: { testId: string; heading: string; items: UnmatchedItem[]; text: string; onOpenRow: (rowNo: number) => void }) {
  return <div data-testid={testId} className="space-y-1.5">
    <p className="font-medium">{heading}</p>
    <ul className="space-y-1">
      {items.map((item) => <li key={item.rowNo} className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
        <span className="min-w-0 [overflow-wrap:anywhere]">{approveWords.unmatchedRow(item.rowNo, item.label)}</span>
        <Button type="button" variant="link" size="sm" className="h-auto p-0" onClick={() => onOpenRow(item.rowNo)}>{approveWords.seeRow(item.rowNo)}</Button>
      </li>)}
    </ul>
    <p className="text-muted-foreground">{text}</p>
  </div>;
}

/** Mounted only while the dialog is open: the box starts unticked on every opening. It is also unticked when the list changes. */
function ApproveBody({ cancelRef, targetUrl, lines, unmatched, listChanged, canRun, mayEdit, secondPerson, busy, onCancel, onOpenRow, onApprove }: Omit<Props, "open"> & { cancelRef: RefObject<HTMLButtonElement | null> }) {
  const signature = `${listChanged ? "changed" : "same"}:${unmatched.map((item) => item.rowNo).join(",")}`;
  const [box, setBox] = useState<{ signature: string; on: boolean }>({ signature, on: false });
  const [pressed, setPressed] = useState<"only" | "run" | null>(null);
  const ticked = box.signature === signature && box.on;
  const notFound = unmatched.filter((item) => item.kind === "not_found");
  const notRead = unmatched.filter((item) => item.kind === "not_read");
  const blocked = unmatched.length > 0 && !ticked;
  const accept = () => (unmatched.length > 0 && ticked ? unmatched.map((item) => item.rowNo) : []);
  const press = (thenRun: boolean) => { setPressed(thenRun ? "run" : "only"); onApprove(accept(), thenRun); };
  return <>
    <DialogHeader>
      <DialogTitle>{approveWords.title}</DialogTitle>
      <DialogDescription>{approveWords.description(targetUrl)}</DialogDescription>
    </DialogHeader>
    <ul data-testid="approve-lines" className="list-disc space-y-1.5 pl-5 text-sm">
      {lines.map((line) => <li key={line}>{line}</li>)}
    </ul>
    {unmatched.length > 0 && <Notice tone="warning" data-testid="approve-unmatched" className="space-y-3">
      {notFound.length > 0 && <Group testId="approve-not-found" heading={approveWords.notFoundHeading(notFound.length)} items={notFound} text={approveWords.notFoundText(mayEdit, secondPerson)} onOpenRow={onOpenRow} />}
      {notRead.length > 0 && <Group testId="approve-not-read" heading={approveWords.notReadHeading(notRead.length)} items={notRead} text={approveWords.notReadText} onOpenRow={onOpenRow} />}
      <CheckboxField checked={ticked} onCheckedChange={(on) => setBox({ signature, on })} disabled={busy}>{approveWords.accept(unmatched.length)}</CheckboxField>
      {blocked && <p className="text-sm" role="status" data-testid="approve-blocked">{approveWords.blocked(unmatched.length)}</p>}
    </Notice>}
    {listChanged && <Notice tone="info" role="status">{approveWords.listChanged}</Notice>}
    {canRun && <Hint>{approveWords.runNote(targetUrl)}</Hint>}
    <Hint className="text-xs">{approveWords.footnote}</Hint>
    <DialogFooter>
      <Button ref={cancelRef} data-initial-focus={initialDialogFocus} type="button" variant="outline" onClick={onCancel} disabled={busy}>{approveWords.cancel}</Button>
      {canRun ? <>
        <Button type="button" variant="outline" onClick={() => press(false)} disabled={busy || blocked}>{busy && pressed === "only" && <Spinner />}{approveWords.approveOnly}</Button>
        <Button type="button" onClick={() => press(true)} disabled={busy || blocked}>{busy && pressed === "run" && <Spinner />}{approveWords.approveAndRun}</Button>
      </> : <Button type="button" onClick={() => press(false)} disabled={busy || blocked}>{busy && <Spinner />}{approveWords.approve}</Button>}
    </DialogFooter>
  </>;
}
