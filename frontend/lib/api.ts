export interface TimestepState {
  t_s: number;
  pv_kw: number;
  battery_kw: number;
  soc_pct: number;
  voltages_pu: Record<string, number>;
  line_loading_pct: Record<string, number>;
  losses_kw: number;
  solver_status: string;
}

export interface SecurityEvent {
  t_s: number;
  attack: string;
  invariant: string;
  severity: string;
  physical_value: number;
  observed_value: number;
}

export interface StepResponse {
  state: TimestepState;
  events: SecurityEvent[];
  running: boolean;
}

export interface Forecast {
  horizon_steps: number;
  pv_kw: number[];
  load_kw: number[];
  trained_on_steps: number;
  mae_pv_kw: number;
  mae_load_kw: number;
  pv_baseline_mae_kw: number;
  load_baseline_mae_kw: number;
}

export interface AttackStatusResponse {
  active: string[];
}

export interface WsMessage {
  state: TimestepState;
  events: SecurityEvent[];
}

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

async function post(path: string): Promise<StepResponse | AttackStatusResponse> {
  const res = await fetch(`${BASE}${path}`, { method: "POST" });
  if (!res.ok) throw new Error(`${path} failed: ${res.status}`);
  return res.json();
}

export async function simulateStep(): Promise<StepResponse> {
  return (await post("/simulate/step")) as StepResponse;
}
export async function simulateStart(): Promise<StepResponse> {
  return (await post("/simulate/start")) as StepResponse;
}
export async function simulatePause(): Promise<StepResponse> {
  return (await post("/simulate/pause")) as StepResponse;
}
export async function fetchState(): Promise<StepResponse | null> {
  const res = await fetch(`${BASE}/state`);
  if (!res.ok) return null;
  return (await res.json()) as StepResponse;
}
export async function fetchEvents(): Promise<SecurityEvent[]> {
  const res = await fetch(`${BASE}/events`);
  return (await res.json()) as SecurityEvent[];
}
export async function fetchForecast(): Promise<Forecast | null> {
  const res = await fetch(`${BASE}/forecast`);
  if (!res.ok) return null;
  return (await res.json()) as Forecast;
}
export async function startAttack(attack: string): Promise<AttackStatusResponse> {
  return (await post(`/attack/start?attack=${encodeURIComponent(attack)}`)) as AttackStatusResponse;
}
export async function stopAttack(attack: string): Promise<AttackStatusResponse> {
  return (await post(`/attack/stop?attack=${encodeURIComponent(attack)}`)) as AttackStatusResponse;
}

export function connectWs(onMessage: (msg: WsMessage) => void): () => void {
  let closed = false;
  let ws: WebSocket | null = null;
  let retry: ReturnType<typeof setTimeout> | null = null;
  const connect = () => {
    ws = new WebSocket(`${BASE.replace("http", "ws")}/ws`);
    ws.onmessage = (ev) => {
      try {
        onMessage(JSON.parse(ev.data) as WsMessage);
      } catch {
        /* ignore malformed frames */
      }
    };
    ws.onerror = () => ws?.close();
    ws.onclose = () => {
      if (!closed) retry = setTimeout(connect, 2000);
    };
  };
  connect();
  return () => {
    closed = true;
    if (retry) clearTimeout(retry);
    ws?.close();
  };
}
