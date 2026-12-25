import type { SecurityEvent } from "@/lib/api";
import { cn } from "@/lib/utils";

/** Security event log with severity badges. */
export function EventLog({ events }: { events: SecurityEvent[] }) {
  if (events.length === 0) {
    return <p className="text-sm text-muted-foreground">No security events yet. Start an attack and watch the detector fire.</p>;
  }
  return (
    <ul className="max-h-64 space-y-2 overflow-y-auto pr-1">
      {[...events].reverse().map((e, i) => (
        <li key={`${e.t_s}-${i}`} className="flex items-start gap-2 rounded-md border border-border bg-card px-3 py-2 text-sm">
          <span
            className={cn(
              "mt-0.5 inline-block rounded-full px-2 py-0.5 text-xs font-semibold",
              e.severity === "high" ? "bg-red-500/20 text-red-300" : "bg-amber-500/20 text-amber-300",
            )}
          >
            {e.severity}
          </span>
          <div className="min-w-0">
            <p className="truncate font-medium">
              {e.attack} · {e.invariant}
            </p>
            <p className="text-xs text-muted-foreground">
              t={Math.round(e.t_s)}s · physical {e.physical_value.toFixed(1)} vs observed {e.observed_value.toFixed(1)}
            </p>
          </div>
        </li>
      ))}
    </ul>
  );
}
