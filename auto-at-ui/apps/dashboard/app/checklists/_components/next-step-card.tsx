import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { cn } from "@/lib/utils";
import { pageWords, type Guide, type GuideAction, type GuideButton } from "../../checklist-review-model";

/** The one place that says what happens now and offers at most one primary action (spec 3.4). */
export function NextStepCard({ guide, busy, onAction }: { guide: Guide; busy: boolean; onAction: (action: GuideAction) => void }) {
  const primary = guide.primary;
  const button = (item: GuideButton, kind: "primary" | "secondary") => {
    const common = { variant: kind === "primary" ? ("default" as const) : ("outline" as const), className: cn(kind === "primary" ? "max-sm:w-full" : "h-auto whitespace-normal text-left max-sm:w-full") };
    if (item.action === "download" && item.href) return <Button key={item.action} asChild {...common} data-testid="next-step-primary"><a href={item.href}>{item.label}</a></Button>;
    return <Button key={`${item.action}-${item.label}`} type="button" {...common} disabled={busy} data-testid={kind === "primary" ? "next-step-primary" : undefined} onClick={() => onAction(item.action)}>{item.label}</Button>;
  };
  return <section
    aria-label={pageWords.cardLabel}
    data-turn={guide.turn}
    className="flex min-w-0 flex-col gap-3 rounded-xl border bg-card px-5 py-5 text-card-foreground shadow-xs sm:px-6"
  >
    <div aria-live="polite" className="flex flex-col gap-3">
    <p data-testid="next-step-eyebrow" className="text-xs font-medium uppercase tracking-wider text-primary">{guide.eyebrow}</p>
    <h2 className="text-lg font-semibold tracking-tight text-balance">{guide.title}</h2>
    {guide.lines.length > 0 && <div data-testid="next-step-lines" className="max-w-3xl space-y-2 text-sm text-pretty">
      {guide.lines.map((line) => <p key={line}>{line}</p>)}
    </div>}
    {guide.progress && <div className="max-w-xl space-y-2" aria-busy="true">
      <Progress value={guide.progress.percent} aria-label={guide.progress.name} />
      <p data-testid="next-step-progress" className="text-sm text-muted-foreground">{guide.progress.label}</p>
    </div>}
    </div>
    {(primary || guide.secondary.length > 0 || guide.links.length > 0) && <div className="flex flex-wrap items-center gap-2 pt-1">
      {primary && button(primary, "primary")}
      {guide.secondary.map((item) => button(item, "secondary"))}
      {guide.links.map((link) => <Link key={link.href} href={link.href} className="rounded-sm text-sm font-medium text-primary underline-offset-4 outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50">{link.label}</Link>)}
    </div>}
  </section>;
}
