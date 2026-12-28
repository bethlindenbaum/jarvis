"""Explicit entry points. No implicit cloud authorization from a profile name."""
import argparse
from dataclasses import replace
import config

PROFILES = ("intelligence", "efficiency", "private")


def preferences(profile):
    if profile == "intelligence":
        return replace(config.ROUTING, priority="intelligence", casual_chat="codex",
                       ambiguous_provider="codex")
    if profile == "private":
        return replace(config.ROUTING, priority="privacy", cloud_chat="never")
    if profile in ("efficiency", None):
        return config.ROUTING
    raise ValueError("Unknown mode")

def startup(argv, *, interactive):
    """Piped commands keep legacy behavior unless a mode is explicitly selected."""
    parser = argparse.ArgumentParser(description="Wayne terminal assistant")
    parser.add_argument("--mode", choices=("local", "native", "desktop", "inventory", "launch", *PROFILES),
                        help="local starts the original terminal, private disables cloud connections")
    selected = parser.parse_args(argv).mode
    if selected is None:
        selected = config.STARTUP_MODE if interactive else "local"
    if selected not in ("local", "native", "desktop", "inventory", "launch", *PROFILES):
        parser.error("Invalid STARTUP_MODE in config.py")
    return selected
