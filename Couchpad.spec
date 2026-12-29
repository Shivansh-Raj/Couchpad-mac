# PyInstaller recipe for Couchpad.app (used by build.sh)
import re

version = re.search(r'VERSION = "(.+)"', open("server.py").read()).group(1)
a = Analysis(["server.py"], datas=[("index.html", "."), ("icon.png", "."), ("fonts/*.woff2", "fonts")],
             hiddenimports=["PyObjCTools.AppHelper"], excludes=["tkinter"])
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Couchpad", console=False)
app = BUNDLE(COLLECT(exe, a.binaries, a.datas, name="Couchpad"), name="Couchpad.app", icon="build/Couchpad.icns",
             bundle_identifier="local.couchpad.mac", version=version, info_plist={
                 "LSUIElement": True,
                 "NSHighResolutionCapable": True,
                 "NSLocalNetworkUsageDescription": "Couchpad announces this Mac so your phone can find it.",
                 "NSBonjourServices": ["_http._tcp"],
                 "NSAppleEventsUsageDescription": "Couchpad asks macOS to restart or shut down when you choose it on your phone, and to list and switch your browser tabs.",
             })
