"""Run with: python -m unittest discover tests. It never moves the mouse, types or changes the volume."""
import asyncio
import base64
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["COUCHPAD_DATA"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import aiohttp  # noqa: E402
import Quartz as Q  # noqa: E402

import keymap  # noqa: E402
import login  # noqa: E402
import macos  # noqa: E402
import nowplaying
import tabs  # noqa: E402
import server  # noqa: E402


class Keymap(unittest.TestCase):
    def test_translations(self):
        for keys, app, want in (("ctrl+c", "", ["cmd", "c"]), ("ctrl+shift+n", "Finder", ["cmd", "shift", "n"]),
                                ("f5", "Safari", ["cmd", "r"]), ("f5", "Keynote", ["opt", "cmd", "p"]),
                                ("f2", "Finder", ["enter"]), ("f2", "Safari", ["f2"]), ("ctrl+win+left", "", ["ctrl", "left"]),
                                ("alt+tab", "", "!previous_app"), ("win+d", "", "!show_desktop"), ("space", "", ["space"])):
            self.assertEqual(keymap.translate(keys.split("+"), app), want, keys)

    def test_rejects_rubbish(self):
        for bad in (None, [], ["nope"], ["a"] * 6, [1]):
            with self.assertRaises(ValueError):
                keymap.translate(bad)

    def test_every_shortcut_in_the_page_can_be_pressed(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        used = set(re.findall(r'sendKeys\("([^"]+)"\)', page))
        used |= set(re.findall(r'\[tr\("[^"]+"\),"[a-z]+","([^"]+)"\]', page))
        self.assertGreater(len(used), 15)
        layout = macos.layout_map()
        for combo in used:
            out = keymap.translate(combo.split("+"))
            for k in [] if isinstance(out, str) else out:
                self.assertTrue(k in macos.MODS or k in macos.SPECIAL or k in macos.MEDIA or k in layout, f"{combo}: {k}")


class Events(unittest.TestCase):
    """Real CoreGraphics events, caught before they are posted."""

    def setUp(self):
        self.sent = []
        p = mock.patch.object(Q, "CGEventPost", lambda tap, e: self.sent.append(e))
        p.start()
        self.addCleanup(p.stop)
        self.inp = macos.Input()

    def field(self, e, f):
        return Q.CGEventGetIntegerValueField(e, f)

    def test_combo(self):
        self.inp.combo("cmd", "c")
        self.assertEqual([self.field(e, Q.kCGKeyboardEventKeycode) for e in self.sent], [55, self.inp.layout["c"][0]] * 1 + [self.inp.layout["c"][0], 55])
        self.assertTrue(Q.CGEventGetFlags(self.sent[1]) & macos.CMD)
        self.assertFalse(Q.CGEventGetFlags(self.sent[-1]) & macos.CMD)
        self.assertEqual(self.inp.flags, 0)

    def test_double_click(self):
        for _ in range(2):
            self.inp.button("l", True)
            self.inp.button("l", False)
        self.assertEqual([self.field(e, Q.kCGMouseEventClickState) for e in self.sent], [1, 1, 2, 2])

    def test_dragging(self):
        self.inp.button("l", True)
        self.inp.move(5, 5)
        self.inp.button("l", False)
        self.inp.move(5, 5)
        self.assertEqual([Q.CGEventGetType(e) for e in self.sent],
                         [Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseDragged, Q.kCGEventLeftMouseUp, Q.kCGEventMouseMoved])

    def test_corner_of_the_screen(self):
        self.inp.moveto(1, 1)
        b, p = Q.CGDisplayBounds(Q.CGMainDisplayID()), Q.CGEventGetLocation(self.sent[0])
        self.assertEqual((p.x, p.y), (b.size.width - 1, b.size.height - 1))
        self.assertNotEqual(self.inp.clamp(1e6, 1e6), (1e6, 1e6))

    def test_click_lands_where_the_cursor_was_just_sent(self):
        self.inp.moveto(0.25, 0.5)                       # caught, so macOS still reports the old position: the worst case
        self.inp.button("r", True)
        self.inp.button("r", False)
        a, b, c = (Q.CGEventGetLocation(e) for e in self.sent)
        self.assertEqual((a.x, a.y), (b.x, b.y))
        self.assertEqual((a.x, a.y), (c.x, c.y))
        self.assertEqual(Q.CGEventGetType(self.sent[1]), Q.kCGEventRightMouseDown)

    def test_slow_scroll_is_not_lost(self):
        for _ in range(30):
            self.inp.wheel(0.01, 0)
        total = sum(self.field(e, Q.kCGScrollWheelEventPointDeltaAxis1) for e in self.sent)
        self.assertIn(total, (17, 18))

    def test_typing_and_media(self):
        text = "ñandú 👋 héllo wörld\nbye"
        self.inp.type(text)
        got = ""
        for e in self.sent:
            if Q.CGEventGetType(e) == Q.kCGEventKeyDown:
                got += "\n" if self.field(e, Q.kCGKeyboardEventKeycode) == 36 else Q.CGEventKeyboardGetUnicodeString(e, 40, None, None)[1]
        self.assertEqual(got, text)
        self.sent.clear()
        self.inp.combo("play_pause")
        self.assertEqual(len(self.sent), 2)


class Mac(unittest.TestCase):
    def test_reads(self):
        d = macos.Desktop()
        apps = d.apps()
        self.assertTrue(apps)
        self.assertTrue(all(a["exe"] for a in d.describe(apps)))
        info, _ = d.state()
        self.assertTrue(info["exe"])
        self.assertTrue(d.icon_png(d.default_browser()).startswith(b"\x89PNG"))

    def test_switching_never_runs_a_bare_program(self):
        d = macos.Desktop()
        for path, opened in (("/Applications/Safari.app", True), ("/sdk/emulator/qemu-system-x86_64", False)):
            app = mock.Mock()
            app.isHidden.return_value = False
            app.bundleURL.return_value.path.return_value = path
            with mock.patch.object(macos.subprocess, "Popen") as popen, mock.patch.object(d, "_ax"), \
                    mock.patch.object(macos.AS, "AXUIElementSetAttributeValue") as front:
                d.activate(app)
            self.assertEqual(popen.called, opened, path)
            front.assert_called_once()

    def test_power_can_be_cancelled(self):
        with mock.patch.object(macos.Power, "_finish") as finish, mock.patch.object(macos.Power, "DELAY", 0.2):
            p = macos.Power(None)
            p.run("shutdown")
            p.run("cancel")
            time.sleep(0.4)
            finish.assert_not_called()


class Server(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from aiohttp.test_utils import TestClient, TestServer
        self.cfg = server.load_config()
        self.pc = server.Computer(dry=True)
        self.h = TestClient(TestServer(server.make_app(self.cfg, self.pc, "Test Mac")))
        await self.h.start_server()
        self.k = self.cfg["token"]

    async def asyncTearDown(self):
        await self.h.close()

    async def test_needs_the_key(self):
        for path in ("/config", "/screen", "/peers", "/appicon/browser", "/nowplaying", "/cover"):
            self.assertEqual((await self.h.get(path + "?k=wrong")).status, 401, path)
        ws = await self.h.ws_connect("/ws?k=wrong")
        await ws.receive()
        self.assertEqual(ws.close_code, 4001)
        self.assertEqual(server.CONFIG_PATH.stat().st_mode & 0o777, 0o600)

    async def test_pages(self):
        for path in ("/", "/icon.png", "/fonts/instrument-sans-600.woff2", f"/appicon/browser?k={self.k}"):
            self.assertEqual((await self.h.get(path)).status, 200, path)
        c = await (await self.h.get(f"/config?k={self.k}")).json()
        self.assertEqual((c["os"], c["host"]), ("mac", "Test Mac"))

    async def test_a_phone(self):
        ws = await self.h.ws_connect(f"/ws?k={self.k}&c=phone")
        for m in ({"t": "m", "x": 5, "y": 5}, {"t": "k", "k": ["ctrl", "c"]}, {"t": "s", "y": 1}, {"t": "z", "d": 1}, {"t": "nope"},
                  {"t": "wnd", "a": "min"}, {"t": "power", "a": "shutdown"}, {"t": "txt", "s": "hi", "enter": True},
                  {"t": "vol", "get": 1}, {"t": "at", "a": "start"}, {"t": "at", "a": "next"}, {"t": "at", "a": "end"}, {"t": "ping"}):
            await ws.send_json(m)
        got = {}
        while not {"pong", "wins", "vol", "win", "caret"} <= set(got):
            m = await ws.receive_json(timeout=8)
            got[m["t"]] = m
        self.assertTrue(got["wins"]["list"])
        other = await self.h.ws_connect(f"/ws?k={self.k}&c=phone")
        while (await ws.receive(timeout=5)).type == aiohttp.WSMsgType.TEXT:
            pass
        self.assertEqual(ws.close_code, 4002)
        await other.close()

    async def test_lifting_the_dial_picks_the_app_shown(self):
        s = server.Session(self.pc, self.cfg)
        picked = []
        with mock.patch.object(self.pc, "act", lambda fn, *a: picked.append(a[0])), \
                mock.patch.object(self.pc.desktop, "apps", lambda: ["a", "b", "c"]), \
                mock.patch.object(self.pc.desktop, "describe", lambda apps: apps):
            for a in ("start", "next", "next", "prev", "end"):
                await s.handle({"t": "at", "a": a})
        self.assertEqual(picked, ["c"])

    async def test_live_typing(self):
        s, calls = server.Session(self.pc, self.cfg), mock.Mock()
        s.inp = calls
        await s.handle({"t": "ed", "del": 2, "s": "the", "enter": True})
        self.assertEqual(calls.mock_calls, [mock.call.combo("backspace")] * 2 + [mock.call.type("the"), mock.call.combo("enter")])

    async def test_halo_goes_when_the_last_phone_leaves(self):
        self.pc.set_halo = mock.Mock()
        ws = await self.h.ws_connect(f"/ws?k={self.k}&c=phone")
        await ws.send_json({"t": "halo", "on": True})
        await asyncio.sleep(0.2)
        await ws.close()
        await asyncio.sleep(0.2)
        self.assertEqual(self.pc.set_halo.mock_calls, [mock.call(True), mock.call(False)])

    def test_start_at_login(self):
        plist = Path(tempfile.mkdtemp()) / "agents" / "x.plist"
        self.assertIsNone(login.enabled())
        with mock.patch.object(login, "PLIST", plist), mock.patch.object(login, "available", lambda: True):
            login.set_enabled(True)
            self.assertTrue(login.enabled())
            with mock.patch.object(login, "command", lambda: ["/moved/Couchpad", "--login"]):
                login.heal()
            self.assertIn(b"/moved/Couchpad", plist.read_bytes())
            login.set_enabled(False)
            self.assertFalse(login.enabled())

    async def test_now_playing(self):
        jpg = b"\xff\xd8cover"
        raw = json.dumps({"Title": "Song", "Artist": "Band", "PlaybackRate": 1, "Artwork": base64.b64encode(jpg).decode()})
        with mock.patch.object(nowplaying, "read", lambda: nowplaying.parse(raw)):
            n = await (await self.h.get(f"/nowplaying?k={self.k}")).json()
        self.assertEqual((n["title"], n["artist"], n["playing"]), ("Song", "Band", True))
        r = await self.h.get(f"/cover?k={self.k}&v={n['art']}")
        self.assertEqual((await r.read(), r.content_type), (jpg, "image/jpeg"))
        self.assertIsNone(nowplaying.parse("{}"))
        self.assertIsNone(nowplaying.parse(json.dumps({"Title": "x", "Artwork": base64.b64encode(b"<svg>").decode()}))[1])

    async def test_tabs(self):
        found = {"browsers": [], "denied": False}
        with mock.patch.object(tabs, "read", lambda: found):
            self.assertEqual(await (await self.h.get(f"/tabs?k={self.k}")).json(), found)
        good = {"app": "com.brave.Browser", "w": 5, "t": 9}
        with mock.patch.object(tabs, "go") as go:
            go.__name__ = "go"
            self.assertEqual((await self.h.post("/tabs?k=wrong", json=good)).status, 401)
            for bad in ({**good, "app": "com.apple.Terminal"}, {**good, "w": "1"}, {**good, "t": -1}, []):
                self.assertEqual((await self.h.post(f"/tabs?k={self.k}", json=bad)).status, 400)
            self.assertEqual((await self.h.post(f"/tabs?k={self.k}", json=good)).status, 200)
        self.assertEqual(tabs.target(good), ("com.brave.Browser", "5", "9"))

    async def test_windows(self):
        pc = self.h.server.app["pc"]
        with mock.patch.object(pc.desktop, "windows", lambda: None):
            self.assertEqual(await (await self.h.get(f"/windows?k={self.k}")).json(), {"windows": [], "lock": True})
        with mock.patch.object(pc.desktop, "focus") as focus:
            focus.__name__ = "focus"
            self.assertEqual((await self.h.post("/windows?k=wrong", json={"id": 1})).status, 401)
            for bad in ({"id": "1"}, {}, []):
                self.assertEqual((await self.h.post(f"/windows?k={self.k}", json=bad)).status, 400)
            self.assertEqual((await self.h.post(f"/windows?k={self.k}", json={"id": 1})).status, 200)

    def test_tv_list(self):
        self.assertEqual(server.clean_tv([{"name": "x", "url": "file:///etc/passwd"}, {"name": "y", "url": "https://a.com"}, 3]),
                         [{"name": "y", "url": "https://a.com"}])


if __name__ == "__main__":
    unittest.main()
