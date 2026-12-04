#!/usr/bin/env python3
"""One-day front page: Friday 4 December 2026, drawn from scratch.

Standard library only, no network, deterministic: two runs write the
same bytes to MAKEFUN_OUTPUT_DIR/entry.png (default /output).
Glyphs come from the baked font_data module next to this file.
"""

import base64
import binascii
import math
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import font_data

W = 1024
H = 1024

# Palette: a newspaper front page.
PAPER = (247, 242, 231)
INK = (26, 26, 26)
NAVY = (27, 42, 74)
NAVY_DARK = (18, 30, 56)
GOLD = (217, 154, 31)
GOLD_DARK = (176, 118, 16)
RED = (176, 42, 42)
TEAL = (15, 107, 107)
BROWN = (138, 90, 26)
MUTED = (90, 84, 72)
WHITE = (255, 255, 255)
CREAM_LINE = (214, 203, 178)
CARD_BG = (255, 253, 247)


# ---------------------------------------------------------------- PNG writer

def _chunk(kind, data):
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(
        ">I", binascii.crc32(body) & 0xFFFFFFFF)


def write_png(path, width, height, pixels):
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    blob = zlib.compress(bytes(raw), 6)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", blob) + _chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(data)
    os.chmod(path, 0o644)


# ---------------------------------------------------------------- canvas

class Canvas:
    def __init__(self, width, height, bg):
        self.w = width
        self.h = height
        self.px = bytearray(width * height * 3)
        self.fill(bg)

    def fill(self, color):
        r, g, b = color
        for i in range(0, len(self.px), 3):
            self.px[i] = r
            self.px[i + 1] = g
            self.px[i + 2] = b

    def dot(self, x, y, color, alpha=255):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 3
        if alpha >= 255:
            self.px[i], self.px[i + 1], self.px[i + 2] = color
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
            for xx in range(x0, x1):
                i = base + (xx - x0) * 3
                self.px[i], self.px[i + 1], self.px[i + 2] = color

    def disc(self, cx, cy, r, color):
        for yy in range(cy - r, cy + r + 1):
            dy = yy - cy
            span = int(math.sqrt(max(0, r * r - dy * dy)))
            for xx in range(cx - span, cx + span + 1):
                self.dot(xx, yy, color)

    def ring(self, cx, cy, r, color, thick=2):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                d = math.hypot(xx - cx, yy - cy)
                if r - thick <= d <= r:
                    self.dot(xx, yy, color)

    def hline(self, x, y, w, color, thick=1):
        self.rect(x, y, w, thick, color)

    def vline(self, x, y, h, color, thick=1):
        self.rect(x, y, thick, h, color)

    def line(self, x0, y0, x1, y1, color, thick=1):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for s in range(steps + 1):
            t = s / steps
            x = int(round(x0 + (x1 - x0) * t))
            y = int(round(y0 + (y1 - y0) * t))
            if thick <= 1:
                self.dot(x, y, color)
            else:
                self.disc(x, y, thick // 2, color)

    def poly(self, points, color):
        # Scanline fill; works for convex and simple concave polygons.
        if len(points) < 3:
            return
        ys = [p[1] for p in points]
        for y in range(min(ys), max(ys) + 1):
            xs = []
            n = len(points)
            for k in range(n):
                ax, ay = points[k]
                bx, by = points[(k + 1) % n]
                if ay == by:
                    continue
                if (ay <= y < by) or (by <= y < ay):
                    t = (y - ay) / (by - ay)
                    xs.append(ax + t * (bx - ax))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                x0 = int(math.ceil(xs[k]))
                x1 = int(math.floor(xs[k + 1]))
                for x in range(x0, x1 + 1):
                    self.dot(x, y, color)

    def star(self, cx, cy, r_out, r_in, points, color, rot=-math.pi / 2):
        pts = []
        for k in range(points * 2):
            r = r_out if k % 2 == 0 else r_in
            a = rot + k * math.pi / points
            pts.append((int(round(cx + r * math.cos(a))),
                        int(round(cy + r * math.sin(a)))))
        self.poly(pts, color)


# ---------------------------------------------------------------- fonts

class Font:
    def __init__(self, raw):
        self.size = raw["size"]
        self.ascent = raw["ascent"]
        self.descent = raw["descent"]
        self.box = self.ascent + self.descent
        self.glyphs = {}
        for code, g in raw["glyphs"].items():
            adv, xoff, yoff, gw, gh, b64 = g
            data = base64.b64decode(b64) if b64 else b""
            self.glyphs[int(code)] = (adv, xoff, yoff, gw, gh, data)

    def glyph(self, ch):
        g = self.glyphs.get(ord(ch))
        if g is None:
            g = self.glyphs.get(63)  # '?'
        return g

    def width(self, text):
        return sum(self.glyph(ch)[0] for ch in text)

    def draw(self, cv, x, y_top, text, color):
        cx = x
        for ch in text:
            adv, xoff, yoff, gw, gh, data = self.glyph(ch)
            if gw and gh and data:
                for row in range(gh):
                    py = y_top + yoff + row
                    for col in range(gw):
                        a = data[row * gw + col]
                        if a:
                            cv.dot(cx + xoff + col, py, color, a)
            cx += adv
        return cx - x

    def wrap(self, text, max_w):
        lines = []
        for para in text.split("\n"):
            words = para.split(" ")
            cur = ""
            for word in words:
                trial = word if not cur else cur + " " + word
                if self.width(trial) <= max_w or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = word
            if cur:
                lines.append(cur)
        return lines


FONTS = {name: Font(raw) for name, raw in font_data.load().items()}


def text(cv, font_name, x, y, s, color, align="left", max_w=None):
    f = FONTS[font_name]
    w = f.width(s)
    if align == "center":
        x = x - w // 2
    elif align == "right":
        x = x - w
    if max_w is not None and w > max_w:
        # shrink one step rather than overflow
        order = ["B56", "B40", "B30", "B22", "B18", "R24", "R20"]
        idx = order.index(font_name) if font_name in order else len(order)
        for cand in order[idx + 1:]:
            if cand.startswith(font_name[0]) and FONTS[cand].width(s) <= max_w:
                return text(cv, cand, x, y, s, color, align="left")
        # last resort: clip by wrapping
        lines = FONTS[font_name].wrap(s, max_w)
        yy = y
        for ln in lines:
            FONTS[font_name].draw(cv, x, yy, ln, color)
            yy += FONTS[font_name].box
        return yy - y
    f.draw(cv, x, y, s, color)
    return f.box


def para(cv, font_name, x, y, s, color, max_w, leading):
    f = FONTS[font_name]
    yy = y
    for ln in f.wrap(s, max_w):
        f.draw(cv, x, yy, ln, color)
        yy += leading
    return yy


# ---------------------------------------------------------------- content

LEAD_KICKER = "UKRAINE \u00b7 WAR IN EUROPE"
LEAD_HEAD = "MISSILE HITS KYIV MALL, 4 DEAD"
LEAD_BODY = ("A Russian missile hits a shopping centre roof in Obolon; "
             "a fifth person dies in the morning attacks. Strikes hit "
             "bridges, rail and energy in seven regions.")

TIMELINE = [
    ("07:00", "KYIV", "Mall strike kills 4"),
    ("09:30", "WASHINGTON", "Rubio: Russia not serious"),
    ("12:00", "KATHMANDU", "Nepal flood toll jumps to 5,366"),
    ("14:00", "OSLO", "Nobel chair ousted"),
    ("16:00", "WASHINGTON", "Huang grilled on chips"),
    ("18:00", "TEL AVIV", "Bennett MPs break away, back Eisenkot"),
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
     "Six Bennett MPs break ranks; talks race the deadline.",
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

TICKER_ITEMS = [
    "Gukesh draws Game 8, trails 3-5",
    "Google launches Gemini 4 Live",
    "OpenAI reverses Cursor cutoff",
    "Hakimi named African Player of the Year",
    "Strongest El Nino on record into 2027",
    "Billionaires top 3,000; wealth nears $20tn",
    "Hasan faces firing squad as appeal heard",
    "UN seeks $2.8bn to fight hunger in Africa",
]


# ---------------------------------------------------------------- icons

def icon_explosion(cv, cx, cy):
    # City skyline bars.
    for i, h in enumerate((34, 52, 44, 62, 40, 56, 30)):
        x = cx - 84 + i * 25
        cv.rect(x, cy + 58 - h, 18, h, NAVY)
    # Smoke puffs.
    cv.disc(cx - 62, cy - 34, 13, (150, 148, 140))
    cv.disc(cx + 64, cy - 30, 11, (150, 148, 140))
    cv.disc(cx - 44, cy - 52, 9, (176, 172, 162))
    # Blast starburst.
    cv.star(cx, cy - 6, 62, 30, 12, (217, 120, 20))
    cv.star(cx, cy - 6, 40, 20, 12, GOLD)
    cv.star(cx, cy - 6, 20, 10, 8, (255, 226, 140))
    cv.disc(cx, cy - 6, 9, (255, 244, 200))


def icon_medal(cv, cx, cy):
    cv.poly([(cx - 13, cy - 26), (cx + 13, cy - 26),
             (cx + 6, cy - 2), (cx - 6, cy - 2)], RED)
    cv.poly([(cx - 13, cy - 26), (cx + 13, cy - 26),
             (cx + 13, cy - 14), (cx - 13, cy - 14)], (176, 42, 42))
    cv.disc(cx, cy + 6, 20, GOLD)
    cv.ring(cx, cy + 6, 20, GOLD_DARK, 2)
    cv.disc(cx, cy + 6, 14, (232, 178, 60))
    cv.star(cx, cy + 6, 10, 4, 5, (255, 244, 200))


def icon_chip(cv, cx, cy):
    for k in range(3):
        off = -12 + k * 12
        cv.rect(cx + off - 2, cy - 26, 4, 6, INK)
        cv.rect(cx + off - 2, cy + 20, 4, 6, INK)
        cv.rect(cx - 26, cy + off - 2, 6, 4, INK)
        cv.rect(cx + 20, cy + off - 2, 6, 4, INK)
    cv.rect(cx - 20, cy - 20, 40, 40, NAVY)
    cv.rect(cx - 13, cy - 13, 26, 26, (58, 84, 130))
    cv.rect(cx - 6, cy - 6, 12, 12, GOLD)


def icon_gavel(cv, cx, cy):
    # Handle: a rotated bar.
    ang = math.radians(-38)
    dx, dy = math.cos(ang), math.sin(ang)
    px, py = -dy, dx
    hx0, hy0 = cx - 26 * dx, cy - 26 * dy
    hx1, hy1 = cx + 26 * dx, cy + 26 * dy
    hw = 4
    cv.poly([(int(hx0 + px * hw), int(hy0 + py * hw)),
             (int(hx1 + px * hw), int(hy1 + py * hw)),
             (int(hx1 - px * hw), int(hy1 - py * hw)),
             (int(hx0 - px * hw), int(hy0 - py * hw))], BROWN)
    # Head: a rotated block at the top end.
    bx, by = cx + 14 * dx, cy + 14 * dy
    bx0, by0 = bx - 8 * dx, by - 8 * dy
    bx1, by1 = bx + 8 * dx, by + 8 * dy
    hw = 11
    cv.poly([(int(bx0 + px * hw), int(by0 + py * hw)),
             (int(bx1 + px * hw), int(by1 + py * hw)),
             (int(bx1 - px * hw), int(by1 - py * hw)),
             (int(bx0 - px * hw), int(by0 - py * hw))], (122, 78, 30))
    cv.rect(cx - 16, cy + 18, 32, 6, NAVY)


def icon_parliament(cv, cx, cy):
    cv.poly([(cx - 24, cy - 6), (cx, cy - 26), (cx + 24, cy - 6)], NAVY)
    cv.disc(cx, cy - 12, 4, GOLD)
    for k in range(4):
        x = cx - 18 + k * 12
        cv.rect(x, cy - 4, 6, 22, NAVY)
    cv.rect(cx - 26, cy + 18, 52, 5, NAVY)
    cv.rect(cx - 22, cy + 23, 44, 4, NAVY)


def icon_ballot(cv, cx, cy):
    cv.rect(cx - 20, cy - 6, 40, 26, WHITE)
    cv.rect(cx - 20, cy - 6, 40, 26, NAVY)  # filled, then inner panel
    cv.rect(cx - 17, cy - 3, 34, 20, CARD_BG)
    cv.rect(cx - 17, cy - 3, 34, 20, NAVY)
    cv.rect(cx - 14, cy, 28, 14, CARD_BG)
    cv.rect(cx - 10, cy - 16, 20, 10, WHITE)
    cv.rect(cx - 10, cy - 16, 20, 10, NAVY)
    cv.rect(cx - 7, cy - 13, 14, 4, NAVY)
    # Green check mark.
    cv.line(cx - 9, cy + 6, cx - 3, cy + 12, (22, 130, 60), 3)
    cv.line(cx - 3, cy + 12, cx + 11, cy - 4, (22, 130, 60), 3)


def icon_coin(cv, cx, cy):
    cv.disc(cx, cy - 4, 19, GOLD)
    cv.ring(cx, cy - 4, 19, GOLD_DARK, 2)
    cv.disc(cx, cy - 4, 14, (232, 178, 60))
    text(cv, "B18", cx, cy - 12, "$", GOLD_DARK, align="center")
    # Falling arrow below the coin.
    cv.rect(cx - 3, cy + 16, 6, 10, RED)
    cv.poly([(cx - 10, cy + 16), (cx + 10, cy + 16), (cx, cy + 28)], RED)


ICONS = {
    "medal": icon_medal,
    "chip": icon_chip,
    "gavel": icon_gavel,
    "parliament": icon_parliament,
    "ballot": icon_ballot,
    "coin": icon_coin,
}


# ---------------------------------------------------------------- sections

def draw_masthead(cv):
    cv.rect(0, 0, W, 72, NAVY)
    cv.rect(0, 70, W, 2, GOLD)
    text(cv, "B56", W // 2, 3, "THE WORLD IN ONE PICTURE", WHITE,
         align="center")
    cv.rect(0, 72, W, 34, GOLD)
    text(cv, "B30", W // 2, 70, "FRIDAY \u00b7 4 DECEMBER 2026", NAVY,
         align="center")


def draw_lead(cv):
    y = 114
    text(cv, "B18", 24, y, LEAD_KICKER, RED)
    text(cv, "B40", 24, 138, LEAD_HEAD, INK)
    para(cv, "R24", 24, 192, LEAD_BODY, INK, 716, 30)
    icon_explosion(cv, 900, 200)
    cv.hline(24, 286, W - 48, INK, 2)


def draw_timeline(cv):
    y = 292
    text(cv, "B22", 24, y, "THE DAY IN TIME", NAVY)
    cv.hline(24, 318, W - 48, GOLD, 3)
    col_w = (W - 48 - 5 * 10) // 6
    for i, (t, city, what) in enumerate(TIMELINE):
        x = 24 + i * (col_w + 10)
        cv.disc(x + 8, 319, 5, GOLD)
        cv.ring(x + 8, 319, 5, GOLD_DARK, 1)
        text(cv, "B22", x, 326, t, NAVY)
        text(cv, "B18", x, 348, city, GOLD_DARK)
        para(cv, "R20", x, 368, what, INK, col_w, 21)
    cv.hline(24, 440, W - 48, CREAM_LINE, 2)


def draw_cards(cv):
    card_w = 317
    card_h = 128
    xs = [24, 353, 682]
    ys = [448, 584]
    for idx, (kicker, head, body, accent, icon) in enumerate(CARDS):
        x = xs[idx % 3]
        y = ys[idx // 3]
        cv.rect(x, y, card_w, card_h, CARD_BG)
        cv.rect(x, y, card_w, card_h, CREAM_LINE)  # border base
        cv.rect(x + 1, y + 1, card_w - 2, card_h - 2, CARD_BG)
        cv.rect(x, y, card_w, 5, accent)
        text(cv, "B18", x + 12, y + 10, kicker, accent)
        ICONS[icon](cv, x + card_w - 30, y + 28)
        yy = para(cv, "B22", x + 12, y + 32, head, INK, card_w - 80, 24)
        para(cv, "R20", x + 12, yy + 4, body, MUTED, card_w - 24, 20)


def draw_regions(cv):
    y = 720
    text(cv, "B22", 24, y, "AROUND THE WORLD", NAVY)
    cv.hline(24, 746, W - 48, GOLD, 3)
    col_w = (W - 48 - 3 * 16) // 4
    for i, (name, items) in enumerate(REGIONS):
        x = 24 + i * (col_w + 16)
        text(cv, "B18", x, 752, name, NAVY)
        yy = 774
        for item in items:
            yy = para(cv, "R20", x, yy, item, INK, col_w, 21)


def draw_ticker(cv):
    cv.rect(0, 904, W, H - 904, NAVY_DARK)
    cv.rect(0, 904, W, 3, GOLD)
    label = "ALSO TODAY"
    sep = "  \u2022  "
    # Build wrapped lines: label first, then items separated by dots.
    f = FONTS["R20"]
    lf = FONTS["B22"]
    words = []
    words.append(("label", label))
    for item in TICKER_ITEMS:
        words.append(("item", item))
    lines = []
    cur = []
    cur_w = 0
    max_w = W - 48
    for kind, chunk in words:
        font = lf if kind == "label" else f
        piece_w = font.width(chunk)
        sep_w = f.width(sep) if cur else 0
        if cur and cur_w + sep_w + piece_w > max_w:
            lines.append(cur)
            cur = [(kind, chunk)]
            cur_w = piece_w
        else:
            if cur:
                cur.append(("sep", sep))
                cur_w += sep_w
            cur.append((kind, chunk))
            cur_w += piece_w
    if cur:
        lines.append(cur)
    y = 914
    for line in lines:
        x = 24
        for kind, chunk in line:
            if kind == "label":
                x += lf.draw(cv, x, y, chunk, GOLD)
            elif kind == "sep":
                x += f.draw(cv, x, y, chunk, GOLD)
            else:
                x += f.draw(cv, x, y, chunk, WHITE)
        y += 23
    return y


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    cv = Canvas(W, H, PAPER)
    draw_masthead(cv)
    draw_lead(cv)
    draw_timeline(cv)
    draw_cards(cv)
    draw_regions(cv)
    end = draw_ticker(cv)
    path = os.path.join(out_dir, "entry.png")
    write_png(path, W, H, cv.px)
    print("masthead 0-106")
    print("lead 114-286")
    print("timeline 292-440")
    print("cards 448-712")
    print("regions 720-900")
    print("ticker 904-%d (canvas %d)" % (end, H))
    print("wrote %s" % path)


if __name__ == "__main__":
    main()
