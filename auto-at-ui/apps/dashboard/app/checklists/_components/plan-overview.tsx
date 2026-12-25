"use client";
import { useId } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { Hint } from "../../components/agent-ui";
import { Section } from "../../components/section";
import { planCounts, planWords, replanWords, type Drafts, type RowFilter } from "../../checklist-review-model";
import type { ChecklistRow, RowClass } from "../../checklist-types";

/** The secondary action "Plan again with Claude". `lock` is the reason it is off (it stays visible and says why), null when it can be pressed. */
export type ReplanAction = { lock: string | null; /** A request is in flight: off for a moment, with nothing to explain. */ busy?: boolean; onClick: () => void };

/**
 * The four numbers of the plan. Each is a button that sets (or, pressed again, clears) one part of the filter.
 * "Plan again with Claude" sits in the header of this panel: it is about the whole plan, it is not the next step (that is the card's one primary button), so it is a small outline button.
 */
export function PlanOverview({ rows, drafts, filter, onFilterChange, replan = null, map = false }: { rows: ChecklistRow[]; drafts: Drafts; filter: RowFilter; onFilterChange: (next: RowFilter) => void; replan?: ReplanAction | null; /** The checklist has a page map: rows not matched to it count as "must be fixed". */ map?: boolean }) {
  const lockId = useId();
  const counts = planCounts(rows, drafts, map);
  const cards: { key: "check" | "agent" | "manual" | "attention"; number: number; caption: string; pressed: boolean; press: () => void }[] = (["check", "agent", "manual"] as RowClass[]).map((rowClass) => ({
    key: rowClass,
    number: counts[rowClass],
    caption: rowClass === "manual" && (counts.noQuestion ?? 0) > 0 ? `${planWords.cards.manual.caption} ${planWords.noQuestionCaption(counts.noQuestion ?? 0)}` : planWords.cards[rowClass].caption,
    pressed: filter.rowClass === rowClass,
    press: () => onFilterChange({ ...filter, rowClass: filter.rowClass === rowClass ? "all" : rowClass }),
  }));
  cards.push({
    key: "attention",
    number: counts.attention,
    caption: planWords.attentionCaption(counts.fix, counts.look),
    pressed: filter.attention,
    press: () => onFilterChange({ ...filter, attention: !filter.attention }),
  });
  return <Section title={planWords.overviewTitle} description={planWords.overviewHint(counts.total)} aria-label={planWords.overviewLabel} actions={replan && <Button type="button" variant="outline" size="sm" data-testid="replan-button" disabled={replan.lock !== null || replan.busy === true} aria-describedby={replan.lock ? lockId : undefined} onClick={replan.onClick}>{replanWords.button}</Button>}>
    {replan?.lock && <Hint id={lockId} data-testid="replan-lock" className="-mt-2 mb-3 text-xs">{replan.lock}</Hint>}
    <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      {cards.map((card) => {
        const label = planWords.cards[card.key].label;
        return <button
          key={card.key}
          type="button"
          aria-pressed={card.pressed}
          aria-label={planWords.cardName(label, card.number)}
          onClick={card.press}
          className={cn("flex min-w-0 flex-col gap-1 rounded-xl border bg-card p-4 text-left outline-none transition-colors hover:bg-accent/50 focus-visible:ring-[3px] focus-visible:ring-ring/50", card.pressed && "border-primary bg-accent")}
        >
          <span className="text-2xl font-semibold tabular-nums" aria-hidden="true">{card.number}</span>
          <span className="text-sm font-medium" aria-hidden="true">{label}</span>
          <span className="text-xs text-muted-foreground [overflow-wrap:anywhere]" aria-hidden="true">{card.caption}</span>
        </button>;
      })}
    </div>
  </Section>;
}
