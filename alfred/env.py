"""Backward-compatibility shim for alfred.env imports."""
from .config.env import load_env

__all__ = ["load_env"]