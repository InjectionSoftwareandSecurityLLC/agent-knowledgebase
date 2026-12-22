"""Optional LiveKit voice worker for the KB Harness.

The shipping voice stays local macOS `say`; this worker is opt-in and is not
imported by the harness server.
"""
from .config import Config, ConfigError, config_status, load_config
from .routing import route_model

__all__ = ["Config", "ConfigError", "config_status", "load_config", "route_model"]
