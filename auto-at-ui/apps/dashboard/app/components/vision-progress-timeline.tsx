"use client";

import { useEffect, useRef, useState } from "react";

import { listVisionProgress, visionProgressStreamUrl } from "../generation-api";
import type { VisionProgressActivity } from "../generation-types";
import { Code, Notice } from "./agent-ui";
import { Section } from "./section";
import { StatusBadge } from "./status-badge";
import {
  latestVisionProgress, orderedVisionProgress, parseVisionProgress, visionConnectionLabel, visionDurationLabel, visionOriginDetail, visionProgressLabel, visionProgressMetrics,
  type VisionProgressConnection,
} from "./vision-progress-timeline-model";
import { visionFailureMessage } from "./vision-provider-model";

function resumeAfter(items: VisionProgressActivity[]): string | undefined {
  const newest = Math.max(...items.map((item) => Date.parse(item.occurred_at)).filter(Number.isFinite));
  return Number.isFinite(newest) ? new Date(newest - 10_000).toISOString() : undefined;
}

export function VisionProgressTimeline({ apiUrl, sessionId, live, failureReason, onActivity, onProgress }: {
  apiUrl: string;
  sessionId: string;
  live: boolean;
  /** Already-computed reason the session failed; empty or undefined shows no line. */
  failureReason?: string;
  onActivity: () => void;
  onProgress?: (item: VisionProgressActivity | null) => void;
}) {
  const [items, setItems] = useState<VisionProgressActivity[]>([]);
  const [connection, setConnection] = useState<VisionProgressConnection>("connecting");
  const [error, setError] = useState("");
  const itemsRef = useRef<VisionProgressActivity[]>([]);
  itemsRef.current = items;
  const log = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const onActivityRef = useRef(onActivity);
  onActivityRef.current = onActivity;
  const onProgressRef = useRef(onProgress);
  onProgressRef.current = onProgress;

  useEffect(() => {
    let disposed = false;
    let timer: number | undefined;
    // After the first load only the tail is asked for: newest known row minus a 10 s overlap (rows are merged by id).
    const refresh = () => listVisionProgress(apiUrl, sessionId, resumeAfter(itemsRef.current)).then((events) => {
      if (!disposed) {
        setItems((current) => orderedVisionProgress([...current, ...events]));
        setError("");
        onActivityRef.current();
      }
    }).catch(() => { if (!disposed) setError("Progress history is unavailable. Retrying while the session is running."); });
    const polling = () => {
      setConnection("polling");
      timer = window.setInterval(refresh, 5_000);
    };
    refresh();
    if (!live) {
      setConnection("complete");
      return () => { disposed = true; };
    }
    if (typeof EventSource === "undefined") {
      polling();
      return () => { disposed = true; if (timer) window.clearInterval(timer); };
    }
    const source = new EventSource(visionProgressStreamUrl(apiUrl, sessionId), { withCredentials: true });
    source.onopen = () => { if (!disposed) setConnection("live"); };
    source.addEventListener("activity", (message) => {
      try {
        const event = parseVisionProgress(JSON.parse(message.data));
        if (event && !disposed) {
          setItems((current) => orderedVisionProgress([...current, event]));
          onActivityRef.current();
        }
      } catch {
        // Malformed server data is ignored; it cannot be treated as an action payload.
      }
    });
    source.onerror = () => {
      source.close();
      if (!disposed && timer === undefined) polling();
    };
    return () => { disposed = true; source.close(); if (timer) window.clearInterval(timer); };
  }, [apiUrl, live, sessionId]);

  useEffect(() => { if (log.current && follow.current) log.current.scrollTop = log.current.scrollHeight; }, [items]);
  useEffect(() => { onProgressRef.current?.(latestVisionProgress(items)); }, [items]);

  return <Section aria-label="Advisory session progress" title="Advisory session progress" description={<span aria-live="polite">{visionConnectionLabel(connection)}</span>} contentClassName="grid gap-3">
    {error && <Notice tone="warning" role="status">{error}</Notice>}
    {failureReason && <Notice tone="danger" role="status">{failureReason}</Notice>}
    <div ref={log} role="log" aria-live="polite" className="max-h-96 overflow-y-auto rounded-lg border bg-muted/20 p-3 scrollbar-thin" onScroll={() => { const node = log.current; if (node) follow.current = node.scrollHeight - node.scrollTop - node.clientHeight < 40; }}>
      {items.length ? <ol className="grid gap-3">{items.map((item) => <li key={item.id} className="grid gap-1 border-l-2 pl-3 text-sm"><span className="flex flex-wrap items-center gap-2"><StatusBadge status={item.status} /> <span className="font-medium">{visionProgressLabel(item.stage)}</span></span><small className="block text-xs text-muted-foreground">{item.safe_summary} / {new Date(item.occurred_at).toLocaleTimeString()}</small>{visionProgressMetrics(item) && <small className="block text-xs text-muted-foreground">{visionProgressMetrics(item)}</small>}{visionDurationLabel(item) && <small className="block text-xs text-muted-foreground">{visionDurationLabel(item)}</small>}{originDetail(item)}{typeof item.metadata.reason_code === "string" && <small className="block text-xs text-muted-foreground">{visionFailureMessage(item.metadata.reason_code) ?? item.metadata.reason_code.replaceAll("_", " ")}</small>}</li>)}</ol> : <p className="text-sm text-muted-foreground">{live ? "Waiting for safe advisory progress." : "No progress events were saved for this session."}</p>}
    </div>
  </Section>;
}

function originDetail(item: VisionProgressActivity) {
  const detail = visionOriginDetail(item);
  return detail && <small className="block text-xs text-muted-foreground">{detail.host && <Code>{detail.host}</Code>}{detail.text}</small>;
}
