import socket

from backend.engine.engine import SimulationEngine
from backend.grid.network import GridConfig, build_network
from backend.ot.client import ModbusTwinClient
from backend.ot.server import ModbusTwinServer
from backend.security.attacks import DosFloodAttack, Attack
from backend.security.attacks import MitmSpoofAttack, ReplayStaleAttack
from backend.security.detectors import Detector


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _Loop:
    """Engine + Modbus server/client + detector; optionally falsified by an attack."""

    def __init__(self, attack=None):
        self.config = GridConfig()
        self.engine = SimulationEngine(build_network(self.config), self.config)
        self.port = _free_port()
        self.server = ModbusTwinServer(port=self.port)
        self.server.start()
        self.attack = attack
        if attack is not None:
            if isinstance(attack, DosFloodAttack):
                attack.port = self.port
            attack.start()
            if isinstance(attack, DosFloodAttack):
                attack.wait_saturated()
        self.client = ModbusTwinClient(port=self.port)
        try:
            self.client.connect()
        except Exception:
            pass  # DoS may reject the client early; reads will be missed -> detector fires
        self.detector = Detector()
        self.events = []

    def run_steps(self, n):
        for _ in range(n):
            state = self.engine.step(dt=60.0)
            published = state
            if self.attack is not None and hasattr(self.attack, "falsify"):
                published = self.attack.falsify(state)
            self.server.update_state(published)
            try:
                observed = self.client.read_state()
            except Exception:
                observed = None
            self.events.extend(self.detector.observe(state, observed))

    def close(self):
        try:
            self.client.close()
        finally:
            self.server.stop()
            if self.attack is not None:
                self.attack.stop()


def test_mitm_spoof_detected():
    loop = _Loop(attack=MitmSpoofAttack())
    try:
        loop.run_steps(15)
    finally:
        loop.close()
    assert any(e.attack == "mitm_spoof" for e in loop.events)


def test_replay_stale_detected():
    loop = _Loop(attack=ReplayStaleAttack())
    try:
        loop.run_steps(15)
    finally:
        loop.close()
    assert any(e.attack == "replay_stale" for e in loop.events)


def test_dos_flood_detected():
    loop = _Loop(attack=DosFloodAttack())
    try:
        loop.run_steps(15)
    finally:
        loop.close()
    assert any(e.attack == "dos_flood" for e in loop.events)


def test_no_false_positives_on_nominal_run():
    loop = _Loop(attack=None)
    try:
        loop.run_steps(200)
    finally:
        loop.close()
    assert loop.events == []


def test_recovery_after_attack_stops():
    attack = MitmSpoofAttack()
    loop = _Loop(attack=attack)
    try:
        loop.run_steps(6)
        assert any(e.attack == "mitm_spoof" for e in loop.events)
        attack.stop()
        loop.attack = None
        marker = len(loop.events)
        loop.run_steps(3)
        assert loop.events[marker:] == []
    finally:
        loop.close()
