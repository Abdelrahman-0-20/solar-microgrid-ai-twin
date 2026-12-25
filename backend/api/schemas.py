from pydantic import BaseModel

from backend.engine.engine import TimestepState
from backend.security.detectors import SecurityEvent

__all__ = ["TimestepState", "SecurityEvent", "StepResponse", "AttackStatusResponse"]


class StepResponse(BaseModel):
    state: TimestepState
    events: list[SecurityEvent]
    running: bool


class AttackStatusResponse(BaseModel):
    active: list[str]
