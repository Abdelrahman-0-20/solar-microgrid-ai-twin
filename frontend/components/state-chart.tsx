export interface ChartPoint {
  t: number;
  pv: number;
  soc: number;
  vag: number | null;
}

const W = 640;
const H = 220;
const PAD = 28;

function series(points: ChartPoint[], key: "pv" | "soc" | "vag", max: number): string {
  if (points.length < 2) return "";
  const maxT = Math.max(...points.map((p) => p.t));
  const minT = Math.min(...points.map((p) => p.t));
  const span = Math.max(1, maxT - minT);
  return points
    .map((p) => {
      const x = PAD + ((p.t - minT) / span) * (W - PAD * 2);
      const raw = key === "soc" ? p.soc : key === "pv" ? p.pv : (p.vag ?? 0);
      const y = H - PAD - (raw / max) * (H - PAD * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

function forecastLine(points: ChartPoint[], values: number[], max: number, fixedStep?: number): string {
  if (points.length < 2 || values.length === 0) return "";
  const xs = points.map((p, i) => {
    const span = Math.max(1, points[points.length - 1].t - points[0].t);
    return PAD + ((p.t - points[0].t) / span) * (W - PAD * 2);
  });
  const stepPx = fixedStep ?? (xs[xs.length - 1] - xs[xs.length - 2]);
  const pts = [{ x: xs[xs.length - 1], y: yOf(values[0] ?? 0, max) }];
  values.forEach((v, i) => pts.push({ x: xs[xs.length - 1] + stepPx * (i + 1), y: yOf(v, max) }));
  return pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
}

function yOf(raw: number, max: number) {
  return H - PAD - (raw / max) * (H - PAD * 2);
}

/** Live time-series: PV kW (emerald), SOC % (sky), voltage (amber) over streamed steps. */
export function StateChart({ points, forecast }: { points: ChartPoint[]; forecast?: { pv_kw: number[]; load_kw: number[] } | null }) {
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Live state time series" className="w-full">
      <line x1={PAD} y1={H - PAD} x2={W - PAD} y2={H - PAD} stroke="hsl(var(--border))" />
      <line x1={PAD} y1={PAD} x2={PAD} y2={H - PAD} stroke="hsl(var(--border))" />
      {points.length < 2 ? (
        <text x={W / 2} y={H / 2} textAnchor="middle" fill="hsl(var(--muted-foreground))" fontSize="13">
          Waiting for solver stream… start the simulation
        </text>
      ) : (
        <>
          <polyline fill="none" stroke="#34d399" strokeWidth="2" points={series(points, "pv", 120)} />
          <polyline fill="none" stroke="#38bdf8" strokeWidth="2" points={series(points, "soc", 100)} />
          <polyline fill="none" stroke="#fbbf24" strokeWidth="1.5" strokeDasharray="5 3" points={series(points, "vag", 1.2)} />
          {forecast && (
            <>
              <polyline fill="none" stroke="#34d399" strokeWidth="2" strokeDasharray="6 4" points={forecastLine(points, forecast.pv_kw, 120)} />
              <text x={W - 150} y="30" fill="#34d399" fontSize="10">- - PV forecast</text>
            </>
          )}
        </>
      )}
      <g fontSize="10" fill="hsl(var(--muted-foreground))">
        <text x={W - 150} y="16">— PV kW</text>
        <text x={W - 95} y="16">— SOC %</text>
        <text x={W - 40} y="16">- - V p.u.</text>
      </g>
    </svg>
  );
}
