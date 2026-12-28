"""Draws docs/couch.gif, the pixel-art scene in the README. Run: .venv/bin/python tools/make_gif.py"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

W, H, SCALE, FRAMES, MS = 240, 135, 4, 72, 80
C = dict(wall="#2b2a4c", wall2="#323158", floor="#5a3a3a", floor2="#4b3033", skirt="#1f1e38", rug="#7a4a6b", rug2="#94608a",
         night="#141a3c", star="#dfe6ff", moon="#f6efc4", frame="#8a6a52", couch="#3f8f8a", couch2="#2f716f", couch3="#58aba3",
         pillow="#f2b25c", pillow2="#d8923f", skin="#e8a97c", skin2="#cd8a62", hair="#3a2430", shirt="#f0605a", shirt2="#cc4650",
         jean="#4a66b0", jean2="#3a4f8e", sock="#f4f1e8", dark="#15141f", metal="#c3c7d4", metal2="#8f94a6", wood="#9a6844",
         wood2="#7a4f34", white="#ffffff", glow="#8fe3ff", leaf="#4f9e5b", leaf2="#3a7d4a", pot="#c7683f", lamp="#ffd98a",
         cat="#e99a4b", cat2="#c67a33", desk1="#5a6fd6", desk2="#8f6fd6", desk3="#e08ab5", red="#ff5f57", yellow="#febc2e", green="#28c840")


def ease(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


def cursor(d, x, y):
    for row, n in enumerate((1, 2, 3, 4, 5, 3)):
        d.line((x, y + row, x + n - 1, y + row), fill=C["white"])
        d.point((x + n, y + row), fill=C["dark"])
    d.line((x + 2, y + 6, x + 3, y + 6), fill=C["white"])


def room(d, f):
    d.rectangle((0, 0, W, 108), fill=C["wall"])
    for x in range(0, W, 16):
        d.rectangle((x, 0, x + 7, 108), fill=C["wall2"])
    d.rectangle((0, 106, W, 109), fill=C["skirt"])
    d.rectangle((0, 110, W, H), fill=C["floor"])
    for y in range(116, H, 7):
        d.line((0, y, W, y), fill=C["floor2"])
    d.ellipse((30, 113, 178, 131), fill=C["rug"])
    d.ellipse((40, 116, 168, 128), outline=C["rug2"])
    # window
    d.rectangle((66, 8, 118, 46), fill=C["frame"])
    d.rectangle((69, 11, 115, 43), fill=C["night"])
    for i, (x, y) in enumerate(((74, 16), (84, 24), (78, 35), (108, 34), (95, 38), (89, 14), (111, 15))):
        if (f // 9 + i) % 4:
            d.point((x, y), fill=C["star"])
    d.ellipse((96, 15, 106, 25), fill=C["moon"])
    d.ellipse((93, 14, 102, 23), fill=C["night"])
    d.line((92, 11, 92, 43), fill=C["frame"])
    d.line((69, 27, 115, 27), fill=C["frame"])
    # floor lamp
    d.line((9, 40, 9, 112), fill=C["metal2"], width=2)
    d.rectangle((4, 112, 15, 114), fill=C["metal2"])
    d.polygon(((4, 26), (15, 26), (20, 41), (0, 41)), fill=C["lamp"])
    # plant
    d.polygon(((147, 100), (159, 100), (157, 113), (149, 113)), fill=C["pot"])
    for x, y, c in ((144, 82, "leaf2"), (161, 83, "leaf2"), (148, 74, "leaf"), (157, 75, "leaf"), (153, 70, "leaf")):
        d.line((153, 100, x, y), fill=C[c], width=3)


def couch_back(d):
    d.rounded_rectangle((22, 60, 134, 104), 5, fill=C["couch2"])
    d.rounded_rectangle((26, 62, 77, 92), 4, fill=C["couch"])
    d.rounded_rectangle((80, 62, 131, 92), 4, fill=C["couch"])
    d.line((29, 63, 74, 63), fill=C["couch3"])
    d.line((83, 63, 128, 63), fill=C["couch3"])


def couch_front(d):
    d.rounded_rectangle((22, 91, 134, 107), 3, fill=C["couch"])
    d.line((25, 91, 131, 91), fill=C["couch3"])
    d.rectangle((24, 101, 132, 107), fill=C["couch2"])
    for x in (26, 125):
        d.rectangle((x, 108, x + 4, 113), fill=C["wood2"])
    for x in (14, 128):
        d.rounded_rectangle((x, 74, x + 13, 107), 4, fill=C["couch"])
        d.line((x + 3, 74, x + 10, 74), fill=C["couch3"])
        d.line((x + 12, 80, x + 12, 105), fill=C["couch2"])


def cat(d, f):
    """Asleep on the back of the couch."""
    up = 1 if f % 36 < 18 else 0                         # breathing
    d.ellipse((98, 51 - up, 119, 62), fill=C["cat"])
    for x in (105, 109, 113):
        d.line((x, 52 - up, x, 55), fill=C["cat2"])
    d.ellipse((92, 52, 102, 61), fill=C["cat"])
    d.polygon(((93, 54), (93, 49), (96, 53)), fill=C["cat"])
    d.polygon(((98, 53), (101, 49), (101, 54)), fill=C["cat"])
    d.line((94, 57, 95, 57), fill=C["dark"])
    d.line((98, 57, 99, 57), fill=C["dark"])
    sway = round(2 * math.sin(f / FRAMES * 4 * math.pi))
    d.line((118, 60, 122, 65), fill=C["cat"], width=3)
    d.line((122, 65, 122 + sway, 73), fill=C["cat"], width=3)


def person(d, f, thumb, tap, playing):
    # pillow and head, looking at the screen
    d.rounded_rectangle((25, 74, 43, 92), 4, fill=C["pillow"])
    d.line((28, 90, 41, 90), fill=C["pillow2"])
    d.rounded_rectangle((31, 65, 46, 81), 5, fill=C["skin"])
    d.rounded_rectangle((28, 62, 42, 70), 4, fill=C["hair"])
    d.rounded_rectangle((28, 64, 35, 79), 3, fill=C["hair"])
    d.rectangle((41, 63, 44, 66), fill=C["hair"])
    d.rectangle((36, 72, 37, 75), fill=C["skin2"])       # ear
    d.point((47, 74), fill=C["skin"])                    # nose
    if f % 36 in (20, 21):                               # blink
        d.line((42, 73, 43, 73), fill=C["skin2"])
    else:
        d.rectangle((42, 71, 43, 73), fill=C["dark"])
    d.line((42, 78, 45, 78 - playing), fill=C["dark"])
    d.point((40, 76), fill="#f08f7c")
    d.rectangle((40, 80, 46, 85), fill=C["skin2"])       # neck
    # far leg, knee up
    d.line((82, 87, 98, 70), fill=C["jean2"], width=9)
    d.line((98, 70, 110, 87), fill=C["jean2"], width=8)
    d.ellipse((94, 66, 102, 74), fill=C["jean2"])
    d.rounded_rectangle((106, 85, 118, 91), 2, fill=C["sock"])
    # body
    up = 1 if f % 36 < 18 else 0
    d.rounded_rectangle((42, 79 - up, 82, 92), 5, fill=C["shirt"])
    d.line((47, 90, 80, 90), fill=C["shirt2"], width=2)
    # near leg, stretched; the foot keeps the beat while the video plays
    d.rounded_rectangle((76, 82, 122, 92), 4, fill=C["jean"])
    d.line((80, 91, 120, 91), fill=C["jean2"])
    lean = (2 if (f // 4) % 2 else 0) if playing else 0
    d.polygon(((120, 92), (120, 83), (122 + lean, 74), (128 + lean, 74), (128, 92)), fill=C["sock"])
    d.line((121, 88, 127, 88), fill=C["shirt"])
    # arm and phone
    d.line((51, 84, 62, 88), fill=C["shirt2"], width=7)
    d.line((62, 87, 70, 72), fill=C["skin"], width=5)
    d.polygon(((66, 71), (71, 54), (76, 55), (71, 73)), fill=C["dark"])
    d.polygon(((66, 70), (70, 55), (71, 55), (67, 71)), fill=C["white"] if tap else C["glow"])
    d.rounded_rectangle((67, 66, 75, 74), 2, fill=C["skin"])
    d.line((69, 68, 67 + thumb, 62 - thumb), fill=C["skin"], width=3)


def mac(d, f, cur, state, t):
    # cabinet
    d.rectangle((162, 96, 238, 113), fill=C["wood"])
    d.rectangle((162, 96, 238, 98), fill="#b57d54")
    d.line((200, 99, 200, 113), fill=C["wood2"])
    for x in (196, 204):
        d.point((x, 105), fill=C["lamp"])
    for x in (165, 231):
        d.rectangle((x, 114, x + 4, 118), fill=C["wood2"])
    # screen
    d.polygon(((193, 84), (207, 84), (210, 95), (190, 95)), fill=C["metal2"])
    d.rectangle((186, 94, 214, 95), fill=C["metal"])
    d.rounded_rectangle((162, 38, 238, 86), 3, fill=C["metal"])
    d.rectangle((164, 40, 236, 81), fill=C["dark"])
    x0, y0, x1, y1 = 165, 41, 235, 80
    for y in range(y0, y1 + 1):                          # wallpaper
        d.line((x0, y, x1, y), fill=C[("desk1", "desk2", "desk3")[min(2, (y - y0) // 14)]])
    d.rectangle((x0, y0, x1, y0 + 2), fill="#d9dcf0")
    d.point((x0 + 2, y0 + 1), fill=C["dark"])
    d.rounded_rectangle((184, 74, 216, 79), 1, fill="#c9c6ea")
    for i, c in enumerate(("glow", "green", "yellow", "red", "white")):
        d.rectangle((187 + i * 6, 75, 189 + i * 6, 77), fill=C[c])
    # video window: small while waiting, larger while playing
    k = {"wait": 0, "play": ease(t * 6), "end": 1 - ease(t * 3)}[state]
    a = [round(p + (q - p) * k) for p, q in zip((182, 50, 218, 71), (167, 45, 233, 79))]
    d.rectangle(a, fill="#ececf4")
    for i, c in enumerate(("red", "yellow", "green")):
        d.point((a[0] + 2 + i * 2, a[1] + 1), fill=C[c])
    v = (a[0] + 1, a[1] + 3, a[2] - 1, a[3] - 1)
    d.rectangle(v, fill="#ffb26b")
    mid, vw = (v[1] + v[3]) // 2 + 2, v[2] - v[0]
    r = 4 + round(3 * k)
    cx = v[0] + vw // 2
    d.ellipse((cx - r, mid - r, cx + r, mid + r), fill="#fff0b0")
    d.rectangle((v[0], mid, v[2], v[3]), fill="#7a4a8e")
    if state == "wait":
        d.rectangle((cx - 5, mid - 6, cx + 5, mid + 4), fill=C["dark"])
        d.polygon(((cx - 2, mid - 4), (cx - 2, mid + 2), (cx + 3, mid - 1)), fill=C["white"])
    else:
        for i in range(4):                               # the road goes by
            x = v[0] + (i * 18 - f * 2) % (vw + 1)
            d.line((x, v[3] - 3, min(v[2], x + 6), v[3] - 3), fill="#f6d9ff")
        bob = (f // 3) % 2
        if vw > 40:                                      # a little car
            d.rectangle((cx - 9, v[3] - 9 - bob, cx + 9, v[3] - 5 - bob), fill=C["shirt"])
            d.rectangle((cx - 5, v[3] - 13 - bob, cx + 4, v[3] - 9 - bob), fill=C["glow"])
            for x in (cx - 6, cx + 4):
                d.rectangle((x, v[3] - 5, x + 2, v[3] - 3), fill=C["dark"])
    cursor(d, *cur)


def signal(d, f):
    """Dots travelling from the phone to the Mac."""
    for i in range(4):
        t = (f / 24 + i / 4) % 1
        x, y = 78 + t * 80, 56 - math.sin(t * math.pi) * 16
        s = 1 if 0.1 < t < 0.9 else 0
        d.rectangle((round(x), round(y), round(x) + s, round(y) + s), fill=C["glow"])


def frame(f):
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    home, play = (171, 72), (200, 61)
    if f < 24:
        state, t, k = "wait", 0, ease((f - 4) / 16)
    elif f < 60:
        state, t, k = "play", (f - 24) / 36, 1
    else:
        state, t, k = "end", (f - 60) / 12, 1 - ease((f - 60) / 11)
    cur = [round(a + (b - a) * k) for a, b in zip(home, play)]
    moving, tap = 4 <= f < 20 or f >= 61, 22 <= f < 25
    room(d, f)
    couch_back(d)
    cat(d, f)
    couch_front(d)
    person(d, f, 2 + (round(1.5 * math.sin(f * 0.9)) if moving else 0) - (2 if tap else 0), tap, state == "play")
    mac(d, f, cur, state, t)
    if tap:
        r = 2 + (f - 22) * 2
        d.ellipse((cur[0] - r, cur[1] - r, cur[0] + r, cur[1] + r), outline=C["white"])
    if moving or tap:
        signal(d, f)
    if state == "play":                                  # notes rising from the Mac
        for i in range(2):
            n = (f - 24 + i * 12) % 24
            x, y = 172 + i * 46 + round(2 * math.sin(n / 3)), 34 - n
            d.rectangle((x, y + 4, x + 1, y + 5), fill=C["lamp"])
            d.line((x + 2, y, x + 2, y + 5), fill=C["lamp"])
            d.line((x + 2, y, x + 4, y + 1), fill=C["lamp"])
    return im


def main():
    frames = [frame(f) for f in range(FRAMES)]
    sheet = Image.new("RGB", (W * 3, H))                 # one palette for all the frames: no flicker
    for i, f in enumerate((0, 23, 45)):
        sheet.paste(frames[f], (W * i, 0))
    pal = sheet.quantize(128, dither=Image.Dither.NONE)
    out = [im.quantize(palette=pal, dither=Image.Dither.NONE).resize((W * SCALE, H * SCALE), Image.NEAREST) for im in frames]
    path = Path(__file__).resolve().parent.parent / "docs/couch.gif"
    path.parent.mkdir(exist_ok=True)
    out[0].save(path, save_all=True, append_images=out[1:], duration=MS, loop=0, optimize=False)
    print(path, path.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
