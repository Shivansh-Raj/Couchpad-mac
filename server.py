#!/usr/bin/env python3
"""
Couchpad for Mac: serves the remote to the phone and carries out what it asks.

    python server.py            normal
    python server.py --dry-run  logs the actions instead of moving the mouse
"""
import argparse
import asyncio
import ipaddress
import json
import logging
import logging.handlers
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import WSMsgType, web

import keymap
import login as login_item
import macos
import nowplaying
import tabs

VERSION = "0.2.4"
FROZEN = login_item.available()                        # running as Couchpad.app
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATA = Path(os.environ.get("COUCHPAD_DATA") or Path.home() / "Library/Application Support/Couchpad")
CONFIG_PATH = DATA / "config.json"
log = logging.getLogger("couchpad")

DEFAULT_CONFIG = {
    "port": 8765,
    "mdns": True,                                        # announce this Mac as couchpad-<name>.local
    "tv": [
        {"name": "Browser", "kind": "browser"},
        {"name": "YouTube", "url": "https://www.youtube.com"},
        {"name": "Netflix", "url": "https://www.netflix.com"},
        {"name": "Prime Video", "url": "https://www.primevideo.com"},
        {"name": "Disney+", "url": "https://www.disneyplus.com"},
        {"name": "Max", "url": "https://play.max.com"},
        {"name": "Twitch", "url": "https://www.twitch.tv"},
        {"name": "Spotify", "url": "https://open.spotify.com"},
    ],
}


# ---------------------------------------------------------------- config

def load_config():
    DATA.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else {}
    before = json.dumps(cfg)
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, json.loads(json.dumps(v)))
    cfg["token"] = cfg.get("token") or secrets.token_urlsafe(12)
    cfg["id"] = cfg.get("id") or secrets.token_hex(8)    # the phone recognises this Mac by it, even if the IP changes
    if json.dumps(cfg) != before:
        save_config(cfg)
    return cfg


def save_config(cfg):
    tmp = CONFIG_PATH.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)     # it holds the access key
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CONFIG_PATH)


def clean_tv(items):
    """The TV list sent by the phone: only http(s) sites and the browser."""
    if not isinstance(items, list):
        raise ValueError("invalid TV list")
    out = []
    for it in items[:40]:
        if not isinstance(it, dict):
            continue
        name, url = str(it.get("name", "")).strip()[:40], str(it.get("url", "")).strip()[:500]
        if it.get("kind") == "browser":
            out.append({"name": name or "Browser", "kind": "browser"})
        elif re.match(r"^https?://[^\s/$.?#][^\s]*$", url, re.I):
            out.append({"name": name or url, "url": url})
    return out


def mac_name():
    try:
        name = subprocess.run(["/usr/sbin/scutil", "--get", "ComputerName"], capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        name = ""
    return name or socket.gethostname().removesuffix(".local")


# ---------------------------------------------------------------- actions

class DryRun:
    """Stands in for the mouse, the power menu and the volume: only logs what it would do."""

    def __init__(self, name):
        self._name = name

    def __getattr__(self, method):
        return lambda *a: log.info("[dry run] %s.%s%s", self._name, method, a)


class Computer:
    """What the phones share: input, apps, volume and power."""

    def __init__(self, dry=False):
        self.dry = dry
        self.desktop = macos.Desktop()
        self.inp = DryRun("input") if dry else macos.Input()
        self.power = DryRun("power") if dry else macos.Power(self.inp)
        self.volume = macos.Volume()
        self.set_halo = lambda on: None                  # the interface puts the real one here
        self.front = ""                                  # app in front, as last seen
        self.pool = ThreadPoolExecutor(1)                # Accessibility calls can block: one at a time, off the event loop

    async def slow(self, fn, *a):
        return await asyncio.get_running_loop().run_in_executor(self.pool, fn, *a)

    def act(self, what, *a):
        """Runs something that changes the Mac, or just logs it in a dry run."""
        if self.dry:
            log.info("[dry run] %s", getattr(what, "__name__", what))
        else:
            what(*a)

    def named(self, action):
        if action == "!previous_app":
            apps = self.desktop.apps()
            if len(apps) > 1:
                self.act(self.desktop.activate, apps[1])
        elif action == "!mission_control":
            self.act(macos.mission_control)
        elif action == "!show_desktop":
            self.act(macos.mission_control, True)
        elif action == "!finder":
            self.act(macos.open_app, "Finder")
        elif action == "!settings":
            self.act(macos.open_app, "System Settings")

    def set_volume(self, m):
        """-> (level, muted), or (None, None) if this output has no volume control."""
        try:
            if not self.dry:
                if "set" in m:
                    self.volume.set(float(m["set"]))
                if "mute" in m:
                    self.volume.mute(bool(m["mute"]))
            return self.volume.get()
        except OSError:
            if "mute" in m:
                self.inp.press("mute")
                self.inp.release("mute")
            return None, None


def num(m, key, limit, kind=float, default=0):
    return max(-limit, min(limit, kind(m.get(key, default))))


class Session:
    """One connected phone. When it leaves, everything it was holding is released."""

    def __init__(self, pc, cfg):
        self.pc, self.cfg, self.inp = pc, cfg, pc.inp
        self.held = set()                                # mouse buttons
        self.dial = None                                 # [apps, index] while the dial is held

    def click(self, b, n):
        for _ in range(max(1, min(3, int(n)))):
            self.inp.button(b, True)
            self.inp.button(b, False)

    async def handle(self, m):
        t, a, b = m.get("t"), m.get("a"), m.get("b", "l")
        if t in ("c", "bd", "bu") and b not in ("l", "r", "m"):
            raise ValueError("invalid button")
        if t in ("c", "bd", "abs", "k", "txt", "ed", "at", "tv"):
            self.pc.desktop.mini = None                  # another window is in use: minimize means minimize again
        if t == "m":
            self.inp.move(num(m, "x", 800, int), num(m, "y", 800, int))
        elif t == "abs":                                 # a point of the screen view
            self.inp.moveto(max(0.0, num(m, "x", 1)), max(0.0, num(m, "y", 1)))
            if m.get("b") in ("l", "r"):
                self.click(m["b"], m.get("n", 1))
        elif t == "c":
            self.click(b, m.get("n", 1))
        elif t == "bd":
            self.held.add(b)
            self.inp.button(b, True)
        elif t == "bu":
            self.held.discard(b)
            self.inp.button(b, False)
        elif t == "s":
            self.inp.wheel(num(m, "y", 20), num(m, "x", 20))
        elif t == "z":                                   # pinch: Cmd + and Cmd -
            d = num(m, "d", 5, int)
            for _ in range(abs(d)):
                self.inp.combo("cmd", "=" if d > 0 else "-")
        elif t == "k":
            keys = keymap.translate(m.get("k"), self.pc.front)
            if isinstance(keys, str):
                await self.pc.slow(self.pc.named, keys)
            else:
                self.inp.combo(*keys)
        elif t == "txt":
            s = str(m.get("s", ""))[:2000]
            if s:
                await self.pc.slow(self.inp.type, s)
            if m.get("enter"):
                self.inp.combo("enter")
        elif t == "ed":                                  # live typing: delete some characters, then type
            await self.pc.slow(self.edit, int(num(m, "del", 2000, int)), str(m.get("s", ""))[:2000], bool(m.get("enter")))
        elif t == "at":
            return await self.turn_dial(a)
        elif t == "wnd":
            if a in ("min", "max", "close", "reopen", "leave"):
                await self.pc.slow(self.pc.act, self.pc.desktop.window, a, self.inp)
        elif t == "tv":
            items, i = self.cfg["tv"], int(m.get("i", -1))
            if 0 <= i < len(items):
                log.info("Opening %s", items[i].get("name"))
                if items[i].get("kind") == "browser":
                    self.pc.act(macos.open_app, self.pc.desktop.default_browser() or "Safari")
                else:
                    self.pc.act(macos.open_url, items[i]["url"])
        elif t == "tvset":
            self.cfg["tv"] = clean_tv(m.get("list"))
            save_config(self.cfg)
        elif t == "power":
            if a in ("lock", "sleep", "restart", "shutdown", "cancel"):
                log.info("Power: %s", a)
                if a == "sleep":
                    await asyncio.sleep(0.8)             # let the phone get its answer first
                self.pc.power.run(a)
        elif t == "vol":
            if "step" in m:                              # outputs without a volume control: the volume keys
                n = num(m, "step", 50, int)
                for _ in range(abs(n)):
                    self.inp.combo("vol_up" if n > 0 else "vol_down")
                return None
            level, muted = self.pc.set_volume(m)
            return {"t": "vol", "level": level, "mute": muted}
        elif t == "ping":
            return {"t": "pong"}
        elif t == "halo":
            self.pc.set_halo(bool(m.get("on")))
        else:
            raise ValueError(f"unknown message: {t!r}")

    def edit(self, delete, text, enter):
        for _ in range(delete):
            self.inp.combo("backspace")
            time.sleep(0.004)
        if text:
            self.inp.type(text)
        if enter:
            self.inp.combo("enter")

    async def turn_dial(self, a):
        """The phone shows the apps as they go by; the Mac switches when the finger is lifted."""
        if a == "start":
            apps = await self.pc.slow(self.pc.desktop.apps)
            self.dial = [apps, 1 if len(apps) > 1 else 0]
            return {"t": "wins", "list": await self.pc.slow(self.pc.desktop.describe, apps)}
        if not self.dial or not self.dial[0]:
            return None
        if a in ("next", "prev"):
            self.dial[1] = (self.dial[1] + (1 if a == "next" else -1)) % len(self.dial[0])
        elif a == "end":
            apps, i = self.dial
            self.dial = None
            await self.pc.slow(self.pc.act, self.pc.desktop.activate, apps[i])

    def release_all(self):
        self.dial = None
        for b in list(self.held):
            self.inp.button(b, False)
        self.held.clear()


# ---------------------------------------------------------------- web

def token_ok(request):
    return secrets.compare_digest(request.query.get("k", "").encode(), request.app["cfg"]["token"].encode())


def need_token(request):
    if not token_ok(request):
        raise web.HTTPUnauthorized()


def origin_ok(origin):
    """Only pages served from the home network (another Couchpad) may read answers, never ones from the internet."""
    try:
        host = urlsplit(origin).hostname or ""
        return host == "localhost" or host.endswith(".local") or ipaddress.ip_address(host).is_private
    except ValueError:
        return False


@web.middleware
async def cors(request, handler):
    """The phone switches computers without reloading: the page of one talks to the others."""
    origin = request.headers.get("Origin", "")
    try:
        res = await handler(request)
    except web.HTTPException as e:
        if origin and origin_ok(origin):
            e.headers["Access-Control-Allow-Origin"] = origin
        raise
    if origin and origin_ok(origin) and not res.prepared:
        res.headers["Access-Control-Allow-Origin"] = origin
        res.headers["Vary"] = "Origin"
    return res


async def index(request):
    return web.FileResponse(RES / "index.html", headers={"Cache-Control": "no-cache"})


async def manifest(request):
    return web.json_response({
        "name": "Couchpad", "short_name": "Couchpad", "start_url": "/", "scope": "/", "display": "fullscreen",
        "orientation": "portrait", "background_color": "#050505", "theme_color": "#050505",
        "icons": [{"src": "/icon.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
    }, content_type="application/manifest+json")


async def font(request):
    name = request.match_info["name"]
    if not re.fullmatch(r"[a-z-]+-\d00\.woff2", name) or not (RES / "fonts" / name).is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(RES / "fonts" / name, headers={"Cache-Control": "max-age=31536000, immutable"})


async def icon(request):
    return web.FileResponse(RES / "icon.png", headers={"Cache-Control": "max-age=86400"})


async def config(request):
    need_token(request)
    app, cfg = request.app, request.app["cfg"]
    browser, namer = app["pc"].desktop.default_browser(), app["namer"]
    return web.json_response({
        "version": VERSION, "os": "mac", "host": app["name"], "id": cfg["id"], "ip": local_ip(), "port": cfg["port"],
        "mdns": namer.host if namer and namer.active else "", "screen": True, "icons": True,
        "browser": os.path.basename(browser).removesuffix(".app") if browser else "",
        "tv": cfg["tv"], "apps": [], "shortcuts": [],
    })


async def ping(request):
    """Nothing private: how the phone finds out which computer answers at an address."""
    return web.json_response({"app": "mando", "id": request.app["cfg"]["id"], "name": request.app["name"], "v": VERSION},
                             headers={"Cache-Control": "no-store"})


async def peers(request):
    need_token(request)
    namer = request.app["namer"]
    found = await asyncio.get_running_loop().run_in_executor(None, namer.peers) if namer else []
    return web.json_response({"list": found}, headers={"Cache-Control": "no-store"})


async def appicon(request):
    need_token(request)
    desktop, name = request.app["pc"].desktop, request.match_info["name"].lower()
    path = desktop.default_browser() if name == "browser" else desktop.paths.get(name)
    png = await request.app["pc"].slow(desktop.icon_png, path) if path else None
    if not png:
        raise web.HTTPNotFound()
    return web.Response(body=png, content_type="image/png", headers={"Cache-Control": "max-age=3600"})


async def screen(request):
    need_token(request)
    try:
        width, quality = int(request.query.get("w", 1280)), int(request.query.get("q", 60))
    except ValueError:
        raise web.HTTPBadRequest()
    try:
        data = await asyncio.get_running_loop().run_in_executor(
            None, macos.Grabber().grab, max(320, min(2560, width)), max(20, min(90, quality)))
    except Exception as e:
        log.warning("Could not capture the screen: %s", e)
        raise web.HTTPServiceUnavailable(text="Could not capture the screen")
    return web.Response(body=data, content_type="image/jpeg", headers={"Cache-Control": "no-store"})


async def now_playing(request):
    """What is playing on the Mac. The phone asks while its player is open."""
    need_token(request)
    found = await asyncio.get_running_loop().run_in_executor(None, nowplaying.read)
    info, art = found or ({}, None)
    request.app["cover"][:] = [info.get("art", ""), art]
    return web.json_response(info, headers={"Cache-Control": "no-store"})


async def cover(request):
    need_token(request)
    version, art = request.app["cover"]
    if not art or request.query.get("v") != version:
        raise web.HTTPNotFound()
    return web.Response(body=art, content_type="image/png" if art.startswith(b"\x89PNG") else "image/jpeg",
                        headers={"Cache-Control": "max-age=3600", "X-Content-Type-Options": "nosniff"})


async def tab_list(request):
    """The open browser tabs. The phone asks while its list is open."""
    need_token(request)
    found = await asyncio.get_running_loop().run_in_executor(None, tabs.read)
    return web.json_response(found, headers={"Cache-Control": "no-store"})


async def tab_go(request):
    need_token(request)
    try:
        where = tabs.target(await request.json())
    except ValueError:
        raise web.HTTPBadRequest()
    await asyncio.get_running_loop().run_in_executor(None, request.app["pc"].act, tabs.go, *where)
    return web.json_response({})


async def window_list(request):
    """The open windows of every app. The phone asks while its list is open."""
    need_token(request)
    pc = request.app["pc"]
    found = await pc.slow(pc.desktop.windows)
    return web.json_response({"windows": found or [], "lock": found is None}, headers={"Cache-Control": "no-store"})


async def window_go(request):
    need_token(request)
    try:
        n = (await request.json())["id"]
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest()
    if type(n) is not int:
        raise web.HTTPBadRequest()
    pc = request.app["pc"]
    await pc.slow(pc.act, pc.desktop.focus, n)
    return web.json_response({})


async def watch_front(ws, pc):
    """Tells the phone which app is in front, and whether a text box is active, every time it changes."""
    last = caret = None
    while not ws.closed:
        try:
            info, typing = await pc.slow(pc.desktop.state)
            if info:
                pc.front = info["exe"]
                if info != last:
                    last = info
                    await ws.send_json({"t": "win", **info})
            if typing != caret:
                caret = typing
                await ws.send_json({"t": "caret", "on": typing})
        except ConnectionError:
            return
        except Exception as e:
            log.debug("app in front: %s", e)
        await asyncio.sleep(0.35)


async def ws_handler(request):
    ws = web.WebSocketResponse(heartbeat=8)
    await ws.prepare(request)
    if not token_ok(request):
        log.warning("Connection refused (wrong key) from %s", request.remote)
        await ws.close(code=4001, message=b"token")
        return ws
    # one connection per phone: a new tab or a reconnection replaces the previous one
    cid, live = request.query.get("c", "")[:40], request.app["live"]
    if cid:
        old = live.get(cid)
        live[cid] = ws
        if old is not None and not old.closed:
            asyncio.ensure_future(old.close(code=4002, message=b"replaced"))
    log.info("Phone connected: %s", request.remote)
    s = Session(request.app["pc"], request.app["cfg"])
    request.app["phones"].add(ws)
    watcher = asyncio.create_task(watch_front(ws, request.app["pc"]))
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                reply = await s.handle(json.loads(msg.data))
                if reply:
                    await ws.send_json(reply)
            except Exception as e:                       # the type only: the message may hold what the person typed
                log.warning("Could not handle a message: %s: %s", type(e).__name__, e)
    finally:
        watcher.cancel()
        s.release_all()
        request.app["phones"].discard(ws)
        if not request.app["phones"]:
            request.app["pc"].set_halo(False)            # a phone that wants it asks again when it connects
        if live.get(cid) is ws:
            del live[cid]
        log.info("Phone disconnected: %s", request.remote)
    return ws


def make_app(cfg, pc, name="Mac", namer=None):
    app = web.Application(middlewares=[cors])
    app["cfg"], app["pc"], app["name"], app["namer"], app["live"], app["phones"] = cfg, pc, name, namer, {}, set()
    app["cover"] = ["", None]                             # the last cover read: [version, bytes]
    for path, handler in (("/", index), ("/config", config), ("/manifest.webmanifest", manifest), ("/icon.png", icon),
                          ("/fonts/{name}", font), ("/appicon/{name}", appicon), ("/screen", screen), ("/ws", ws_handler),
                          ("/ping", ping), ("/peers", peers),
                          ("/nowplaying", now_playing), ("/cover", cover), ("/tabs", tab_list),
                          ("/windows", window_list)):
        app.router.add_get(path, handler)
    app.router.add_post("/tabs", tab_go)
    app.router.add_post("/windows", window_go)
    return app


# ---------------------------------------------------------------- network

def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class Namer(threading.Thread):
    """Announces this Mac as couchpad-<name>.local, so the phone's link survives a change of IP."""

    def __init__(self, cfg, name):
        super().__init__(daemon=True)
        self.cfg, self.title = cfg, name
        slug = re.sub(r"[^a-z0-9]+", "-", socket.gethostname().lower().removesuffix(".local")).strip("-") or "mac"
        self.name_ = ("couchpad-" + slug)[:63].rstrip("-")
        self.host = self.name_ + ".local"
        self.active, self.zc, self.ip, self.seen = False, None, None, set()

    def stop(self):
        self.active = False
        if self.zc:
            try:
                self.zc.unregister_all_services()
                self.zc.close()
            except Exception:
                pass
            self.zc = None

    def _announce(self, ip):
        from zeroconf import ServiceBrowser, ServiceInfo, Zeroconf
        self.stop()                                      # from scratch: after a sleep, old sockets stop hearing phones
        info = ServiceInfo("_http._tcp.local.", f"Couchpad ({self.name_})._http._tcp.local.",
                           addresses=[socket.inet_aton(ip)], port=self.cfg["port"], server=f"{self.host}.",
                           properties={"app": "couchpad", "id": self.cfg["id"], "name": self.title, "v": VERSION})
        self.seen = set()
        self.zc = Zeroconf()
        self.zc.register_service(info, allow_name_change=True)
        ServiceBrowser(self.zc, "_http._tcp.local.", self)
        self.ip, self.active = ip, True
        log.info("Announced as %s", self.host)

    def add_service(self, zc, kind, name):
        if name.startswith("Couchpad ("):
            self.seen.add(name)

    update_service = add_service

    def remove_service(self, zc, kind, name):
        self.seen.discard(name)

    def peers(self):
        """Other computers with Couchpad: [{id, name, host, ip, port}]"""
        out, zc = [], self.zc
        for name in sorted(self.seen) if zc else []:
            try:
                i = zc.get_service_info("_http._tcp.local.", name, timeout=1200)
                pr = {k.decode(): (v or b"").decode(errors="replace") for k, v in i.properties.items()} if i else {}
                if pr.get("app") != "couchpad" or not pr.get("id") or pr["id"] == self.cfg["id"]:
                    continue
                out.append({"id": pr["id"][:40], "name": pr.get("name", "PC")[:40], "host": (i.server or "").rstrip("."),
                            "ip": next((a for a in i.parsed_addresses() if "." in a), ""), "port": i.port})
            except Exception as e:
                log.debug("other computer (%s): %s", name, e)
        return out

    def run(self):
        last = time.time()
        while True:
            slept, last = time.time() - last > 75, time.time()
            try:
                ip = local_ip()
                if ip.startswith("127."):
                    self.stop()
                elif not self.active or ip != self.ip or slept:
                    self._announce(ip)
            except Exception as e:
                log.warning("Could not announce the name: %s", e)
                self.stop()
            time.sleep(30)


class ServerThread(threading.Thread):
    """The web server. The main thread is for macOS, which only updates the app in front there."""

    def __init__(self, app, port, host="0.0.0.0"):
        super().__init__(daemon=True)
        self.app, self.port, self.host = app, port, host
        self.ready, self.error, self.loop = threading.Event(), None, asyncio.new_event_loop()

    def run(self):
        asyncio.set_event_loop(self.loop)
        runner = web.AppRunner(self.app, access_log=None, shutdown_timeout=1)
        try:
            self.loop.run_until_complete(runner.setup())
            self.loop.run_until_complete(web.TCPSite(runner, self.host, self.port).start())
        except OSError as e:
            self.error = e
        self.ready.set()
        if not self.error:
            self.loop.run_forever()
        self.loop.run_until_complete(runner.cleanup())

    def stop(self):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.join(4)


class Info:
    """What the window and the menu show, and what they can do."""

    CONTROL_PANE, SCREEN_PANE = macos.SETTINGS_PANE, macos.SCREEN_PANE

    def __init__(self, cfg, app, finish):
        self.cfg, self.app, self.finish = cfg, app, finish

    def url(self):
        return f"http://{local_ip()}:{self.cfg['port']}/?k={self.cfg['token']}"

    def phones(self):
        return len(self.app["phones"])

    control = staticmethod(macos.can_control)
    screen = staticmethod(macos.can_see)
    login = staticmethod(login_item.enabled)
    set_login = staticmethod(login_item.set_enabled)


def print_qr(url, dry):
    import qrcode
    print(f"\n  Couchpad {VERSION}{' (dry run)' if dry else ''}\n  Scan this with your phone, on the same Wi-Fi:\n")
    qr = qrcode.QRCode(border=2)
    qr.add_data(url)
    qr.print_ascii(invert=True)
    print(f"  {url}\n\n  Ctrl+C to stop.\n", flush=True)


def main():
    ap = argparse.ArgumentParser(description="Couchpad for Mac")
    ap.add_argument("--dry-run", action="store_true", help="log the actions instead of carrying them out")
    ap.add_argument("--login", action="store_true", help="start quietly: no window")
    args, _ = ap.parse_known_args()                      # macOS may add arguments of its own when it opens the app
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S",
                        handlers=[logging.handlers.RotatingFileHandler(
                            DATA / "couchpad.log", maxBytes=500_000, backupCount=1, encoding="utf-8")] if FROZEN else None)

    import ui
    cfg, name = load_config(), mac_name()
    pc = Computer(args.dry_run)
    namer = Namer(cfg, name) if cfg["mdns"] else None
    app = make_app(cfg, pc, name, namer)
    srv = ServerThread(app, cfg["port"])
    srv.start()
    srv.ready.wait()
    if srv.error:
        text = f"Port {cfg['port']} is in use. Couchpad may already be running: look for it in the menu bar or in Terminal."
        log.error(text)
        if FROZEN and not args.login:
            ui.alert("Couchpad could not start", text)
        sys.exit(1)
    if not args.dry_run:
        macos.ask_permissions()
    login_item.heal()
    threading.Thread(target=nowplaying.read, daemon=True).start()      # from the source, this compiles the helper in advance
    if namer:
        namer.start()

    def finish():
        if namer:
            namer.stop()
        srv.stop()

    info, stop = Info(cfg, app, finish), threading.Event()
    if not FROZEN:
        print_qr(info.url(), args.dry_run)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    face = ui.Interface.alloc().initWithInfo_(info)
    pc.set_halo = face.set_halo
    face.run(show=not args.login, stop=stop)


if __name__ == "__main__":
    main()
