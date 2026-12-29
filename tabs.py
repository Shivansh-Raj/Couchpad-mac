"""The tabs of the browsers that are open, and switching to one of them.

It asks the browsers through AppleScript, so macOS asks once, for each browser, to let Couchpad control it.
Firefox has no way to list its tabs.
"""
import json
import logging
import subprocess

log = logging.getLogger("couchpad")
BROWSERS = ("com.brave.Browser", "com.google.Chrome", "com.microsoft.edgemac", "com.apple.Safari")
SAFARI = "com.apple.Safari"

# Values from the phone reach the script as arguments, never as part of its text
SCRIPT = """
ObjC.import("AppKit");
function run(argv) {
  if (argv[0] === "go") {
    const app = Application(argv[1]);
    if (!app.running()) return "{}";
    const win = app.windows().find(w => String(w.id()) === argv[2]), tab = Number(argv[3]);
    if (!win) return "{}";
    if (argv[1] === "com.apple.Safari") win.currentTab = win.tabs[tab - 1];
    else win.activeTabIndex = win.tabs.id().map(String).indexOf(String(tab)) + 1;
    win.index = 1;
    app.activate();
    return "{}";
  }
  const front = ObjC.unwrap($.NSWorkspace.sharedWorkspace.frontmostApplication.bundleIdentifier);
  const out = {browsers: [], denied: false};
  for (const id of argv.slice(1).sort((a, b) => (b === front) - (a === front))) {
    try {
      const app = Application(id), safari = id === "com.apple.Safari";
      if (!app.running()) continue;
      const tabs = [];
      for (const win of app.windows()) {
        try {
          if (!safari && win.mode() === "incognito") continue;
          const w = Number(win.id()), titles = safari ? win.tabs.name() : win.tabs.title();
          const ids = safari ? titles.map((_, i) => i + 1) : win.tabs.id().map(Number);
          const current = safari ? win.currentTab.index() : win.activeTabIndex();
          titles.forEach((title, i) => tabs.push({w, t: ids[i], title: title || "", active: i + 1 === current}));
        } catch (e) { if (e.errorNumber === -1743) throw e; }     // a window without tabs
      }
      if (tabs.length) out.browsers.push({app: id, name: app.name(), tabs});
    } catch (e) { if (e.errorNumber === -1743) out.denied = true; }
  }
  return JSON.stringify(out);
}
"""


def run(*args):
    r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", SCRIPT, *args],
                       capture_output=True, text=True, timeout=30)     # long enough to answer macOS's question
    if r.returncode:
        log.warning("The browser did not answer: %s", r.stderr.strip()[-200:])
        return None
    return r.stdout


def read():
    """{"browsers": [{app, name, tabs: [{w, t, title, active}]}], "denied": bool}, the browser in front first."""
    try:
        return json.loads(run("list", *BROWSERS))
    except (OSError, subprocess.TimeoutExpired, TypeError, ValueError):
        return {"browsers": [], "denied": False}


def target(data):
    """Checks what the phone asks for; raises ValueError if it is not a tab."""
    if not isinstance(data, dict) or data.get("app") not in BROWSERS:
        raise ValueError("not a browser")
    if not all(type(data.get(k)) is int and data[k] > 0 for k in ("w", "t")):
        raise ValueError("not a tab")
    return data["app"], str(data["w"]), str(data["t"])


def go(app, w, t):
    try:
        run("go", app, w, t)
    except (OSError, subprocess.TimeoutExpired):
        log.warning("The browser did not answer")
