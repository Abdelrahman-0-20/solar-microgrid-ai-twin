import struct

from pymodbus.client import ModbusTcpClient


def _decode_f32(regs: list[int], i: int) -> float:
    return struct.unpack(">f", struct.pack(">HH", regs[i], regs[i + 1]))[0]


class ModbusTwinClient:
    COUNT = 19

    def __init__(self, host: str = "127.0.0.1", port: int = 5020, device_id: int = 1):
        self.host = host
        self.port = port
        self.device_id = device_id
        self.client = ModbusTcpClient(host, port=port)

    def connect(self) -> None:
        if not self.client.connect():
            raise ConnectionError(f"cannot connect to Modbus server {self.host}:{self.port}")

    def read_state(self) -> dict[str, float]:
        rr = self.client.read_holding_registers(0, count=self.COUNT, device_id=self.device_id)
        if rr.isError():
            raise RuntimeError(f"Modbus read failed: {rr}")
        regs = list(rr.registers)
        return {
            "pv_kw": _decode_f32(regs, 0),
            "battery_kw": _decode_f32(regs, 2),
            "soc_pct": _decode_f32(regs, 4),
            "v_slack_pu": _decode_f32(regs, 6),
            "v_pv_pu": _decode_f32(regs, 8),
            "v_battery_pu": _decode_f32(regs, 10),
            "v_load_pu": _decode_f32(regs, 12),
            "losses_kw": _decode_f32(regs, 14),
            "solver_status": float(regs[16]),
            "t_s": float((regs[17] << 16) | regs[18]),
        }

    def close(self) -> None:
        self.client.close()
