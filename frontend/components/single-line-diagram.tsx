import type { TimestepState } from "@/lib/api";

function fmt(v: number, digits = 1) {
  return v.toFixed(digits);
}

/** SVG single-line diagram: slack hub feeding PV / battery / load buses. */
export function SingleLineDiagram({ state }: { state: TimestepState | null }) {
  const v = state?.voltages_pu ?? {};
  const pv = state ? fmt(state.pv_kw) : "—";
  const batt = state ? fmt(state.battery_kw) : "—";
  const soc = state ? fmt(state.soc_pct, 0) : "—";
  const load = state ? `${fmt(state.line_loading_pct["line_slack_load"] ?? 0)}%` : "—";
  const converged = !state || state.solver_status === "converged";

  return (
    <svg viewBox="0 0 640 360" role="img" aria-label="Microgrid single-line diagram" className="w-full">
      {/* slack hub */}
      <g>
        <circle cx="320" cy="90" r="34" fill="hsl(var(--card))" stroke="hsl(var(--ring))" strokeWidth="2" />
        <text x="320" y="86" textAnchor="middle" fill="hsl(var(--foreground))" fontSize="13" fontWeight="700">
          SLACK
        </text>
        <text x="320" y="104" textAnchor="middle" fill="hsl(var(--muted-foreground))" fontSize="11">
          {state ? `${fmt(v.slack ?? 0, 3)} p.u.` : "—"}
        </text>
      </g>
      {/* branches */}
      <line x1="320" y1="124" x2="120" y2="220" stroke="hsl(var(--border))" strokeWidth="3" />
      <line x1="320" y1="124" x2="320" y2="220" stroke="hsl(var(--border))" strokeWidth="3" />
      <line x1="320" y1="124" x2="520" y2="220" stroke="hsl(var(--border))" strokeWidth="3" />
      {[
        { x: 120, title: "PV", kpi: `${pv} kW`, sub: state ? `${fmt(v.pv ?? 0, 3)} p.u.` : "—" },
        { x: 320, title: "BATT", kpi: `${batt} kW`, sub: `SOC ${soc}%` },
        { x: 520, title: "LOAD", kpi: `${load} kW`, sub: state ? `${fmt(v.load ?? 0, 3)} p.u.` : "—" },
      ].map((b) => (
        <g key={b.title}>
          <rect x={b.x - 70} y="220" width="140" height="78" rx="10" fill="hsl(var(--card))" stroke="hsl(var(--border))" strokeWidth="1.5" />
          <text x={b.x} y="246" textAnchor="middle" fill="hsl(var(--foreground))" fontSize="14" fontWeight="700">
            {b.title}
          </text>
          <text x={b.x} y="268" textAnchor="middle" fill="hsl(var(--primary))" fontSize="13" fontWeight="600">
            {b.kpi}
          </text>
          <text x={b.x} y="286" textAnchor="middle" fill="hsl(var(--muted-foreground))" fontSize="11">
            {b.sub}
          </text>
        </g>
      ))}
      {!converged && (
        <text x="320" y="340" textAnchor="middle" fill="hsl(var(--destructive))" fontSize="13" fontWeight="700">
          SOLVER FAILED — voltages unavailable
        </text>
      )}
    </svg>
  );
}

