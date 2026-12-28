"""What you see on the Mac: the menu bar icon, the QR window and the ring around the cursor. Main thread only."""
import io
import logging

import objc
from AppKit import (NSURL, NSAlert, NSApplication, NSApplicationActivationPolicyAccessory, NSBackingStoreBuffered, NSBezierPath,
                    NSButton, NSButtonTypeSwitch, NSColor, NSEvent, NSFont, NSImage, NSImageView, NSMakeRect, NSMenu, NSMenuItem,
                    NSPasteboard, NSPasteboardTypeString, NSStatusBar, NSTextAlignmentCenter, NSTextField, NSView, NSWindow, NSWindowStyleMaskBorderless,
                    NSWindowStyleMaskClosable, NSWindowStyleMaskTitled, NSWorkspace)
from Foundation import NSData, NSObject, NSRunLoop, NSRunLoopCommonModes, NSTimer
from PyObjCTools import AppHelper

log = logging.getLogger("couchpad")
W, H, PAD = 340, 564, 24


def alert(title, text):
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    a = NSAlert.alloc().init()
    a.setMessageText_(title)
    a.setInformativeText_(text)
    app.activateIgnoringOtherApps_(True)
    a.runModal()


def menu_icon():
    """The Couchpad button, as a template: macOS paints it to suit the menu bar."""
    def draw(rect):
        p = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(1.5, 1.5, 15, 15))
        for x in (5.2, 10):
            for y in (5.2, 10):
                p.appendBezierPathWithOvalInRect_(NSMakeRect(x, y, 2.8, 2.8))
        p.setWindingRule_(1)                             # even-odd: the four dots are holes
        NSColor.blackColor().set()
        p.fill()
        return True
    im = NSImage.imageWithSize_flipped_drawingHandler_((18, 18), False, draw)
    im.setTemplate_(True)
    im.setAccessibilityDescription_("Couchpad")
    return im


def qr_image(url):
    import qrcode
    buf = io.BytesIO()
    qrcode.make(url, border=2, box_size=10).save(buf, "PNG")
    data = buf.getvalue()
    return NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(data, len(data)))


class RingView(NSView):
    def drawRect_(self, rect):
        s = self.bounds().size.width
        for inset, width, color in ((5, 10, NSColor.blackColor().colorWithAlphaComponent_(0.65)),
                                    (5, 6, NSColor.colorWithSRGBRed_green_blue_alpha_(1, 0.84, 0.04, 1))):
            p = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(inset, inset, s - 2 * inset, s - 2 * inset))
            p.setLineWidth_(width)
            color.set()
            p.stroke()


class Halo:
    """A ring that follows the cursor. Clicks go through it."""

    SIZE = 110

    def __init__(self):
        self.win = self.timer = None

    def set(self, on):
        if on and not self.win:
            w = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(0, 0, self.SIZE, self.SIZE), NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False)
            w.setReleasedWhenClosed_(False)
            w.setOpaque_(False)
            w.setBackgroundColor_(NSColor.clearColor())
            w.setHasShadow_(False)
            w.setIgnoresMouseEvents_(True)
            w.setLevel_(1000)                            # above everything, the menu bar and the Dock included
            w.setCollectionBehavior_(1 | 16 | 64 | 256)  # every Space, stationary, not in Cmd+`, over fullscreen apps
            w.setContentView_(RingView.alloc().initWithFrame_(NSMakeRect(0, 0, self.SIZE, self.SIZE)))
            self.win = w
            self._follow()
            w.orderFrontRegardless()
            self.timer = NSTimer.timerWithTimeInterval_repeats_block_(1 / 60, True, lambda t: self._follow())
            NSRunLoop.currentRunLoop().addTimer_forMode_(self.timer, NSRunLoopCommonModes)
        elif not on and self.win:
            self.timer.invalidate()
            self.win.orderOut_(None)
            self.win = self.timer = None

    def _follow(self):
        p = NSEvent.mouseLocation()
        self.win.setFrameOrigin_((p.x - self.SIZE / 2, p.y - self.SIZE / 2))


class Interface(NSObject):
    """The app's delegate. `info` is an object with url(), phones(), control(), screen(), login() and the actions."""

    def initWithInfo_(self, info):
        self = objc.super(Interface, self).init()
        self.info, self.win, self.shown, self.halo = info, None, None, Halo()
        return self

    # start and finish

    @objc.python_method
    def run(self, show, stop):
        """Blocks until the person quits or `stop` is set."""
        app = NSApplication.sharedApplication()
        app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)     # menu bar only, no Dock icon
        app.setDelegate_(self)
        self.stop = stop
        self.item = NSStatusBar.systemStatusBar().statusItemWithLength_(-2)
        self.item.button().setImage_(menu_icon())
        self.menu = NSMenu.alloc().init()
        self.menu.setAutoenablesItems_(False)
        self.m_phone = self._item("", None)
        self.m_phone.setEnabled_(False)
        self.menu.addItem_(NSMenuItem.separatorItem())
        self._item("Show QR Code…", "showWindow:")
        self.m_login = self._item("Start at Login", "toggleLogin:")
        self.menu.addItem_(NSMenuItem.separatorItem())
        self._item("Quit Couchpad", "quit:", "q")
        self.item.setMenu_(self.menu)
        self.menu.setDelegate_(self)
        self.refresh()
        self.timer = NSTimer.timerWithTimeInterval_repeats_block_(0.5, True, lambda t: self.tick())
        NSRunLoop.currentRunLoop().addTimer_forMode_(self.timer, NSRunLoopCommonModes)
        if show:
            self.showWindow_(None)
        app.run()

    @objc.python_method
    def _item(self, title, action, key=""):
        it = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
        it.setTarget_(self)
        self.menu.addItem_(it)
        return it

    @objc.python_method
    def tick(self):
        if self.stop.is_set():                           # Ctrl+C or a signal
            NSApplication.sharedApplication().terminate_(None)
        elif self.win and self.win.isVisible():
            self.refresh()

    @objc.python_method
    def set_halo(self, on):
        """From any thread."""
        AppHelper.callAfter(self.halo.set, bool(on))

    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):
        self.showWindow_(None)                           # Couchpad opened again while running
        return True

    def applicationWillTerminate_(self, note):
        self.halo.set(False)
        self.info.finish()

    def menuWillOpen_(self, menu):
        self.refresh()

    # window

    @objc.python_method
    def _label(self, y, h, size, bold=False, color=None):
        t = NSTextField.wrappingLabelWithString_("")
        t.setFrame_(NSMakeRect(PAD, y, W - 2 * PAD, h))
        t.setAlignment_(NSTextAlignmentCenter)
        t.setFont_(NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size))
        t.setTextColor_(color or NSColor.labelColor())
        t.setSelectable_(False)
        self.win.contentView().addSubview_(t)
        return t

    @objc.python_method
    def _button(self, title, action, x, y, w):
        b = NSButton.buttonWithTitle_target_action_(title, self, action)
        b.setFrame_(NSMakeRect(x, y, w, 30))
        self.win.contentView().addSubview_(b)
        return b

    @objc.python_method
    def build(self):
        w = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, W, H), NSWindowStyleMaskTitled | NSWindowStyleMaskClosable, NSBackingStoreBuffered, False)
        w.setReleasedWhenClosed_(False)
        w.setTitle_("Couchpad")
        self.win = w
        grey, side = NSColor.secondaryLabelColor(), 228
        self._label(H - 52, 28, 20, True).setStringValue_("Connect your phone")
        self._label(H - 92, 36, 13, color=grey).setStringValue_("Scan the code with your camera.\nBoth on the same Wi-Fi.")
        self.qr = NSImageView.alloc().initWithFrame_(NSMakeRect((W - side) / 2, H - 334, side, side))
        self.qr.setImageScaling_(3)
        self.qr.setAccessibilityLabel_("QR code to connect your phone")
        w.contentView().addSubview_(self.qr)
        self.phone = self._label(H - 366, 20, 13, True)
        self.copy = self._button("Copy Link", "copyLink:", (W - 120) / 2, H - 404, 120)
        half = (W - 2 * PAD - 8) / 2
        self.b_control = self._button("", "allowControl:", PAD, 112, half)
        self.b_screen = self._button("", "allowScreen:", PAD + half + 8, 112, half)
        self.note = self._label(48, 58, 11, color=grey)
        self.login = self._button("Start at login", "toggleLogin:", (W - 120) / 2, 14, 130)
        self.login.setButtonType_(NSButtonTypeSwitch)
        w.center()

    @objc.python_method
    def refresh(self):
        i = self.info
        n = i.phones()
        status = "Phone connected" if n == 1 else f"{n} phones connected" if n else "Waiting for your phone"
        self.m_phone.setTitle_(status)
        login = i.login()                                # None: not available when running from the source
        self.m_login.setState_(1 if login else 0)
        self.m_login.setEnabled_(login is not None)
        if not self.win:
            return
        url = i.url()
        if url != self.shown:                            # also when the Mac changes networks
            self.shown = url
            self.qr.setImage_(qr_image(url))
        self.phone.setStringValue_(status)
        self.phone.setTextColor_(NSColor.systemGreenColor() if n else NSColor.secondaryLabelColor())
        control, screen = i.control(), i.screen()
        self.b_control.setTitle_("✓ Accessibility" if control else "Allow Control…")
        self.b_control.setEnabled_(not control)
        self.b_screen.setTitle_("✓ Screen" if screen else "Allow Screen…")
        self.b_screen.setEnabled_(not screen)
        self.note.setStringValue_(
            "Couchpad stays in the menu bar.\nYou can close this window." if control and screen else
            "Accessibility lets your phone control the Mac. Screen Recording lets it see your windows. Reopen Couchpad after allowing them.")
        self.login.setState_(1 if login else 0)
        self.login.setHidden_(login is None)

    def showWindow_(self, sender):
        if not self.win:
            self.build()
        self.refresh()
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.win.makeKeyAndOrderFront_(None)

    def copyLink_(self, sender):
        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        pb.setString_forType_(self.info.url(), NSPasteboardTypeString)
        self.copy.setTitle_("Copied!")
        AppHelper.callLater(1.5, self.copy.setTitle_, "Copy Link")

    def allowControl_(self, sender):
        NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(self.info.CONTROL_PANE))

    def allowScreen_(self, sender):
        NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(self.info.SCREEN_PANE))

    def toggleLogin_(self, sender):
        try:
            self.info.set_login(not self.info.login())
        except OSError as e:
            log.warning("Could not change Start at Login: %s", e)
        self.refresh()

    def quit_(self, sender):
        NSApplication.sharedApplication().terminate_(None)
