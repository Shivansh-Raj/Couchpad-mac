"""What the Mac is playing: title, artist and cover.

macOS has no public way to ask, and its private one only answers Apple's own programs. So /usr/bin/perl, which is
one, loads the small library in nowplaying.m. A macOS update could close this door: then read() just returns None.
"""
import base64
import hashlib
import json
import logging
import subprocess
import sys
import threading
from pathlib import Path

log = logging.getLogger("couchpad")
building = threading.Lock()
HERE = Path(__file__).resolve().parent
LOADER = ('use DynaLoader; my $l = DynaLoader::dl_load_file($ARGV[0], 0) or die; '
          'my $f = DynaLoader::dl_find_symbol($l, "now_playing") or die; DynaLoader::dl_install_xsub("main::np", $f); np();')


def library():
    if getattr(sys, "frozen", False):                    # inside Couchpad.app
        return Path(sys.executable).resolve().parent.parent / "Resources" / "nowplaying.dylib"
    return HERE / "build" / "nowplaying.dylib"


def build(out):
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["/usr/bin/clang", "-dynamiclib", "-fobjc-arc", "-O2", "-arch", "x86_64", "-arch", "arm64", "-arch", "arm64e",
                    "-mmacosx-version-min=11.0", "-framework", "Foundation", str(HERE / "nowplaying.m"), "-o", str(out)],
                   check=True, capture_output=True, timeout=60)


def parse(raw):
    """The library's JSON -> ({title, artist, playing, art}, cover bytes or None), or None if nothing is loaded."""
    d = json.loads(raw)
    title = str(d.get("Title") or "")[:200]
    if not title:
        return None
    try:
        art = base64.b64decode(d.get("Artwork") or "", validate=True) or None
    except ValueError:
        art = None
    if art and not art.startswith((b"\xff\xd8", b"\x89PNG")):
        art = None                                       # only pictures the phone page can show
    return {"title": title, "artist": str(d.get("Artist") or "")[:200], "playing": bool(d.get("PlaybackRate")),
            "art": hashlib.sha1(art).hexdigest()[:12] if art else ""}, art


def read():
    """-> the same as parse(), or None."""
    try:
        lib = library()
        with building:                                   # running from the source, the first time: compile it, once
            if not lib.exists():
                build(lib)
        r = subprocess.run(["/usr/bin/perl", "-e", LOADER, str(lib)], capture_output=True, timeout=5)
        return parse(r.stdout) if r.returncode == 0 else None
    except Exception as e:
        log.debug("now playing: %s", e)
        return None


if __name__ == "__main__":
    build(Path(sys.argv[1]))                             # used by build.sh
