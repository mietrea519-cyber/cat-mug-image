#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

One square picture, drawn from scratch with the Python standard library
only: a tiny scanline rasterizer (2x supersampled) plus a zlib/struct
PNG encoder. No Pillow, no assets, no network.

Scene: an orange tabby sits primly on the kitchen table, paws together,
eyes pointedly looking the other way, beside a freshly toppled red mug
and a spreading coffee spill with paw prints in it.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor for anti-aliasing


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self, w, h, ss):
        self.w, self.h, self.ss = w * ss, h * ss, ss
        self.px = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, color, alpha):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 1.0:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            inv = 1.0 - alpha
            r, g, b = color
            for i in range(base, base + n * 3, 3):
                self.px[i] = int(self.px[i] * inv + r * alpha)
                self.px[i + 1] = int(self.px[i + 1] * inv + g * alpha)
                self.px[i + 2] = int(self.px[i + 2] * inv + b * alpha)

    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        s = self.ss
        for y in range(int(y0 * s), int(y1 * s)):
            self._span(y, int(x0 * s), int(x1 * s) - 1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        s = self.ss
        cx, cy, rx, ry = cx * s, cy * s, rx * s, ry * s
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(y, int(cx - dx), int(cx + dx), color, alpha)

    def poly(self, pts, color, alpha=1.0):
        s = self.ss
        pts = [(x * s, y * s) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(nodes[i]), int(nodes[i + 1]), color, alpha)

    def capsule(self, x0, y0, x1, y1, r, color, alpha=1.0):
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * r, dx / length * r
        self.poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                   (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color, alpha)
        self.ellipse(x0, y0, r, r, color, alpha)
        self.ellipse(x1, y1, r, r, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, r, color, alpha=1.0, tilt=0.0):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
        ct, st = math.cos(tilt), math.sin(tilt)
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            self.ellipse(cx + ex * ct - ey * st, cy + ex * st + ey * ct,
                          r, r, color, alpha)

    def rounded(self, x0, y0, x1, y1, r, color, alpha=1.0):
        self.rect(x0 + r, y0, x1 - r, y1, color, alpha)
        self.rect(x0, y0 + r, x1, y1 - r, color, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.ellipse(cx, cy, r, r, color, alpha)

    def downsample(self):
        s, w = self.ss, self.w
        out = bytearray(W * H * 3)
        src = self.px
        for y in range(H):
            row0 = (y * s) * w * 3
            row1 = (y * s + 1) * w * 3
            dst = y * W * 3
            for x in range(W):
                i0 = row0 + x * s * 3
                i1 = row1 + x * s * 3
                j = dst + x * 3
                out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
                out[j + 1] = (src[i0 + 1] + src[i0 + 4] +
                              src[i1 + 1] + src[i1 + 4]) >> 2
                out[j + 2] = (src[i0 + 2] + src[i0 + 5] +
                              src[i1 + 2] + src[i1 + 5]) >> 2
        return out


# --- palette -------------------------------------------------------------
WALL_TOP = (250, 231, 196)
WALL_BOT = (243, 205, 155)
WOOD = (166, 106, 62)
WOOD_D = (138, 84, 46)
WOOD_L = (192, 132, 80)
FUR = (238, 145, 52)
FUR_D = (205, 105, 32)
FUR_L = (252, 176, 92)
CREAM = (255, 238, 214)
PINK = (244, 150, 150)
INK = (52, 36, 28)
COFFEE = (74, 42, 24)
COFFEE_L = (112, 70, 38)
MUG = (204, 48, 48)
MUG_D = (158, 32, 38)
MUG_L = (232, 92, 84)


# Tiny stroke font (unit box, y down) for the wall sign.
FONT = {
    "N": [[(0, 1), (0, 0), (0.7, 1), (0.7, 0)]],
    "O": [[(0.35, 0), (0.65, 0.15), (0.7, 0.5), (0.65, 0.85), (0.35, 1),
           (0.05, 0.85), (0, 0.5), (0.05, 0.15), (0.35, 0)]],
    "C": [[(0.68, 0.18), (0.4, 0), (0.08, 0.2), (0, 0.5), (0.08, 0.8),
           (0.4, 1), (0.68, 0.82)]],
    "A": [[(0, 1), (0.35, 0), (0.7, 1)], [(0.15, 0.62), (0.55, 0.62)]],
    "T": [[(0, 0), (0.7, 0)], [(0.35, 0), (0.35, 1)]],
    "S": [[(0.65, 0.15), (0.35, 0), (0.05, 0.18), (0.1, 0.42), (0.6, 0.58),
           (0.65, 0.82), (0.35, 1), (0.05, 0.85)]],
    "H": [[(0, 0), (0, 1)], [(0.7, 0), (0.7, 1)], [(0, 0.5), (0.7, 0.5)]],
    "E": [[(0.65, 0), (0, 0), (0, 1), (0.65, 1)], [(0, 0.5), (0.5, 0.5)]],
    "B": [[(0, 0), (0, 1)],
          [(0, 0), (0.45, 0), (0.65, 0.22), (0.45, 0.48), (0, 0.48)],
          [(0, 0.48), (0.5, 0.48), (0.68, 0.72), (0.5, 1), (0, 1)]],
    "L": [[(0, 0), (0, 1), (0.65, 1)]],
    "!": [[(0.35, 0), (0.35, 0.66)]],
}


def text(c, s, cx, y, size, color, width):
    advance = 0.88 * size
    x = cx - (len(s) * advance - 0.18 * size) / 2
    for ch in s:
        if ch == "!":
            c.ellipse(x + 0.35 * size, y + 0.92 * size, width, width, color)
        for stroke in FONT.get(ch, []):
            pts = [(x + px * size, y + py * size) for px, py in stroke]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                c.capsule(x0, y0, x1, y1, width, color)
        x += advance


def paw_print(c, cx, cy, scale, color, tilt=0.0):
    ct, st = math.cos(tilt), math.sin(tilt)
    for dx, dy, rx, ry in ((0, 8, 17, 13), (-20, -12, 8, 11),
                           (0, -18, 8, 11), (20, -12, 8, 11)):
        c.ellipse(cx + (dx * ct - dy * st) * scale,
                  cy + (dx * st + dy * ct) * scale,
                  rx * scale, ry * scale, color, 0.9)


def draw():
    c = Canvas(W, H, SS)

    # wall: warm vertical gradient with faint stripes
    for y in range(0, 660):
        c.rect(0, y, W, y + 1, mix(WALL_TOP, WALL_BOT, y / 660))
    for x in range(40, W, 128):
        c.rect(x, 0, x + 26, 660, (255, 244, 214), 0.35)
    c.rect(0, 636, W, 664, (214, 164, 110))          # skirting / table back edge

    # framed fish print, top left
    c.rounded(48, 48, 262, 196, 10, WOOD_D)
    c.rounded(62, 62, 248, 182, 6, (196, 226, 220))
    c.ellipse(148, 122, 58, 30, (84, 150, 168))
    c.poly([(196, 122), (232, 94), (232, 150)], (64, 126, 146))
    c.ellipse(116, 114, 7, 7, INK)
    c.arc(96, 124, 16, 20, -1.1, 1.1, 4, (64, 126, 146))
    for bx, by, br in ((92, 84, 7), (112, 72, 5), (222, 80, 6)):
        c.arc(bx, by, br, br, 0, 2 * math.pi, 3, (120, 180, 190))

    # the house rule, posted where everyone can read it. Everyone.
    c.rounded(592, 42, 986, 228, 14, WOOD_D)
    c.rounded(608, 58, 970, 212, 10, (255, 246, 226))
    for nx in (626, 952):
        c.ellipse(nx, 76, 6, 6, (120, 84, 50))
    text(c, "NO CATS", 789, 72, 54, (150, 44, 40), 6)
    text(c, "ON THE TABLE!", 789, 152, 30, INK, 4)

    # tabletop
    c.rect(0, 664, W, H, WOOD)
    for i, y in enumerate(range(664, H, 72)):
        c.rect(0, y, W, y + 5, WOOD_D, 0.55)
        c.rect(0, y + 5, W, y + 9, WOOD_L, 0.35)
    for x in (150, 470, 800):
        c.capsule(x, 668, x - 90, H, 3, WOOD_D, 0.35)

    # soft shadows on the table
    c.ellipse(400, 952, 265, 46, (90, 52, 28), 0.35)
    c.ellipse(800, 905, 190, 38, (90, 52, 28), 0.35)

    # ---- coffee spill (under cat paws and mug) ----
    for cx, cy, rx, ry in ((655, 928, 225, 52), (540, 905, 110, 34),
                           (770, 950, 150, 40), (455, 935, 70, 24),
                           (585, 966, 265, 44)):
        c.ellipse(cx, cy, rx, ry, COFFEE)
    for cx, cy, rx, ry in ((640, 918, 150, 30), (760, 940, 90, 22)):
        c.ellipse(cx, cy, rx, ry, COFFEE_L, 0.7)
    for cx, cy, r in ((430, 880, 13), (486, 852, 9), (905, 880, 11),
                      (950, 925, 8), (395, 925, 8), (860, 975, 10)):
        c.ellipse(cx, cy, r, r * 0.7, COFFEE)
    # drip over the table's front edge
    c.capsule(690, 962, 690, 1010, 9, COFFEE)
    c.ellipse(690, 1016, 12, 9, COFFEE)

    # ---- tail: curled around the left side, tip twitching up ----
    tail = [(255, 905), (165, 942), (100, 918), (78, 855), (92, 800)]
    for (x0, y0), (x1, y1) in zip(tail, tail[1:]):
        c.capsule(x0, y0, x1, y1, 34, FUR)
    for x, y in ((150, 936), (92, 890), (82, 838)):
        c.capsule(x - 26, y - 8, x + 26, y + 8, 10, FUR_D, 0.8)
    c.ellipse(94, 796, 30, 36, CREAM)                # pale tail tip

    # ---- body: a prim pear, sitting up straight ----
    c.ellipse(395, 725, 232, 238, FUR)
    c.ellipse(395, 760, 150, 185, CREAM)             # chest / belly
    c.ellipse(205, 845, 105, 118, FUR)               # haunches
    c.ellipse(585, 845, 105, 118, FUR)
    for x, y, a in ((215, 790, 0.5), (575, 790, -0.5), (245, 700, 0.4),
                    (545, 700, -0.4)):
        c.capsule(x - 34 * math.cos(a), y - 34 * math.sin(a),
                   x + 34 * math.cos(a), y + 34 * math.sin(a), 11, FUR_D, 0.75)
    # front legs pressed together, paws neat and blameless
    c.capsule(352, 760, 348, 918, 40, FUR_L)
    c.capsule(438, 760, 442, 918, 40, FUR_L)
    c.ellipse(348, 932, 52, 30, CREAM)
    c.ellipse(442, 932, 52, 30, CREAM)
    for x in (330, 366, 424, 460):                   # toe beans lines
        c.capsule(x, 918, x, 946, 4, FUR_D, 0.7)
    c.ellipse(215, 945, 72, 28, CREAM)               # side feet
    c.ellipse(578, 945, 72, 28, CREAM)

    # ---- ears ----
    c.poly([(252, 300), (268, 118), (392, 218)], FUR)
    c.poly([(538, 300), (522, 118), (398, 218)], FUR)
    c.poly([(282, 272), (292, 162), (362, 224)], PINK)
    c.poly([(508, 272), (498, 162), (428, 224)], PINK)

    # ---- head: big, round, devastatingly innocent ----
    c.ellipse(395, 382, 205, 182, FUR)
    c.ellipse(395, 452, 128, 92, CREAM)              # muzzle
    for x in (330, 395, 460):                        # forehead stripes
        c.capsule(x, 212, x, 272, 12, FUR_D, 0.85)
    for x, y in ((215, 400), (575, 400)):            # cheek stripes
        c.capsule(x - 30, y, x + 30, y + 14, 10, FUR_D, 0.7)

    # raised brows: who, me?
    c.arc(318, 330, 52, 40, math.pi * 1.12, math.pi * 1.88, 8, FUR_D)
    c.arc(472, 330, 52, 40, math.pi * 1.12, math.pi * 1.88, 8, FUR_D)
    # wide eyes, pupils slid hard to the left, away from the evidence
    for cx in (318, 472):
        c.ellipse(cx, 382, 54, 62, (255, 255, 255))
        c.ellipse(cx - 26, 372, 30, 38, (74, 160, 84))
        c.ellipse(cx - 30, 372, 15, 26, INK)
        c.ellipse(cx - 38, 356, 8, 10, (255, 255, 255))
    # nose and a tiny, tight, totally-normal mouth
    c.poly([(378, 448), (412, 448), (395, 470)], (226, 110, 120))
    c.arc(378, 472, 20, 15, 0.15 * math.pi, 0.95 * math.pi, 5, INK)
    c.arc(412, 472, 20, 15, 0.05 * math.pi, 0.85 * math.pi, 5, INK)
    c.ellipse(268, 470, 34, 20, PINK, 0.55)          # blush
    c.ellipse(522, 470, 34, 20, PINK, 0.55)
    for side in (-1, 1):                             # whiskers
        for dy, tilt in ((-16, -14), (2, 2), (20, 18)):
            x0 = 395 + side * 92
            c.capsule(x0, 458 + dy, x0 + side * 138, 458 + dy + tilt,
                      4, (255, 252, 244), 0.9)

    # a halo, worn at a careless angle. Pure coincidence, surely.
    c.arc(398, 104, 108, 27, 0, 2 * math.pi, 17, (250, 205, 80), 0.35,
          tilt=-0.16)
    c.arc(398, 104, 108, 27, 0, 2 * math.pi, 9, (246, 190, 52), 0.95,
          tilt=-0.16)

    # evidence: coffee splatter on the chest and the nearer paw
    for x, y, r in ((478, 668, 9), (505, 706, 6), (452, 716, 5),
                    (468, 928, 10), (438, 946, 7), (492, 948, 5)):
        c.ellipse(x, y, r, r * 0.75, COFFEE, 0.9)

    # ---- the mug: on its side, still pouring ----
    # handle, kicked up behind the body
    c.arc(845, 700, 58, 52, math.pi * 0.9, math.pi * 2.02, 19, MUG_D,
          tilt=0.22)
    c.arc(845, 700, 58, 52, math.pi * 0.9, math.pi * 2.02, 11, MUG,
          tilt=0.22)
    # body, tapering toward its base on the right
    c.poly([(712, 700), (918, 726), (918, 872), (712, 898)], MUG)
    c.poly([(712, 700), (918, 726), (918, 772), (712, 748)], MUG_L, 0.8)
    c.ellipse(918, 799, 30, 73, MUG_D)               # base
    c.ellipse(918, 799, 18, 54, (120, 24, 30))
    # white band + paw-print emblem, now sideways like everything else
    c.poly([(838, 718), (878, 724), (878, 876), (838, 882)], CREAM)
    c.ellipse(858, 812, 17, 14, MUG)
    for dx, dy in ((-20, -22), (0, -28), (20, -22)):
        c.ellipse(858 + dx, 812 + dy, 8, 10, MUG)
    # rim and the coffee still inside
    c.ellipse(712, 799, 46, 99, MUG_D)
    c.ellipse(712, 799, 34, 84, (250, 240, 228))
    c.ellipse(706, 812, 26, 68, COFFEE)
    c.ellipse(700, 780, 13, 30, COFFEE_L, 0.8)
    # the pour: a glossy arc from rim to puddle
    c.poly([(692, 852), (716, 866), (668, 928), (618, 920)], COFFEE)
    c.capsule(700, 862, 648, 918, 7, COFFEE_L, 0.85)

    # paw prints in the spill, leading from the mug to one particular cat
    paw_print(c, 735, 955, 0.95, (158, 106, 62), tilt=0.5)
    paw_print(c, 642, 982, 0.9, (158, 106, 62), tilt=0.9)
    paw_print(c, 560, 958, 0.85, (158, 106, 62), tilt=1.2)

    # scattered coffee beans
    for x, y, a in ((505, 975, 0.6), (945, 835, -0.4), (150, 985, 0.2)):
        c.ellipse(x, y, 17, 12, (96, 58, 32))
        c.capsule(x - 12 * math.cos(a), y - 12 * math.sin(a),
                   x + 12 * math.cos(a), y + 12 * math.sin(a), 3, COFFEE)

    return c.downsample()


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), draw())


if __name__ == "__main__":
    main()
