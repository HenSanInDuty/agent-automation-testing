import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { barWords } from "../../checklist-review-model";

/** The sticky bar with the unsaved edits (spec 3.7). The page renders it only while there are any. */
export function UnsavedBar({ count, consequence, becomesAuthor, gaps, blocked, saving, onSave, onDiscard, onOpenRow }: {
  count: number;
  consequence: string | null;
  becomesAuthor: boolean;
  gaps: { rowNo: number; text: string }[];
  blocked: boolean;
  saving: boolean;
  onSave: () => void;
  onDiscard: () => void;
  onOpenRow: (rowNo: number) => void;
}) {
  return <section role="region" aria-label={barWords.region} className="sticky bottom-4 z-10 flex min-w-0 flex-col gap-3 rounded-xl border bg-card px-4 py-3 text-card-foreground shadow-lg sm:px-5">
    <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <p className="text-sm font-semibold">{barWords.count(count)}</p>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Button type="button" variant="outline" onClick={onDiscard} disabled={saving} className="max-sm:w-full">{barWords.discard}</Button>
        <Button type="button" onClick={onSave} disabled={gaps.length > 0 || blocked || saving} className="max-sm:w-full">{saving && <Spinner />}{barWords.save(count)}</Button>
      </div>
    </div>
    {(consequence || becomesAuthor) && <div className="space-y-1 text-sm text-muted-foreground">
      {consequence && <p>{consequence}</p>}
      {becomesAuthor && <p>{barWords.becomesAuthor}</p>}
    </div>}
    {gaps.length > 0 && <ul className="space-y-1 text-sm">
      {gaps.map((gap) => <li key={gap.rowNo} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-destructive">
        <span className="min-w-0 [overflow-wrap:anywhere]">{barWords.gap(gap.rowNo, gap.text)}</span>
        <Button type="button" variant="link" size="sm" className="h-auto p-0" onClick={() => onOpenRow(gap.rowNo)}>{barWords.fix(gap.rowNo)}</Button>
      </li>)}
    </ul>}
  </section>;
}
