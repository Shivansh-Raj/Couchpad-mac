"""Turns the shortcuts the phone sends (written for Windows) into what a Mac expects.

The phone page is shared with Couchpad for Windows, and one phone can control both kinds of computer,
so the page always speaks Windows and each computer translates.
"""
NAMED = {"enter", "tab", "space", "backspace", "esc", "delete", "home", "end", "pgup", "pgdn", "left", "right", "up", "down",
         "vol_up", "vol_down", "mute", "play_pause", "next", "prev", "ctrl", "alt", "shift", "win", "cmd", "opt",
         *(f"f{i}" for i in range(1, 13))}

# combination -> keys to press, or an action ("!name") that server.py carries out
COMBOS = {
    "alt+tab": "!previous_app",
    "win+tab": "!mission_control",
    "win+d": "!show_desktop",
    "win+e": "!finder",
    "win+i": "!settings",
    "win+s": "cmd+space",
    "win": "cmd+space",
    "win+shift+s": "cmd+shift+5",
    "ctrl+win+left": "ctrl+left",
    "ctrl+win+right": "ctrl+right",
    "alt+left": "cmd+[",
    "alt+right": "cmd+]",
    "alt+up": "cmd+up",
    "alt+f4": "cmd+w",
    "f5": "cmd+r",
}
# the same button means something else in these apps
PER_APP = {
    "Microsoft PowerPoint": {"f5": "cmd+shift+enter"},
    "Keynote": {"f5": "opt+cmd+p"},
    "Finder": {"f2": "enter"},
    "VLC": {"f": "cmd+f"},
    "QuickTime Player": {"f": "ctrl+cmd+f"},
    "TV": {"f": "ctrl+cmd+f"},
}
MODS = {"ctrl": "cmd", "alt": "opt", "win": "cmd"}


def valid(keys):
    return isinstance(keys, list) and 0 < len(keys) <= 5 and all(
        isinstance(k, str) and (k in NAMED or (len(k) == 1 and k.isprintable())) for k in keys)


def translate(keys, app=""):
    """["ctrl", "c"] -> ["cmd", "c"]; ["win", "d"] -> "!show_desktop"."""
    if not valid(keys):
        raise ValueError(f"invalid shortcut: {keys!r}")
    name = "+".join(keys)
    hit = PER_APP.get(app, {}).get(name) or COMBOS.get(name)
    if hit:
        return hit if hit.startswith("!") else hit.split("+")
    return [MODS.get(k, k) for k in keys]
