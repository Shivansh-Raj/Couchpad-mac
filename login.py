"""Start at login, with a LaunchAgent. Only for Couchpad.app: from the source, macOS would ask Python for the permissions."""
import plistlib
import sys
from pathlib import Path

LABEL = "local.couchpad.mac"
PLIST = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"


def available():
    return bool(getattr(sys, "frozen", False))


def command():
    return [sys.executable, "--login"]


def enabled():
    """True or False, or None if it is not available."""
    return PLIST.exists() if available() else None


def set_enabled(on):
    if not available():
        return
    if on:
        PLIST.parent.mkdir(parents=True, exist_ok=True)
        with open(PLIST, "wb") as f:
            plistlib.dump({"Label": LABEL, "ProgramArguments": command(), "RunAtLoad": True, "ProcessType": "Interactive"}, f)
    else:
        PLIST.unlink(missing_ok=True)


def heal():
    """If Couchpad.app has been moved, start it from where it is now."""
    if enabled():
        with open(PLIST, "rb") as f:
            if plistlib.load(f).get("ProgramArguments") != command():
                set_enabled(True)
