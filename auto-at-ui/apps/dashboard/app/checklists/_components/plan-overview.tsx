"use client";
import { cn } from "@/lib/utils";
import { Section } from "../../components/section";
import { planCounts, planWords, type Drafts, type RowFilter } from "../../checklist-review-model";
import type { ChecklistRow, RowClass } from "../../checklist-types";

/** The four numbers of the plan. Each is a button that sets (or, pressed again, clears) one part of the filter. */
export function PlanOverview({ rows, drafts, filter, onFilterChange }: { rows: ChecklistRow[]; drafts: Drafts; filter: RowFilter; onFilterChange: (next: RowFilter) => void }) {
  const counts = planCounts(rows, drafts);
  const cards: { key: "check" | "agent" | "manual" | "attention"; number: number; caption: string; pressed: boolean; press: () => void }[] = (["check", "agent", "manual"] as RowClass[]).map((rowClass) => ({
    key: rowClass,
    number: counts[rowClass],
    caption: planWords.cards[rowClass].caption,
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
  return <Section title={planWords.overviewTitle} description={planWords.overviewHint(counts.total)} aria-label={planWords.overviewLabel}>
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
