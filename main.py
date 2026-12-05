#!/usr/bin/env python3
"""news-image-20261204 v3 — broadsheet: masthead, hero panorama, 3-column body.

Pure stdlib, offline, deterministic. Writes a 1024x1024 PNG to $MAKEFUN_OUTPUT_DIR
(default "out") / entry.png. All drawing is hand-rolled: Canvas, bitmap fonts
from font_data, hand-drawn icons, deterministic PNG encoder.
"""
import base64
import binascii
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import font_data

W = 1024
H = 1024

PAPER = (246, 241, 229)
INK = (27, 35, 64)
NAVY = (27, 35, 64)
RED = (140, 29, 24)
GOLD = (185, 138, 47)
GOLD_LT = (214, 178, 94)
WHITE = (255, 255, 255)
SKY_TOP = (27, 35, 64)
SKY_MID = (62, 66, 108)
HORIZON = (203, 140, 78)
SKYLINE = (24, 28, 52)
WINDOW = (232, 190, 110)
RULE_LT = (198, 178, 138)
BODY_INK = (38, 38, 38)


class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 3)
        r, g, b = bg
        for i in range(0, len(self.buf), 3):
            self.buf[i] = r
            self.buf[i + 1] = g
            self.buf[i + 2] = b

    def _idx(self, x, y):
        return (y * self.w + x) * 3

    def put(self, x, y, color, alpha=255):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = self._idx(x, y)
            if alpha >= 255:
                self.buf[i], self.buf[i + 1], self.buf[i + 2] = color
            elif alpha > 0:
                inv = 255 - alpha
                self.buf[i] = (color[0] * alpha + self.buf[i] * inv) // 255
                self.buf[i + 1] = (color[1] * alpha + self.buf[i + 1] * inv) // 255
                self.buf[i + 2] = (color[2] * alpha + self.buf[i + 2] * inv) // 255

    def rect(self, x0, y0, x1, y1, color):
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self.w, x1)
        y1 = min(self.h, y1)
        for y in range(y0, y1):
            base = (y * self.w + x0) * 3
            for x in range(x0, x1):
                i = base + (x - x0) * 3
                self.buf[i], self.buf[i + 1], self.buf[i + 2] = color

    def disc(self, cx, cy, r, color):
        for dy in range(-r, r + 1):
            dx = int((r * r - dy * dy) ** 0.5)
            for x in range(cx - dx, cx + dx + 1):
                self.put(x, cy + dy, color)

    def ring(self, cx, cy, r0, r1, color):
        for dy in range(-r1, r1 + 1):
            for x in range(cx - r1, cx + r1 + 1):
                d2 = (x - cx) ** 2 + dy * dy
                if r0 * r0 <= d2 <= r1 * r1:
                    self.put(x, cy + dy, color)

    def line(self, x0, y0, x1, y1, color, w=1):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x, y = x0, y0
        while True:
            if w <= 1:
                self.put(x, y, color)
            else:
                self.disc(x, y, w // 2, color)
            if x == x1 and y == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy

    def poly(self, pts, color):
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for y in range(min(ys), max(ys) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    t = (y - y0) / (y1 - y0)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                for x in range(int(xs[k]), int(xs[k + 1]) + 1):
                    self.put(x, y, color)

    def star(self, cx, cy, r_out, r_in, n, color, rot=-90.0):
        import math
        pts = []
        for i in range(2 * n):
            r = r_out if i % 2 == 0 else r_in
            a = math.radians(rot + i * 180.0 / n)
            pts.append((int(cx + r * math.cos(a)), int(cy + r * math.sin(a))))
        self.poly(pts, color)

    def vgrad(self, y0, y1, c_top, c_bot):
        for y in range(y0, y1):
            t = (y - y0) / max(1, y1 - y0 - 1)
            c = tuple(int(c_top[i] + (c_bot[i] - c_top[i]) * t) for i in range(3))
            self.rect(0, y, self.w, y + 1, c)


def _chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(
        ">I", binascii.crc32(tag + data) & 0xFFFFFFFF)


def png_bytes(cv):
    raw = bytearray()
    for y in range(cv.h):
        raw.append(0)
        raw += cv.buf[y * cv.w * 3:(y + 1) * cv.w * 3]
    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    comp = zlib.compress(bytes(raw), 9)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", comp) + _chunk(b"IEND", b""))

FONTS = font_data.load()
_GLYPHS = {}


def _glyphs(name):
    if name not in _GLYPHS:
        f = FONTS[name]
        out = {}
        for k, v in f["glyphs"].items():
            out[int(k)] = (v[0], v[1], v[2], v[3], v[4],
                           base64.b64decode(v[5]))
        _GLYPHS[name] = (f["ascent"], f["descent"], out)
    return _GLYPHS[name]


def text_width(text, name, tracking=0):
    _, _, g = _glyphs(name)
    total = 0
    for ch in text:
        gv = g.get(ord(ch))
        total += gv[0] if gv else g.get(32, (10,))[0]
        total += tracking
    return total - tracking if text else 0


def draw_text(cv, text, x, baseline, name, color, tracking=0, align="left"):
    asc, _, g = _glyphs(name)
    w = text_width(text, name, tracking)
    if align == "center":
        x = x - w // 2
    elif align == "right":
        x = x - w
    pen = x
    for ch in text:
        gv = g.get(ord(ch))
        if gv is None:
            pen += g.get(32, (10,))[0] + tracking
            continue
        adv, xoff, yoff, gw, gh, bmp = gv
        top = baseline - asc + yoff
        for row in range(gh):
            for col in range(gw):
                a = bmp[row * gw + col]
                if a:
                    cv.put(pen + xoff + col, top + row, color, a)
        pen += adv + tracking
    return pen


def wrap_text(text, name, maxw, tracking=0):
    words = text.split(" ")
    lines = []
    cur = ""
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if text_width(trial, name, tracking) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def draw_lines(cv, lines, x, first_baseline, name, color, lh, tracking=0,
               align="left", maxw=None):
    y = first_baseline
    for ln in lines:
        if align == "center":
            draw_text(cv, ln, x + (maxw or 0) // 2, y, name, color, tracking,
                      align="center")
        else:
            draw_text(cv, ln, x, y, name, color, tracking, align=align)
        y += lh
    return y

def icon_medal(cv, cx, cy, s):
    # red ribbon + gold medal disc + star
    cv.poly([(cx - s // 2, cy - s), (cx - s // 6, cy - s // 4),
             (cx - s // 2, cy + s // 6)], RED)
    cv.poly([(cx + s // 2, cy - s), (cx + s // 6, cy - s // 4),
             (cx + s // 2, cy + s // 6)], (168, 52, 40))
    r = s * 3 // 5
    cv.disc(cx, cy + s // 5, r, GOLD)
    cv.ring(cx, cy + s // 5, r - 3, r, GOLD_LT)
    cv.star(cx, cy + s // 5, r * 2 // 3, r // 3, 5, WHITE)


def icon_chip(cv, cx, cy, s):
    # dark square, gold core, pins on four sides
    h = s // 2
    cv.rect(cx - h, cy - h, cx + h, cy + h, INK)
    cv.rect(cx - h // 2, cy - h // 2, cx + h // 2, cy + h // 2, GOLD)
    cv.rect(cx - h // 4, cy - h // 4, cx + h // 4, cy + h // 4, (232, 190, 110))
    for k in (-1, 0, 1):
        off = k * s // 3
        cv.rect(cx + off - 2, cy - h - 6, cx + off + 2, cy - h, GOLD)
        cv.rect(cx + off - 2, cy + h, cx + off + 2, cy + h + 6, GOLD)
        cv.rect(cx - h - 6, cy + off - 2, cx - h, cy + off + 2, GOLD)
        cv.rect(cx + h, cy + off - 2, cx + h + 6, cy + off + 2, GOLD)


def icon_gavel(cv, cx, cy, s):
    # head as a rotated bar, handle, sounding block
    import math
    a = math.radians(-35)
    dx, dy = math.cos(a), math.sin(a)
    px, py = -dy, dx
    hw, hh = s // 2, s // 5
    pts = []
    for sx, sy in ((hw, hh), (hw, -hh), (-hw, -hh), (-hw, hh)):
        pts.append((int(cx + sx * dx + sy * px), int(cy + sx * dy + sy * py)))
    cv.poly(pts, (122, 82, 44))
    cv.line(cx - int(6 * dx), cy - int(6 * dy),
            cx + int(s * 0.9 * dx), cy + int(s * 0.9 * dy), (90, 60, 30), 4)
    cv.rect(cx - s // 2, cy + s // 2, cx + s // 2, cy + s // 2 + 5, (90, 60, 30))


def icon_parliament(cv, cx, cy, s):
    # pediment triangle, columns, base steps
    cv.poly([(cx - s // 2, cy - s // 4), (cx + s // 2, cy - s // 4),
             (cx, cy - s // 2)], INK)
    cv.disc(cx, cy - s // 3, s // 10, GOLD)
    for k in (-2, -1, 0, 1, 2):
        x = cx + k * s // 5
        cv.rect(x - 3, cy - s // 4, x + 3, cy + s // 3, INK)
    cv.rect(cx - s // 2, cy + s // 3, cx + s // 2, cy + s // 3 + 4, INK)
    cv.rect(cx - s // 2 - 4, cy + s // 3 + 5, cx + s // 2 + 4,
            cy + s // 3 + 9, GOLD)


def icon_ballot(cv, cx, cy, s):
    # ballot box, slot, paper slip, green check
    cv.rect(cx - s // 2, cy - s // 6, cx + s // 2, cy + s // 2, (232, 226, 210))
    cv.rect(cx - s // 2, cy - s // 6, cx + s // 2, cy - s // 6 + 5, INK)
    cv.rect(cx - s // 4, cy - s // 6 + 2, cx + s // 4, cy - s // 6 + 4, PAPER)
    cv.poly([(cx - s // 5, cy - s // 2), (cx + s // 5, cy - s // 2),
             (cx + s // 5, cy - s // 6), (cx - s // 5, cy - s // 6)], WHITE)
    cv.line(cx - s // 3, cy + s // 8, cx - s // 8, cy + s // 4, (34, 120, 60), 4)
    cv.line(cx - s // 8, cy + s // 4, cx + s // 3, cy - s // 8, (34, 120, 60), 4)


def icon_coin(cv, cx, cy, s):
    # gold coin with down arrow
    r = s // 2
    cv.disc(cx, cy - s // 6, r, GOLD)
    cv.ring(cx, cy - s // 6, r - 3, r, GOLD_LT)
    cv.disc(cx, cy - s // 6, r // 2, (232, 190, 110))
    cv.line(cx, cy + s // 6, cx, cy + s // 2, RED, 5)
    cv.poly([(cx - s // 4, cy + s // 4), (cx + s // 4, cy + s // 4),
             (cx, cy + s // 2 + 4)], RED)


def icon_burst(cv, cx, cy, s):
    # explosion starburst: red outer rays, gold mid, white core
    cv.star(cx, cy, s, s // 3, 10, RED, rot=-90)
    cv.star(cx, cy, s * 3 // 4, s // 4, 10, GOLD, rot=-72)
    cv.star(cx, cy, s // 2, s // 5, 8, WHITE, rot=-90)
    cv.disc(cx, cy, s // 6, (255, 240, 200))

STARS = [(330, 118), (420, 132), (520, 112), (610, 140), (700, 116),
         (760, 132), (880, 108), (960, 150), (370, 160), (560, 168),
         (660, 108), (990, 120), (300, 140), (470, 150)]
SKYLINE_BLDGS = [(300, 42), (340, 60), (385, 36), (425, 55), (465, 30),
           (505, 62), (550, 40), (590, 58), (640, 34), (680, 56),
           (725, 44), (770, 62), (815, 38), (860, 58), (905, 36),
           (950, 54), (990, 44)]


def draw_globe(cv, cx, cy, r):
    cv.disc(cx, cy, r, (46, 74, 122))
    cv.disc(cx - r // 3, cy - r // 4, r // 3, (86, 130, 84))
    cv.disc(cx + r // 4, cy + r // 5, r // 4, (86, 130, 84))
    cv.disc(cx + r // 6, cy - r // 2, r // 5, (110, 150, 100))
    cv.disc(cx - r // 2, cy + r // 3, r // 6, (110, 150, 100))
    cv.ring(cx, cy, r - 2, r, GOLD_LT)
    cv.line(cx - r, cy, cx + r, cy, (120, 150, 190), 1)
    # meridian ellipse approximated by two arcs of discs
    for dy in range(-r, r + 1):
        dx = int(((r * r - dy * dy) ** 0.5) * 0.45)
        cv.put(cx - dx, cy + dy, (120, 150, 190))
        cv.put(cx + dx, cy + dy, (120, 150, 190))


def draw_panorama(cv):
    y0, y1 = 100, 248
    # dusk sky: navy top -> warm horizon
    for y in range(y0, y1):
        t = (y - y0) / (y1 - y0 - 1)
        if t < 0.55:
            u = t / 0.55
            c = tuple(int(SKY_TOP[i] + (SKY_MID[i] - SKY_TOP[i]) * u)
                      for i in range(3))
        else:
            u = (t - 0.55) / 0.45
            c = tuple(int(SKY_MID[i] + (HORIZON[i] - SKY_MID[i]) * u)
                      for i in range(3))
        cv.rect(0, y, W, y + 1, c)
    for sx, sy in STARS:
        cv.star(sx, sy, 4, 2, 4, WHITE)
    # crescent moon top-right
    cv.disc(918, 128, 18, (240, 214, 150))
    cv.disc(926, 124, 16, SKY_MID)
    # globe, left
    draw_globe(cv, 152, 176, 56)
    # explosion burst above the skyline, right of centre
    icon_burst(cv, 836, 158, 34)
    # city skyline silhouette with lit windows
    base = 248
    for i, (bx, bh) in enumerate(SKYLINE_BLDGS):
        bw = 44
        cv.rect(bx, base - bh, bx + bw, base, SKYLINE)
        for wy in range(base - bh + 8, base - 6, 12):
            for wx in (bx + 8, bx + 22, bx + 34):
                if (wx + wy + i) % 3 == 0:
                    cv.rect(wx, wy, wx + 4, wy + 5, WINDOW)
    # navy caption strip at the panorama bottom
    cv.rect(0, 248, W, 272, NAVY)
    draw_text(cv, "THE DAY IN ONE PICTURE — KYIV MOURNS, OSLO DECIDES, "
                 "WASHINGTON GRILLS", 512, 265, "R20", WHITE, align="center")

LEAD_KICKER = "UKRAINE · WAR IN EUROPE"
LEAD_HEAD = "MISSILE HITS KYIV MALL, 4 DEAD"
LEAD_DECK = ("A Russian missile hits a shopping centre roof in Obolon; "
             "a fifth person dies in the morning attacks. Bridges, rail "
             "and energy are hit in seven regions.")

TIMELINE = [
    ("07:00", "KYIV", "Mall strike kills 4; fifth dies in raids."),
    ("09:30", "WASHINGTON", "Rubio: Russia not serious about peace."),
    ("12:00", "KATHMANDU", "Nepal flood toll hits 5,366."),
    ("14:00", "OSLO", "Nobel chair ousted in shock vote."),
    ("16:00", "WASHINGTON", "Huang grilled on chips in Senate."),
    ("18:00", "TEL AVIV", "Bennett MPs back Eisenkot."),
]

FEATURES = [
    ("U.S. · POLITICS", "TRUMP HAILS NOBEL OUSTER",
     "\u201cPolitically controlled,\u201d he says; Oslo says no.",
     icon_medal),
    ("TECH · CHIPS", "HUANG GRILLED ON CHINA CHIPS",
     "He admits some Nvidia chips were smuggled to China.",
     icon_chip),
]

CARDS = [
    ("U.S. · CONGRESS", "EPSTEIN BILL HEADS TO TRUMP",
     "Senate passes files bill; survivors may sue the DOJ.", icon_gavel),
    ("ISRAEL · POLITICS", "BENNETT MPs DEFECT",
     "Six Bennett MPs break ranks; deadline looms.", icon_parliament),
    ("INDIA · PARLIAMENT", "WOMEN\u2019S QUOTA BILLS PASS",
     "Three bills clear Parliament; quotas move closer.", icon_ballot),
    ("MARKETS · CRYPTO", "BITCOIN TUMBLES 10%",
     "Falls to $53,018, lowest since May 2024.", icon_coin),
]

REGIONS = [
    ("EUROPE", ["Russia summons French, British envoys",
                "EU to phase out Russian gas by 2027",
                "Germany deploys Arrow defence first"]),
    ("MIDDLE EAST", ["UAE quits Sudan Quad over ceasefire split",
                     "Saudi nuclear deal faces key Senate vote",
                     "500 Gaza troops may deploy in 60 days"]),
    ("ASIA-PACIFIC", ["Hasina postpones return to Bangladesh",
                      "Turkey quake 5.5 hits Corum",
                      "ADB approves $350m for Bangladesh schools"]),
    ("AMERICAS", ["Trump grants pardons to 63 people",
                  "Venezuela to join IMF Article IV by mid-2027",
                  "Ecuador journalist murder condemned"]),
]

TICKER_ITEMS = [
    "Gukesh draws Game 8, 3-5 down",
    "Google launches Gemini 4 Live",
    "OpenAI reverses Cursor cutoff",
    "Hakimi is African Player of the Year",
    "Strongest El Nino on record",
    "Billionaires top 3,000 — $20tn",
    "Hasan faces firing squad",
    "UN seeks $2.8bn for Africa hunger",
]

def draw_masthead(cv):
    draw_text(cv, "ONE DAY · ONE PICTURE · 33 STORIES", 512, 20, "B18",
              NAVY, tracking=3, align="center")
    title = "THE WORLD IN ONE PICTURE"
    font = "B56" if text_width(title, "B56") <= 960 else "B40"
    draw_text(cv, title, 512, 74, font, NAVY, align="center")
    draw_text(cv, "FRIDAY · 4 DECEMBER 2026", 512, 92, "B18", RED,
              tracking=2, align="center")
    cv.rect(20, 96, 1004, 98, RED)

def draw_timeline(cv):
    draw_text(cv, "THE DAY IN TIME", 20, 306, "B22", NAVY)
    cv.rect(20, 312, 312, 314, GOLD)
    for i, (t, city, txt) in enumerate(TIMELINE):
        y0 = 322 + i * 75
        draw_text(cv, t, 20, y0 + 22, "B22", NAVY)
        tx = 20 + text_width(t, "B22") + 8
        draw_text(cv, city, tx, y0 + 22, "B18", RED)
        lines = wrap_text(txt, "R20", 292)[:2]
        draw_lines(cv, lines, 20, y0 + 46, "R20", BODY_INK, 22)


def draw_centre(cv):
    draw_text(cv, LEAD_KICKER, 336, 306, "B18", RED)
    head = wrap_text(LEAD_HEAD, "B30", 352)
    draw_lines(cv, head, 336, 342, "B30", NAVY, 36)
    deck = wrap_text(LEAD_DECK, "R20", 352)
    draw_lines(cv, deck, 336, 404, "R20", BODY_INK, 22)
    cv.rect(336, 504, 688, 505, RULE_LT)
    for j, (kick, head_txt, body_txt, icon_fn) in enumerate(FEATURES):
        y0 = 512 + j * 132
        draw_text(cv, kick, 336, y0 + 20, "B18", RED)
        hl = wrap_text(head_txt, "B22", 280)[:2]
        draw_lines(cv, hl, 336, y0 + 46, "B22", NAVY, 25)
        bl = wrap_text(body_txt, "R20", 352)[:2]
        draw_lines(cv, bl, 336, y0 + 95, "R20", BODY_INK, 21)
        icon_fn(cv, 664, y0 + 30, 32)
        if j == 0:
            cv.rect(336, y0 + 128, 688, y0 + 129, RULE_LT)


def draw_right(cv):
    for i, (kick, head_txt, body_txt, icon_fn) in enumerate(CARDS):
        y0 = 282 + i * 122
        if i > 0:
            cv.rect(712, y0, 1004, y0 + 1, RULE_LT)
        draw_text(cv, kick, 712, y0 + 20, "B18", RED)
        hl = wrap_text(head_txt, "B22", 244)[:2]
        draw_lines(cv, hl, 712, y0 + 46, "B22", NAVY, 25)
        bl = wrap_text(body_txt, "R20", 292)[:2]
        draw_lines(cv, bl, 712, y0 + 95, "R20", BODY_INK, 21)
        icon_fn(cv, 976, y0 + 26, 30)


def draw_body(cv):
    cv.rect(324, 282, 325, 770, RULE_LT)
    cv.rect(700, 282, 701, 770, RULE_LT)
    draw_timeline(cv)
    draw_centre(cv)
    draw_right(cv)

def draw_regions(cv):
    draw_text(cv, "AROUND THE WORLD", 20, 796, "B22", NAVY)
    cv.rect(20, 802, 1004, 804, GOLD)
    col_x = [20, 270, 520, 770]
    for ci, (name, briefs) in enumerate(REGIONS):
        x = col_x[ci]
        draw_text(cv, name, x, 824, "B18", RED)
        y = 846
        for b in briefs:
            lines = wrap_text(b, "R20", 236)[:2]
            y = draw_lines(cv, lines, x, y, "R20", BODY_INK, 19)
            y += 3


def draw_ticker(cv):
    cv.rect(0, 960, W, H, NAVY)
    items = "  •  ".join(TICKER_ITEMS)
    prefix = "ALSO TODAY  •  "
    pw = text_width(prefix, "B18")
    draw_text(cv, prefix, 20, 978, "B18", GOLD_LT)
    # wrap manually: first line shares width with the prefix, later lines
    # use the full width
    words = items.split(" ")
    lines = []
    cur = ""
    maxw = 984 - pw - 8
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if text_width(trial, "R20") <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
            maxw = 984
    if cur:
        lines.append(cur)
    y = 978
    for i, ln in enumerate(lines[:3]):
        x = 20 + pw + 8 if i == 0 else 20
        draw_text(cv, ln, x, y, "R20", WHITE)
        y += 20


def main():
    cv = Canvas(W, H, PAPER)
    draw_masthead(cv)
    draw_panorama(cv)
    cv.rect(20, 276, 1004, 278, GOLD)
    draw_body(cv)
    cv.rect(20, 774, 1004, 776, GOLD)
    draw_regions(cv)
    draw_ticker(cv)
    data = png_bytes(cv)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "out")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)
    import hashlib
    print("masthead 0-98, panorama 100-272, gold rule 276-278, "
          "body 282-770, gold rule 774-776, regions 782-958, ticker 960-1024")
    print("sha256", hashlib.sha256(data).hexdigest())
    print("bytes", len(data))


if __name__ == "__main__":
    main()
