import { Check } from "lucide-react";
import { cn } from "@/lib/utils";
import { pageWords, type JourneyStep } from "../../checklist-review-model";

/**
 * The six steps of a checklist, as a numbered strip (spec 3.4). Not inside a <header>. From 640 px the steps show
 * a circle, a title and a caption; below that each step is a thin segment and one line names the current step.
 */
export function Journey({ steps }: { steps: JourneyStep[] }) {
  const current = steps.find((step) => step.status === "current") ?? null;
  return <nav aria-label={pageWords.journeyLabel} className="min-w-0 space-y-2">
    {current && <p aria-hidden="true" className="text-sm font-medium sm:hidden">{pageWords.stepOf(current.no, current.title)}</p>}
    <ol className="flex min-w-0 gap-1.5 sm:gap-3">
      {steps.map((step) => <li
        key={step.key}
        data-testid={`journey-step-${step.key}`}
        data-status={step.status}
        aria-current={step.status === "current" ? "step" : undefined}
        className="min-w-0 flex-1"
      >
        <span aria-hidden="true" className={cn("block h-1.5 rounded-full sm:hidden", step.status === "todo" ? "bg-muted" : "bg-primary", step.status === "current" && "ring-2 ring-primary/30")} />
        <div className="flex min-w-0 gap-2.5 max-sm:sr-only">
          <span
            aria-hidden="true"
            className={cn(
              "grid size-6 shrink-0 place-items-center rounded-full border text-xs font-semibold",
              step.status === "done" && "border-primary bg-primary text-primary-foreground",
              step.status === "current" && "border-primary bg-primary/10 text-primary",
              step.status === "todo" && "bg-muted text-muted-foreground",
            )}
          >{step.status === "done" ? <Check className="size-3.5" /> : step.no}</span>
          <div className="min-w-0">
            <p className={cn("text-sm leading-6 [overflow-wrap:anywhere]", step.status === "current" ? "font-semibold" : "font-medium text-muted-foreground")}>{step.title}</p>
            <p className="hidden text-xs text-muted-foreground lg:block">{step.caption}</p>
          </div>
        </div>
      </li>)}
    </ol>
  </nav>;
}
