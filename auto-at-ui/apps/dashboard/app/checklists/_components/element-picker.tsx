"use client";
import { useState } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Hint } from "../../components/agent-ui";
import { EmptyState } from "../../components/states";
import { StatusBadge } from "../../components/status-badge";
import { cropWords, pickerWords, viewports } from "../../checklist-review-model";
import { elementScreens, pickerCandidates } from "../../checklist-scan-model";
import type { PageMap, ScanElement, TargetRef } from "../../checklist-types";
import { ElementCrop } from "./element-crop";

/** "Footer, desktop and mobile": the part of the page and the screens the element is on. */
const placeOf = (element: ScanElement): string => pickerWords.place(element.region ?? null, elementScreens(element));

function Choice({ apiUrl, element, rowNo, name, checked, best, disabled, onPick }: { apiUrl: string; element: ScanElement; rowNo: number; name: string; checked: boolean; best: boolean; disabled: boolean; onPick: () => void }) {
  const screens = elementScreens(element);
  const only = screens.length === 1 ? screens[0] : null;
  const id = `${name}-${element.id}`;
  return <li className={`min-w-0 space-y-2 rounded-lg border p-3 ${checked ? "border-primary bg-accent/40" : ""}`} data-testid={`choice-${element.id}`}>
    <div className="flex flex-wrap items-start gap-x-2 gap-y-1">
      <input id={id} type="radio" name={name} value={element.id} checked={checked} disabled={disabled} onChange={onPick} className="mt-1 size-4 shrink-0 accent-primary" />
      <label htmlFor={id} className="min-w-0 flex-1 text-sm">
        <span className="block font-medium [overflow-wrap:anywhere]">{cropWords.element(element.role, element.name)}</span>
        <span className="block text-xs text-muted-foreground">{placeOf(element)}</span>
      </label>
      <span className="flex flex-wrap gap-1">
        {best && <StatusBadge status="best guess" tone="success" className="normal-case">{pickerWords.bestGuess}</StatusBadge>}
        {only && <StatusBadge status="only on one screen" tone="neutral" className="normal-case">{cropWords.onlyOn(only)}</StatusBadge>}
      </span>
    </div>
    <div className="flex flex-wrap gap-2">
      {viewports.map((view) => {
        const crop = element.crop[view] ?? null;
        return <ElementCrop key={view} apiUrl={apiUrl} crop={crop} role={element.role} name={element.name} view={view} rowNo={rowNo} size="picker" note={element.screens[view]?.present ? "no_picture" : "not_on"} />;
      })}
    </div>
  </li>;
}

/**
 * Pick the element of the page map this element of a row means. A native radio group (arrow keys move, Space picks, Tab leaves the group)
 * with the candidates first (`pickerCandidates`) and a search box for the rest. Picking calls `onPick`; nothing is sent from here.
 * `disabled` (the row is locked) shows only the element chosen now, with its pictures, and changes nothing.
 */
export function ElementPicker({ apiUrl, map, target, anchor, claudePick, rowNo, index, many, disabled, groupId, onPick }: {
  apiUrl: string;
  map: PageMap;
  target: TargetRef | null;
  /** The same element in the saved plan: the list of candidates is built around it, so it keeps its order while the person chooses. */
  anchor: TargetRef | null;
  /** The element in the saved plan (`anchor`) is the one Claude chose (the plan was not changed by a person), so it is labelled "best guess". */
  claudePick: boolean;
  rowNo: number;
  index: number;
  many: boolean;
  disabled: boolean;
  groupId: string;
  onPick: (element: ScanElement) => void;
}) {
  const [query, setQuery] = useState("");
  const current = target?.element ? map.elements.find((element) => element.id === target.element) : undefined;
  const searching = query.trim() !== "";
  // The list is built around the element of the SAVED plan, so choosing one does not reorder it under the person's keys; a pick not in it yet is added at the end.
  const offered = pickerCandidates(map, anchor, query);
  if (!searching && current && !offered.some((element) => element.id === current.id)) offered.push(current);
  const shown = disabled ? (current ? [current] : []) : offered;
  const legend = many ? pickerWords.legendMany(index + 1) : pickerWords.legend;
  return <fieldset className="min-w-0 space-y-2" data-testid={`picker-${index + 1}`}>
    <legend className="mb-1 text-sm font-medium">{legend}</legend>
    {disabled ? <Hint className="text-xs">{pickerWords.readOnly}</Hint> : <Hint className="text-xs">{pickerWords.hint}</Hint>}
    {target?.element && !current && <p className="text-sm text-muted-foreground" role="status">{pickerWords.currentGone}</p>}
    {shown.length > 0
      ? <ul className="min-w-0 space-y-2">
        {shown.map((element) => <Choice key={element.id} apiUrl={apiUrl} element={element} rowNo={rowNo} name={`${groupId}-pick`} checked={target?.element === element.id} best={claudePick && !searching && anchor?.element === element.id} disabled={disabled} onPick={() => onPick(element)} />)}
      </ul>
      : !searching && <EmptyState title={pickerWords.emptyTitle} className="py-4">{pickerWords.emptyText}</EmptyState>}
    {!disabled && <div className="min-w-0 space-y-1.5">
      <Label htmlFor={`${groupId}-search`} className="text-sm">{pickerWords.searchLabel}</Label>
      <Input id={`${groupId}-search`} type="search" placeholder={pickerWords.searchPlaceholder} value={query} onChange={(event) => setQuery(event.target.value)} />
      {searching && shown.length === 0 && <p className="text-sm text-muted-foreground" role="status">{pickerWords.noMatch(query.trim())}</p>}
    </div>}
  </fieldset>;
}
