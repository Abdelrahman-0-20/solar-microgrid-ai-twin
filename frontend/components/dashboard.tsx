"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AttackPanel } from "@/components/attack-panel";
import { EventLog } from "@/components/event-log";
import { SingleLineDiagram } from "@/components/single-line-diagram";
import { StateChart, type ChartPoint } from "@/components/state-chart";
import { BlurFade } from "@/components/ui/blur-fade";
import { FlickeringGrid } from "@/components/ui/flickering-grid";
import {
  connectWs,
  fetchEvents,
  fetchForecast,
  simulatePause,
  simulateStart,
  simulateStep,
  startAttack,
  stopAttack,
  type SecurityEvent,
  type StepResponse,
  type TimestepState,
} from "@/lib/api";

const MAX_POINTS = 120;
const MAX_EVENTS = 50;

function Panel({ title, children, delay }: { title: string; children: React.ReactNode; delay: number }) {
  return (
    <BlurFade delay={delay}>
      <section aria-label={title} className="rounded-xl border border-border bg-card/80 p-4 shadow-lg backdrop-blur">
        <h2 className="mb-3 text-sm font-semibold tracking-wide text-muted-foreground">{title}</h2>
        {children}
      </section>
    </BlurFade>
  );
}

export function Dashboard() {
  const [state, setState] = useState<TimestepState | null>(null);
  const [events, setEvents] = useState<SecurityEvent[]>([]);
  const [points, setPoints] = useState<ChartPoint[]>([]);
  const [running, setRunning] = useState(false);
  const [activeAttacks, setActiveAttacks] = useState<string[]>([]);
  const [forecast, setForecast] = useState<import("@/lib/api").Forecast | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mounted = useRef(true);

  const apply = useCallback((resp: StepResponse) => {
    if (!mounted.current) return;
    setState(resp.state);
    setRunning(resp.running);
    if (resp.events.length) setEvents((e) => [...e, ...resp.events].slice(-MAX_EVENTS));
    setPoints((p) =>
      [
        ...p,
        { t: resp.state.t_s, pv: resp.state.pv_kw, soc: resp.state.soc_pct, vag: resp.state.voltages_pu?.pv ?? null },
      ].slice(-MAX_POINTS),
    );
  }, []);

  useEffect(() => {
    mounted.current = true;
    const disconnect = connectWs((msg) =>
      apply({ state: msg.state, events: msg.events, running: true }),
    );
    fetchEvents().then((evts) => mounted.current && setEvents(evts.slice(-MAX_EVENTS))).catch(() => {});
    const poll = setInterval(() => {
      fetchForecast().then((fc) => mounted.current && fc && setForecast(fc)).catch(() => {});
    }, 5000);
    return () => {
      clearInterval(poll);
      mounted.current = false;
      disconnect();
    };
  }, [apply]);

  const guard = async (fn: () => Promise<StepResponse | { active: string[] }>) => {
    setPending(true);
    setError(null);
    try {
      const res = await fn();
      if ("active" in res) setActiveAttacks(res.active);
      else apply(res);
    } catch (e) {
      // Generic UI text (no backend internals leak); details stay in the console.
      console.error("dashboard request failed", e);
      setError("Request failed — is the backend running on :8000?");
    } finally {
      setPending(false);
    }
  };

  const toggleAttack = (attack: string) => {
    const active = activeAttacks.includes(attack);
    void guard(() => (active ? stopAttack(attack) : startAttack(attack)));
  };

  const divergence = events.length > 0;

  return (
    <main className="relative min-h-screen">
      <FlickeringGrid />
      <div className="relative mx-auto max-w-6xl space-y-4 p-4 sm:p-6">
        <BlurFade delay={0}>
          <header className="flex flex-wrap items-center gap-3">
            <div>
              <h1 className="text-2xl font-bold sm:text-3xl">Microgrid Digital Twin</h1>
              <p className="text-sm text-muted-foreground">
                pandapower physics · Modbus OT lab · live Magic UI dashboard
              </p>
            </div>
            <span
              className={
                divergence
                  ? "ml-auto rounded-full bg-red-500/20 px-3 py-1 text-xs font-semibold text-red-300"
                  : "ml-auto rounded-full bg-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-300"
              }
              aria-live="polite"
            >
              {divergence ? "Twin diverges from physics" : "Twin in sync"}
            </span>
          </header>
        </BlurFade>

        {error && (
          <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">
            Backend unreachable or request failed: {error}. Is uvicorn running on :8000?
          </p>
        )}

        <Panel title="Controls" delay={0.1}>
          <AttackPanel
            running={running}
            activeAttacks={activeAttacks}
            pending={pending}
            onStart={() => void guard(simulateStart)}
            onPause={() => void guard(simulatePause)}
            onStep={() => void guard(simulateStep)}
            onToggleAttack={toggleAttack}
          />
        </Panel>

        <div className="grid gap-4 lg:grid-cols-2">
          <Panel title="Single-line diagram" delay={0.2}>
            <SingleLineDiagram state={state} />
          </Panel>
          <Panel title="Live state" delay={0.3}>
            <StateChart points={points} forecast={forecast} />
          </Panel>
        </div>

        <Panel title="Security events" delay={0.4}>
          <EventLog events={events} />
        </Panel>
      </div>
    </main>
  );
}
