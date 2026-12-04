import base64
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import font_data

W = 1024
H = 1024

NAVY = (18, 27, 68)
NAVY2 = (30, 44, 96)
GOLD = (214, 158, 46)
GOLD_LT = (238, 196, 90)
PAPER = (250, 246, 236)
INK = (24, 24, 24)
GREY = (96, 90, 82)
RED = (178, 34, 34)
TEAL = (0, 122, 110)
BROWN = (146, 96, 34)
WHITE = (255, 255, 255)
CREAM = (244, 238, 224)


class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(bytes(bg)) * (w * h)

    def blend(self, x, y, color, alpha):
        if 0 <= x < self.w and 0 <= y < self.h and alpha > 0:
            i = (y * self.w + x) * 3
            if alpha >= 255:
                self.px[i] = color[0]
                self.px[i + 1] = color[1]
                self.px[i + 2] = color[2]
            else:
                inv = 255 - alpha
                self.px[i] = (color[0] * alpha + self.px[i] * inv) // 255
                self.px[i + 1] = (color[1] * alpha + self.px[i + 1] * inv) // 255
                self.px[i + 2] = (color[2] * alpha + self.px[i + 2] * inv) // 255

    def rect(self, x, y, w, h, color):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        for yy in range(y0, y1):
            base = (yy * self.w + x0) * 3
            row = bytes(color) * (x1 - x0)
            self.px[base:base + (x1 - x0) * 3] = row

    def disc(self, cx, cy, r, color):
        for yy in range(cy - r, cy + r + 1):
            dy = yy - cy
            dx = int((r * r - dy * dy) ** 0.5)
            for xx in range(cx - dx, cx + dx + 1):
                self.blend(xx, yy, color, 255)

    def ring(self, cx, cy, r, thick, color):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                d = ((xx - cx) ** 2 + (yy - cy) ** 2) ** 0.5
                if r - thick <= d <= r:
                    self.blend(xx, yy, color, 255)

    def line(self, x0, y0, x1, y1, color, thick=1):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(steps + 1):
            t = i / steps
            x = int(round(x0 + (x1 - x0) * t))
            y = int(round(y0 + (y1 - y0) * t))
            self.disc(x, y, thick // 2, color)

    def poly(self, pts, color):
        ys = [p[1] for p in pts]
        for yy in range(max(0, min(ys)), min(self.h, max(ys) + 1)):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    t = (yy - y0) / (y1 - y0)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                for xx in range(int(xs[k]), int(xs[k + 1]) + 1):
                    self.blend(xx, yy, color, 255)

    def star(self, cx, cy, ro, ri, n, color, rot=-1.5708):
        import math
        pts = []
        for i in range(n * 2):
            r = ro if i % 2 == 0 else ri
            a = rot + i * math.pi / n
            pts.append((int(cx + r * math.cos(a)), int(cy + r * math.sin(a))))
        self.poly(pts, color)


def write_png(path, cv):
    raw = bytearray()
    for y in range(cv.h):
        raw.append(0)
        raw += cv.px[y * cv.w * 3:(y + 1) * cv.w * 3]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n"
    data += chunk(b"IHDR", ihdr)
    data += chunk(b"IDAT", comp)
    data += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)


FONTS = font_data.load()


def _glyph(fname, ch):
    f = FONTS[fname]
    g = f["glyphs"].get(str(ord(ch)))
    if g is None:
        g = f["glyphs"].get("32")
    return g


def text_width(fname, s):
    w = 0
    for ch in s:
        g = _glyph(fname, ch)
        if g:
            w += g[0]
    return w


def draw_text(cv, fname, x, baseline, s, color):
    f = FONTS[fname]
    asc = f["ascent"]
    pen = x
    for ch in s:
        g = _glyph(fname, ch)
        if g is None:
            continue
        adv, xoff, yoff, gw, gh, b64 = g
        if gw > 0 and gh > 0 and b64:
            bmp = base64.b64decode(b64)
            top = baseline - asc + yoff
            left = pen + xoff
            for row in range(gh):
                for col in range(gw):
                    a = bmp[row * gw + col]
                    if a:
                        cv.blend(left + col, top + row, color, a)
        pen += adv
    return pen


def draw_centre(cv, fname, cx, baseline, s, color):
    w = text_width(fname, s)
    draw_text(cv, fname, cx - w // 2, baseline, s, color)


def wrap(fname, s, maxw):
    words = s.split(" ")
    lines = []
    cur = ""
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if text_width(fname, trial) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


    if cur:
        lines.append(cur)
    return lines


def draw_wrapped(cv, fname, x, baseline, s, color, maxw, leading):
    lines = wrap(fname, s, maxw)
    y = baseline
    for ln in lines:
        draw_text(cv, fname, x, y, ln, color)
        y += leading
    return len(lines)


def icon_burst(cv, x, y, s):
    cx, cy = x + s // 2, y + s // 2
    cv.disc(x + 8, y + 10, 9, (150, 150, 148))
    cv.disc(x + s - 12, y + 14, 8, (150, 150, 148))
    cv.disc(x + s - 6, y + s - 8, 7, (120, 118, 114))
    for bx in range(5):
        bh = 14 + ((bx * 37) % 26)
        cv.rect(x + 6 + bx * (s - 12) // 5, y + s - 8 - bh, 10, bh, NAVY)
    cv.star(cx, cy - 4, s // 2, s // 5, 9, (232, 126, 12))
    cv.star(cx, cy - 4, s // 3, s // 7, 9, GOLD_LT)
    cv.star(cx, cy - 4, s // 6, s // 12, 8, WHITE)


def icon_medal(cv, x, y, s):
    cx = x + s // 2
    cv.poly([(cx - 12, y), (cx + 12, y), (cx + 5, y + 22), (cx - 5, y + 22)], RED)
    cv.disc(cx, y + s - 20, 20, GOLD)
    cv.ring(cx, y + s - 20, 20, 2, BROWN)
    cv.ring(cx, y + s - 20, 15, 1, BROWN)
    cv.star(cx, y + s - 20, 10, 4, 5, (255, 246, 200))


def icon_chip(cv, x, y, s):
    cx, cy = x + s // 2, y + s // 2
    for i in range(3):
        for px in (x + 2, x + s - 6):
            cv.rect(px, y + 10 + i * 16, 5, 8, NAVY)
        for py in (y + 2, y + s - 6):
            cv.rect(x + 10 + i * 16, py, 8, 5, NAVY)
    cv.rect(x + 8, y + 8, s - 16, s - 16, NAVY)
    cv.rect(x + 12, y + 12, s - 24, s - 24, (40, 58, 120))
    cv.rect(cx - 7, cy - 7, 14, 14, GOLD)


def icon_gavel(cv, x, y, s):
    cv.line(x + 12, y + s - 16, x + s - 8, y + 10, BROWN, 7)
    cv.line(x + 10, y + 22, x + 34, y + 6, BROWN, 13)
    cv.line(x + 28, y + 34, x + 52, y + 18, BROWN, 13)
    cv.rect(x + 8, y + s - 8, s - 16, 4, NAVY)


def icon_parliament(cv, x, y, s):
    cx = x + s // 2
    cv.poly([(x + 4, y + 20), (cx, y + 2), (x + s - 4, y + 20)], NAVY)
    cv.disc(cx, y + 12, 4, GOLD)
    for i in range(4):
        cv.rect(x + 8 + i * 12, y + 24, 5, 22, NAVY)
    cv.rect(x + 4, y + 46, s - 8, 4, NAVY)
    cv.rect(x + 2, y + 52, s - 4, 4, NAVY)


def icon_ballot(cv, x, y, s):
    cv.rect(x + 6, y + 18, s - 12, s - 26, WHITE)
    cv.rect(x + 6, y + 18, s - 12, s - 26, NAVY)
    cv.rect(x + 10, y + 22, s - 20, s - 34, WHITE)
    cv.rect(x + s // 2 - 12, y + 6, 24, 5, NAVY)
    cv.line(x + 16, y + 34, x + 26, y + 44, TEAL, 5)
    cv.line(x + 26, y + 44, x + 44, y + 24, TEAL, 5)


def icon_coin(cv, x, y, s):
    cx, cy = x + s // 2, y + s // 2 - 8
    cv.disc(cx, cy, 19, GOLD)
    cv.ring(cx, cy, 19, 2, BROWN)
    draw_centre(cv, "B18", cx, cy + 6, "$", BROWN)
    cv.poly([(x + 8, y + s - 18), (x + s - 8, y + s - 18),
             (x + s // 2, y + s - 2)], RED)
    cv.rect(x + s // 2 - 3, y + s - 30, 6, 14, RED)


LEAD_KICKER = "UKRAINE \u00b7 WAR IN EUROPE"
LEAD_HEAD = ["MISSILE HITS KYIV MALL,", "4 DEAD"]
LEAD_BODY = ("A Russian missile hits a shopping centre roof in Obolon; "
             "a fifth person dies in the morning attacks. Strikes hit "
             "bridges, rail and energy in seven regions.")

TIMELINE = [
    ("07:00", "KYIV", "Kyiv mall hit, 4 dead"),
    ("09:30", "WASHINGTON", "Rubio: Russia not serious"),
    ("12:00", "KATHMANDU", "Flood toll hits 5,366"),
    ("14:00", "OSLO", "Nobel chair ousted"),
    ("16:00", "WASHINGTON", "Huang grilled on chips"),
    ("18:00", "TEL AVIV", "Bennett MPs back Eisenkot"),
]

CARDS = [
    ("U.S. \u00b7 POLITICS", "TRUMP HAILS NOBEL OUSTER",
     "\u201cPolitically controlled,\u201d he says; Oslo says no.",
     RED, "medal"),
    ("TECH \u00b7 CHIPS", "HUANG GRILLED ON CHINA CHIPS",
     "He admits some Nvidia chips were smuggled to China.",
     TEAL, "chip"),
    ("U.S. \u00b7 CONGRESS", "EPSTEIN BILL HEADS TO TRUMP",
     "Senate passes files bill; survivors may sue the DOJ.",
     NAVY, "gavel"),
    ("ISRAEL \u00b7 POLITICS", "BENNETT MPs DEFECT",
     "Six Bennett MPs break ranks; deadline looms.",
     BROWN, "parliament"),
    ("INDIA \u00b7 PARLIAMENT", "WOMEN\u2019S QUOTA BILLS PASS",
     "Three bills clear Parliament; quotas move closer.",
     RED, "ballot"),
    ("MARKETS \u00b7 CRYPTO", "BITCOIN TUMBLES 10%",
     "Falls to $53,018, lowest since May 2024.",
     BROWN, "coin"),
]

REGIONS = [
    ("EUROPE", [
        "Russia summons French, British envoys",
        "EU to phase out Russian gas by 2027",
        "Germany deploys Arrow defence first",
    ]),
    ("MIDDLE EAST", [
        "UAE quits Sudan Quad over ceasefire split",
        "Saudi nuclear deal faces key Senate vote",
        "500 Gaza troops may deploy in 60 days",
    ]),
    ("ASIA-PACIFIC", [
        "Hasina postpones return to Bangladesh",
        "Turkey quake: 5.5 hits Corum",
        "ADB approves $350m for Bangladesh schools",
    ]),
    ("AMERICAS", [
        "Trump grants pardons to 63 people",
        "Venezuela to join IMF Article IV by mid-2027",
        "Ecuador journalist murder condemned",
    ]),
]

TICKER = [
    "Gukesh draws Game 8, trails 3-5",
    "Google launches Gemini 4 Live",
    "OpenAI reverses Cursor cutoff",
    "Hakimi named African Player of the Year",
    "Strongest El Nino on record into 2027",
    "Billionaires top 3,000; wealth nears $20tn",
    "Hasan faces firing squad as appeal heard",
    "UN seeks $2.8bn to fight hunger in Africa",
]


def draw_masthead(cv):
    cv.rect(0, 0, W, 92, NAVY)
    cv.rect(0, 88, W, 4, GOLD)
    draw_centre(cv, "B40", W // 2, 60, "THE WORLD IN ONE PICTURE", WHITE)
    cv.rect(0, 92, W, 30, GOLD)
    draw_centre(cv, "B22", W // 2, 116, "FRIDAY \u00b7 4 DECEMBER 2026", NAVY)


def draw_lead(cv):
    x = 28
    draw_text(cv, "B18", x, 148, LEAD_KICKER, RED)
    y = 188
    for ln in LEAD_HEAD:
        draw_text(cv, "B40", x, y, ln, INK)
        y += 42
    body_w = 740
    n = draw_wrapped(cv, "R20", x, 264, LEAD_BODY, INK, body_w, 23)
    print("lead body lines:", n)
    icon_burst(cv, 800, 132, 150)
    cv.rect(x, 320, W - 2 * x, 2, INK)


ICONS = {
    "burst": icon_burst,
    "medal": icon_medal,
    "chip": icon_chip,
    "gavel": icon_gavel,
    "parliament": icon_parliament,
    "ballot": icon_ballot,
    "coin": icon_coin,
}


def draw_timeline(cv):
    x = 28
    draw_text(cv, "B22", x, 344, "THE DAY IN TIME", NAVY)
    cv.rect(x, 352, W - 2 * x, 3, GOLD)
    colw = 151
    gap = 12
    for i, (t, city, txt) in enumerate(TIMELINE):
        cx = x + i * (colw + gap)
        if i:
            cv.rect(cx - 7, 364, 1, 88, (210, 204, 190))
        cv.disc(cx + 5, 364, 4, GOLD)
        draw_text(cv, "B22", cx, 378, t, NAVY)
        draw_text(cv, "B18", cx, 400, city, BROWN)
        draw_wrapped(cv, "R20", cx, 424, txt, INK, colw, 24)
    cv.rect(x, 458, W - 2 * x, 2, INK)


def draw_cards(cv):
    cw = 314
    ch = 128
    gap = 12
    x0 = 28
    for idx, (kick, head, body, color, icon) in enumerate(CARDS):
        row = idx // 3
        col = idx % 3
        x = x0 + col * (cw + gap)
        y = 462 + row * (ch + 8)
        cv.rect(x, y, cw, ch, WHITE)
        cv.rect(x, y, cw, 4, color)
        cv.rect(x, y, 1, ch, (220, 214, 200))
        cv.rect(x + cw - 1, y, 1, ch, (220, 214, 200))
        cv.rect(x, y + ch - 1, cw, 1, (220, 214, 200))
        draw_text(cv, "B18", x + 12, y + 23, kick, color)
        ICONS[icon](cv, x + cw - 64, y + 10, 54)
        hl = wrap("B22", head, cw - 92)
        yy = y + 48
        for ln in hl[:2]:
            draw_text(cv, "B22", x + 12, yy, ln, INK)
            yy += 25
        draw_wrapped(cv, "R20", x + 12, y + 100, body, GREY, cw - 24, 21)


def draw_regions(cv):
    x = 28
    draw_text(cv, "B22", x, 750, "AROUND THE WORLD", NAVY)
    cv.rect(x, 758, W - 2 * x, 3, GOLD)
    colw = 233
    gap = 12
    for i, (name, items) in enumerate(REGIONS):
        cx = x + i * (colw + gap)
        draw_text(cv, "B18", cx, 782, name, NAVY)
        y = 806
        for it in items:
            n = draw_wrapped(cv, "R20", cx, y, it, INK, colw, 21)
            y += n * 21 + 4


def draw_ticker(cv):
    cv.rect(0, 936, W, 88, NAVY)
    joined = " \u2022 ".join(TICKER)
    prefix = "ALSO TODAY \u2022 "
    pw = text_width("B18", prefix)
    words = joined.split(" ")
    lines = []
    cur = ""
    limit = W - 56 - pw
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if text_width("R20", trial) <= limit or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
            limit = W - 56
    if cur:
        lines.append(cur)
    print("ticker lines:", len(lines))
    y = 954
    draw_text(cv, "B18", 28, y, prefix, GOLD)
    draw_text(cv, "R20", 28 + pw, y, lines[0], WHITE)
    for ln in lines[1:]:
        y += 20
        draw_text(cv, "R20", 28, y, ln, WHITE)


def main():
    cv = Canvas(W, H, PAPER)
    draw_masthead(cv)
    draw_lead(cv)
    draw_timeline(cv)
    draw_cards(cv)
    draw_regions(cv)
    draw_ticker(cv)
    out = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out, exist_ok=True)
    write_png(os.path.join(out, "entry.png"), cv)


if __name__ == "__main__":
    main()







