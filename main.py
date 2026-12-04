import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import struct
import zlib

import font_data

W, H = 1024, 1024

# Palette: a newspaper front page.
PAPER = (246, 241, 231)
NAVY = (14, 42, 71)
NAVY_DARK = (9, 30, 52)
GOLD = (198, 148, 42)
GOLD_LIGHT = (232, 196, 110)
INK = (26, 26, 26)
GREY = (92, 92, 92)
CARD = (255, 253, 248)
CARD_LINE = (216, 208, 189)
RED = (176, 34, 34)
TEAL = (24, 110, 138)
GREEN = (46, 92, 46)
ORANGE = (176, 92, 0)
WHITE = (255, 255, 255)
SKY = (174, 205, 226)

FONTS = font_data.load()


# ---------------------------------------------------------------- canvas

class Canvas:
    """An RGB buffer with rectangle, line, circle, polygon and text drawing."""

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 3)
        self.fill_rect(0, 0, w, h, bg)

    def _off(self, x, y):
        return (y * self.w + x) * 3

    def fill_rect(self, x, y, w, h, color):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        r, g, b = color
        row = bytes((r, g, b)) * (x1 - x0)
        for yy in range(y0, y1):
            o = self._off(x0, yy)
            self.buf[o:o + len(row)] = row

    def rect(self, x, y, w, h, color, t=1):
        self.fill_rect(x, y, w, t, color)
        self.fill_rect(x, y + h - t, w, t, color)
        self.fill_rect(x, y, t, h, color)
        self.fill_rect(x + w - t, y, t, h, color)

    def hline(self, x, y, w, color, t=1):
        self.fill_rect(x, y, w, t, color)

    def vline(self, x, y, h, color, t=1):
        self.fill_rect(x, y, t, h, color)

    def line(self, x0, y0, x1, y1, color, t=1):
        """A thick line: stepped along its length, stamping t x t squares."""
        dx = x1 - x0
        dy = y1 - y0
        steps = max(abs(dx), abs(dy), 1)
        half = t // 2
        for i in range(steps + 1):
            x = x0 + dx * i // steps
            y = y0 + dy * i // steps
            self.fill_rect(x - half, y - half, t, t, color)

    def circle(self, cx, cy, r, color):
        for dy in range(-r, r + 1):
            dx = int((r * r - dy * dy) ** 0.5)
            self.fill_rect(cx - dx, cy + dy, 2 * dx + 1, 1, color)

    def ring(self, cx, cy, r, color, t=2):
        for dy in range(-r, r + 1):
            dx = int((r * r - dy * dy) ** 0.5)
            inner = int(((r - t) * (r - t) - dy * dy) ** 0.5) if abs(dy) < r - t else 0
            self.fill_rect(cx - dx, cy + dy, dx - inner, 1, color)
            self.fill_rect(cx + inner + 1, cy + dy, dx - inner, 1, color)

    def polygon(self, points, color):
        """Scanline fill of a simple polygon (points in order)."""
        if len(points) < 3:
            return
        ys = [p[1] for p in points]
        for y in range(max(0, min(ys)), min(self.h, max(ys) + 1)):
            xs = []
            n = len(points)
            for i in range(n):
                x0, y0 = points[i]
                x1, y1 = points[(i + 1) % n]
                if y0 == y1:
                    continue
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.fill_rect(int(xs[i]), y, int(xs[i + 1]) - int(xs[i]) + 1, 1, color)

    # -- text ------------------------------------------------------------

    def text_width(self, font_name, text):
        font = FONTS[font_name]
        total = 0
        for ch in text:
            g = font["glyphs"].get(str(ord(ch)))
            if g is None:
                g = font["glyphs"].get(str(ord("?")))
            total += g[0] if g else 0
        return total

    def draw_text(self, font_name, x, y, text, color, align="left"):
        """Draw text with its top at y (top of the ascender line)."""
        font = FONTS[font_name]
        glyphs = font["glyphs"]
        if align == "center":
            x -= self.text_width(font_name, text) // 2
        elif align == "right":
            x -= self.text_width(font_name, text)
        r, g, b = color
        for ch in text:
            gl = glyphs.get(str(ord(ch)))
            if gl is None:
                gl = glyphs.get(str(ord("?")))
            if gl is None:
                continue
            adv, xoff, yoff, gw, gh, b64 = gl
            if gw and gh:
                import base64
                px = base64.b64decode(b64)
                for row in range(gh):
                    yy = y + yoff + row
                    if yy < 0 or yy >= self.h:
                        continue
                    base = (yy * self.w + x + xoff) * 3
                    for col in range(gw):
                        a = px[row * gw + col]
                        if a == 0:
                            continue
                        xx = x + xoff + col
                        if xx < 0 or xx >= self.w:
                            continue
                        o = base + col * 3
                        if a == 255:
                            self.buf[o] = r
                            self.buf[o + 1] = g
                            self.buf[o + 2] = b
                        else:
                            self.buf[o] = (r * a + self.buf[o] * (255 - a)) // 255
                            self.buf[o + 1] = (g * a + self.buf[o + 1] * (255 - a)) // 255
                            self.buf[o + 2] = (b * a + self.buf[o + 2] * (255 - a)) // 255
            x += adv

    def wrap(self, font_name, text, width):
        """Word-wrap text to lines that fit width (list of strings)."""
        lines = []
        for para in text.split("\n"):
            words = para.split(" ")
            cur = ""
            for word in words:
                trial = word if not cur else cur + " " + word
                if self.text_width(font_name, trial) <= width or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = word
            if cur:
                lines.append(cur)
        return lines

    def wrap_mixed(self, tokens, width):
        """Wrap a word stream where each word may use its own font.

        tokens: list of (font_name, word, color). A single space is
        assumed between consecutive words (its width is taken from
        R20). Returns a list of lines, each a list of tokens.
        """
        lines = []
        cur = []
        cur_w = 0
        space_w = self.text_width("R20", " ")
        for font_name, word, color in tokens:
            ww = self.text_width(font_name, word)
            add = ww if not cur else space_w + ww
            if cur and cur_w + add > width:
                lines.append(cur)
                cur = [(font_name, word, color)]
                cur_w = ww
            else:
                cur.append((font_name, word, color))
                cur_w += add
        if cur:
            lines.append(cur)
        return lines

    def draw_mixed_line(self, line, x, y):
        """Draw one wrap_mixed line; words keep their own fonts/colors."""
        space_w = self.text_width("R20", " ")
        cx = x
        for i, (font_name, word, color) in enumerate(line):
            if i:
                cx += space_w
            self.draw_text(font_name, cx, y, word, color)
            cx += self.text_width(font_name, word)


def png_bytes(canvas):
    """Encode the canvas as a PNG (RGB, filter 0 per scanline)."""
    raw = bytearray()
    stride = canvas.w * 3
    for y in range(canvas.h):
        raw.append(0)
        raw += canvas.buf[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", canvas.w, canvas.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- pictograms

def draw_burst(c, cx, cy, r):
    """An explosion burst: layered star polygons over a city skyline."""
    import math
    # skyline
    base = cy + r + 6
    heights = [26, 44, 34, 52, 30, 40, 24]
    x = cx - r - 8
    step = (2 * r + 16) // len(heights)
    for hh in heights:
        c.fill_rect(x, base - hh, step - 3, hh, NAVY)
        x += step
    c.fill_rect(cx - r - 8, base, 2 * r + 16, 4, NAVY)
    # burst: two star polygons, orange then gold, plus a red core
    for rr, col in ((r, (214, 90, 20)), (int(r * 0.68), GOLD), (int(r * 0.4), (232, 80, 30))):
        pts = []
        for i in range(24):
            ang = math.pi * i / 12
            rad = rr if i % 2 == 0 else rr * 0.45
            pts.append((int(cx + rad * math.cos(ang)),
                        int(cy + rad * math.sin(ang) * 0.85)))
        c.polygon(pts, col)
    c.circle(cx, cy, int(r * 0.22), (255, 236, 170))
    # smoke puffs
    c.circle(cx - r, cy - r // 2, 12, (120, 120, 120))
    c.circle(cx + r, cy - r // 3, 10, (150, 150, 150))



def draw_star(c, cx, cy, r, color):
    """A five-point star polygon."""
    import math
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + math.pi * i / 5
        rad = r if i % 2 == 0 else r * 0.42
        pts.append((int(cx + rad * math.cos(ang)),
                    int(cy + rad * math.sin(ang))))
    c.polygon(pts, color)



def draw_chip(c, cx, cy, s):
    """A microchip: dark square, pins, inner die."""
    half = s // 2
    for i in range(4):
        off = -half + 12 + i * (s - 24) // 3
        c.fill_rect(cx + off - 2, cy - half - 10, 4, 10, INK)
        c.fill_rect(cx + off - 2, cy + half, 4, 10, INK)
        c.fill_rect(cx - half - 10, cy + off - 2, 10, 4, INK)
        c.fill_rect(cx + half, cy + off - 2, 10, 4, INK)
    c.fill_rect(cx - half, cy - half, s, s, NAVY)
    c.rect(cx - half, cy - half, s, s, INK, 2)
    c.fill_rect(cx - half + 12, cy - half + 12, s - 24, s - 24, TEAL)
    c.draw_text("B22", cx, cy - 15, "AI", WHITE, align="center")


def draw_gavel(c, cx, cy, s):
    """A gavel: head block and handle, with a sound block."""
    c.line(cx - s // 2, cy - s // 4, cx + s // 2, cy + s // 4, (122, 82, 40), 10)
    c.fill_rect(cx - s // 2 - 6, cy - s // 2 - 2, 16, 14, (90, 58, 26))
    c.fill_rect(cx + s // 2 - 10, cy + s // 4 - 2, 16, 14, (90, 58, 26))
    c.fill_rect(cx - 14, cy + s // 2 - 4, 28, 8, (150, 105, 20))



def draw_medal(c, cx, cy, r):
    """A gold medal on a ribbon, with a star in the middle."""
    # ribbon: a red-white chevron above the medal (top at cy-r-8,
    # so it starts below the kicker ink, which ends at yy+21)
    c.polygon([(cx - 13, cy - r - 8), (cx, cy - r + 2),
               (cx + 13, cy - r - 8)], RED)
    c.polygon([(cx - 6, cy - r - 8), (cx, cy - r + 2),
               (cx + 6, cy - r - 8)], WHITE)
    c.circle(cx, cy, r, GOLD)
    c.ring(cx, cy, r, (150, 105, 20), 3)
    c.ring(cx, cy, r - 7, (150, 105, 20), 2)
    draw_star(c, cx, cy, r - 9, (120, 84, 16))


def draw_parliament(c, cx, cy, s):
    """A parliament building: domed roof, columns, steps."""
    half = s // 2
    top = cy - half
    # domed roof: triangle pediment over a small dome block
    c.polygon([(cx - half, top + 18), (cx, top),
               (cx + half, top + 18)], NAVY)
    c.fill_rect(cx - half + 4, top + 18, s - 8, 6, NAVY)
    # hall with three white columns
    c.fill_rect(cx - half + 4, top + 24, s - 8, s - 30, NAVY)
    for k in range(3):
        colx = cx - 14 + k * 14
        c.fill_rect(colx, top + 26, 5, s - 34, WHITE)
    # steps
    c.fill_rect(cx - half - 2, cy + half - 4, s + 4, 4, NAVY)


def draw_ballot(c, cx, cy, s):
    """A ballot box with a paper slip and a green tick."""
    half = s // 2
    top = cy - half
    # paper slip sticking out of the slot
    c.fill_rect(cx - 9, top, 18, 14, WHITE)
    c.rect(cx - 9, top, 18, 14, NAVY, 1)
    c.hline(cx - 5, top + 4, 10, GREY, 2)
    c.hline(cx - 5, top + 8, 10, GREY, 2)
    # box
    c.fill_rect(cx - half, top + 12, s, s - 16, CARD)
    c.rect(cx - half, top + 12, s, s - 16, NAVY, 2)
    c.fill_rect(cx - half, top + 12, s, 4, NAVY)
    # green tick on the box front
    c.line(cx - half + 10, top + 30, cx - half + 17, top + 37, GREEN, 3)
    c.line(cx - half + 17, top + 37, cx - half + 30, top + 20, GREEN, 3)


def draw_coin_down(c, cx, cy, r):
    """A gold coin with a dollar sign, over a red down arrow."""
    c.circle(cx, cy, r, GOLD)
    c.ring(cx, cy, r, (150, 105, 20), 3)
    c.ring(cx, cy, r - 7, (150, 105, 20), 2)
    c.draw_text("B22", cx - 1, cy - 13, "$", (120, 84, 16), align="center")
    ax = cx
    ay = cy + r + 2
    c.fill_rect(ax - 3, ay, 6, 8, RED)
    c.polygon([(ax - 10, ay + 8), (ax + 10, ay + 8), (ax, ay + 17)], RED)


# ---------------------------------------------------------------- stories
# All 33 items are verified 4 December 2026 news. Nothing invented.

LEAD = ("UKRAINE  ·  WAR IN EUROPE", RED,
        "MISSILE HITS KYIV MALL, 4 DEAD",
        "A Russian missile hits a shopping centre roof in Obolon; "
        "a fifth person dies in the morning attacks. Strikes hit "
        "bridges, rail and energy in seven regions.")

# time, place, description
TIMELINE = [
    ("07:00", "KYIV", "Mall strike kills 4"),
    ("09:30", "WASHINGTON", "Rubio: Russia not serious"),
    ("12:00", "KATHMANDU", "Nepal flood toll jumps to 5,366"),
    ("14:00", "OSLO", "Nobel chair ousted"),
    ("16:00", "WASHINGTON", "Huang grilled on chips"),
    ("18:00", "TEL AVIV", "Bennett MPs break away, back Eisenkot"),
]

# kicker, kicker colour, headline, body
GRID = [
    ("UNITED STATES  ·  POLITICS", NAVY,
     "TRUMP HAILS NOBEL OUSTER",
     "\u201cPolitically controlled,\u201d he says, as Norway denies "
     "Frydnes a second term."),
    ("TECHNOLOGY  ·  CHIPS", TEAL,
     "HUANG GRILLED ON CHINA CHIPS",
     "Under oath, he admits some Nvidia chips were smuggled to "
     "China."),
    ("U.S.  ·  CONGRESS", GREEN,
     "EPSTEIN BILL HEADS TO TRUMP",
     "Senate passes second files bill unanimously; survivors could "
     "sue the DOJ."),
    ("ISRAEL  ·  POLITICS", ORANGE,
     "BENNETT MPs DEFECT",
     "Six Bennett MPs break ranks; coalition talks race the Dec 6 "
     "deadline."),
    ("INDIA  ·  PARLIAMENT", RED,
     "WOMEN'S QUOTA BILLS PASS",
     "Three bills clear Parliament, paving the way for women's "
     "reservation."),
    ("MARKETS  ·  CRYPTO", ORANGE,
     "BITCOIN TUMBLES 10%",
     "Slides to $53,018, lowest since May 2024, on an encryption "
     "warning."),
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
    "Gukesh draws Game 8, trails Sindarov 3-5",
    "Google launches Gemini 4 Live",
    "OpenAI reverses Cursor cutoff after SpaceX deal",
    "Hakimi named African Player of the Year",
    "El Nino, strongest on record, to persist into 2027",
    "Billionaire count tops 3,000; wealth nears $20tn",
    "Nidal Hasan faces firing squad as final appeal heard",
    "UN seeks $2.8bn to fight hunger in Africa",
]

MX = 24            # side margin
CW = W - 2 * MX    # content width (976)
DEBUG = os.environ.get("MAKEFUN_DEBUG") == "1"


def dbg(msg):
    if DEBUG:
        print("layout: " + msg)


def draw():
    c = Canvas(W, H, PAPER)
    y = 0

    # Masthead: B56 title ink spans rows +10..+52 of its draw y, so
    # the title sits at y=10 inside a 74 px masthead: 20 px of navy
    # above the glyphs and 8 px below them before the gold rule.
    MAST_H = 74
    c.fill_rect(0, 0, W, MAST_H, NAVY)
    c.draw_text("B56", W // 2, 10, "THE WORLD IN ONE PICTURE", WHITE, align="center")
    c.fill_rect(0, MAST_H - 4, W, 4, GOLD)
    y = MAST_H
    dbg("masthead 0-%d" % y)

    # Date strip.
    DATE_H = 30
    c.fill_rect(0, y, W, DATE_H, GOLD)
    c.draw_text("B30", W // 2, y + 1, "FRIDAY  ·  4 DECEMBER 2026", NAVY_DARK, align="center")
    c.fill_rect(0, y + DATE_H, W, 3, NAVY)
    y += DATE_H + 3
    dbg("date strip ends %d" % y)

    GAP = 4
    y += GAP

    # Lead story: kicker, B40 headline (2 lines), R24 body (2 lines),
    # burst scene at the top right, beside the headline rows only so
    # the body can run the full width underneath it.
    kicker, kcolor, headline, body = LEAD
    lead_y = y
    pad_t, pad_b = 5, 5
    kx, kw = MX + 14, CW - 28
    head_lines = c.wrap("B40", headline, kw)
    body_lines = c.wrap("R24", body, kw)
    hy = lead_y + pad_t + 18 + 4
    by = hy + len(head_lines) * 38 + 5
    # The burst scene spans down to lead_y+104: keep the body below
    # it even when the headline is a single line, or the body text
    # runs underneath the burst.
    by = max(by, lead_y + 108)
    lead_h = (by - lead_y) + len(body_lines) * 27 + pad_b
    c.fill_rect(MX, lead_y, CW, lead_h, CARD)
    c.rect(MX, lead_y, CW, lead_h, CARD_LINE, 1)
    c.fill_rect(MX, lead_y, CW, 5, kcolor)
    c.draw_text("B18", MX + 14, lead_y + pad_t, kicker, kcolor)
    yy = hy
    for line in head_lines:
        c.draw_text("B40", MX + 14, yy, line, INK)
        yy += 38
    yy = by
    for line in body_lines:
        c.draw_text("R24", MX + 14, yy, line, (58, 58, 58))
        yy += 27
    draw_burst(c, 916, lead_y + 54, 44)
    y = lead_y + lead_h
    dbg("lead %d-%d head=%d body=%d" % (lead_y, y, len(head_lines), len(body_lines)))

    y += GAP

    # Timeline band: header shares its row with the gold line; the
    # line carries a dot per stop; time and place stack under the dot
    # (both short enough to centre without colliding); the description
    # wraps to at most 4 R20 lines per stop.
    tl_y = y
    c.draw_text("B18", MX, tl_y + 2, "THE DAY IN TIME", NAVY)
    line_y = tl_y + 28
    c.hline(MX, line_y, CW, GOLD, 3)
    pitch = CW / 6.0
    text_top = tl_y + 72
    max_lines = 0
    stop_lines = []
    for i, (t, place, desc) in enumerate(TIMELINE):
        cx = int(MX + pitch * (i + 0.5))
        c.circle(cx, line_y + 1, 5, GOLD)
        c.circle(cx, line_y + 1, 2, NAVY)
        c.draw_text("B18", cx, tl_y + 36, t, NAVY, align="center")
        c.draw_text("B18", cx, tl_y + 54, place, (150, 105, 20), align="center")
        lines = c.wrap("R20", desc, int(pitch) - 8)
        stop_lines.append(lines)
        max_lines = max(max_lines, len(lines))
    for i, lines in enumerate(stop_lines):
        tx = int(MX + pitch * i + 4)
        yy = text_top
        for line in lines:
            c.draw_text("R20", tx, yy, line, (58, 58, 58))
            yy += 18
    tl_h = (text_top - tl_y) + max_lines * 18 + 2
    y = tl_y + tl_h
    dbg("timeline %d-%d maxlines=%d" % (tl_y, y, max_lines))

    y += GAP

    # Grid: 3 columns x 2 rows of story cards. Each card carries its
    # pictogram (~56 px) at the top right, below the kicker row: the
    # kicker ink ends at yy+21 and the icons start at yy+26 or lower,
    # so they never touch. Headlines wrap at tw-62 so their ink ends
    # at x+236, clear of the icon zone (x+242..x+298); with a 2-line
    # headline the body starts at yy+75, below every icon's lowest
    # point (the ballot box ends at yy+76, the down arrow at yy+78,
    # body ink at yy+79). Bodies are at most 3 lines at full width.
    def draw_card_icon(c, idx, x, yy):
        cx = x + gw - 14 - 28  # icon centre: 56 px zone, 14 px margin
        if idx == 0:      # Nobel: gold medal
            draw_medal(c, cx, yy + 54, 20)
        elif idx == 1:    # Nvidia: microchip
            draw_chip(c, cx, yy + 52, 32)
        elif idx == 2:    # Epstein: gavel
            draw_gavel(c, cx, yy + 51, 44)
        elif idx == 3:    # Eisenkot: parliament building
            draw_parliament(c, cx, yy + 52, 52)
        elif idx == 4:    # India bills: ballot box
            draw_ballot(c, cx, yy + 52, 50)
        elif idx == 5:    # Bitcoin: coin with down arrow
            draw_coin_down(c, cx, yy + 46, 19)

    gx = [MX, MX + 332, MX + 664]
    gw = 312
    tw = gw - 28
    hw = tw - 62  # headline wrap width: leaves the icon zone clear
    row_gap = 4
    grid_y = y
    card_h = []
    for r in range(2):
        rh = 0
        for col in range(3):
            kicker, kcolor, headline, body = GRID[r * 3 + col]
            hl = c.wrap("B22", headline, hw)
            bl = c.wrap("R20", body, tw)
            h = 5 + 18 + 3 + len(hl) * 22 + 5 + len(bl) * 19 + 5
            card_h.append(h)
            rh = max(rh, h)
        card_h.append(rh)  # row height appended after the 3 cards
    # card_h now holds 6 card heights + 2 row heights (indices 3, 7).
    row_h = [card_h[3], card_h[7]]
    yy = grid_y
    for r in range(2):
        for col in range(3):
            kicker, kcolor, headline, body = GRID[r * 3 + col]
            x = gx[col]
            rh = row_h[r]
            c.fill_rect(x, yy, gw, rh, CARD)
            c.rect(x, yy, gw, rh, CARD_LINE, 1)
            c.fill_rect(x, yy, gw, 5, kcolor)
            draw_card_icon(c, r * 3 + col, x, yy)
            c.draw_text("B18", x + 14, yy + 5, kicker, kcolor)
            hyy = yy + 5 + 18 + 3
            for line in c.wrap("B22", headline, hw):
                c.draw_text("B22", x + 14, hyy, line, INK)
                hyy += 22
            byy = hyy + 5
            for line in c.wrap("R20", body, tw):
                c.draw_text("R20", x + 14, byy, line, (58, 58, 58))
                byy += 19
        yy += row_h[r] + row_gap
    y = yy - row_gap
    dbg("grid %d-%d rows=%s" % (grid_y, y, row_h))

    y += GAP

    # Region strip: band header, four columns with headers and 3 items.
    # Columns sit on a 244 px pitch (MX, +244, +488, +732) and items
    # wrap at 234 px, so wrapped text stops 10 px short of the next
    # column's x-start and can never run into the neighbouring column.
    rg_y = y
    c.draw_text("B18", MX, rg_y + 2, "AROUND THE WORLD", NAVY)
    c.hline(MX + 230, rg_y + 11, CW - 230, GOLD, 3)
    col_w = 234
    col_x = [MX, MX + 244, MX + 488, MX + 732]
    col_top = rg_y + 24
    max_end = col_top
    for ci, (name, items) in enumerate(REGIONS):
        x = col_x[ci]
        c.draw_text("B18", x, col_top, name, NAVY)
        yy = col_top + 22
        for item in items:
            for line in c.wrap("R20", item, col_w):
                c.draw_text("R20", x, yy, line, (58, 58, 58))
                yy += 19
            yy += 1
        max_end = max(max_end, yy - 1)
    y = max_end + 6
    dbg("region %d-%d" % (rg_y, y))

    y += GAP

    # Ticker band (navy, to the bottom edge): gold "ALSO TODAY" header
    # flows into the wrapped R20 items, joined with bullets.
    tk_y = y
    c.fill_rect(0, tk_y, W, H - tk_y, NAVY)
    c.fill_rect(0, tk_y, W, 3, GOLD)
    tokens = [("B18", "ALSO", GOLD_LIGHT), ("B18", "TODAY", GOLD_LIGHT),
              ("R20", "\u2022", WHITE)]
    for item in TICKER:
        for word in item.split(" "):
            tokens.append(("R20", word, WHITE))
        tokens.append(("R20", "\u2022", WHITE))
    tokens = tokens[:-1]  # drop trailing bullet
    lines = c.wrap_mixed(tokens, CW)
    yy = tk_y + 8
    for line in lines:
        c.draw_mixed_line(line, MX, yy)
        yy += 18
    y = yy + 6
    dbg("ticker %d-%d lines=%d (canvas %d)" % (tk_y, y, len(lines), H))
    if y > H:
        dbg("WARNING: content overflows canvas by %d px" % (y - H))
    return c


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    data = png_bytes(draw())
    dest = os.path.join(out_dir, "entry.png")
    with open(dest, "wb") as f:
        f.write(data)
    # The grader collects /output as another user: the file must be
    # readable by everyone, not just by the user this program runs as.
    os.chmod(dest, 0o644)
    print(f"main.py: wrote {dest} ({len(data)} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
