import type { Activity } from "../run-api";

/** "complete" = the list was loaded once because the run is not live; nothing is polled. */
export type TimelineConnectionState = "connecting" | "live" | "polling" | "complete";

export function orderedActivities(events: Activity[]): Activity[] {
  return [...events].sort((left, right) => (
    left.occurred_at.localeCompare(right.occurred_at) || left.id.localeCompare(right.id)
  ));
}

export function timelineConnectionLabel(connection: TimelineConnectionState): string {
  if (connection === "complete") return "Saved activity";
  if (connection === "live") return "Live updates connected";
  if (connection === "polling") return "Reconnecting - polling fallback active";
  return "Connecting to live updates";
}

export function usesPollingFallback(live: boolean, eventSourceAvailable: boolean): boolean {
  return !live || !eventSourceAvailable;
}
