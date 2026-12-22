"use client";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { Disclosure, Hint, Notice } from "../../components/agent-ui";
import { StatusBadge } from "../../components/status-badge";
import {
  checkKindSpec, checkKinds, clip, foundSentence, kindLabel, manualReasonOptions, manualReasonText, planGap, planSentence, resolveTag, roleChoices, rowClasses, rowClassLabels,
  sentenceCase, setParam, sheetWords, targetFieldHints, targetFieldLabels, targetPhrase, targetWay, targetWayLabels, targetWays, unusedWays, viewports, withClass, withKind, withTarget, withTargetWay,
  type CheckKind, type KindField, type TargetWay,
} from "../../checklist-review-model";
import { useFocusReturn } from "../../checklist-focus";
import type { ChecklistRow, RowClass, RowPlan, TargetRef } from "../../checklist-types";

type Position = { index: number; total: number; prev: number | null; next: number | null };

function Field({ id, label, hint, children }: { id: string; label: string; hint?: string; children: ReactNode }) {
  return <div className="min-w-0 space-y-1.5 [&_[data-slot=native-select-wrapper]]:w-full">
    <Label htmlFor={id}>{label}</Label>
    {children}
    {hint && <Hint className="text-xs">{hint}</Hint>}
  </div>;
}

/** What was found on the page for the row, one box per screen. Page text is shown as text (cut to 200 characters). */
function Found({ row, edited }: { row: ChecklistRow; edited: boolean }) {
  if (!row.resolve) return <p className="text-sm text-muted-foreground">{sheetWords.notLooked}</p>;
  return <div className="space-y-3">
    {viewports.map((viewport) => {
      const entry = row.resolve?.[viewport];
      const tag = resolveTag(entry);
      return <div key={viewport} className="min-w-0 space-y-1.5 rounded-lg border p-3" data-testid={`matched-${viewport}`}>
        {tag && <StatusBadge status={tag.label} tone={tag.tone} className="normal-case">{tag.label}</StatusBadge>}
        <p className="text-sm [overflow-wrap:anywhere]">{foundSentence(entry, viewport)}</p>
        {entry && (entry.tag || entry.html_excerpt) && <Disclosure variant="plain" title={sheetWords.technical}>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
            {entry.tag && <><dt className="text-muted-foreground">{sheetWords.tag}</dt><dd className="break-all font-mono text-xs">{entry.tag}</dd></>}
            {entry.html_excerpt && <><dt className="text-muted-foreground">{sheetWords.html}</dt><dd className="min-w-0"><code className="block max-h-32 overflow-auto whitespace-pre-wrap break-all rounded bg-muted p-2 font-mono text-xs">{clip(entry.html_excerpt)}</code></dd></>}
          </dl>
        </Disclosure>}
      </div>;
    })}
    {edited && <p className="text-xs text-muted-foreground">{sheetWords.foundStale}</p>}
  </div>;
}

/** The field that holds the main words of a way, and the plan key it writes. */
const mainKey = (way: TargetWay): keyof TargetRef => (way === "role_name" ? "name" : way);

/** One setting of the chosen kind. Numbers keep the typed text so the field can be emptied. */
function Setting({ field, plan, row, id, disabled, onPlan }: { field: KindField; plan: RowPlan; row: ChecklistRow; id: string; disabled: boolean; onPlan: (next: RowPlan) => void }) {
  const stored = plan.params?.[field.key];
  const storedText = stored === undefined || stored === null ? "" : String(stored);
  const [typed, setTyped] = useState<string | null>(null);
  const label = sheetWords.control(field.label, row.row_no);
  const requests = field.key === "url_pattern" && plan.check_kind === "network_state" ? row.resolve?.desktop?.requests ?? [] : [];
  const asSelect = field.type === "yesno" || field.type === "choice" || requests.length > 0;
  let control: ReactNode;
  if (asSelect) {
    const options: { value: string; label: string }[] = field.type === "yesno"
      ? [{ value: "true", label: sheetWords.yes }, { value: "false", label: sheetWords.no }]
      : field.type === "choice" ? [...(field.choices ?? [])] : requests.map((request) => ({ value: request, label: request }));
    if (storedText !== "" && !options.some((option) => option.value === storedText)) options.push({ value: storedText, label: storedText });
    control = <NativeSelect id={id} aria-label={label} disabled={disabled} value={storedText} onChange={(event) => onPlan(setParam(plan, field.key, event.target.value))}>
      <NativeSelectOption value="">{sheetWords.notSet}</NativeSelectOption>
      {options.map((option) => <NativeSelectOption key={option.value} value={option.value}>{option.label}</NativeSelectOption>)}
    </NativeSelect>;
  } else if (field.type === "number") {
    control = <Input id={id} aria-label={label} inputMode="numeric" disabled={disabled} value={typed ?? storedText} onChange={(event) => {
      setTyped(event.target.value);
      const next = setParam(plan, field.key, event.target.value);
      if (next !== plan) onPlan(next);
    }} />;
  } else {
    control = <Input id={id} aria-label={label} maxLength={200} disabled={disabled} value={storedText} onChange={(event) => onPlan(setParam(plan, field.key, event.target.value))} />;
  }
  return <Field id={id} label={field.label} hint={field.hint}>{control}</Field>;
}

/** The editor of one row. It is keyed by the row number, so what it keeps locally (the chosen way, the typed numbers) belongs to one open row. */
function Editor({ row, plan, editable, offReason, onPlan }: { row: ChecklistRow; plan: RowPlan; editable: boolean; offReason?: string | null; onPlan: (next: RowPlan) => void }) {
  const no = row.row_no;
  const id = `row-${no}`;
  const disabled = !editable;
  const [way, setWay] = useState<TargetWay | null>(() => targetWay(plan.target));
  const [roleOther, setRoleOther] = useState<boolean>(() => !!plan.target?.role && !roleChoices.some((choice) => choice.value === plan.target?.role && choice.value !== "other"));
  const spec = checkKinds.includes(plan.check_kind as CheckKind) ? checkKindSpec[plan.check_kind as CheckKind] : null;
  const gap = planGap(plan, row);
  const target = plan.target ?? null;
  const storedRole = target?.role ?? "";
  const roleKnown = roleChoices.some((choice) => choice.value === storedRole && choice.value !== "other");
  const roleValue = roleOther || (storedRole !== "" && !roleKnown) ? "other" : storedRole;
  const unused = unusedWays(target, way);
  const inForce = targetWay(target);
  const phrase = targetPhrase(target);
  const suggestions = way && way !== "literal_id" ? [...new Set([row.label, row.item].map((cell) => cell.trim()).filter(Boolean))].slice(0, 2) : [];
  const reasons = [...manualReasonOptions];
  if (plan.manual_reason && !reasons.some((option) => option.value === plan.manual_reason)) reasons.unshift({ value: plan.manual_reason, label: sentenceCase(manualReasonText(plan.manual_reason)) });
  const text = (key: keyof TargetRef, max: number) => <Field id={`${id}-target-${key}`} label={targetFieldLabels[key]} hint={targetFieldHints[key]}>
    <Input id={`${id}-target-${key}`} aria-label={sheetWords.control(targetFieldLabels[key], no)} maxLength={max} disabled={disabled} value={target?.[key] ?? ""} onChange={(event) => onPlan(withTarget(plan, key, event.target.value))} />
  </Field>;
  return <section className="space-y-3" aria-label={sheetWords.how}>
    <h3 className="text-sm font-semibold">{sheetWords.how}</h3>
    <Field id={`${id}-class`} label={sheetWords.classLabel}>
      <NativeSelect id={`${id}-class`} aria-label={sheetWords.control(sheetWords.classLabel, no)} disabled={disabled} value={plan.row_class} onChange={(event) => onPlan(withClass(plan, event.target.value as RowClass))}>
        {rowClasses.map((value) => <NativeSelectOption key={value} value={value}>{rowClassLabels[value]}</NativeSelectOption>)}
      </NativeSelect>
    </Field>
    {plan.row_class === "check" && <>
      <Field id={`${id}-kind`} label={sheetWords.kindLabel}>
        <NativeSelect id={`${id}-kind`} aria-label={sheetWords.control(sheetWords.kindLabel, no)} disabled={disabled} value={plan.check_kind ?? ""} onChange={(event) => onPlan(withKind(plan, event.target.value || null))}>
          <NativeSelectOption value="">{sheetWords.kindPlaceholder}</NativeSelectOption>
          {plan.check_kind && !spec && <NativeSelectOption value={plan.check_kind}>{kindLabel(plan.check_kind)}</NativeSelectOption>}
          {checkKinds.map((kind) => <NativeSelectOption key={kind} value={kind}>{checkKindSpec[kind].label}</NativeSelectOption>)}
        </NativeSelect>
      </Field>
      {spec?.needsElement && <fieldset className="min-w-0 space-y-3">
        <legend className="mb-1 text-sm font-medium">{sheetWords.findLegend}</legend>
        <Hint className="text-xs">{sheetWords.findHelp}</Hint>
        <Field id={`${id}-way`} label={sheetWords.findBy}>
          <NativeSelect id={`${id}-way`} aria-label={sheetWords.control(sheetWords.findBy, no)} disabled={disabled} value={way ?? ""} onChange={(event) => {
            const next = (event.target.value || null) as TargetWay | null;
            setWay(next);
            if (next) onPlan(withTargetWay(plan, next));
          }}>
            {way === null && <NativeSelectOption value="">{sheetWords.findByPlaceholder}</NativeSelectOption>}
            {targetWays.map((value) => <NativeSelectOption key={value} value={value}>{targetWayLabels[value]}</NativeSelectOption>)}
          </NativeSelect>
        </Field>
        {way === "role_name" && <>
          <Field id={`${id}-target-role`} label={targetFieldLabels.role}>
            <NativeSelect id={`${id}-target-role`} aria-label={sheetWords.control(targetFieldLabels.role, no)} disabled={disabled} value={roleValue} onChange={(event) => {
              if (event.target.value === "other") {
                setRoleOther(true);
                if (storedRole !== "" && roleKnown) onPlan(withTarget(plan, "role", ""));
              } else {
                setRoleOther(false);
                onPlan(withTarget(plan, "role", event.target.value));
              }
            }}>
              <NativeSelectOption value="">{sheetWords.kindPlaceholder}</NativeSelectOption>
              {roleChoices.map((choice) => <NativeSelectOption key={choice.value} value={choice.value}>{choice.label}</NativeSelectOption>)}
            </NativeSelect>
          </Field>
          {roleValue === "other" && <Field id={`${id}-target-other`} label={sheetWords.otherKind} hint={sheetWords.otherKindHint}>
            <Input id={`${id}-target-other`} aria-label={sheetWords.control(sheetWords.otherKind, no)} maxLength={40} disabled={disabled} value={roleKnown ? "" : storedRole} onChange={(event) => onPlan(withTarget(plan, "role", event.target.value))} />
          </Field>}
          {text("name", 200)}
        </>}
        {way && way !== "role_name" && text(way, 200)}
        {editable && suggestions.length > 0 && <div className="flex flex-wrap gap-2">
          {suggestions.map((cell) => <Button key={cell} type="button" variant="outline" size="sm" className="max-w-full" onClick={() => onPlan(withTarget(plan, mainKey(way as TargetWay), cell))}><span className="truncate">{sheetWords.use(clip(cell, 40))}</span></Button>)}
        </div>}
        <p className="text-sm text-muted-foreground" aria-live="polite">{sheetWords.lookFor(phrase)}</p>
        {unused.length > 0 && <div className="space-y-2">
          <p className="text-sm text-muted-foreground">{sheetWords.unusedWays(unused.map((value) => targetWayLabels[value]))}</p>
          {editable && inForce && <Button type="button" variant="outline" size="sm" onClick={() => onPlan(withTargetWay(plan, inForce))}>{sheetWords.removeUnused}</Button>}
        </div>}
      </fieldset>}
      {spec && !spec.needsElement && <p className="text-sm text-muted-foreground">{sheetWords.pageLevel}</p>}
      {spec && <fieldset className="min-w-0 space-y-3">
        <legend className="mb-1 text-sm font-medium">{sheetWords.settingsLegend}</legend>
        {spec.fields.length === 0 && <p className="text-sm text-muted-foreground">{sheetWords.noSettings}</p>}
        {spec.fields.map((field) => <Setting key={`${plan.check_kind}-${field.key}`} field={field} plan={plan} row={row} id={`${id}-param-${field.key}`} disabled={disabled} onPlan={onPlan} />)}
      </fieldset>}
    </>}
    {plan.row_class === "agent" && <Field id={`${id}-task`} label={sheetWords.taskLabel} hint={sheetWords.taskHint}>
      <Textarea id={`${id}-task`} aria-label={sheetWords.control(sheetWords.taskLabel, no)} disabled={disabled} rows={4} maxLength={500} value={plan.agent_task ?? ""} onChange={(event) => onPlan({ ...plan, agent_task: event.target.value })} />
    </Field>}
    {plan.row_class === "manual" && <Field id={`${id}-reason`} label={sheetWords.reasonLabel}>
      <NativeSelect id={`${id}-reason`} aria-label={sheetWords.control(sheetWords.reasonLabel, no)} disabled={disabled} value={plan.manual_reason ?? ""} onChange={(event) => onPlan({ ...plan, manual_reason: event.target.value || null })}>
        {!plan.manual_reason && <NativeSelectOption value="">{sheetWords.kindPlaceholder}</NativeSelectOption>}
        {reasons.map((option) => <NativeSelectOption key={option.value} value={option.value}>{option.label}</NativeSelectOption>)}
      </NativeSelect>
    </Field>}
    {gap && <p className="text-sm text-destructive" role="status">{gap}</p>}
    {!editable && offReason && <p className="text-sm text-muted-foreground">{offReason}</p>}
  </section>;
}

/** The detail of one row: its words, what was found on the page, the editor, and a footer to walk to the next row and save. */
export function RowSheet({ row, plan, edited, editable, onChange, onOpenChange, offReason, position, onGo, unsaved = 0, saveBlocked, saving = false, onSave }: {
  row: ChecklistRow | null;
  plan: RowPlan | null;
  edited: boolean;
  editable: boolean;
  onChange: (row: ChecklistRow, plan: RowPlan) => void;
  onOpenChange: (open: boolean) => void;
  offReason?: string | null;
  position?: Position | null;
  onGo?: (rowNo: number) => void;
  unsaved?: number;
  saveBlocked?: string | null;
  saving?: boolean;
  onSave?: () => void;
}) {
  const open = row !== null;
  const focus = useFocusReturn();
  const no = row?.row_no ?? 0;
  const id = `row-${no}`;
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => { scroller.current?.scrollTo?.({ top: 0 }); }, [no]);
  const place = row ? [row.page, row.area].filter(Boolean).join(" / ") : "";
  const where = position ? [place, sheetWords.position(position.index, position.total)].filter(Boolean).join(" · ") : place;
  const go = position && onGo ? onGo : null;
  const showSave = onSave !== undefined && unsaved > 0;
  return <Sheet open={open} onOpenChange={onOpenChange}>
    <SheetContent className="w-full gap-0 sm:max-w-lg" onOpenAutoFocus={focus.onOpenAutoFocus} onCloseAutoFocus={focus.onCloseAutoFocus} aria-describedby={`${id}-description`}>
      <SheetHeader>
        <SheetTitle>{sheetWords.title(no)}</SheetTitle>
        <SheetDescription id={`${id}-description`}>{where}</SheetDescription>
      </SheetHeader>
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto">
        {row && <div className="space-y-6 px-4 pb-6">
          <section className="space-y-2" aria-label={sheetWords.fromFile}>
            <h3 className="text-sm font-semibold">{sheetWords.fromFile}</h3>
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-sm">
              <dt className="text-muted-foreground">{sheetWords.item}</dt><dd className="min-w-0 break-words">{row.item || "-"}</dd>
              <dt className="text-muted-foreground">{sheetWords.content}</dt><dd className="min-w-0 break-words">{row.content || "-"}</dd>
              <dt className="text-muted-foreground">{sheetWords.label}</dt><dd className="min-w-0 break-words">{row.label || "-"}</dd>
            </dl>
            <p className="text-xs text-muted-foreground">{sheetWords.source(row, plan)}</p>
          </section>
          {plan && <Notice tone="neutral">{planSentence(plan)}</Notice>}
          {plan?.row_class === "check" && <section className="space-y-3" aria-label={sheetWords.found}>
            <h3 className="text-sm font-semibold">{sheetWords.found}</h3>
            <Found row={row} edited={edited} />
          </section>}
          {plan
            ? <Editor key={row.row_no} row={row} plan={plan} editable={editable} offReason={offReason} onPlan={(next) => onChange(row, next)} />
            : offReason && <p className="text-sm text-muted-foreground">{offReason}</p>}
        </div>}
      </div>
      {row && (go || edited || showSave) && <SheetFooter className="border-t bg-background">
        <div className="flex flex-wrap items-center gap-2">
          {go && position && <>
            <Button type="button" variant="outline" size="sm" aria-label={sheetWords.prevName} disabled={position.prev === null} onClick={() => { if (position.prev !== null) go(position.prev); }}>
              <ChevronLeft aria-hidden="true" /><span className="max-sm:sr-only">{sheetWords.prev}</span>
            </Button>
            <Button type="button" variant="outline" size="sm" aria-label={sheetWords.nextName} disabled={position.next === null} onClick={() => { if (position.next !== null) go(position.next); }}>
              <span className="max-sm:sr-only">{sheetWords.next}</span><ChevronRight aria-hidden="true" />
            </Button>
          </>}
          {edited && <span className="text-xs text-muted-foreground">{sheetWords.unsaved}</span>}
          {showSave && <Button type="button" size="sm" className="ml-auto max-sm:w-full" disabled={!!saveBlocked || saving} title={saveBlocked ?? undefined} onClick={onSave}>{sheetWords.saveAll(unsaved)}</Button>}
        </div>
        {showSave && saveBlocked && <p className="text-xs text-muted-foreground">{saveBlocked}</p>}
      </SheetFooter>}
    </SheetContent>
  </Sheet>;
}
