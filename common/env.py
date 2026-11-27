"""Tiny .env loader (no extra library). Owner: C.

Usage:  from common.env import get_key;  key = get_key("GROQ_API_KEY")
"""
import os
from .config import ROOT

_loaded = False


def load_env(path=ROOT / ".env"):
    global _loaded
    if _loaded:
        return
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    _loaded = True


def get_key(name, required=True):
    load_env()
    val = os.environ.get(name, "")
    if required and not val:
        raise RuntimeError(f"{name} is not set. Copy .env.example to .env and fill it in.")
    return val
