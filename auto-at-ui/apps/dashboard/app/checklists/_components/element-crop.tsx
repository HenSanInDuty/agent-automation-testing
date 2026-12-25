"use client";
import { cropUrl } from "../../checklist-api";
import { cropWords } from "../../checklist-review-model";
import type { CropRef, Viewport } from "../../checklist-types";
import { ImageButton } from "./screenshot-dialog";

/** Table crops are 112 x 64 px, picker crops 150 x 84 px (design/decisions.md Q1); a missing or broken picture keeps the same box so a row does not jump. */
const sizes = { table: "h-16 w-28", picker: "h-[84px] w-[150px]" } as const;
export type CropSize = keyof typeof sizes;

const box = "flex items-center justify-center overflow-hidden rounded border border-dashed bg-muted/40 p-1 text-center text-xs text-muted-foreground [overflow-wrap:anywhere]";

/**
 * The picture of one element on one screen, with its caption ("Desktop" / "Mobile") below, never over it. Clicking it opens it large.
 * Without a picture (`note` says why) or when it does not load, a box of the same size holds words: the element's own name for a broken picture.
 */
export function ElementCrop({ apiUrl, crop, role, name, view, rowNo, size, note = null }: {
  apiUrl: string;
  crop: CropRef | null;
  role: string | null;
  name: string | null;
  view: Viewport;
  rowNo: number | null;
  size: CropSize;
  note?: "not_on" | "no_picture" | null;
}) {
  const label = cropWords.element(role, name);
  return <figure className="m-0 min-w-0 space-y-1" data-testid={`crop-${view}`}>
    {crop
      ? <ImageButton
        src={cropUrl(apiUrl, crop)}
        alt={cropWords.alt(role, name, view, rowNo)}
        enlargeLabel={cropWords.enlarge(role, name, view, rowNo)}
        largeAlt={cropWords.largeAlt(role, name, view)}
        title={cropWords.title(role, name, view)}
        note={cropWords.taken}
        thumbClassName={sizes[size]}
        fallback={<span className={`${box} ${sizes[size]}`} data-testid="crop-failed">{label}</span>}
      />
      : <span className={`${box} ${sizes[size]}`} data-testid="crop-blank">{note === "not_on" ? cropWords.notOn(view) : cropWords.noPicture}</span>}
    <figcaption className="text-xs text-muted-foreground">{cropWords.caption[view]}</figcaption>
  </figure>;
}
