"use client";
import { useState, type ReactNode } from "react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useFocusReturn } from "../../checklist-focus";
import { resultWords } from "../../checklist-review-model";

const linkClass = "text-xs text-primary underline-offset-4 hover:underline";

/**
 * A picture that opens large in a dialog: a result screenshot, or the picture of an element taken by the page scan. It is a button around a
 * thumbnail (`thumbClassName` sets its size). If the picture does not load, `fallback` takes its place, or a plain link to it when there is none.
 * Sends no request except the image itself.
 */
export function ImageButton({ src, alt, enlargeLabel, largeAlt, title, note, thumbClassName = "h-16", fallback, fallbackLabel = resultWords.downloadShot }: {
  src: string;
  alt: string;
  enlargeLabel: string;
  largeAlt: string;
  title: string;
  note?: string | null;
  thumbClassName?: string;
  /** What shows when the picture does not load (the name of the element, for a crop). */
  fallback?: ReactNode;
  fallbackLabel?: string;
}) {
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const focus = useFocusReturn();
  if (failed) return fallback ? <>{fallback}</> : <a className={linkClass} href={src} target="_blank" rel="noreferrer">{fallbackLabel}</a>;
  return <>
    <button type="button" onClick={() => setOpen(true)} aria-label={enlargeLabel} className="block w-fit max-w-full rounded outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
      <img src={src} alt={alt} loading="lazy" onError={() => setFailed(true)} className={`max-w-full rounded border object-cover object-top ${thumbClassName}`} />
    </button>
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="sm:max-w-4xl" onOpenAutoFocus={focus.onOpenAutoFocus} onCloseAutoFocus={focus.onCloseAutoFocus} {...(note ? {} : { "aria-describedby": undefined })}>
        <DialogHeader className="pr-8">
          <DialogTitle>{title}</DialogTitle>
          {note && <DialogDescription className="break-words">{note}</DialogDescription>}
        </DialogHeader>
        <img src={src} alt={largeAlt} className="mx-auto h-auto max-h-[75svh] w-auto max-w-full rounded border" />
        <a className="w-fit text-sm text-primary underline-offset-4 hover:underline" href={src} target="_blank" rel="noreferrer">{resultWords.openNewTab}</a>
      </DialogContent>
    </Dialog>
  </>;
}
