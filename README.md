<h1 align="center">Couchpad for Mac</h1>

<p align="center"><b>Control your Mac from the couch, with your phone.</b></p>

<p align="center">
  <img src="docs/couch.gif" width="720" alt="Pixel-art scene: someone lying on a couch at night moves the cursor on a Mac across the room with their phone and starts a video, while a cat sleeps behind them; then quick cards show the trackpad, live typing, the screen view, the music player, the window list and browser tabs">
</p>

Couchpad turns your phone into a remote for your Mac. There is nothing to install on the phone: scan a QR code and it runs in the browser, over your own Wi-Fi.

## Features

- **Trackpad:** move, click, drag, scroll and pinch to zoom. Three fingers for Mission Control, the desktop and Spaces.
- **Live typing:** what you type on the phone appears on the Mac as you go, autocorrect included.
- **See your screen:** a live view on the phone. Tap a spot to click it, or long press to right-click. Hold and slide to aim with a magnifier.
- **Buttons that fit the app in front:** playback for videos and music, tabs for browsers, slides for Keynote and PowerPoint.
- **Music player:** tap ♫ for a pop-up with the cover, title and artist of what's playing, a disc you can tap or swipe, previous, play or pause, next and volume. It works for a background tab too.
- **Windows:** tap the switcher button to see every open window of every app and bring one forward. Windows on other desktops or in full screen may be missing.
- **Browser tabs:** switch the same pop-up to Tabs to see every open tab in Brave, Chrome, Edge or Safari, jump to one, or step to the previous or next. macOS asks once per browser to let Couchpad control it. Private Chromium windows are left out; Safari's can't be told apart, so they are listed. Firefox isn't supported.
- **App dial:** hold and slide to flip through your open apps.
- **Volume, TV shortcuts and power:** open YouTube or Netflix, lock, sleep, restart or shut down.
- **Cursor halo:** a big ring around the pointer, so you can find it from across the room.
- **A normal Mac app:** menu bar icon, QR window and start at login.

## Download

Get the zip for your Mac, Intel or Apple silicon, from [Releases](https://github.com/Shivansh-Raj/Couchpad-mac/releases/latest). Drag `Couchpad.app` to Applications and open it.

The app isn't signed with an Apple developer certificate, so macOS blocks it the first time: go to **System Settings > Privacy & Security**, scroll down and choose **Open Anyway**. Then allow the two permissions described below.

**The phone connects but the mouse doesn't move?** Couchpad is missing the Accessibility permission. Turn it on in **System Settings > Privacy & Security > Accessibility**, then quit Couchpad and open it again. If it is already on, remove it with the minus button and add it again.

## Build it yourself

Requires Python 3.10+ to build. The app it makes doesn't need it.

```bash
git clone https://github.com/Shivansh-Raj/Couchpad-mac.git
cd Couchpad-mac
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt pyinstaller
./build.sh
```

Drag `dist/Couchpad.app` to Applications and open it. It lives in the menu bar and shows a window with a QR code: scan it with your phone, on the same Wi-Fi.

macOS asks for two permissions, both in **System Settings > Privacy & Security**:

- **Accessibility**, to move the mouse, type and handle windows.
- **Screen Recording**, to show your windows on the phone.

Reopen Couchpad after allowing them. macOS may also ask about incoming connections and the local network: allow both, or the phone may not connect.
The first time you restart or shut down from the phone, macOS asks to let Couchpad control System Events.

The app isn't signed with an Apple developer certificate, so **macOS may forget the permissions each time you build it again**. To avoid that, create your own certificate once: in Keychain Access, choose **Certificate Assistant > Create a Certificate**, name it `Couchpad Local` and pick the type **Code Signing**. `build.sh` uses it when it exists. Allow it when macOS asks, then grant the two permissions one last time. A copy sent to another Mac is still blocked until its owner allows it in Privacy & Security.

### From the source

`.venv/bin/python server.py` does the same without building, except for Start at Login. The permissions then go to the app you run it from, such as Terminal. Add `--dry-run` to log the actions instead of carrying them out.

## Differences from Windows

- The dial switches between **apps**, not windows. The phone shows them as they go by; the Mac switches when you let go.
- Maximize fills the screen without going fullscreen. Press it again to go back.
- Shortcuts are translated: the phone sends `ctrl+c`, the Mac presses `cmd+c`. See `keymap.py`.
- Three fingers up opens Mission Control, down shows the desktop, and sideways changes Space (this needs the Ctrl+arrow shortcuts turned on in System Settings, as they are by default).

Not available yet: pairing without the QR code.

The title and cover come from a private part of macOS, so a future macOS update could stop them showing. The controls would keep working.

## Privacy

Settings and the access key are in `~/Library/Application Support/Couchpad/config.json`, and the app's log is next to it. Anyone on your network with the link in the QR code can control the Mac, so don't share it.
The connection is plain HTTP: use it on networks you trust. On any network, the Mac announces itself as `couchpad-<name>.local`; set `"mdns": false` in the config to turn that off.

## Code

| File | |
|---|---|
| `server.py` | Web server, phone sessions, network name |
| `macos.py` | Mouse, keyboard, apps, windows, volume, power |
| `ui.py` | Menu bar icon, QR window, cursor halo |
| `login.py` | Start at login |
| `build.sh`, `Couchpad.spec` | Build `Couchpad.app` |
| `nowplaying.py`, `nowplaying.m` | What is playing, with its cover |
| `tabs.py` | Lists and switches browser tabs (windows are in `macos.py`) |
| `keymap.py` | Windows shortcuts to Mac shortcuts |
| `index.html` | The phone page |
| `tools/make_gif.py` | Draws the scene at the top |

Tests: `.venv/bin/python -m unittest discover tests`

## Credits

Based on [Couchpad for Windows](https://github.com/civercras/pc-remote-app) by Pablo Grasa. The phone page comes from there, with changes for the Mac; the Mac side is new.

## License

[MIT](LICENSE) © 2026 Pablo Grasa
