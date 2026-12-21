"""Look up, capture and register mappings for the installed game."""
from tools.voyage_tools.mapping_capture import capture, fingerprint, resolve
from tools.voyage_tools.assets import validate_mapping
from .version import installed_version
from .registry import register

__all__ = ["capture", "fingerprint", "resolve", "validate_mapping", "installed_version", "register"]
