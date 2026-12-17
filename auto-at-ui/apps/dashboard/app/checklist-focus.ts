import { useRef } from "react";

/** The element that gets focus when a dialog closes: the one that had it before the dialog opened, else the fallback (the page heading). */
export function pickReturnTarget<T extends { isConnected: boolean }>(remembered: T | null, fallback: T | null): T | null {
  return remembered !== null && remembered.isConnected ? remembered : fallback;
}

/**
 * Radix returns focus only to a `DialogTrigger`; the dialogs of the checklist pages are controlled and have none, so focus would
 * drop to the document body. Spread the two handlers on `DialogContent` / `SheetContent` (call `onOpenAutoFocus` first inside
 * a handler of your own).
 */
export function useFocusReturn() {
  const from = useRef<HTMLElement | null>(null);
  return {
    onOpenAutoFocus: () => {
      const active = document.activeElement;
      from.current = active instanceof HTMLElement && active !== document.body ? active : null;
    },
    onCloseAutoFocus: (event: Event) => {
      event.preventDefault();
      const heading = document.querySelector<HTMLElement>("h1");
      const target = pickReturnTarget(from.current, heading);
      if (target === heading && heading && !heading.hasAttribute("tabindex")) heading.setAttribute("tabindex", "-1");
      target?.focus({ preventScroll: true });
      from.current = null;
    },
  };
}
