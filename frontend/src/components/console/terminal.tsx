"use client";

import { useEffect, useRef } from "react";
import { cn } from "@/lib/utils";

export interface TerminalLine {
  ts?: string;
  level?: string; // info | warn | error | ok
  message: string;
}

const LEVEL_STYLE: Record<string, string> = {
  info: "text-info",
  ok: "text-success",
  warn: "text-warning",
  error: "text-danger",
};

/** Agent-console style log pane (PentAGI / ARTEX "terminal" tab). */
export function Terminal({
  lines,
  title = "agent.log",
  live = false,
  className,
  maxHeight = "20rem",
}: {
  lines: TerminalLine[];
  title?: string;
  live?: boolean;
  className?: string;
  maxHeight?: string;
}) {
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [lines.length]);

  return (
    <div className={cn("overflow-hidden rounded-xl border", className)}>
      <div className="flex items-center justify-between border-b bg-card/80 px-3 py-2">
        <div className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-danger/70" />
          <span className="h-2.5 w-2.5 rounded-full bg-warning/70" />
          <span className="h-2.5 w-2.5 rounded-full bg-success/70" />
          <span className="ml-2 font-mono text-xs text-muted-foreground">{title}</span>
        </div>
        {live && (
          <span className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-info">
            <span className="live-dot h-1.5 w-1.5 rounded-full bg-info" /> live
          </span>
        )}
      </div>
      <div className="terminal scanline overflow-y-auto p-3 text-xs leading-relaxed" style={{ maxHeight }}>
        {lines.length === 0 && <div className="text-muted-foreground">$ waiting for output…</div>}
        {lines.map((line, i) => (
          <div key={i} className="flex gap-2">
            <span className="shrink-0 select-none text-muted-foreground/60">
              {line.ts ? new Date(line.ts).toLocaleTimeString([], { hour12: false }) : "--:--:--"}
            </span>
            <span className={cn("shrink-0 select-none", LEVEL_STYLE[line.level ?? "info"])}>
              {line.level === "error" ? "✗" : line.level === "warn" ? "!" : line.level === "ok" ? "✓" : "›"}
            </span>
            <span className={cn("whitespace-pre-wrap break-words", line.level === "error" && "text-danger")}>
              {line.message}
            </span>
          </div>
        ))}
        {live && <div className="mt-1 text-info">▍</div>}
        <div ref={bottom} />
      </div>
    </div>
  );
}
