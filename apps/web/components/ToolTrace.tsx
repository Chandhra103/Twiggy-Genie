"use client";

import { useState } from "react";
import {
  Activity,
  CheckCircle2,
  ChevronDown,
  Loader2,
  XCircle,
} from "lucide-react";
import type { TraceEntry } from "./types";

export default function ToolTrace({ entries }: { entries: TraceEntry[] }) {
  const [open, setOpen] = useState(true);
  const [expanded, setExpanded] = useState<number | null>(null);

  if (entries.length === 0) return null;

  const okCount = entries.filter((e) => e.resultText !== undefined && !e.isError).length;

  return (
    <section
      aria-label="Tool call trace"
      className="mx-3 mb-2 rounded-xl border border-orange-100 bg-white shadow-sm dark:border-stone-800 dark:bg-stone-900"
    >
      <button
        type="button"
        className="flex min-h-[44px] w-full items-center gap-2 rounded-xl px-3 py-2 text-left"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <Activity className="h-4 w-4 text-orange-600" aria-hidden />
        <span className="text-sm font-semibold text-stone-800 dark:text-stone-100">
          Tool calls
        </span>
        <span className="rounded-full bg-orange-100 px-2 py-0.5 text-xs font-semibold text-orange-800 dark:bg-orange-900/60 dark:text-orange-100">
          {entries.length}
        </span>
        <span className="text-xs text-stone-400">{okCount} ok</span>
        <ChevronDown
          className={`ml-auto h-4 w-4 text-stone-500 transition-transform ${open ? "rotate-180" : ""}`}
          aria-hidden
        />
      </button>
      {open && (
        <ul className="max-h-64 space-y-1.5 overflow-y-auto px-3 pb-3">
          {entries.map((e) => {
            const isOpen = expanded === e.id;
            const running = e.resultText === undefined;
            return (
              <li
                key={e.id}
                className="rounded-lg bg-stone-50 px-2.5 py-1.5 dark:bg-stone-800/70"
              >
                <button
                  type="button"
                  className="flex min-h-[44px] w-full items-center gap-2 text-left"
                  aria-expanded={isOpen}
                  aria-label={`${e.name} call details`}
                  onClick={() => setExpanded(isOpen ? null : e.id)}
                >
                  {running ? (
                    <Loader2 className="h-4 w-4 shrink-0 animate-spin text-orange-600" aria-hidden />
                  ) : e.isError ? (
                    <XCircle className="h-4 w-4 shrink-0 text-red-600" aria-hidden />
                  ) : (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-green-600" aria-hidden />
                  )}
                  <span className="truncate font-mono text-xs font-semibold text-stone-800 dark:text-stone-100">
                    {e.name}
                  </span>
                  <span className="truncate text-xs text-stone-500 dark:text-stone-400">
                    {running ? "running…" : e.isError ? "failed — tap for details" : "tap for details"}
                  </span>
                </button>
                {isOpen && (
                  <div className="pb-1.5 pl-6 text-xs">
                    <p className="font-mono text-stone-500 dark:text-stone-400">
                      args: {e.argsText || "{}"}
                    </p>
                    {e.resultText !== undefined && (
                      <p
                        className={`mt-1 break-words font-mono ${
                          e.isError ? "text-red-600 dark:text-red-400" : "text-green-700 dark:text-green-300"
                        }`}
                      >
                        {e.isError ? "error: " : "result: "}
                        {e.resultText}
                      </p>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
