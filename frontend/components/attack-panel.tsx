import { RainbowButton } from "@/components/ui/rainbow-button";
import { Button } from "@/components/ui/button";

interface AttackPanelProps {
  running: boolean;
  activeAttacks: string[];
  pending: boolean;
  onStart: () => void;
  onPause: () => void;
  onStep: () => void;
  onToggleAttack: (attack: string) => void;
}

const ATTACKS = [
  { id: "mitm_spoof", label: "MITM spoof" },
  { id: "replay_stale", label: "Replay stale" },
  { id: "dos_flood", label: "DoS flood" },
];

/** Simulation + attack controls. */
export function AttackPanel({ running, activeAttacks, pending, onStart, onPause, onStep, onToggleAttack }: AttackPanelProps) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {running ? (
          <Button variant="outline" onClick={onPause} disabled={pending}>
            Pause
          </Button>
        ) : (
          <RainbowButton onClick={onStart} disabled={pending}>
            Run
          </RainbowButton>
        )}
        <Button variant="outline" onClick={onStep} disabled={pending}>
          Step
        </Button>
        <span className="ml-auto text-xs text-muted-foreground" aria-live="polite">
          {running ? "● streaming" : "○ paused"}
        </span>
      </div>
      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">OT attacks (lab only)</p>
        <div className="flex flex-wrap gap-2">
          {ATTACKS.map((a) => {
            const active = activeAttacks.includes(a.id);
            return (
              <RainbowButton key={a.id} active={active} onClick={() => onToggleAttack(a.id)} disabled={pending}>
                {active ? "Stop " : "Start "}
                {a.label}
              </RainbowButton>
            );
          })}
        </div>
      </div>
    </div>
  );
}
