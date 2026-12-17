"use client";
import { useState } from "react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { artifactDownloadUrl } from "../../api-client";
import { useFocusReturn } from "../../checklist-focus";
import { resultLabels, resultWords } from "../../checklist-review-model";
import type { ResultCell, Viewport } from "../../checklist-types";

const linkClass = "text-xs text-primary underline-offset-4 hover:underline";

/**
 * The thumbnail of a cell (the artifact route answers inline). It is a button that opens the large picture in a dialog.
 * If the image does not load, a plain link takes its place. Sends no request except the image itself.
 */
export function ScreenshotButton({ apiUrl, cell, rowNo, viewport, note }: { apiUrl: string; cell: ResultCell & { run_id: string; artifact_id: string }; rowNo: number; viewport: Viewport; note: string | null }) {
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const focus = useFocusReturn();
  const url = artifactDownloadUrl(apiUrl, cell.run_id, cell.artifact_id);
  if (failed) return <a className={linkClass} href={url} target="_blank" rel="noreferrer">{resultWords.downloadShot}</a>;
  return <>
    <button type="button" onClick={() => setOpen(true)} aria-label={resultWords.enlarge(rowNo, viewport)} className="block w-fit max-w-full rounded outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
      <img src={url} alt={resultWords.screenshotAlt(rowNo, viewport)} loading="lazy" onError={() => setFailed(true)} className="h-16 max-w-full rounded border object-cover object-top" />
    </button>
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="sm:max-w-4xl" onOpenAutoFocus={focus.onOpenAutoFocus} onCloseAutoFocus={focus.onCloseAutoFocus} {...(note ? {} : { "aria-describedby": undefined })}>
        <DialogHeader className="pr-8">
          <DialogTitle>{resultWords.shotTitle(rowNo, viewport, resultLabels[cell.status].label)}</DialogTitle>
          {note && <DialogDescription className="break-words">{note}</DialogDescription>}
        </DialogHeader>
        <img src={url} alt={resultWords.largeAlt(rowNo, viewport)} className="mx-auto h-auto max-h-[75svh] w-auto max-w-full rounded border" />
        <a className="w-fit text-sm text-primary underline-offset-4 hover:underline" href={url} target="_blank" rel="noreferrer">{resultWords.openNewTab}</a>
      </DialogContent>
    </Dialog>
  </>;
}
