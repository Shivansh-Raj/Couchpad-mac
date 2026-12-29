"""Everything that touches macOS: mouse, keyboard, apps, windows, volume, power and permissions."""
import ctypes
import io
import itertools
import logging
import os
import subprocess
import threading
import time

import objc
import Quartz as Q
import ApplicationServices as AS
from AppKit import (NSURL, NSBitmapImageRep, NSCompositingOperationCopy, NSDeviceRGBColorSpace, NSEvent,
                    NSGraphicsContext, NSScreen, NSWorkspace)
from Foundation import NSMakeRect

log = logging.getLogger("couchpad")

# ---------------------------------------------------------------- permissions

SETTINGS_PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
SCREEN_PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"


def can_see():
    """True if macOS lets this process capture other apps' windows (Screen Recording)."""
    return bool(Q.CGPreflightScreenCaptureAccess())


def can_control():
    """True if macOS lets this process move the mouse, type and read windows (Accessibility)."""
    return bool(AS.AXIsProcessTrusted())


def ask_permissions():
    """Shows the macOS prompts for whatever is missing. -> (accessibility, screen recording)"""
    control = bool(AS.AXIsProcessTrustedWithOptions({AS.kAXTrustedCheckOptionPrompt: True}))
    screen = can_see() or bool(Q.CGRequestScreenCaptureAccess())
    return control, screen


# ---------------------------------------------------------------- keyboard

CMD, SHIFT, OPT, CTRL = Q.kCGEventFlagMaskCommand, Q.kCGEventFlagMaskShift, Q.kCGEventFlagMaskAlternate, Q.kCGEventFlagMaskControl
MODS = {"cmd": (55, CMD), "shift": (56, SHIFT), "opt": (58, OPT), "ctrl": (59, CTRL)}
FN, PAD = Q.kCGEventFlagMaskSecondaryFn, Q.kCGEventFlagMaskNumericPad
# name -> (virtual key code, flags a real keyboard adds to it; Ctrl+arrows do nothing without them)
SPECIAL = {
    "enter": (36, 0), "tab": (48, 0), "space": (49, 0), "backspace": (51, 0), "esc": (53, 0),
    "delete": (117, FN), "home": (115, FN), "end": (119, FN), "pgup": (116, FN), "pgdn": (121, FN),
    "left": (123, FN | PAD), "right": (124, FN | PAD), "down": (125, FN | PAD), "up": (126, FN | PAD),
    **{f"f{i + 1}": (c, FN) for i, c in enumerate((122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111))},
}
MEDIA = {"vol_up": 0, "vol_down": 1, "mute": 7, "play_pause": 16, "next": 17, "prev": 18}
ANSI = {c: i for i, c in enumerate("asdfghzxcv\0bqweryt123465=97-80]ou[ip\0lj'k;\\,/nm.") if c != "\0"}
ANSI["`"] = 50


def layout_map():
    """{character: (key code, needs shift)} for the current keyboard layout. Call it from the main thread."""
    out = {c: (k, False) for c, k in ANSI.items()}
    try:
        carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        vp = ctypes.c_void_p
        carbon.TISCopyCurrentKeyboardLayoutInputSource.restype = vp
        carbon.TISGetInputSourceProperty.restype = vp
        carbon.TISGetInputSourceProperty.argtypes = [vp, vp]
        cf.CFDataGetBytePtr.restype = vp
        cf.CFDataGetBytePtr.argtypes = [vp]
        cf.CFRelease.argtypes = [vp]
        carbon.UCKeyTranslate.argtypes = [vp, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                                          ctypes.POINTER(ctypes.c_uint32), ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                                          ctypes.POINTER(ctypes.c_uint16)]
        src = carbon.TISCopyCurrentKeyboardLayoutInputSource()
        data = carbon.TISGetInputSourceProperty(src, vp.in_dll(carbon, "kTISPropertyUnicodeKeyLayoutData"))
        if data:
            ptr, kind, found = cf.CFDataGetBytePtr(data), carbon.LMGetKbdType(), {}
            for shift in (False, True):
                for code in range(51):
                    dead, n, buf = ctypes.c_uint32(0), ctypes.c_ulong(0), (ctypes.c_uint16 * 4)()
                    err = carbon.UCKeyTranslate(ptr, code, 3, 2 if shift else 0, kind, 1,     # 3: display, 1: no dead keys
                                                ctypes.byref(dead), 4, ctypes.byref(n), buf)
                    if err == 0 and n.value == 1 and chr(buf[0]).isprintable():
                        found.setdefault(chr(buf[0]), (code, shift))
            if "a" in found:                             # non-Latin layouts keep the US positions for shortcuts
                out = found
        cf.CFRelease(src)
    except Exception as e:
        log.warning("Keyboard layout not available, using the US one: %s", e)
    return out


# ---------------------------------------------------------------- mouse and keyboard

class Input:
    """Sends mouse and keyboard events with CoreGraphics."""

    BUTTONS = {"l": (Q.kCGMouseButtonLeft, Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseUp, Q.kCGEventLeftMouseDragged),
               "r": (Q.kCGMouseButtonRight, Q.kCGEventRightMouseDown, Q.kCGEventRightMouseUp, Q.kCGEventRightMouseDragged),
               "m": (Q.kCGMouseButtonCenter, Q.kCGEventOtherMouseDown, Q.kCGEventOtherMouseUp, Q.kCGEventOtherMouseDragged)}
    PIXELS_PER_NOTCH = 60

    def __init__(self):
        self.layout = layout_map()
        self.flags = 0                                   # modifiers held right now
        self.down = []                                   # buttons held right now
        self.clicks, self.last = 0, (None, 0.0, 0, 0)    # to tell double clicks apart: button, time, x, y
        self.rest = [0.0, 0.0]
        self.sent = (0, 0, float("-inf"))                # where the cursor was last sent, and when

    # keyboard

    def _post_key(self, code, down, flags):
        e = Q.CGEventCreateKeyboardEvent(None, code, down)
        Q.CGEventSetFlags(e, flags)
        Q.CGEventPost(Q.kCGHIDEventTap, e)

    def _key(self, name, down):
        if name in MODS:
            code, flag = MODS[name]
            self.flags = self.flags | flag if down else self.flags & ~flag
            self._post_key(code, down, self.flags)
        elif name in MEDIA:
            self._media(MEDIA[name], down)
        elif name in SPECIAL:
            code, extra = SPECIAL[name]
            self._post_key(code, down, self.flags | extra)
        elif name in self.layout or name.lower() in self.layout:
            code, shift = self.layout.get(name) or self.layout[name.lower()]
            self._post_key(code, down, self.flags | (SHIFT if shift else 0))
        elif down:
            self.type(name)

    def _media(self, key, down):
        state = 0xA if down else 0xB
        e = NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            14, (0, 0), state << 8, 0, 0, None, 8, (key << 16) | (state << 8), -1)     # 14: system defined, 8: media keys
        Q.CGEventPost(Q.kCGHIDEventTap, e.CGEvent())

    def press(self, name):
        self._key(name, True)

    def release(self, name):
        self._key(name, False)

    def combo(self, *names):
        for n in names:
            self.press(n)
        for n in reversed(names):
            self.release(n)

    def type(self, text):
        """Types any text, whatever the keyboard layout."""
        for i, line in enumerate(text.replace("\r\n", "\n").split("\n")):
            if i:
                self.combo("enter")
            for j in range(0, len(line), 8):             # an event carries at most 20 UTF-16 units
                part = line[j:j + 8]
                units = len(part.encode("utf-16-le")) // 2
                for down in (True, False):
                    e = Q.CGEventCreateKeyboardEvent(None, 0, down)
                    Q.CGEventSetFlags(e, 0)
                    Q.CGEventKeyboardSetUnicodeString(e, units, part)
                    Q.CGEventPost(Q.kCGHIDEventTap, e)
                time.sleep(0.008)                        # some apps lose characters if they come any faster

    # mouse

    def position(self):
        x, y, when = self.sent
        if time.monotonic() - when < 0.06:               # macOS takes a few ms to report a move: trust ours meanwhile
            return x, y
        p = Q.CGEventGetLocation(Q.CGEventCreate(None))
        return p.x, p.y

    @staticmethod
    def clamp(x, y):
        """Keeps the point inside a display: the nearest one if it falls outside all of them."""
        _, ids, n = Q.CGGetActiveDisplayList(16, None, None)
        best = None
        for d in ids[:n]:
            b = Q.CGDisplayBounds(d)
            cx = max(b.origin.x, min(b.origin.x + b.size.width - 1, x))
            cy = max(b.origin.y, min(b.origin.y + b.size.height - 1, y))
            dist = (cx - x) ** 2 + (cy - y) ** 2
            if best is None or dist < best[0]:
                best = (dist, cx, cy)
        return best[1:] if best else (x, y)

    def _goto(self, x, y, dx=0, dy=0):
        if self.down:
            button, _, _, kind = self.BUTTONS[self.down[-1]]
        else:
            button, kind = Q.kCGMouseButtonLeft, Q.kCGEventMouseMoved
        e = Q.CGEventCreateMouseEvent(None, kind, (x, y), button)
        Q.CGEventSetIntegerValueField(e, Q.kCGMouseEventDeltaX, int(dx))
        Q.CGEventSetIntegerValueField(e, Q.kCGMouseEventDeltaY, int(dy))
        Q.CGEventSetFlags(e, self.flags)
        Q.CGEventPost(Q.kCGHIDEventTap, e)
        self.sent = (x, y, time.monotonic())

    def move(self, dx, dy):
        x, y = self.position()
        self._goto(*self.clamp(x + dx, y + dy), dx, dy)

    def moveto(self, fx, fy):
        """Moves to a relative position (0..1) of the main display, the one the phone sees."""
        b = Q.CGDisplayBounds(Q.CGMainDisplayID())
        self._goto(b.origin.x + fx * (b.size.width - 1), b.origin.y + fy * (b.size.height - 1))

    def button(self, b, down):
        number, kdown, kup, _ = self.BUTTONS[b]
        x, y = self.position()
        if down:
            lb, lt, lx, ly = self.last
            now = time.monotonic()
            again = lb == b and now - lt < NSEvent.doubleClickInterval() and abs(x - lx) < 5 and abs(y - ly) < 5
            self.clicks = self.clicks + 1 if again else 1
            self.last = (b, now, x, y)
            self.down.append(b)
        elif b in self.down:
            self.down.remove(b)
        e = Q.CGEventCreateMouseEvent(None, kdown if down else kup, (x, y), number)
        Q.CGEventSetIntegerValueField(e, Q.kCGMouseEventClickState, max(1, self.clicks))
        Q.CGEventSetFlags(e, self.flags)
        Q.CGEventPost(Q.kCGHIDEventTap, e)

    def wheel(self, v, h):
        """v, h in wheel notches, fractions included. v > 0 goes up, h > 0 goes right."""
        self.rest[0] += v * self.PIXELS_PER_NOTCH
        self.rest[1] -= h * self.PIXELS_PER_NOTCH        # macOS counts the horizontal wheel the other way
        iv, ih = int(self.rest[0]), int(self.rest[1])
        self.rest[0] -= iv
        self.rest[1] -= ih
        if iv or ih:
            e = Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitPixel, 2, iv, ih)
            Q.CGEventSetFlags(e, self.flags)
            Q.CGEventPost(Q.kCGHIDEventTap, e)


# ---------------------------------------------------------------- apps and windows

def ax(el, name):
    """An Accessibility attribute, or None."""
    if el is None:
        return None
    err, value = AS.AXUIElementCopyAttributeValue(el, name, None)
    return value if err == 0 else None


class Desktop:
    """The app in front, its window and the list of open apps."""

    TEXT_ROLES = {"AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"}

    def __init__(self):
        self.ws = NSWorkspace.sharedWorkspace()
        self.paths = {}                                  # app name in lowercase -> its .app
        self.icons = {}
        self.mini = None                                 # last window minimized from the phone: [window, pid, app left in front, time]
        self.zoomed = {}                                 # (pid, window) -> frame before maximizing
        self.listed, self.ids = {}, itertools.count(1)   # the windows the phone was last shown: id -> (app, window)

    def _name(self, app):
        """The app's name on disk: the same in every language, unlike the one on screen."""
        url = app.bundleURL()
        if url is None:
            return app.localizedName() or ""
        name = os.path.basename(url.path()).removesuffix(".app")
        self.paths[name.lower()] = url.path()
        return name

    @staticmethod
    def _ax(app):
        el = AS.AXUIElementCreateApplication(app.processIdentifier())
        AS.AXUIElementSetMessagingTimeout(el, 0.4)       # a frozen app must not freeze the remote
        return el

    def _window(self, app):
        el = self._ax(app)
        w = ax(el, "AXFocusedWindow") or ax(el, "AXMainWindow")
        return w if w is not None and ax(w, "AXRole") == "AXWindow" and ax(w, "AXSubrole") != "AXDesktop" else None

    def state(self):
        """What the phone's card shows: {title, exe, lock, back}, and whether a text box is active."""
        app = self.ws.frontmostApplication()
        if app is None:
            return None, False
        trusted = can_control()
        name, win = self._name(app), self._window(app) if trusted else None
        title = ax(win, "AXTitle") or ""
        if name == "Finder" and trusted and win is None:
            name = "desktop"
        focus = ax(self._ax(app), "AXFocusedUIElement") if trusted else None
        caret = focus is not None and ax(focus, "AXRole") in self.TEXT_ROLES
        return {"title": str(title), "exe": name, "lock": not trusted, "back": self._can_reopen(app)}, caret

    def _can_reopen(self, front):
        if not self.mini:
            return False
        win, _, after, when = self.mini
        pid = front.processIdentifier()
        if not ax(win, "AXMinimized"):
            if time.time() - when > 1:                   # the animation takes a moment
                self.mini = None
        elif after is None:
            if time.time() - when > 0.5:
                self.mini[2] = pid
        elif pid != after:
            self.mini = None
        return self.mini is not None

    def apps(self, limit=15):
        """Open apps, most recent first: the order of their windows on screen, then the ones without any."""
        running = {a.processIdentifier(): a for a in self.ws.runningApplications() if a.activationPolicy() == 0}
        order = []
        front = self.ws.frontmostApplication()
        if front is not None:
            order.append(front.processIdentifier())
        opts = Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements
        for w in Q.CGWindowListCopyWindowInfo(opts, Q.kCGNullWindowID) or []:
            if w.get("kCGWindowLayer") == 0:
                order.append(w["kCGWindowOwnerPID"])
        order = list(dict.fromkeys(p for p in order + list(running) if p in running))
        return [running[p] for p in order][:limit]

    def describe(self, apps):
        return [{"title": a.localizedName() or "", "exe": self._name(a)} for a in apps]

    def activate(self, app):
        """Brings an app to the front, with a window if it has none open."""
        if app.isHidden():
            app.unhide()
        AS.AXUIElementSetAttributeValue(self._ax(app), "AXFrontmost", True)
        url = app.bundleURL()
        # Like clicking it in the Dock: also reopens its window. Only for a real .app: "open" would run a bare
        # program (the Android emulator, for example) again, in a Terminal window.
        if url is not None and url.path().rstrip("/").endswith(".app"):
            subprocess.Popen(["/usr/bin/open", url.path()])

    def windows(self):
        """Every open window, the app in front first; None without Accessibility."""
        if not can_control():
            return None
        known, self.listed, out = self.listed, {}, []
        front = self.ws.frontmostApplication()
        front = front.processIdentifier() if front is not None else None
        for app in self.apps(limit=30):
            el = self._ax(app)
            focused = ax(el, "AXFocusedWindow")
            for win in ax(el, "AXWindows") or []:
                if ax(win, "AXSubrole") not in ("AXStandardWindow", "AXDialog"):
                    continue
                # a window keeps its number from one list to the next, so a tap never lands on another one
                n = next((n for n, (_, w) in known.items() if w == win), None) or next(self.ids)
                self.listed[n] = (app, win)
                out.append({"id": n, "app": app.localizedName() or "", "exe": self._name(app),
                            "title": str(ax(win, "AXTitle") or ""), "min": bool(ax(win, "AXMinimized")),
                            "active": app.processIdentifier() == front and win == focused})
        return out

    def focus(self, n):
        """Brings one of the listed windows to the front."""
        if n not in self.listed:
            return
        app, win = self.listed[n]
        if app.isHidden():
            app.unhide()
        if ax(win, "AXMinimized"):
            AS.AXUIElementSetAttributeValue(win, "AXMinimized", False)
        AS.AXUIElementSetAttributeValue(win, "AXMain", True)
        AS.AXUIElementPerformAction(win, "AXRaise")
        AS.AXUIElementSetAttributeValue(self._ax(app), "AXFrontmost", True)

    # window buttons

    def window(self, action, inp):
        if action == "leave":                            # the phone's "Open Settings" button
            open_url(SETTINGS_PANE)
            return
        if action == "reopen":
            if self.mini:
                win, pid = self.mini[:2]
                AS.AXUIElementSetAttributeValue(win, "AXMinimized", False)
                AS.AXUIElementPerformAction(win, "AXRaise")
                AS.AXUIElementSetAttributeValue(AS.AXUIElementCreateApplication(pid), "AXFrontmost", True)
            self.mini = None
            return
        app = self.ws.frontmostApplication()
        win = self._window(app) if app is not None else None
        if win is None:
            return
        if action == "min":
            if AS.AXUIElementSetAttributeValue(win, "AXMinimized", True) == 0:
                self.mini = [win, app.processIdentifier(), None, time.time()]
        elif action == "close":
            close = ax(win, "AXCloseButton")
            if close is None or AS.AXUIElementPerformAction(close, "AXPress") != 0:
                inp.combo("cmd", "w")
        elif action == "max":
            self._maximize(win, app.processIdentifier())

    def _frame(self, win):
        p, s = ax(win, "AXPosition"), ax(win, "AXSize")
        if p is None or s is None:
            return None
        ok1, p = AS.AXValueGetValue(p, AS.kAXValueCGPointType, None)
        ok2, s = AS.AXValueGetValue(s, AS.kAXValueCGSizeType, None)
        return (p.x, p.y, s.width, s.height) if ok1 and ok2 else None

    @staticmethod
    def _set_frame(win, f):
        pos = AS.AXValueCreate(AS.kAXValueCGPointType, Q.CGPoint(f[0], f[1]))
        size = AS.AXValueCreate(AS.kAXValueCGSizeType, Q.CGSize(f[2], f[3]))
        for name, value in (("AXPosition", pos), ("AXSize", size), ("AXPosition", pos)):
            AS.AXUIElementSetAttributeValue(win, name, value)

    def _maximize(self, win, pid):
        """Fills the screen without going fullscreen; a second time, it goes back to its size."""
        if ax(win, "AXFullScreen"):
            AS.AXUIElementSetAttributeValue(win, "AXFullScreen", False)
            return
        f = self._frame(win)
        if not f:
            return
        top = NSScreen.screens()[0].frame().size.height  # AppKit measures from the bottom, Accessibility from the top
        cx, cy = f[0] + f[2] / 2, f[1] + f[3] / 2
        areas = []
        for s in NSScreen.screens():
            a, v = s.frame(), s.visibleFrame()
            inside = a.origin.x <= cx < a.origin.x + a.size.width and 0 <= cy - (top - a.origin.y - a.size.height) < a.size.height
            areas.append((not inside, (v.origin.x, top - v.origin.y - v.size.height, v.size.width, v.size.height)))
        full = min(areas, key=lambda t: t[0])[1]
        key = next((k for k in self.zoomed if k[0] == pid and AS.CFEqual(k[1], win)), None)
        if all(abs(a - b) < 12 for a, b in zip(f, full)):
            if key:
                self._set_frame(win, self.zoomed.pop(key))
            return
        if len(self.zoomed) > 50:
            self.zoomed.clear()
        self.zoomed[key or (pid, win)] = f
        self._set_frame(win, full)

    # icons

    def default_browser(self):
        url = self.ws.URLForApplicationToOpenURL_(NSURL.URLWithString_("https://example.com"))
        if url is None:
            return None
        self.paths[os.path.basename(url.path()).removesuffix(".app").lower()] = url.path()
        return url.path()

    def icon_png(self, path, size=96):
        if path not in self.icons:
            with objc.autorelease_pool():
                try:
                    rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
                        None, size, size, 8, 4, True, False, NSDeviceRGBColorSpace, 0, 0)
                    NSGraphicsContext.saveGraphicsState()
                    try:
                        NSGraphicsContext.setCurrentContext_(NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
                        self.ws.iconForFile_(path).drawInRect_fromRect_operation_fraction_(
                            NSMakeRect(0, 0, size, size), NSMakeRect(0, 0, 0, 0), NSCompositingOperationCopy, 1.0)
                    finally:
                        NSGraphicsContext.restoreGraphicsState()
                    self.icons[path] = bytes(rep.representationUsingType_properties_(4, {}))     # 4: PNG
                except Exception as e:
                    log.warning("No icon for %s: %s", path, e)
                    self.icons[path] = None
        return self.icons[path]


# ---------------------------------------------------------------- screen

class Grabber:
    """The main display as a JPEG."""

    def grab(self, width, quality):
        import mss
        from PIL import Image
        with (getattr(mss, "MSS", None) or mss.mss)() as s:
            shot = s.grab(s.monitors[1])
        im = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        if im.width > width:
            im = im.resize((width, round(im.height * width / im.width)), Image.BILINEAR)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality)
        return buf.getvalue()


# ---------------------------------------------------------------- volume

class Volume:
    """System volume through CoreAudio. Raises OSError if the output has none (HDMI, some monitors)."""

    class _Addr(ctypes.Structure):
        _fields_ = [("sel", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("el", ctypes.c_uint32)]

    def __init__(self):
        self.ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")

    def _addr(self, sel, scope):
        return ctypes.byref(self._Addr(int.from_bytes(sel, "big"), int.from_bytes(scope, "big"), 0))

    def _read(self, obj, sel, scope, kind):
        v = kind()
        n = ctypes.c_uint32(ctypes.sizeof(v))
        err = self.ca.AudioObjectGetPropertyData(ctypes.c_uint32(obj), self._addr(sel, scope), 0, None, ctypes.byref(n), ctypes.byref(v))
        if err:
            raise OSError(f"CoreAudio {err}")
        return v.value

    def _write(self, sel, value):
        err = self.ca.AudioObjectSetPropertyData(ctypes.c_uint32(self._device()), self._addr(sel, b"outp"), 0, None,
                                                 ctypes.c_uint32(ctypes.sizeof(value)), ctypes.byref(value))
        if err:
            raise OSError(f"CoreAudio {err}")

    def _device(self):
        return self._read(1, b"dOut", b"glob", ctypes.c_uint32)

    def get(self):
        d = self._device()
        level = self._read(d, b"vmvc", b"outp", ctypes.c_float)
        try:
            muted = bool(self._read(d, b"mute", b"outp", ctypes.c_uint32))
        except OSError:
            muted = False
        return round(level * 100), muted

    def set(self, level):
        self._write(b"vmvc", ctypes.c_float(max(0, min(100, level)) / 100))

    def mute(self, on):
        self._write(b"mute", ctypes.c_uint32(1 if on else 0))


# ---------------------------------------------------------------- system

def open_url(url):
    subprocess.Popen(["/usr/bin/open", url])


def open_app(path):
    subprocess.Popen(["/usr/bin/open", "-a", path])


MISSION_CONTROL = "/System/Applications/Mission Control.app/Contents/MacOS/Mission Control"


def mission_control(desktop=False):
    subprocess.Popen([MISSION_CONTROL] + (["1"] if desktop else []))


class Power:
    """Lock, sleep, restart and shut down. The last two wait 10 seconds so they can be cancelled."""

    DELAY = 10

    def __init__(self, inp):
        self.inp, self.timer = inp, None

    def run(self, action):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if action == "lock":
            self.inp.combo("ctrl", "cmd", "q")
        elif action == "sleep":
            subprocess.Popen(["/usr/bin/pmset", "sleepnow"])
        elif action in ("restart", "shutdown"):
            self.timer = threading.Timer(self.DELAY, self._finish, [action])
            self.timer.daemon = True
            self.timer.start()

    @staticmethod
    def _finish(action):
        verb = "restart" if action == "restart" else "shut down"
        r = subprocess.run(["/usr/bin/osascript", "-e", f'tell application "System Events" to {verb}'], capture_output=True, text=True)
        if r.returncode:
            log.warning("macOS did not %s: %s", verb, r.stderr.strip())
