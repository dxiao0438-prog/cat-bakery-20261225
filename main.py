#!/usr/bin/env python3
"""A cat secretly running a Christmas bakery.

Pure-stdlib storybook illustration rendered at 2x and box-downscaled
to a 1024x1024 PNG at /output/entry.png (./entry.png if /output
is not writable, for local runs).
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
CW, CH = W * SS, H * SS


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def mix(a, b, t):
    return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def set(self, x, y, c):
        if 0 <= x < CW and 0 <= y < CH:
            i = (y * CW + x) * 3
            self.px[i:i + 3] = bytes(c)

    def blend(self, x, y, c, a):
        if 0 <= x < CW and 0 <= y < CH:
            i = (y * CW + x) * 3
            for k in range(3):
                self.px[i + k] = clamp(self.px[i + k] * (1 - a) + c[k] * a)

    def vgrad(self, top, bottom):
        for y in range(CH):
            c = bytes(mix(top, bottom, y / CH))
            row = c * CW
            self.px[y * CW * 3:(y + 1) * CW * 3] = row

    def rect(self, x0, y0, x1, y1, c, a=1.0):
        x0, y0, x1, y1 = [int(v * SS) for v in (x0, y0, x1, y1)]
        for y in range(max(0, y0), min(CH, y1)):
            for x in range(max(0, x0), min(CW, x1)):
                if a >= 1.0:
                    self.set(x, y, c)
                else:
                    self.blend(x, y, c, a)

    def ellipse(self, cx, cy, rx, ry, c, a=1.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            for x in range(int(cx - dx), int(cx + dx) + 1):
                if a >= 1.0:
                    self.set(x, y, c)
                else:
                    self.blend(x, y, c, a)

    def ring(self, cx, cy, rx, ry, wdt, c, a=1.0):
        cx, cy, rx, ry, wdt = cx * SS, cy * SS, rx * SS, ry * SS, wdt * SS
        for y in range(int(cy - ry - wdt), int(cy + ry + wdt) + 1):
            for x in range(int(cx - rx - wdt), int(cx + rx + wdt) + 1):
                d = math.hypot((x - cx) / rx, (y - cy) / ry)
                if abs(d - 1.0) * min(rx, ry) <= wdt / 2:
                    if a >= 1.0:
                        self.set(x, y, c)
                    else:
                        self.blend(x, y, c, a)

    def poly(self, pts, c, a=1.0):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) / (y1 - y0) * (x1 - x0))
            nodes.sort()
            for j in range(0, len(nodes) - 1, 2):
                for x in range(int(nodes[j]), int(nodes[j + 1]) + 1):
                    if a >= 1.0:
                        self.set(x, y, c)
                    else:
                        self.blend(x, y, c, a)

    def line(self, x0, y0, x1, y1, wdt, c, a=1.0):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * SS * 2))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                         wdt / 2, wdt / 2, c, a)

    def curve(self, pts, wdt, c, a=1.0):
        # Catmull-Rom through pts.
        p = [pts[0]] + list(pts) + [pts[-1]]
        for i in range(len(p) - 3):
            for s in range(41):
                t = s / 40
                t2, t3 = t * t, t * t * t
                xy = []
                for k in range(2):
                    xy.append(0.5 * ((2 * p[i + 1][k])
                                     + (-p[i][k] + p[i + 2][k]) * t
                                     + (2 * p[i][k] - 5 * p[i + 1][k]
                                        + 4 * p[i + 2][k] - p[i + 3][k]) * t2
                                     + (-p[i][k] + 3 * p[i + 1][k]
                                        - 3 * p[i + 2][k] + p[i + 3][k]) * t3))
                self.ellipse(xy[0], xy[1], wdt / 2, wdt / 2, c, a)

    def glow(self, cx, cy, r, c, strength=0.55):
        cx, cy, r = cx * SS, cy * SS, r * SS
        for y in range(int(cy - r), int(cy + r) + 1):
            for x in range(int(cx - r), int(cx + r) + 1):
                d = math.hypot(x - cx, y - cy) / r
                if d < 1:
                    self.blend(x, y, c, strength * (1 - d) ** 2)

    def downscale(self):
        out = bytearray(W * H * 3)
        for y in range(H):
            for x in range(W):
                acc = [0, 0, 0]
                for dy in range(SS):
                    base = ((y * SS + dy) * CW + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        acc[0] += self.px[i]
                        acc[1] += self.px[i + 1]
                        acc[2] += self.px[i + 2]
                j = (y * W + x) * 3
                n = SS * SS
                out[j:j + 3] = bytes((acc[0] // n, acc[1] // n, acc[2] // n))
        return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3]
                   for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# Tiny 5x7 bitmap font (only the glyphs the signs need).
FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "D": "11100 10010 10001 10001 10001 10010 11100",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010",
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    ".": "00000 00000 00000 00000 00000 01100 01100",
    "!": "00100 00100 00100 00100 00100 00000 00100",
    "-": "00000 00000 00000 01110 00000 00000 00000",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}


def text(cv, s, cx, cy, scale, c):
    s = s.upper()
    width = len(s) * 6 * scale - scale
    x = cx - width / 2
    for ch in s:
        rows = FONT.get(ch, FONT[" "]).split()
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == "1":
                    cv.rect(x + rx * scale, cy + ry * scale,
                            x + (rx + 1) * scale, cy + (ry + 1) * scale, c)
        x += 6 * scale


# Palette: midnight teal against oven-amber and cranberry.
TEAL_D = (23, 52, 58)
TEAL = (34, 78, 82)
TEAL_L = (52, 106, 104)
CREAM = (252, 238, 205)
PAPER = (246, 226, 188)
WOOD_D = (92, 54, 32)
WOOD = (140, 86, 48)
WOOD_L = (186, 124, 72)
RED = (178, 42, 44)
RED_D = (128, 28, 36)
GREEN = (42, 104, 62)
GREEN_L = (74, 148, 84)
GOLD = (240, 178, 74)
AMBER = (255, 166, 66)
FLAME = (255, 116, 40)
BRICK = (150, 74, 56)
BRICK_D = (112, 52, 42)
NIGHT = (24, 38, 74)
SNOW = (238, 244, 252)
ORANGE = (232, 138, 52)
ORANGE_D = (196, 102, 34)
ORANGE_L = (250, 184, 102)
PINK = (244, 150, 150)
INK = (46, 30, 26)


def draw_room(cv):
    cv.vgrad(TEAL, TEAL_D)
    # Wall planks, faint.
    for x in range(0, 1024, 86):
        cv.rect(x, 0, x + 3, 800, TEAL_D, 0.45)
    # Warm pool of light in the middle of the room.
    cv.glow(520, 430, 560, (255, 190, 110), 0.30)

    # --- Arched snowy window, left: it is the middle of the night.
    cv.poly([(64, 470), (64, 210), (92, 128), (150, 84), (208, 84),
             (266, 128), (294, 210), (294, 470)], WOOD_D)
    cv.poly([(82, 452), (82, 216), (106, 146), (152, 102), (206, 102),
             (252, 146), (276, 216), (276, 452)], NIGHT)
    cv.ellipse(222, 168, 34, 34, (250, 240, 200))          # moon
    cv.ellipse(208, 158, 30, 30, NIGHT)
    for i in range(46):                                    # snowflakes
        x = 96 + (i * 67) % 168
        y = 126 + (i * 53) % 300
        cv.ellipse(x, y, 3.2, 3.2, SNOW, 0.9)
    cv.poly([(82, 452), (82, 396), (140, 368), (196, 392),
             (238, 372), (276, 398), (276, 452)], SNOW)    # snowy sill drift
    cv.rect(172, 104, 186, 452, WOOD_D)                    # mullions
    cv.rect(82, 272, 276, 286, WOOD_D)
    # Frost corners.
    cv.ellipse(96, 440, 42, 26, SNOW, 0.55)
    cv.ellipse(264, 440, 40, 24, SNOW, 0.55)
    # Wreath on the window.
    cv.ring(179, 330, 44, 44, 20, GREEN)
    cv.ring(179, 330, 44, 44, 9, GREEN_L)
    for i in range(9):
        a = i * 2.399
        cv.ellipse(179 + 44 * math.cos(a), 330 + 44 * math.sin(a),
                   6, 6, RED)
    cv.poly([(179, 382), (158, 362), (164, 396)], RED)     # bow
    cv.poly([(179, 382), (200, 362), (194, 396)], RED)
    cv.ellipse(179, 382, 8, 8, RED_D)

    # --- Shelf of jars and loaves, upper middle-left.
    for sy in (196, 300):
        cv.rect(330, sy, 560, sy + 12, WOOD)
        cv.rect(330, sy + 12, 560, sy + 17, WOOD_D)
    jar_cols = [RED, GOLD, GREEN_L, (214, 120, 70), (150, 90, 160)]
    for i, c in enumerate(jar_cols):
        x = 348 + i * 42
        cv.rect(x, 150, x + 30, 196, mix(c, CREAM, 0.25))
        cv.rect(x + 3, 140, x + 27, 152, WOOD_D)
        cv.ellipse(x + 15, 172, 8, 11, c)
    for i in range(4):                                     # loaves
        x = 356 + i * 52
        cv.ellipse(x + 22, 282, 25, 19, (206, 140, 74))
        cv.ellipse(x + 22, 276, 22, 15, (226, 164, 92))
        for s in range(3):
            cv.line(x + 10 + s * 12, 268, x + 16 + s * 12, 278, 3.4,
                    (246, 214, 156))

    # --- Brick oven, right, glowing: the bakery is hard at work.
    cv.rect(742, 168, 992, 700, BRICK_D)
    cv.rect(758, 184, 976, 700, BRICK)
    for row in range(9):
        y = 210 + row * 56
        cv.rect(758, y, 976, y + 5, BRICK_D, 0.7)
        for col in range(4):
            x = 800 + col * 52 + (26 if row % 2 else 0)
            cv.rect(x, y - 51, x + 5, y, BRICK_D, 0.7)
    cv.rect(726, 140, 1008, 176, WOOD_D)                   # mantel beam
    # Arched mouth with fire and buns.
    cv.poly([(790, 560), (790, 380), (818, 308), (867, 276), (916, 308),
             (944, 380), (944, 560)], (58, 26, 22))
    cv.poly([(806, 560), (806, 392), (830, 330), (867, 304), (904, 330),
             (928, 392), (928, 560)], (122, 44, 24))
    cv.glow(867, 470, 190, AMBER, 0.75)
    for i, (fx, fh, fc) in enumerate([(828, 92, FLAME), (862, 128, AMBER),
                                      (898, 96, FLAME), (845, 70, GOLD),
                                      (884, 76, GOLD)]):
        cv.poly([(fx - 20, 548), (fx, 548 - fh), (fx + 20, 548)], fc)
    cv.rect(806, 540, 928, 560, (74, 38, 26))
    for i in range(3):                                     # buns on a tray
        x = 822 + i * 38
        cv.ellipse(x + 16, 526, 17, 12, (232, 168, 92))
        cv.ellipse(x + 16, 520, 13, 9, (250, 198, 122))
    cv.rect(812, 534, 922, 542, (70, 70, 78))
    # Chimney pipe and a stocking on the mantel.
    cv.rect(884, 40, 936, 142, (96, 64, 54))
    cv.rect(876, 32, 944, 52, WOOD_D)
    cv.poly([(776, 176), (806, 176), (806, 228), (832, 252), (826, 282),
             (786, 282), (776, 252)], RED)
    cv.rect(772, 168, 810, 190, CREAM)

    # --- String lights swagged across the top.
    bulb_cols = [AMBER, RED, GREEN_L, GOLD, (120, 180, 240)]
    for swag in range(3):
        x0 = -20 + swag * 360
        pts = [(x0 + i * 45, 26 + 62 * math.sin(i / 8 * math.pi))
               for i in range(9)]
        cv.curve(pts, 3.4, (30, 40, 38))
        for i in range(1, 8):
            bx, by = pts[i]
            c = bulb_cols[(i + swag * 2) % len(bulb_cols)]
            cv.glow(bx, by + 14, 30, c, 0.5)
            cv.rect(bx - 3, by, bx + 3, by + 9, INK)
            cv.ellipse(bx, by + 17, 7.5, 10, c)
            cv.ellipse(bx - 2, by + 13, 2.6, 3.6, (255, 250, 230))

    # --- Clock at midnight, upper centre.
    cv.ellipse(640, 128, 52, 52, WOOD_D)
    cv.ellipse(640, 128, 44, 44, CREAM)
    for i in range(12):
        a = i * math.pi / 6
        cv.ellipse(640 + 36 * math.sin(a), 128 - 36 * math.cos(a),
                   3, 3, INK)
    cv.line(640, 128, 640, 96, 6, INK)
    cv.line(640, 128, 648, 100, 5, RED)
    cv.ellipse(640, 128, 5, 5, RED_D)

    # --- Checker floor.
    cv.rect(0, 796, 1024, 1024, (74, 46, 40))
    for r in range(4):
        y0 = 796 + r * 57
        for col in range(9):
            x0 = col * 128 - (64 if r % 2 else 0)
            if (col + r) % 2 == 0:
                cv.poly([(x0, y0), (x0 + 128, y0), (x0 + 142, y0 + 57),
                         (x0 - 14, y0 + 57)], (226, 204, 172))


def draw_cat(cv):
    # Tail curling out from behind the counter, tip dusted with flour.
    cv.curve([(404, 650), (292, 668), (222, 612), (232, 524), (300, 486), (338, 500)],
             34, ORANGE)
    for (tx, ty) in [(238, 572), (240, 528), (272, 498)]:
        cv.line(tx - 14, ty + 8, tx + 14, ty - 8, 10, ORANGE_D)
    cv.ellipse(338, 500, 24, 20, ORANGE_L)
    cv.ellipse(346, 493, 14, 10, (255, 252, 244), 0.85)   # floury tip

    # Body in a cream apron over a cranberry scarf.
    cv.ellipse(512, 612, 138, 132, ORANGE)
    cv.poly([(446, 540), (578, 540), (612, 716), (412, 716)], CREAM)
    cv.poly([(446, 540), (578, 540), (588, 606), (436, 606)], PAPER)
    cv.rect(430, 618, 594, 632, RED)                       # apron tie
    cv.poly([(512, 632), (480, 608), (484, 656)], RED_D)  # bow
    cv.poly([(512, 632), (544, 608), (540, 656)], RED_D)
    cv.ellipse(512, 632, 11, 11, RED)
    cv.rect(478, 676, 546, 716, PAPER)                     # pocket
    cv.line(478, 676, 546, 676, 4, WOOD_L)
    cv.ellipse(512, 694, 13, 10, (206, 140, 74))           # pocket biscuit
    for i in range(5):
        cv.ellipse(504 + (i % 3) * 8, 690 + (i // 3) * 8, 2, 2, INK)

    # Ears with pink inners, poking either side of the chef hat.
    cv.poly([(414, 356), (398, 238), (486, 300)], ORANGE)
    cv.poly([(610, 356), (626, 238), (538, 300)], ORANGE)
    cv.poly([(424, 336), (416, 268), (466, 306)], PINK)
    cv.poly([(600, 336), (608, 268), (558, 306)], PINK)

    # Head: round, caught mid-shift.
    cv.ellipse(512, 404, 122, 106, ORANGE)
    cv.ellipse(512, 452, 74, 52, ORANGE_L)                 # muzzle
    for i, sx in enumerate((-52, -18, 18, 52)):            # forehead stripes
        cv.line(512 + sx, 308, 512 + sx * 0.82, 344, 11, ORANGE_D)
    for sx in (-1, 1):                                    # cheek stripes
        cv.line(512 + sx * 112, 420, 512 + sx * 84, 430, 9, ORANGE_D)
        cv.line(512 + sx * 108, 452, 512 + sx * 82, 456, 9, ORANGE_D)
    cv.ellipse(428, 458, 24, 15, PINK, 0.55)               # blush
    cv.ellipse(596, 458, 24, 15, PINK, 0.55)

    # Wide eyes staring straight at whoever just walked in.
    for sx in (-1, 1):
        ex = 512 + sx * 50
        cv.ellipse(ex, 404, 27, 32, (255, 252, 244))
        cv.ellipse(ex, 408, 15, 21, (58, 96, 52))
        cv.ellipse(ex, 408, 7.5, 15, INK)
        cv.ellipse(ex - 5, 396, 5, 7, (255, 255, 255))
        cv.curve([(ex - 30, 362), (ex, 348), (ex + 30, 362)], 7, ORANGE_D)
    # Nose, small open mouth, whiskers.
    cv.poly([(498, 448), (526, 448), (512, 464)], (214, 96, 104))
    cv.ellipse(512, 482, 13, 10, (120, 44, 44))
    cv.ellipse(512, 487, 8, 5, PINK)
    for sx in (-1, 1):
        for i, dy in enumerate((-8, 4, 16)):
            cv.line(512 + sx * 44, 456 + dy,
                    512 + sx * 128, 444 + dy * 2.2, 3.2, (255, 248, 232), 0.9)

    # Chef hat, slightly too big, holly tucked in the band.
    cv.ellipse(452, 292, 56, 48, (255, 252, 246))
    cv.ellipse(512, 268, 64, 56, (255, 252, 246))
    cv.ellipse(572, 292, 56, 48, (255, 252, 246))
    cv.rect(436, 296, 588, 344, (250, 246, 236))
    cv.rect(436, 330, 588, 344, (232, 222, 204))
    cv.ellipse(476, 282, 30, 20, (255, 255, 255), 0.8)
    for i in range(3):
        cv.ellipse(578 + i * 9, 322 - (i % 2) * 8, 6, 6, RED)
    cv.poly([(566, 330), (540, 316), (546, 342)], GREEN_L)
    cv.poly([(590, 330), (614, 314), (610, 342)], GREEN)

    # Scarf ends over the apron.
    cv.poly([(452, 512), (512, 540), (572, 512), (560, 486),
             (512, 508), (464, 486)], RED)
    cv.poly([(486, 528), (538, 528), (512, 576)], RED_D)
    cv.ellipse(512, 540, 8, 8, GOLD)


def draw_counter(cv):
    # Stool the cat stands on, just visible at the counter's left end.
    cv.rect(128, 742, 236, 766, WOOD_D)
    cv.rect(142, 766, 158, 900, WOOD_D)
    cv.rect(206, 766, 222, 900, WOOD_D)

    # Counter body with panelled front.
    cv.rect(76, 676, 948, 922, WOOD)
    cv.rect(76, 676, 948, 922, WOOD_D, 0.18)
    for i in range(5):
        x = 104 + i * 168
        cv.rect(x, 724, x + 132, 884, WOOD_D, 0.55)
        cv.rect(x + 10, 734, x + 122, 874, mix(WOOD, WOOD_L, 0.35))
    cv.rect(56, 646, 968, 684, WOOD_L)                     # counter top
    cv.rect(56, 646, 968, 658, (222, 168, 104))
    cv.rect(56, 676, 968, 684, WOOD_D)
    # Flour dusted all over the worktop.
    for i in range(26):
        x = 110 + (i * 137) % 800
        y = 652 + (i * 29) % 24
        cv.ellipse(x, y, 16 + (i % 4) * 7, 4.5, (255, 252, 244), 0.5)

    # Order-ticket rail: business is brisk, customers unseen.
    cv.line(612, 404, 734, 404, 5, (70, 70, 78))
    for i, word in enumerate(("PIE", "BUN", "CAKE")):
        x = 618 + i * 40
        cv.rect(x, 406, x + 36, 462, PAPER)
        cv.rect(x, 406, x + 36, 416, RED if i == 1 else GREEN)
        text(cv, word, x + 18, 422, 1.35, INK)
        for r in range(2):
            cv.rect(x + 6, 440 + r * 10, x + 30, 443 + r * 10,
                    (170, 150, 128))

    # Till with coins spilling out, left end of the counter.
    cv.rect(112, 566, 238, 648, (64, 92, 96))
    cv.rect(124, 520, 226, 570, (82, 116, 120))
    cv.rect(140, 532, 210, 560, CREAM)
    text(cv, "SALE", 175, 538, 2.2, INK)
    for r in range(2):
        for col in range(4):
            cv.ellipse(136 + col * 26, 592 + r * 26, 9, 9, CREAM)
    cv.rect(104, 640, 246, 652, WOOD_D)
    for i in range(6):
        cv.ellipse(252 + i * 17, 668 - (i % 2) * 7, 9, 9, GOLD)
        cv.ellipse(252 + i * 17, 668 - (i % 2) * 7, 5, 5, (255, 214, 120))

    # Rolling pin on a sheet of dough, centre-left: work in progress.
    cv.ellipse(392, 664, 82, 17, (250, 232, 196))
    cv.ellipse(392, 660, 72, 13, (254, 242, 214))
    cv.rect(316, 622, 468, 648, (222, 168, 104))
    cv.rect(316, 622, 468, 632, (240, 196, 136))
    cv.rect(288, 630, 318, 642, WOOD_D)
    cv.rect(466, 630, 496, 642, WOOD_D)

    # Gingerbread house with icing roof, right of the cat.
    cv.rect(668, 566, 788, 648, (156, 96, 52))
    cv.poly([(652, 570), (728, 500), (804, 570)], (128, 72, 40))
    cv.poly([(652, 570), (728, 500), (804, 570), (788, 570),
             (728, 518), (668, 570)], (255, 252, 246))
    cv.rect(706, 596, 750, 648, WOOD_D)
    cv.ellipse(728, 622, 5, 5, GOLD)
    for wx in (684, 758):
        cv.rect(wx, 588, wx + 22, 614, AMBER)
        cv.line(wx + 11, 588, wx + 11, 614, 3, WOOD_D)
    for i in range(7):
        cv.ellipse(672 + i * 19, 556 - abs(i - 3) * -4, 6, 6,
                   [RED, GREEN_L, GOLD][i % 3])

    # Cake stand with a cranberry layer cake, far right.
    cv.line(884, 648, 884, 606, 8, (150, 150, 160))
    cv.ellipse(884, 650, 44, 8, (170, 170, 182))
    cv.ellipse(884, 604, 62, 12, (200, 200, 212))
    cv.rect(838, 548, 930, 602, (250, 240, 222))
    cv.rect(838, 570, 930, 584, RED)
    cv.ellipse(884, 548, 46, 13, (255, 252, 246))
    for i in range(5):
        cv.ellipse(852 + i * 16, 540, 7, 7, RED)
        cv.poly([(852 + i * 16, 534), (846 + i * 16, 524),
                 (858 + i * 16, 524)], GREEN_L)

    # Tray of mince pies and cupcakes along the front edge.
    cv.rect(596, 656, 760, 668, (90, 90, 100))
    for i in range(4):
        x = 616 + i * 40
        cv.ellipse(x + 14, 654, 17, 10, (206, 140, 74))
        cv.line(x + 2, 650, x + 26, 658, 4, (246, 214, 156))
        cv.line(x + 2, 658, x + 26, 650, 4, (246, 214, 156))
    for i, c in enumerate((PINK, (170, 220, 190), (250, 220, 150))):
        x = 788 + i * 52
        cv.poly([(x, 646), (x + 38, 646), (x + 32, 676), (x + 6, 676)], RED_D)
        cv.ellipse(x + 19, 642, 21, 13, c)
        cv.ellipse(x + 19, 628, 7, 7, RED)

    # Flour sack slumped by the counter, pawprints leading away.
    cv.poly([(846, 922), (856, 812), (892, 782), (936, 796),
             (956, 922)], PAPER)
    cv.poly([(856, 812), (892, 782), (936, 796), (928, 824),
             (866, 830)], (232, 212, 176))
    text(cv, "FLOUR", 902, 848, 2.6, WOOD_D)
    cv.ellipse(902, 896, 26, 12, (255, 252, 244), 0.8)
    for i in range(5):
        x = 720 - i * 118
        y = 958 + (i % 2) * 34
        cv.ellipse(x, y, 15, 11, (255, 252, 244), 0.75)
        for t in range(3):
            cv.ellipse(x - 13 + t * 13, y - 15, 5.5, 7,
                       (255, 252, 244), 0.75)


def draw_arms_and_signs(cv):
    # Left paw flat on the rolling pin.
    cv.curve([(428, 576), (392, 606), (392, 632)], 54, ORANGE_D)
    cv.curve([(428, 576), (392, 606), (392, 632)], 44, ORANGE)
    cv.ellipse(392, 636, 32, 21, ORANGE_D)
    cv.ellipse(392, 634, 29, 19, ORANGE_L)
    for i in range(3):
        cv.line(374 + i * 17, 626, 374 + i * 17, 642, 4, ORANGE_D)
    cv.ellipse(392, 630, 20, 9, (255, 252, 244), 0.7)     # floury paw
    # Right paw pressed to its mouth: shhh, nobody must know.
    cv.curve([(604, 584), (668, 548), (646, 478), (572, 470)], 52, ORANGE_D)
    cv.curve([(604, 584), (668, 548), (646, 478), (572, 470)], 42, ORANGE)
    cv.ellipse(556, 472, 29, 26, ORANGE_D)
    cv.ellipse(556, 472, 25, 22, ORANGE_L)
    for i in range(3):
        cv.line(542 + i * 14, 456, 542 + i * 14, 474, 4, ORANGE_D)

    # Hanging CLOSED sign on the window: the humans think it is shut.
    cv.line(140, 452, 124, 474, 3.4, INK)
    cv.line(218, 452, 234, 474, 3.4, INK)
    cv.rect(104, 472, 254, 530, WOOD_D)
    cv.rect(112, 480, 246, 522, PAPER)
    text(cv, "CLOSED", 179, 490, 3.4, RED_D)

    # Chalkboard menu leaning on the counter front.
    cv.rect(318, 758, 706, 896, WOOD_D)
    cv.rect(330, 770, 694, 884, (38, 62, 58))
    text(cv, "NO HUMANS.", 512, 786, 4.2, CREAM)
    text(cv, "JUST CRUMBS.", 512, 830, 4.2, GOLD)

    # Garland along the counter front.
    pts = [(70 + i * 55, 700 + 20 * math.sin(i / 16 * math.pi * 4))
           for i in range(17)]
    cv.curve(pts, 9, GREEN)
    for i in range(1, 16, 2):
        bx, by = pts[i]
        cv.ellipse(bx, by + 8, 6.5, 6.5, RED if i % 4 == 1 else GOLD)
        cv.glow(bx, by + 8, 18, AMBER, 0.35)

    # Vignette to pull the eye to the cat.
    for y in range(0, H, 4):
        for x in range(0, W, 4):
            d = math.hypot(x - 512, y - 470) / 760
            if d > 0.72:
                cv.rect(x, y, x + 4, y + 4, (10, 18, 24),
                        min(0.42, (d - 0.72) * 0.9))


def main():
    cv = Canvas()
    draw_room(cv)
    draw_cat(cv)
    draw_counter(cv)
    draw_arms_and_signs(cv)
    rgb = cv.downscale()
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        size = write_png(out, rgb)
    except OSError:
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "entry.png")
        size = write_png(out, rgb)
    print(f"wrote {out} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
