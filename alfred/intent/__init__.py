"""Intent Parser module for Alfred.

Classifies user intent from transcribed speech into structured action specifications.
"""

from .parser import IntentParser, ActionSpec, get_parser, reset_parser

__all__ = ["IntentParser", "ActionSpec", "get_parser", "reset_parser"]