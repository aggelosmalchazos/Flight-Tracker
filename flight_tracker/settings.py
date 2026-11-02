"""User preferences.

The customisability promised back in commit 02cce65: a home airport (which
unlocks every distance-from-home statistic), unit choice, globe appearance and
how arcs are coloured.
"""
import contextlib
import json
import os
import tempfile

UNITS = ("km", "mi")
GLOBE_TEXTURES = ("blue-marble", "night", "topology", "dark")
ARC_COLOR_MODES = ("frequency", "haul", "cabin", "airline", "manufacturer")
ARC_ANIMATIONS = ("off", "slow", "normal")

DEFAULTS = {
    "home_iata": "",
    "units": "km",
    "globe_texture": "blue-marble",
    "arc_color_mode": "frequency",
    # Great-circle distance understates the track actually flown (airways,
    # holding, weather avoidance). 1.0 reports the pure great circle; ~1.03
    # is a common allowance.
    "routing_factor": 1.0,
    "show_day_night": True,
    # Arcs animate a travelling dash, and each one draws itself in from its
    # origin on load. The original 3-second loop was busy with a dozen routes
    # on screen, so "slow" is the default and "normal" restores the old pace.
    "arc_animation": "slow",
}


def _coerce(data):
    settings = dict(DEFAULTS)
    for key, default in DEFAULTS.items():
        if key not in data:
            continue
        value = data[key]
        if isinstance(default, bool):
            settings[key] = bool(value)
        elif isinstance(default, float):
            with contextlib.suppress(TypeError, ValueError):
                settings[key] = max(1.0, min(1.25, float(value)))
        else:
            settings[key] = str(value or "")
    if settings["units"] not in UNITS:
        settings["units"] = DEFAULTS["units"]
    if settings["globe_texture"] not in GLOBE_TEXTURES:
        settings["globe_texture"] = DEFAULTS["globe_texture"]
    if settings["arc_color_mode"] not in ARC_COLOR_MODES:
        settings["arc_color_mode"] = DEFAULTS["arc_color_mode"]
    if settings["arc_animation"] not in ARC_ANIMATIONS:
        settings["arc_animation"] = DEFAULTS["arc_animation"]
    settings["home_iata"] = settings["home_iata"].strip().upper()[:4]
    return settings


class SettingsStore:
    def __init__(self, path):
        self.path = path

    def load(self):
        if not os.path.exists(self.path):
            return dict(DEFAULTS)
        try:
            with open(self.path, encoding="utf-8") as handle:
                return _coerce(json.load(handle))
        except (json.JSONDecodeError, OSError, AttributeError):
            return dict(DEFAULTS)

    def save(self, data):
        settings = _coerce({**self.load(), **(data or {})})
        directory = os.path.dirname(os.path.abspath(self.path)) or "."
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".settings-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(settings, handle, indent=2)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                with contextlib.suppress(OSError):
                    os.unlink(tmp)
        return settings
