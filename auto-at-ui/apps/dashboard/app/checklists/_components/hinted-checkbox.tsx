"use client";

import { useId, type ReactNode } from "react";
import { Hint } from "../../components/agent-ui";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

/**
 * A checkbox with a sibling hint that is tied to it by aria-describedby, so the accessible name stays the
 * label text only and a screen reader still reads the hint (spec 3.2 item 10). The shared CheckboxField
 * has no describedby prop, so this lives next to the screens that need it.
 */
export function HintedCheckbox({ checked, onCheckedChange, disabled, label, hint, className }: {
  checked: boolean; onCheckedChange: (checked: boolean) => void; disabled?: boolean; label: ReactNode; hint: ReactNode; className?: string;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  return <div className={cn("grid gap-1.5", className)}>
    <div className="flex items-start gap-2.5">
      <Checkbox id={id} checked={checked} disabled={disabled} aria-describedby={hintId} onCheckedChange={(next) => onCheckedChange(next === true)} className="mt-0.5" />
      <Label htmlFor={id} className="items-start text-sm leading-snug font-normal text-pretty">{label}</Label>
    </div>
    <Hint id={hintId} className="pl-[1.625rem] text-xs">{hint}</Hint>
  </div>;
}
