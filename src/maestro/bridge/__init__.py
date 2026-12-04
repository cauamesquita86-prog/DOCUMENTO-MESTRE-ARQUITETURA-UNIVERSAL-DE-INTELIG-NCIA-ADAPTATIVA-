"""AI_EXTERNAL_BRIDGE: ponte verificável MAESTRO ↔ API oficial da OpenAI (ver docs/AI_EXTERNAL_BRIDGE.md)."""

from .core import STATES, BridgeError, Challenge, Config, RunResult, connect_test, roundtrip_test, status

__all__ = ["STATES", "BridgeError", "Challenge", "Config", "RunResult", "connect_test", "roundtrip_test", "status"]
