"use client";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOptGroup, NativeSelectOption } from "@/components/ui/native-select";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { Disclosure, Hint, Notice } from "../../components/agent-ui";
import { StatusBadge } from "../../components/status-badge";
import {
  addTarget, checkKindSpec, checkKinds, clip, foundSentence, hasManyTargets, keepFirstTarget, kindLabel, manualReasonOptions, manualReasonText, maxTargets, partsWords, partViews, planGap, planSentence, removeTarget, resolveTag, roleChoices, rowClasses, rowClassLabels,
  pickerWords, requestWords, sentenceCase, setParam, sheetWords, withRequest, takesManyTargets, targetFieldHints, targetFieldLabels, targetList, targetPhrase, targetWay, targetWayLabels, targetWays, unusedWays, viewports, withinChoices, withClass, withKind, withTarget, withPicked, withTargetAt, withTargetWay,
  type CheckKind, type KindField, type TargetWay,
} from "../../checklist-review-model";
import { useFocusReturn } from "../../checklist-focus";
import { dataRequests, pickerCandidates, previewFacts, requestFields, requestGroups } from "../../checklist-scan-model";
import type { ChecklistRow, PageMap, RowClass, RowPlan, TargetRef } from "../../checklist-types";
import { ElementCrop } from "./element-crop";
import { ElementPicker } from "./element-picker";

type Position = { index: number; total: number; prev: number | null; next: number | null };

function Field({ id, label, hint, children }: { id: string; label: string; hint?: string; children: ReactNode }) {
  return <div className="min-w-0 space-y-1.5 [&_[data-slot=native-select-wrapper]]:w-full">
    <Label htmlFor={id}>{label}</Label>
    {children}
    {hint && <Hint className="text-xs">{hint}</Hint>}
  </div>;
}

/** What was found on the page for the row, one box per screen. Page text is shown as text (cut to 200 characters). */
function Found({ row, plan, edited, apiUrl }: { row: ChecklistRow; plan: RowPlan | null; edited: boolean; apiUrl: string }) {
  if (!row.resolve) return <p className="text-sm text-muted-foreground">{sheetWords.notLooked}</p>;
  const first = (plan?.targets && plan.targets.length > 0 ? plan.targets[0] : plan?.target) ?? null;
  return <div className="space-y-3">
    {viewports.map((viewport) => {
      const entry = row.resolve?.[viewport];
      const tag = resolveTag(entry);
      const parts = partViews(entry, plan);
      const facts = previewFacts(entry?.facts);
      return <div key={viewport} className="min-w-0 space-y-1.5 rounded-lg border p-3" data-testid={`matched-${viewport}`}>
        {tag && <StatusBadge status={tag.label} tone={tag.tone} className="normal-case">{tag.label}</StatusBadge>}
        {/* The picture of the element replaces the sentence when the scan took one. */}
        {entry?.crop
          ? <ElementCrop apiUrl={apiUrl} crop={entry.crop} role={first?.role ?? null} name={entry.name ?? first?.name ?? null} view={viewport} rowNo={row.row_no} size="picker" />
          : <p className="text-sm [overflow-wrap:anywhere]">{foundSentence(entry, viewport)}</p>}
        {parts && <ul className="space-y-1.5" aria-label={partsWords.heading} data-testid={`parts-${viewport}`}>
          {parts.map((part) => <li key={part.index} data-testid={`part-${viewport}-${part.index + 1}`} data-problem={part.problem ? "true" : "false"} className={part.problem ? "flex flex-wrap items-center gap-2 rounded-md border-l-4 border-l-amber-500 bg-amber-500/10 px-2 py-1.5 text-sm" : "flex flex-wrap items-center gap-2 px-2 py-1.5 text-sm"}>
            <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">{part.text}</span>
            <StatusBadge status={part.tag.label} tone={part.tag.tone} className="normal-case">{part.problem ? part.tag.label : partsWords.okMark}</StatusBadge>
          </li>)}
        </ul>}
        {entry && (entry.tag || entry.html_excerpt || facts.length > 0) && <Disclosure variant="plain" title={sheetWords.technical}>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
            {entry.tag && <><dt className="text-muted-foreground">{sheetWords.tag}</dt><dd className="break-all font-mono text-xs">{entry.tag}</dd></>}
            {facts.map((fact) => <Fragment key={fact.label}><dt className="text-muted-foreground">{fact.label}</dt><dd className="min-w-0 [overflow-wrap:anywhere]">{fact.value}</dd></Fragment>)}
            {entry.html_excerpt && <><dt className="text-muted-foreground">{sheetWords.html}</dt><dd className="min-w-0"><code className="block max-h-32 overflow-auto whitespace-pre-wrap break-all rounded bg-muted p-2 font-mono text-xs">{clip(entry.html_excerpt)}</code></dd></>}
          </dl>
          {facts.length > 0 && <p className="mt-2 text-xs text-muted-foreground">{pickerWords.scanFacts}</p>}
        </Disclosure>}
      </div>;
    })}
    {edited && <p className="text-xs text-muted-foreground">{sheetWords.foundStale}</p>}
  </div>;
}

/** The field that holds the main words of a way, and the plan key it writes. */
const mainKey = (way: TargetWay): keyof TargetRef => (way === "role_name" ? "name" : way);

/**
 * One setting of the chosen kind. Numbers keep the typed text so the field can be emptied.
 * A data request (`request`) is chosen from the page map when there is one (grouped by how it answered, labelled with method, path, status and kind only),
 * else from the requests the search found (`resolve`, network checks only), else typed. A field of its reply (`request_field`) is chosen among the field
 * names of the request chosen before it; choosing another request clears it.
 */
function Setting({ field, plan, row, id, disabled, onPlan, map }: { field: KindField; plan: RowPlan; row: ChecklistRow; id: string; disabled: boolean; onPlan: (next: RowPlan) => void; map: PageMap | null }) {
  const stored = plan.params?.[field.key];
  const storedText = stored === undefined || stored === null ? "" : String(stored);
  const [typed, setTyped] = useState<string | null>(null);
  const label = sheetWords.control(field.label, row.row_no);
  const mapRequests = dataRequests(map);
  const found = field.type === "request" && plan.check_kind === "network_state" ? row.resolve?.desktop?.requests ?? [] : [];
  const groups = field.type === "request" && mapRequests.length > 0 ? requestGroups(mapRequests) : null;
  const pickedPath = typeof plan.params?.url_pattern === "string" ? plan.params.url_pattern : "";
  const fieldNames = field.type === "request_field" ? requestFields(mapRequests, pickedPath) : [];
  const requestList = groups !== null || found.length > 0;
  const fieldList = field.type === "request_field" && fieldNames.length > 0;
  const noRequestYet = field.type === "request_field" && pickedPath === "";
  const asSelect = field.type === "yesno" || field.type === "choice" || requestList || fieldList || noRequestYet;
  let control: ReactNode;
  if (asSelect && (groups !== null || noRequestYet || fieldList)) {
    const optionOf = (option: { value: string; label: string }) => <NativeSelectOption key={`${option.value}|${option.label}`} value={option.value} title={option.label}>{clip(option.label, requestWords.optionMax)}</NativeSelectOption>;
    const flat = groups ? [...groups.ok, ...groups.error] : fieldNames.map((name) => ({ value: name, label: name }));
    const extra = storedText !== "" && !flat.some((option) => option.value === storedText) ? [{ value: storedText, label: storedText }] : [];
    const shown = [...flat, ...extra].find((option) => option.value === storedText)?.label ?? "";
    control = <NativeSelect id={id} aria-label={label} title={shown || undefined} disabled={disabled || noRequestYet} value={storedText} onChange={(event) => onPlan(field.type === "request" ? withRequest(plan, event.target.value) : setParam(plan, field.key, event.target.value))}>
      <NativeSelectOption value="">{noRequestYet ? requestWords.chooseRequestFirst : sheetWords.notSet}</NativeSelectOption>
      {groups
        ? <>
          {groups.ok.length > 0 && <NativeSelectOptGroup label={requestWords.groupOk}>{groups.ok.map(optionOf)}</NativeSelectOptGroup>}
          {groups.error.length > 0 && <NativeSelectOptGroup label={requestWords.groupError}>{groups.error.map(optionOf)}</NativeSelectOptGroup>}
        </>
        : flat.map(optionOf)}
      {extra.map(optionOf)}
    </NativeSelect>;
  } else if (asSelect) {
    const options: { value: string; label: string }[] = field.type === "yesno"
      ? [{ value: "true", label: sheetWords.yes }, { value: "false", label: sheetWords.no }]
      : field.type === "choice" ? [...(field.choices ?? [])] : found.map((request) => ({ value: request, label: request }));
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
  // Without a page map the list of requests exists only after the elements were looked for (a network check); with one the sentence is gone.
  const hint = field.type === "request" && plan.check_kind === "network_state" && !map ? `${field.hint ?? ""} ${requestWords.afterFind}`.trim()
    : field.type === "request_field" && pickedPath !== "" && !fieldList ? requestWords.noFields
    : field.hint;
  return <Field id={id} label={field.label} hint={hint}>{control}</Field>;
}

/**
 * The fields that describe ONE element: "Find it by", its kind and words, and the "Use ..." suggestions. A row with several elements shows one of these for each,
 * keyed by its place and the number of elements, so what it keeps locally (the chosen way) never moves to another element after an add or a remove.
 */
function ElementFields({ row, plan, index, many, editable, onPlan, apiUrl, map }: { row: ChecklistRow; plan: RowPlan; index: number; many: boolean; editable: boolean; onPlan: (next: RowPlan) => void; apiUrl: string; map: PageMap | null }) {
  const no = row.row_no;
  const target = (many ? targetList(plan)[index] : plan.target) ?? null;
  const base = many ? `row-${no}-e${index}` : `row-${no}`;
  // Picking an element rebuilds the hand fields from the new target (they keep the chosen "Find it by" locally); typing in them must not, or the field would lose focus.
  const [picks, setPicks] = useState(0);
  const savedTarget = (row.plan ? targetList(row.plan)[index] : undefined) ?? null;
  const savedElement = savedTarget?.element ?? null;
  const candidates = map ? pickerCandidates(map, savedTarget).length : 0;
  const [handOpen, setHandOpen] = useState<boolean>(() => !map || candidates === 0 || (!target?.element && targetWay(target) !== null));
  const header = many && <div className="flex items-center justify-between gap-2">
    <p className="text-sm font-medium">{sheetWords.elementTitle(index + 1, targetList(plan).length)}</p>
    {editable && <Button type="button" variant="ghost" size="sm" aria-label={sheetWords.removeElementName(index + 1, no)} onClick={() => onPlan(removeTarget(plan, index))}>{sheetWords.removeElement(index + 1)}</Button>}
  </div>;
  const hand = <HandFields key={picks} row={row} plan={plan} index={index} many={many} editable={editable} onPlan={onPlan} />;
  return <div className={many ? "min-w-0 space-y-3 rounded-lg border p-3" : "min-w-0 space-y-3"} data-testid={many ? `element-${index + 1}` : undefined}>
    {header}
    {map
      ? <>
        <ElementPicker apiUrl={apiUrl} map={map} target={target} anchor={savedTarget} claudePick={row.plan_source !== "human" && !!savedElement} rowNo={no} index={index} many={many} disabled={!editable} groupId={base} onPick={(element) => { setPicks((count) => count + 1); onPlan(withPicked(plan, index, element)); }} />
        <Disclosure variant="plain" title={pickerWords.handTitle} open={handOpen} onToggle={(event) => setHandOpen(event.currentTarget.open)} data-testid={`hand-${index + 1}`}>
          <Hint className="mb-3 text-xs">{pickerWords.handHint}</Hint>
          {hand}
        </Disclosure>
      </>
      : hand}
  </div>;
}

/** The fields that describe the element by hand. Keyed by the page so what it keeps locally follows one pick. */
function HandFields({ row, plan, index, many, editable, onPlan }: { row: ChecklistRow; plan: RowPlan; index: number; many: boolean; editable: boolean; onPlan: (next: RowPlan) => void }) {
  const no = row.row_no;
  const base = many ? `row-${no}-e${index}` : `row-${no}`;
  const disabled = !editable;
  const target = (many ? targetList(plan)[index] : plan.target) ?? null;
  const ctl = (label: string): string => (many ? sheetWords.elementControl(label, index + 1, no) : sheetWords.control(label, no));
  const change = (edit: (single: RowPlan) => RowPlan) => onPlan(withTargetAt(plan, index, edit));
  const [way, setWay] = useState<TargetWay | null>(() => targetWay(target));
  const [roleOther, setRoleOther] = useState<boolean>(() => !!target?.role && !roleChoices.some((choice) => choice.value === target?.role && choice.value !== "other"));
  const storedRole = target?.role ?? "";
  const roleKnown = roleChoices.some((choice) => choice.value === storedRole && choice.value !== "other");
  const roleValue = roleOther || (storedRole !== "" && !roleKnown) ? "other" : storedRole;
  const unused = unusedWays(target, way);
  const inForce = targetWay(target);
  const phrase = targetPhrase(target);
  const suggestions = way && way !== "literal_id" ? [...new Set([row.label, row.item].map((cell) => cell.trim()).filter(Boolean))].slice(0, 2) : [];
  const text = (key: keyof TargetRef, max: number) => <Field id={`${base}-target-${key}`} label={targetFieldLabels[key]} hint={targetFieldHints[key]}>
    <Input id={`${base}-target-${key}`} aria-label={ctl(targetFieldLabels[key])} maxLength={max} disabled={disabled} value={target?.[key] ?? ""} onChange={(event) => change((single) => withTarget(single, key, event.target.value))} />
  </Field>;
  return <div className="min-w-0 space-y-3">
    <Field id={`${base}-way`} label={many ? sheetWords.elementFindBy(index + 1) : sheetWords.findBy}>
      <NativeSelect id={`${base}-way`} aria-label={ctl(sheetWords.findBy)} disabled={disabled} value={way ?? ""} onChange={(event) => {
        const next = (event.target.value || null) as TargetWay | null;
        setWay(next);
        if (next) change((single) => withTargetWay(single, next));
      }}>
        {way === null && <NativeSelectOption value="">{sheetWords.findByPlaceholder}</NativeSelectOption>}
        {targetWays.map((value) => <NativeSelectOption key={value} value={value}>{targetWayLabels[value]}</NativeSelectOption>)}
      </NativeSelect>
    </Field>
    {way === "role_name" && <>
      <Field id={`${base}-target-role`} label={targetFieldLabels.role}>
        <NativeSelect id={`${base}-target-role`} aria-label={ctl(targetFieldLabels.role)} disabled={disabled} value={roleValue} onChange={(event) => {
          if (event.target.value === "other") {
            setRoleOther(true);
            if (storedRole !== "" && roleKnown) change((single) => withTarget(single, "role", ""));
          } else {
            setRoleOther(false);
            change((single) => withTarget(single, "role", event.target.value));
          }
        }}>
          <NativeSelectOption value="">{sheetWords.kindPlaceholder}</NativeSelectOption>
          {roleChoices.map((choice) => <NativeSelectOption key={choice.value} value={choice.value}>{choice.label}</NativeSelectOption>)}
        </NativeSelect>
      </Field>
      {roleValue === "other" && <Field id={`${base}-target-other`} label={sheetWords.otherKind} hint={sheetWords.otherKindHint}>
        <Input id={`${base}-target-other`} aria-label={ctl(sheetWords.otherKind)} maxLength={40} disabled={disabled} value={roleKnown ? "" : storedRole} onChange={(event) => change((single) => withTarget(single, "role", event.target.value))} />
      </Field>}
      {text("name", 200)}
    </>}
    {way && way !== "role_name" && text(way, 200)}
    {editable && suggestions.length > 0 && <div className="flex flex-wrap gap-2">
      {suggestions.map((cell) => <Button key={cell} type="button" variant="outline" size="sm" className="max-w-full" onClick={() => change((single) => withTarget(single, mainKey(way as TargetWay), cell))}><span className="truncate">{sheetWords.use(clip(cell, 40))}</span></Button>)}
    </div>}
    {way && <Field id={`${base}-target-within`} label={targetFieldLabels.within} hint={targetFieldHints.within}>
      <NativeSelect id={`${base}-target-within`} aria-label={ctl(targetFieldLabels.within)} disabled={disabled} value={target?.within ?? ""} onChange={(event) => change((single) => withTarget(single, "within", event.target.value))}>
        {withinChoices.map((choice) => <NativeSelectOption key={choice.value} value={choice.value}>{choice.label}</NativeSelectOption>)}
      </NativeSelect>
    </Field>}
    <p className="text-sm text-muted-foreground" aria-live="polite">{sheetWords.lookFor(phrase)}</p>
    {unused.length > 0 && <div className="space-y-2">
      <p className="text-sm text-muted-foreground">{sheetWords.unusedWays(unused.map((value) => targetWayLabels[value]))}</p>
      {editable && inForce && <Button type="button" variant="outline" size="sm" onClick={() => change((single) => withTargetWay(single, inForce))}>{sheetWords.removeUnused}</Button>}
    </div>}
  </div>;
}

/** The editor of one row. It is keyed by the row number, so what it keeps locally (the typed numbers) belongs to one open row. */
function Editor({ row, plan, editable, offReason, onPlan, apiUrl, map }: { row: ChecklistRow; plan: RowPlan; editable: boolean; offReason?: string | null; onPlan: (next: RowPlan) => void; apiUrl: string; map: PageMap | null }) {
  const no = row.row_no;
  const id = `row-${no}`;
  const disabled = !editable;
  const spec = checkKinds.includes(plan.check_kind as CheckKind) ? checkKindSpec[plan.check_kind as CheckKind] : null;
  const gap = planGap(plan, row);
  const many = hasManyTargets(plan);
  const count = many ? targetList(plan).length : 1;
  const kindTakesMany = takesManyTargets(plan.check_kind);
  const reasons = [...manualReasonOptions];
  if (plan.manual_reason && !reasons.some((option) => option.value === plan.manual_reason)) reasons.unshift({ value: plan.manual_reason, label: sentenceCase(manualReasonText(plan.manual_reason)) });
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
      {(spec?.needsElement || many) && <fieldset className="min-w-0 space-y-3">
        <legend className="mb-1 text-sm font-medium">{many ? sheetWords.elementsLegend : map ? pickerWords.section : sheetWords.findLegend}</legend>
        {!map && <Hint className="text-xs">{sheetWords.findHelp}</Hint>}
        {kindTakesMany && <Hint className="text-xs">{sheetWords.elementsHelp(maxTargets)}</Hint>}
        {Array.from({ length: count }, (_, index) => <ElementFields key={`${index}/${count}`} row={row} plan={plan} index={index} many={many} editable={editable} onPlan={onPlan} apiUrl={apiUrl} map={map} />)}
        {editable && kindTakesMany && count < maxTargets && <Button type="button" variant="outline" size="sm" aria-label={sheetWords.addElementName(no)} onClick={() => onPlan(addTarget(plan))}>{sheetWords.addElement}</Button>}
        {kindTakesMany && count >= maxTargets && <Hint className="text-xs">{sheetWords.elementsAtMost(maxTargets)}</Hint>}
        {editable && many && !kindTakesMany && <Button type="button" variant="outline" size="sm" onClick={() => onPlan(keepFirstTarget(plan))}>{sheetWords.keepFirstOnly}</Button>}
      </fieldset>}
      {spec && !spec.needsElement && !many && <p className="text-sm text-muted-foreground">{sheetWords.pageLevel}</p>}
      {spec && <fieldset className="min-w-0 space-y-3">
        <legend className="mb-1 text-sm font-medium">{sheetWords.settingsLegend}</legend>
        {spec.fields.length === 0 && <p className="text-sm text-muted-foreground">{sheetWords.noSettings}</p>}
        {spec.fields.map((field) => <Setting key={`${plan.check_kind}-${field.key}`} field={field} plan={plan} row={row} id={`${id}-param-${field.key}`} disabled={disabled} onPlan={onPlan} map={map} />)}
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
export function RowSheet({ row, plan, edited, editable, onChange, onOpenChange, offReason, position, onGo, unsaved = 0, saveBlocked, saving = false, onSave, apiUrl = "", map = null }: {
  /** The API address the pictures of elements come from, and the page map the picker chooses from (null: the checklist has none, the sheet is as it was). */
  apiUrl?: string;
  map?: PageMap | null;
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
            <Found row={row} plan={plan} edited={edited} apiUrl={apiUrl} />
          </section>}
          {plan
            ? <Editor key={row.row_no} row={row} plan={plan} editable={editable} offReason={offReason} onPlan={(next) => onChange(row, next)} apiUrl={apiUrl} map={map} />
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
