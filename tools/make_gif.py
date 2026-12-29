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


# ---------------- after the scene: one quick card per feature, the phone on the left and the Mac answering on the right

FONT = {k: v.split() for k, v in {                       # 3x5 letters
    "A": "010 101 111 101 101", "B": "110 101 110 101 110", "C": "011 100 100 100 011", "D": "110 101 101 101 110",
    "E": "111 100 110 100 111", "H": "101 101 111 101 101", "I": "111 010 010 010 111", "K": "101 101 110 101 101",
    "L": "100 100 100 100 111", "M": "101 111 111 101 101", "N": "110 101 101 101 101", "O": "010 101 101 101 010",
    "P": "110 101 110 100 100", "R": "110 101 110 101 101", "S": "011 100 010 001 110", "T": "111 010 010 010 010",
    "U": "101 101 101 101 111", "V": "101 101 101 101 010", "W": "101 101 111 111 101", "Y": "101 101 010 010 010",
    "F": "111 100 110 100 100", "G": "011 100 101 101 011", " ": "000 000 000 000 000"}.items()}
BARS = ("desk1", "green", "yellow")
CARD = 22                                                # frames per feature


def text(d, x, y, s, color, size=1):
    for i, ch in enumerate(s):
        for r, row in enumerate(FONT[ch]):
            for c, on in enumerate(row):
                if on == "1":
                    px, py = x + (i * 4 + c) * size, y + r * size
                    d.rectangle((px, py, px + size - 1, py + size - 1), fill=color)


def finger(d, x, y, down):
    if down:
        d.ellipse((x - 5, y - 5, x + 5, y + 5), outline=C["white"])
    d.rounded_rectangle((x - 2, y, x + 3, y + 14), 2, fill=C["skin"])
    d.rounded_rectangle((x - 4, y + 9, x + 8, y + 19), 3, fill=C["skin"])


def window(d, a, color, bar="#ececf4"):
    d.rectangle(a, fill=color)
    d.rectangle((a[0], a[1], a[2], a[1] + 4), fill=bar)
    for i, c in enumerate(("red", "yellow", "green")):
        d.point((a[0] + 2 + i * 3, a[1] + 2), fill=C[c])


def trackpad(d, n):
    k = ease(n / 14)
    x, y = 44 + round(24 * k), 100 - round(34 * k)
    d.rounded_rectangle((35, 45, 79, 108), 4, fill=C["wall2"])
    for i in range(1, 5):                                # the trail of the finger
        j = ease((n - i * 2) / 14)
        d.point((44 + round(24 * j), 100 - round(34 * j)), fill=C["glow"])
    window(d, (150, 58, 194, 86), "#ffb26b")
    cur = (126 + round(52 * k), 90 - round(20 * k))
    cursor(d, *cur)
    if n in (16, 17, 18):
        d.ellipse((cur[0] - 6, cur[1] - 6, cur[0] + 6, cur[1] + 6), outline=C["white"])
    finger(d, x, y, n in (16, 17, 18))


def typing(d, n):
    word = "HELLO COUCH"[:max(0, n - 1) * 11 // 17]
    d.rectangle((35, 47, 79, 57), fill=C["wall2"])
    text(d, 36, 50, word[-10:], C["white"])
    hit = n % 27
    for i in range(20):
        x, y = 35 + i % 5 * 9, 68 + i // 5 * 10
        d.rounded_rectangle((x, y, x + 7, y + 8), 1, fill=C["glow"] if 1 < n < 19 and i == hit * 7 % 20 else C["metal2"])
    window(d, (118, 50, 216, 92), C["white"])
    text(d, 124, 66, word, C["dark"], 2)
    if n % 6 < 4:
        d.rectangle((124 + len(word) * 8, 66, 125 + len(word) * 8, 75), fill=C["desk1"])


def desk(d, a, n):
    """A small desktop, used on both screens."""
    x0, y0, x1, y1 = a
    w, h = x1 - x0, y1 - y0
    d.rectangle(a, fill=C["desk2"])
    window(d, (x0 + w // 10, y0 + h // 6, x0 + w * 6 // 10, y0 + h * 7 // 10), "#ffb26b")
    window(d, (x0 + w // 2, y0 + h // 3, x0 + w * 9 // 10, y0 + h * 8 // 10), C["glow"])
    cursor(d, x0 + round(w * (0.15 + 0.6 * ease(n / 16))), y0 + round(h * (0.7 - 0.25 * ease(n / 16))))


def screen_view(d, n):
    desk(d, (35, 56, 79, 86), n)
    desk(d, (112, 42, 222, 100), n)
    for i in range(3):                                   # the picture travelling to the phone
        x = 104 - ((n * 2 + i * 8) % 24)
        d.rectangle((x, 70, x + 1, 71), fill=C["glow"])


def music(d, n):
    def disc(cx, cy, r, turn):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=C["dark"], outline=C["metal2"])
        d.ellipse((cx - r + 3, cy - r + 3, cx + r - 3, cy + r - 3), outline=C["wall2"])
        d.ellipse((cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2), fill=C["desk3"])
        x, y = cx + math.cos(turn) * r / 3, cy + math.sin(turn) * r / 3
        d.rectangle((round(x) - 1, round(y) - 1, round(x) + 1, round(y) + 1), fill=C["lamp"])
        d.point((cx, cy), fill=C["white"])

    skipped = n >= 12
    disc(57, 64, 19, n / 2)
    for x, way in ((43, -1), (71, 1)):
        for dx in (0, 4):
            tip = x + dx + way * 2
            d.polygon(((x + dx - way * 2, 93), (x + dx - way * 2, 101), (tip, 97)), fill=C["white"])
    d.ellipse((50, 90, 64, 104), fill=C["shirt"])
    d.rectangle((54, 94, 55, 100), fill=C["white"])
    d.rectangle((59, 94, 60, 100), fill=C["white"])
    for i in range(12):                                  # equaliser
        h = 4 + round(22 * abs(math.sin(n * 0.7 + i * (1.9 if skipped else 1.1))))
        d.rectangle((118 + i * 8, 90 - h, 123 + i * 8, 90), fill=C[BARS[skipped + 1 if i % 3 else 0]])
    text(d, 118, 46, "SUMMER DAYS" if skipped else "NIGHT DRIVE", C["white"], 2)
    if 10 <= n < 16:
        finger(d, 66 - (n - 10) * 4, 64, n < 13)


def switcher(d, rows, pick):
    """The list on the phone."""
    d.rectangle((35, 44, 79, 50), fill=C["wall2"])
    for i, color in enumerate(rows):
        y = 56 + i * 16
        d.rounded_rectangle((35, y, 79, y + 12), 2, fill=C["wall2"], outline=C["desk3"] if i == pick else None)
        d.rectangle((38, y + 3, 44, y + 9), fill=C[color])
        d.line((48, y + 5, 74, y + 5), fill=C["white"])
        d.line((48, y + 8, 66, y + 8), fill=C["metal2"])


def windows(d, n):
    pick = 2 if n >= 10 else 0
    switcher(d, ("desk1", "shirt", "green"), pick)
    places = ((114, 40, 178, 78), (138, 54, 202, 92), (162, 68, 226, 106))
    for i in sorted(range(3), key=lambda i: (i == pick and n >= 12, i)) if pick else (2, 1, 0):
        window(d, places[i], C[("desk1", "shirt", "green")[i]])
    if 8 <= n < 14:
        finger(d, 60, 94, n >= 10)


def tabs(d, n):
    pick = 1 if n >= 10 else 0
    colors = ("shirt", "desk1", "green")
    switcher(d, colors, pick)
    window(d, (112, 42, 224, 104), "#ececf4", C["metal2"])
    for i, color in enumerate(colors):
        x = 126 + i * 30
        d.rectangle((x, 43, x + 27, 51), fill="#ececf4" if i == pick else C["metal"])
        d.rectangle((x + 2, 45, x + 6, 49), fill=C[color])
    d.rectangle((118, 58, 218, 98), fill=C[colors[pick]])
    for y in (66, 74, 82):
        d.line((126, y, 210 - (y % 3) * 14, y), fill=C["white"])
    if 8 <= n < 14:
        finger(d, 60, 78, n >= 10)


FEATURES = (("TRACKPAD", trackpad), ("LIVE TYPING", typing), ("SEE THE SCREEN", screen_view),
            ("MUSIC PLAYER", music), ("WINDOWS", windows), ("BROWSER TABS", tabs))


def feature(i, n):
    title, draw = FEATURES[i]
    im = Image.new("RGB", (W, H), C["night"])
    d = ImageDraw.Draw(im)
    for j in range(24):                                  # stars
        if (n // 4 + j) % 5:
            d.point((j * 53 % W, j * 37 % H), fill=C["frame"] if j % 3 else C["star"])
    text(d, (W - (len(title) * 4 - 1) * 3) // 2, 10, title, C["lamp"], 3)
    d.rounded_rectangle((30, 34, 84, 122), 8, fill=C["dark"], outline=C["metal2"])     # phone
    d.line((50, 38, 64, 38), fill=C["metal2"])
    if draw not in (screen_view,):
        d.rectangle((168, 108, 182, 114), fill=C["metal2"])
    d.rounded_rectangle((108, 36, 228, 108), 3, outline=C["metal"], width=3)          # Mac
    d.rectangle((150, 115, 186, 116), fill=C["metal"])
    d.rectangle((163, 108, 173, 115), fill=C["metal2"])
    draw(d, n)
    for j in range(len(FEATURES)):
        x = W // 2 - 24 + j * 9
        d.rectangle((x, 128, x + 4, 130), fill=C["glow"] if j == i else C["skirt"])
    if n < 3:                                            # a quick wipe in
        d.rectangle((W * (n + 1) // 4, 0, W, H), fill=C["skirt"])
    return im


def main():
    frames = [frame(f) for f in range(FRAMES)]
    frames += [feature(i, n) for i in range(len(FEATURES)) for n in range(CARD)]
    picks = (0, 23, 45, *(FRAMES + i * CARD + 13 for i in range(len(FEATURES))))
    sheet = Image.new("RGB", (W * len(picks), H))        # one palette for all the frames: no flicker
    for i, f in enumerate(picks):
        sheet.paste(frames[f], (W * i, 0))
    pal = sheet.quantize(128, dither=Image.Dither.NONE)
    out = [im.quantize(palette=pal, dither=Image.Dither.NONE).resize((W * SCALE, H * SCALE), Image.NEAREST) for im in frames]
    path = Path(__file__).resolve().parent.parent / "docs/couch.gif"
    path.parent.mkdir(exist_ok=True)
    out[0].save(path, save_all=True, append_images=out[1:], duration=MS, loop=0, optimize=False)
    print(path, path.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
