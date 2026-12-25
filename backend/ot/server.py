import asyncio
import socket
import struct
import threading
import time

from pymodbus.server import StartAsyncTcpServer
from pymodbus.simulator import DataType, SimData, SimDevice

from backend.engine.engine import TimestepState


def _f32_regs(value: float) -> tuple[int, int]:
    hi, lo = struct.unpack(">HH", struct.pack(">f", value))
    return hi, lo


def state_to_registers(state: TimestepState) -> list[int]:
    v = state.voltages_pu or {}
    regs: list[int] = []
    regs.extend(_f32_regs(state.pv_kw))                      # 0-1
    regs.extend(_f32_regs(state.battery_kw))                 # 2-3
    regs.extend(_f32_regs(state.soc_pct))                    # 4-5
    regs.extend(_f32_regs(v.get("slack", 0.0)))              # 6-7
    regs.extend(_f32_regs(v.get("pv", 0.0)))                 # 8-9
    regs.extend(_f32_regs(v.get("battery", 0.0)))            # 10-11
    regs.extend(_f32_regs(v.get("load", 0.0)))               # 12-13
    regs.extend(_f32_regs(state.losses_kw))                  # 14-15
    regs.append(0 if state.solver_status == "converged" else 1)  # 16
    t = int(state.t_s)
    regs.append((t >> 16) & 0xFFFF)                           # 17
    regs.append(t & 0xFFFF)                                  # 18
    return regs


class ModbusTwinServer:
    HOLDING_COUNT = 19

    def __init__(self, host: str = "127.0.0.1", port: int = 5020, device_id: int = 1):
        self.host = host
        self.port = port
        self.device_id = device_id
        self._simdata = SimData(address=0, count=self.HOLDING_COUNT, values=[0] * self.HOLDING_COUNT, datatype=DataType.REGISTERS)
        self.context = SimDevice(id=device_id, simdata=self._simdata)
        self._thread = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=lambda: asyncio.run(
                StartAsyncTcpServer(context=self.context, address=(self.host, self.port))
            ),
            daemon=True,
        )
        self._thread.start()
        for _ in range(100):
            try:
                with socket.create_connection((self.host, self.port), timeout=0.2):
                    return
            except OSError:
                time.sleep(0.05)
        raise RuntimeError(f"Modbus server did not bind {self.host}:{self.port}")

    def update_state(self, state: TimestepState) -> None:
        # The server builds its own runtime copy of the SimDevice at startup;
        # live updates must go through the running SimCore.
        from pymodbus.server import ModbusBaseServer

        core = ModbusBaseServer.active_server.context
        loop = ModbusBaseServer.active_server.loop
        fut = asyncio.run_coroutine_threadsafe(
            core.async_setValues(self.device_id, 3, 0, state_to_registers(state)), loop
        )
        fut.result(timeout=5)

    def stop(self) -> None:
        from pymodbus.server import ServerStop

        try:
            ServerStop()
        except RuntimeError:
            pass
        if self._thread is not None:
            self._thread.join(timeout=10)
