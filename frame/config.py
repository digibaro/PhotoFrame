"""Reads config.toml and .env."""
import os
import tomllib
from pathlib import Path

from .memory import OPTIONS

BASE = Path(__file__).resolve().parent.parent  # the folder of the project


def load_config(path=None):
    """The settings: those of config.example.toml, with the ones of config.toml over them."""
    cfg = tomllib.loads((BASE / "config.example.toml").read_text())
    path = Path(path) if path else BASE / "config.toml"
    if path.exists():
        for key, value in tomllib.loads(path.read_text()).items():
            if isinstance(value, dict):
                cfg.setdefault(key, {}).update(value)
            else:
                cfg[key] = value
    cfg["data"] = str(BASE / "data")
    cfg["change_seconds"] = {screen: seconds(minutes) for screen, minutes in cfg["change_minutes"].items()}
    cfg["seconds_per_picture"] = max(5, int(cfg["seconds_per_picture"]))
    # Each once, and only those that exist. The status is opened from the settings
    screens = [s for s in dict.fromkeys(cfg["screens"]) if s in OPTIONS["view"] and s != "status"]
    cfg["screens"] = screens if "photos" in screens else ["photos", *screens]
    return cfg


def seconds(minutes):
    """0 stays 0: that means never."""
    return max(6, round(float(minutes) * 60)) if float(minutes) > 0 else 0


def load_env():
    """The passwords and tokens from .env; those in the environment go first."""
    env, path = {}, BASE / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip()
    env.update({k: v for k, v in os.environ.items() if k.startswith("FRAME_")})
    return env
