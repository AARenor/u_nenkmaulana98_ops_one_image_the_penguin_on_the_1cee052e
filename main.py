#!/usr/bin/env python3
"""One Image: The Penguin on the Night Shift at the Tiny Lighthouse.

Pure standard library -- the grading image (stock python:3.13-slim) has no
Pillow, so this file ships its own rasteriser and PNG encoder. The scene is
laid out in 1024x1024 logical coordinates, drawn on a 2x supersampled canvas
with span fills, box-filtered down to 1024x1024 and encoded with zlib.

Pip, a small penguin in a red nightcap and green scarf, stands on tiptoe on a
wooden stool at the base of a tiny striped lighthouse, stretching up with a
long pole to trim the lamp wick. The lamp casts a warm golden beam across the
night sky and a shimmering path on the water. A mug of cocoa steams on the
gallery railing. Below, two sleepy boats bob on the dark sea with "Zzz"
drifting up from their cabins.

Run: python3 -I -S main.py
Writes $MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).
"""

import math
import os
import struct
import zlib

W = 1024            # output width and height
H = 1024
SS = 2              # supersample factor (downsample assumes SS == 2)
OUT_DIR = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")

# ---------------------------------------------------------------- palette
SKY_TOP     = (7, 10, 28)
SKY_MID     = (16, 22, 52)
SKY_BOT     = (34, 42, 84)
STAR        = (238, 240, 255)
MOON        = (252, 246, 214)
MOON_DK     = (228, 220, 180)

SEA_TOP     = (18, 26, 56)
SEA_BOT     = (6, 10, 26)
WAVE_HI     = (44, 62, 104)
WAVE_LO     = (12, 18, 40)

ROCK        = (52, 46, 64)
ROCK_DK     = (36, 32, 48)
ROCK_HI     = (78, 70, 92)
ROCK_EDGE   = (28, 24, 38)

LH_WHITE    = (246, 244, 250)
LH_RED      = (212, 62, 56)
LH_RED_DK   = (172, 44, 42)
LH_RED_HI   = (236, 96, 88)
LH_DARK     = (38, 40, 56)
LH_METAL    = (72, 78, 100)
LH_METAL_HI = (108, 116, 142)

LAMP_GLOW   = (255, 214, 110)
LAMP_MID    = (255, 232, 150)
LAMP_CORE   = (255, 252, 224)
LAMP_HOUSE  = (44, 46, 64)

PEG_BLACK   = (26, 28, 42)
PEG_WHITE   = (250, 248, 244)
PEG_BEAK    = (255, 152, 56)
PEG_BEAK_DK = (224, 120, 36)
PEG_FOOT    = (255, 152, 56)
PEG_FOOT_DK = (224, 120, 36)
PEG_EYE     = (252, 252, 255)
PEG_PUPIL   = (22, 24, 38)
PEG_CHEEK   = (255, 170, 150)

CAP_RED     = (220, 64, 58)
CAP_RED_DK  = (182, 46, 44)
CAP_TRIM    = (250, 250, 254)
CAP_POM     = (255, 255, 255)
CAP_POM_DK  = (224, 226, 236)

SCARF_G     = (74, 178, 96)
SCARF_G_DK  = (52, 142, 72)
SCARF_CREAM = (248, 240, 220)

WOOD        = (132, 94, 62)
WOOD_DK     = (100, 70, 46)
WOOD_HI     = (164, 122, 84)

MUG         = (236, 238, 246)
MUG_DK      = (196, 200, 214)
COCOA       = (112, 66, 42)
COCOA_HI    = (146, 92, 60)
STEAM       = (196, 206, 228)

BOAT_HULL   = (128, 76, 48)
BOAT_HULL_DK= (96, 56, 36)
BOAT_TRIM   = (212, 170, 110)
BOAT_SAIL   = (238, 234, 224)
BOAT_SAIL_DK= (206, 200, 188)
BOAT_MAST   = (92, 64, 42)
BOAT_CABIN  = (196, 148, 92)
BOAT_WIN    = (255, 214, 120)
BOAT2_HULL  = (68, 88, 128)
BOAT2_HULL_DK=(48, 64, 98)

ZZZ         = (158, 176, 224)
ZZZ_DIM     = (110, 126, 170)

GLOW_WARM   = (255, 200, 100)

# Lighthouse geometry (shared by several draw functions)
LH_X = 690
LH_BASE_Y = 700
LH_TOP_Y = 380
LH_BASE_W = 44
LH_TOP_W = 28
LH_LAMP_Y = LH_TOP_Y - 52
LH_LAMP_CY = (LH_LAMP_Y + LH_TOP_Y - 6) / 2


def mix(c0, c1, t):
    return tuple(int(c0[i] + (c1[i] - c0[i]) * t) for i in range(3))


def sky_at(y):
    """Sky colour at logical height y (matches draw_sky gradient)."""
    if y <= 340:
        return mix(SKY_TOP, SKY_MID, max(0.0, y / 340.0))
    return mix(SKY_MID, SKY_BOT, min(1.0, (y - 340) / 320.0))


class Canvas:
    """RGB canvas; public draw methods take logical (1024) coordinates."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def _span(self, y, xa, xb, c):
        if xb <= xa:
            return
        row = bytes(c) * (xb - xa)
        i = y * self.w * 3 + xa * 3
        self.px[i:i + len(row)] = row

    def rect(self, x0, y0, x1, y1, c):
        xa = max(0, int(round(x0 * SS)))
        xb = min(self.w, int(round(x1 * SS)))
        ya = max(0, int(round(y0 * SS)))
        yb = min(self.h, int(round(y1 * SS)))
        for y in range(ya, yb):
            self._span(y, xa, xb, c)

    def vgrad(self, x0, y0, x1, y1, c0, c1):
        xa = max(0, int(round(x0 * SS)))
        xb = min(self.w, int(round(x1 * SS)))
        ya = max(0, int(round(y0 * SS)))
        yb = min(self.h, int(round(y1 * SS)))
        span = max(1, yb - ya - 1)
        for y in range(ya, yb):
            t = (y - ya) / span
            self._span(y, xa, xb, mix(c0, c1, t))

    def ellipse(self, cx, cy, rx, ry, c):
        cx *= SS; cy *= SS; rx *= SS; ry *= SS
        if rx <= 0 or ry <= 0:
            return
        ya = max(0, int(cy - ry))
        yb = min(self.h, int(cy + ry) + 1)
        for y in range(ya, yb):
            dy = (y + 0.5 - cy) / ry
            if dy <= -1.0 or dy >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            xa = max(0, int(cx - dx))
            xb = min(self.w, int(cx + dx) + 1)
            self._span(y, xa, xb, c)

    def circle(self, cx, cy, r, c):
        self.ellipse(cx, cy, r, r, c)

    def crescent(self, cx, cy, r, ox, oy, c):
        """Filled crescent: circle at (cx,cy,r) minus circle at (cx+ox,cy+oy,r)."""
        cx *= SS; cy *= SS; r *= SS; ox *= SS; oy *= SS
        ya = max(0, int(cy - r))
        yb = min(self.h, int(cy + r) + 1)
        for y in range(ya, yb):
            dy = (y + 0.5 - cy) / r
            if dy <= -1.0 or dy >= 1.0:
                continue
            dx = r * math.sqrt(1.0 - dy * dy)
            xa = cx - dx
            xb = cx + dx
            # Subtract the offset circle on this row
            ccy = cy + oy
            cdy = (y + 0.5 - ccy) / r
            if -1.0 < cdy < 1.0:
                cdx = r * math.sqrt(1.0 - cdy * cdy)
                cxa = cx + ox - cdx
                cxb = cx + ox + cdx
                # Draw left part [xa, min(xb,cxa)] and right part [max(xa,cxb), xb]
                if cxa > xa:
                    self._span(y, max(0, int(xa)), min(self.w, int(min(xb, cxa)) + 1), c)
                if cxb < xb:
                    self._span(y, max(0, int(max(xa, cxb))), min(self.w, int(xb) + 1), c)
            else:
                self._span(y, max(0, int(xa)), min(self.w, int(xb) + 1), c)

    def poly(self, pts, c):
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        ya = max(0, int(min(ys)))
        yb = min(self.h, int(max(ys)) + 1)
        n = len(p)
        for y in range(ya, yb):
            yc = y + 0.5
            xs = []
            for i in range(n):
                ax, ay = p[i]
                bx, by = p[(i + 1) % n]
                if (ay <= yc < by) or (by <= yc < ay):
                    xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                xa = max(0, int(xs[i]))
                xb = min(self.w, int(xs[i + 1]) + 1)
                self._span(y, xa, xb, c)

    def line(self, x0, y0, x1, y1, wd, c):
        dx = x1 - x0
        dy = y1 - y0
        ln = math.hypot(dx, dy)
        if ln == 0:
            self.circle(x0, y0, wd / 2.0, c)
            return
        nx = -dy / ln * wd / 2.0
        ny = dx / ln * wd / 2.0
        self.poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                   (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], c)
        self.circle(x0, y0, wd / 2.0, c)
        self.circle(x1, y1, wd / 2.0, c)

    def rrect(self, x0, y0, x1, y1, r, c):
        self.rect(x0 + r, y0, x1 - r, y1, c)
        self.rect(x0, y0 + r, x1, y1 - r, c)
        self.circle(x0 + r, y0 + r, r, c)
        self.circle(x1 - r, y0 + r, r, c)
        self.circle(x0 + r, y1 - r, r, c)
        self.circle(x1 - r, y1 - r, r, c)

    def ring(self, cx, cy, r, wd, c):
        steps = max(24, int(r * 6.28))
        for i in range(steps):
            a = 2 * math.pi * i / steps
            self.circle(cx + r * math.cos(a), cy + r * math.sin(a), wd / 2.0, c)

    def downsample(self):
        assert SS == 2
        w = self.w // SS
        src = self.px
        sw3 = self.w * 3
        out = bytearray(w * w * 3)
        o = 0
        for y in range(w):
            r0 = (y * 2) * sw3
            r1 = r0 + sw3
            for x in range(w):
                i = r0 + x * 6
                j = r1 + x * 6
                out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3]) >> 2
                out[o + 1] = (src[i + 1] + src[i + 4] +
                              src[j + 1] + src[j + 4]) >> 2
                out[o + 2] = (src[i + 2] + src[i + 5] +
                              src[j + 2] + src[j + 5]) >> 2
                o += 3
        return out


def save_png(path, rgb, w, h):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 6)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", comp) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ---------------------------------------------------------------- scene

def draw_sky(cv):
    cv.vgrad(0, 0, W, 340, SKY_TOP, SKY_MID)
    cv.vgrad(0, 340, W, 660, SKY_MID, SKY_BOT)


def draw_stars(cv):
    stars = [
        (80, 60, 2.0), (160, 120, 1.5), (240, 50, 2.2), (320, 90, 1.3),
        (400, 40, 1.8), (480, 110, 1.4), (560, 60, 2.0), (640, 130, 1.2),
        (800, 100, 2.1), (880, 40, 1.4), (950, 90, 1.8),
        (120, 200, 1.3), (280, 180, 1.7), (440, 220, 1.2), (600, 190, 1.5),
        (760, 210, 1.3), (920, 180, 1.6), (60, 300, 1.4), (200, 280, 1.2),
        (360, 310, 1.5), (520, 290, 1.3), (840, 300, 1.2),
        (980, 280, 1.5), (140, 400, 1.2), (300, 380, 1.4), (460, 410, 1.3),
        (620, 390, 1.2), (780, 420, 1.4), (940, 400, 1.3), (100, 500, 1.1),
        (260, 480, 1.3), (420, 510, 1.2), (580, 490, 1.1), (900, 500, 1.2),
    ]
    for x, y, r in stars:
        cv.circle(x, y, r, STAR)


def draw_moon(cv):
    mx, my, mr = 160, 110, 44
    # Soft halo using many subtle steps
    for i in range(8):
        r = mr + 24 - i * 3
        t = 0.03 + i * 0.015
        cv.circle(mx, my, r, mix(sky_at(my), MOON, t))
    # Crescent: full moon minus offset circle (cutout never touches sky)
    cv.crescent(mx, my, mr, 22, -12, MOON)
    # Craters on the lit crescent (lower-left)
    cv.circle(mx - 18, my + 12, 5, MOON_DK)
    cv.circle(mx - 8, my + 22, 3.5, MOON_DK)
    cv.circle(mx - 24, my - 4, 4, MOON_DK)


def draw_sky_glow(cv):
    # Row-aware radial glow: every outer edge exactly matches the local sky.
    lx, ly = LH_X, LH_LAMP_CY
    radius = 190
    steps = 24
    for y in range(max(0, int(ly - radius)), min(660, int(ly + radius) + 1)):
        dy = y - ly
        dx = math.sqrt(max(0.0, radius * radius - dy * dy))
        base = sky_at(y)
        for i in range(steps):
            f = i / (steps - 1.0)
            half = dx * (1.0 - 0.96 * f)
            col = mix(base, GLOW_WARM, 0.14 * f * f)
            for yy in (y * SS, y * SS + 1):
                cv._span(yy, max(0, int((lx - half) * SS)),
                         min(cv.w, int((lx + half) * SS) + 1), col)


def draw_beam(cv):
    # A warm cone built row by row so it never turns grey against the gradient.
    lx, ly = LH_X, LH_LAMP_CY
    tx, ty = 180, 700
    steps = 28
    for y in range(max(0, int(ly)), 660):
        f = (y - ly) / (ty - ly)
        cx = lx + (tx - lx) * f
        half = 5.0 + 95.0 * f
        base = sky_at(y)
        for i in range(steps):
            g = i / (steps - 1.0)
            width = half * (1.0 - 0.94 * g)
            light = mix(GLOW_WARM, (255, 250, 225), g)
            col = mix(base, light, 0.42 * g * g)
            for yy in (y * SS, y * SS + 1):
                cv._span(yy, max(0, int((cx - width) * SS)),
                         min(cv.w, int((cx + width) * SS) + 1), col)


def draw_sea(cv):
    cv.vgrad(0, 660, W, H, SEA_TOP, SEA_BOT)
    for i, y in enumerate(range(680, 1024, 28)):
        off = (i * 37) % 80
        for x in range(-40 + off, W + 40, 160):
            w = 60 + (i * 13) % 40
            cv.ellipse(x, y, w, 4, WAVE_HI if i % 2 == 0 else WAVE_LO)
    for i, y in enumerate(range(700, 1024, 44)):
        off = (i * 53) % 120
        for x in range(-60 + off, W + 60, 220):
            cv.ellipse(x, y, 40, 3, mix(SEA_TOP, WAVE_HI, 0.4))


def draw_light_path(cv):
    # Warm shimmering reflection of the lamp on the water below the lighthouse
    lx = LH_X
    for i, y in enumerate(range(720, 1000, 16)):
        t = i / 18.0
        w = 30 + i * 4
        a = 0.25 * (1.0 - t * 0.7)
        col = mix(SEA_TOP, GLOW_WARM, a)
        off = math.sin(i * 1.7) * 12
        cv.ellipse(lx + off, y, w, 3, col)


def draw_island(cv):
    cv.poly([(570, 780), (590, 725), (630, 698), (680, 690), (730, 695),
             (775, 718), (800, 755), (808, 792), (780, 810), (610, 810)], ROCK)
    cv.poly([(590, 725), (630, 698), (680, 690), (730, 695), (775, 718),
             (748, 738), (680, 728), (628, 742)], ROCK_HI)
    cv.poly([(570, 780), (590, 725), (628, 742), (610, 810)], ROCK_DK)
    cv.poly([(775, 718), (800, 755), (808, 792), (780, 810), (762, 765)], ROCK_DK)
    cv.ellipse(685, 810, 130, 12, ROCK_EDGE)
    cv.ellipse(645, 708, 18, 7, ROCK_HI)
    cv.ellipse(725, 716, 14, 5, ROCK_HI)


def draw_lighthouse(cv):
    bx = LH_X
    base_y = LH_BASE_Y
    top_y = LH_TOP_Y
    base_w = LH_BASE_W
    top_w = LH_TOP_W

    # Tower body with bold red/white stripes
    stripes = 5
    for i in range(stripes):
        y0 = base_y - (base_y - top_y) * i / stripes
        y1 = base_y - (base_y - top_y) * (i + 1) / stripes
        w0 = base_w + (top_w - base_w) * i / stripes
        w1 = base_w + (top_w - base_w) * (i + 1) / stripes
        col = LH_WHITE if i % 2 == 0 else LH_RED
        cv.poly([(bx - w0, y0), (bx + w0, y0), (bx + w1, y1), (bx - w1, y1)], col)
        cv.poly([(bx - w0, y0), (bx - w0 + 7, y0),
                 (bx - w1 + 4, y1), (bx - w1, y1)],
                mix(col, (0, 0, 0), 0.15))

    # Door at base
    cv.rrect(bx - 12, base_y - 32, bx + 12, base_y, 10, LH_DARK)
    cv.circle(bx + 7, base_y - 16, 2.5, LH_METAL_HI)

    # Gallery deck
    cv.rect(bx - top_w - 14, top_y - 5, bx + top_w + 14, top_y + 3, LH_DARK)
    cv.rect(bx - top_w - 14, top_y - 5, bx + top_w + 14, top_y - 2, LH_METAL)
    cv.poly([(bx - top_w - 14, top_y + 3), (bx - top_w, top_y + 3),
             (bx - top_w, top_y + 14)], LH_DARK)
    cv.poly([(bx + top_w + 14, top_y + 3), (bx + top_w, top_y + 3),
             (bx + top_w, top_y + 14)], LH_DARK)

    # Railing posts and top rail
    for px in range(bx - top_w - 10, bx + top_w + 12, 10):
        cv.rect(px, top_y - 28, px + 3, top_y - 5, LH_METAL)
    cv.rect(bx - top_w - 12, top_y - 30, bx + top_w + 12, top_y - 26, LH_METAL_HI)

    # Tight bright halo behind the lamp glass, leaving the frame readable
    for i in range(20):
        r = 36 - i * 1.5
        t = 0.08 + i * 0.045
        cv.circle(bx, LH_LAMP_CY, r, mix(LAMP_GLOW, LAMP_CORE, min(1.0, t)))

    # Lamp room: dark frame with glowing glass panes
    lamp_y = LH_LAMP_Y
    lamp_bot = top_y - 5
    cv.rect(bx - top_w + 2, lamp_y, bx + top_w - 2, lamp_bot, LAMP_HOUSE)
    cv.rect(bx - top_w + 5, lamp_y + 3, bx + top_w - 5, lamp_bot - 3, LAMP_GLOW)
    cv.rect(bx - top_w + 8, lamp_y + 6, bx + top_w - 8, lamp_bot - 6, LAMP_MID)
    # Bright lamp core
    cv.circle(bx, LH_LAMP_CY, 13, LAMP_CORE)
    cv.circle(bx, LH_LAMP_CY, 8, (255, 255, 242))
    # Window mullions
    cv.rect(bx - 1.5, lamp_y + 3, bx + 1.5, lamp_bot - 3, LAMP_HOUSE)
    cv.rect(bx - top_w + 5, LH_LAMP_CY - 1.5, bx + top_w - 5, LH_LAMP_CY + 1.5, LAMP_HOUSE)
    # Corner posts
    cv.rect(bx - top_w + 2, lamp_y, bx - top_w + 5, lamp_bot, LAMP_HOUSE)
    cv.rect(bx + top_w - 5, lamp_y, bx + top_w - 2, lamp_bot, LAMP_HOUSE)

    # Roof: red cone
    cv.poly([(bx - top_w - 5, lamp_y), (bx + top_w + 5, lamp_y), (bx, lamp_y - 30)], LH_RED)
    cv.poly([(bx - top_w - 5, lamp_y), (bx, lamp_y), (bx, lamp_y - 30)], LH_RED_DK)
    cv.poly([(bx - top_w - 5, lamp_y), (bx - top_w + 1, lamp_y),
             (bx, lamp_y - 30)], LH_RED_HI)
    cv.circle(bx, lamp_y - 34, 4, LH_METAL_HI)
    cv.line(bx, lamp_y - 34, bx, lamp_y - 48, 2, LH_METAL)


def draw_stool(cv):
    sx, sy = 495, 772
    cv.rect(sx - 28, sy, sx + 28, sy + 9, WOOD_HI)
    cv.rect(sx - 28, sy + 9, sx + 28, sy + 15, WOOD)
    cv.rect(sx - 22, sy + 15, sx - 15, sy + 46, WOOD_DK)
    cv.rect(sx + 15, sy + 15, sx + 22, sy + 46, WOOD_DK)
    cv.rect(sx - 18, sy + 28, sx + 18, sy + 34, WOOD)


def draw_penguin(cv):
    cx = 495
    feet_y = 772

    # Feet
    cv.ellipse(cx - 20, feet_y, 17, 8, PEG_FOOT)
    cv.ellipse(cx + 20, feet_y, 17, 8, PEG_FOOT)
    cv.ellipse(cx - 20, feet_y + 2, 13, 5, PEG_FOOT_DK)
    cv.ellipse(cx + 20, feet_y + 2, 13, 5, PEG_FOOT_DK)

    # Body (black back)
    cv.ellipse(cx, 665, 50, 92, PEG_BLACK)
    # Belly (white front)
    cv.ellipse(cx, 673, 36, 77, PEG_WHITE)
    cv.ellipse(cx, 680, 28, 62, PEG_WHITE)

    # Flippers raised, gripping the pole (pole runs diagonally up-right)
    # Left flipper
    cv.poly([(cx - 46, 625), (cx - 64, 565), (cx - 52, 556), (cx - 38, 615)], PEG_BLACK)
    cv.circle(cx - 58, 560, 7, PEG_BLACK)
    # Right flipper (higher, closer to pole)
    cv.poly([(cx + 46, 625), (cx + 72, 555), (cx + 60, 547), (cx + 38, 615)], PEG_BLACK)
    cv.circle(cx + 66, 551, 7, PEG_BLACK)

    # Head
    cv.circle(cx, 560, 40, PEG_BLACK)
    # Face patch (white)
    cv.ellipse(cx, 567, 28, 26, PEG_WHITE)
    cv.ellipse(cx, 570, 22, 20, PEG_WHITE)

    # Eyes (determined, squinting with effort)
    cv.ellipse(cx - 13, 553, 7.5, 8.5, PEG_EYE)
    cv.ellipse(cx + 13, 553, 7.5, 8.5, PEG_EYE)
    cv.circle(cx - 11, 555, 3.8, PEG_PUPIL)
    cv.circle(cx + 15, 555, 3.8, PEG_PUPIL)
    cv.circle(cx - 10, 553, 1.4, PEG_EYE)
    cv.circle(cx + 16, 553, 1.4, PEG_EYE)
    # Determined eyebrows angled down toward centre
    cv.line(cx - 22, 542, cx - 7, 547, 3, PEG_BLACK)
    cv.line(cx + 22, 542, cx + 7, 547, 3, PEG_BLACK)

    # Cheeks (effort blush)
    cv.ellipse(cx - 22, 569, 6.5, 4.5, PEG_CHEEK)
    cv.ellipse(cx + 22, 569, 6.5, 4.5, PEG_CHEEK)

    # Beak (open in concentration, tongue out)
    cv.poly([(cx - 7, 573), (cx + 7, 573), (cx, 586)], PEG_BEAK)
    cv.poly([(cx - 5, 582), (cx + 5, 582), (cx, 593)], PEG_BEAK_DK)
    cv.ellipse(cx, 587, 3.5, 4.5, (255, 120, 120))

    # Nightcap: red cone with white trim and pom-pom, flopping right
    cv.poly([(cx - 36, 536), (cx + 36, 536), (cx + 26, 496), (cx - 26, 496)], CAP_RED)
    cv.poly([(cx - 36, 536), (cx, 536), (cx, 496), (cx - 26, 496)], CAP_RED_DK)
    cv.ellipse(cx, 536, 38, 9, CAP_TRIM)
    cv.ellipse(cx, 538, 38, 5, CAP_RED)
    # Floppy top bending right
    cv.poly([(cx + 16, 500), (cx + 54, 478), (cx + 60, 493), (cx + 26, 512)], CAP_RED)
    cv.poly([(cx + 16, 500), (cx + 38, 487), (cx + 42, 496), (cx + 26, 512)], CAP_RED_DK)
    # Pom-pom
    cv.circle(cx + 58, 485, 10, CAP_POM)
    cv.circle(cx + 55, 482, 5.5, CAP_POM_DK)
    cv.circle(cx + 61, 488, 3.5, CAP_POM)

    # Scarf around neck
    cv.ellipse(cx, 605, 38, 11, SCARF_G)
    cv.ellipse(cx, 607, 38, 7, SCARF_G_DK)
    for i in range(-28, 29, 14):
        cv.rect(cx + i, 599, cx + i + 6, 611, SCARF_CREAM)
    # Scarf tail hanging down
    cv.poly([(cx + 26, 610), (cx + 42, 665), (cx + 28, 671), (cx + 16, 615)], SCARF_G)
    cv.poly([(cx + 26, 610), (cx + 34, 659), (cx + 28, 663), (cx + 21, 615)], SCARF_G_DK)
    for i in range(3):
        cv.rect(cx + 24 + i * 2, 626 + i * 13, cx + 38 - i * 2, 632 + i * 13, SCARF_CREAM)


def draw_pole(cv):
    # Long pole from penguin's flippers up to the lamp room
    x0, y0 = 561, 553
    x1, y1 = LH_X - 8, LH_LAMP_CY + 8
    cv.line(x0, y0, x1, y1, 5, WOOD)
    cv.line(x0, y0, x1, y1, 2, WOOD_HI)
    # Wick trimmer tool at the top
    cv.circle(x1, y1, 5, LH_METAL)
    cv.line(x1 - 4, y1 - 4, x1 + 4, y1 + 4, 2, LH_METAL_HI)
    cv.line(x1 - 4, y1 + 4, x1 + 4, y1 - 4, 2, LH_METAL_HI)


def draw_mug(cv):
    # Mug sitting on the gallery railing, right side
    mx = LH_X + LH_TOP_W + 18
    my = LH_TOP_Y - 28
    cv.rrect(mx - 10, my - 16, mx + 10, my, 3, MUG)
    cv.rect(mx - 10, my - 16, mx + 10, my - 12, MUG_DK)
    cv.ellipse(mx, my - 14, 8, 3, COCOA)
    cv.ellipse(mx - 2, my - 14, 4, 2, COCOA_HI)
    cv.ring(mx + 13, my - 8, 5.5, 2.5, MUG)
    # Steam wisps
    for i, (sx, sy, r) in enumerate([(mx - 3, my - 24, 2.5), (mx + 2, my - 33, 3.5),
                                      (mx - 2, my - 42, 2.5), (mx + 3, my - 49, 2)]):
        cv.circle(sx, sy, r, mix(STEAM, sky_at(sy), 0.2 + i * 0.15))


def draw_boat(cv, bx, by, scale, hull_col, hull_dk, sail_col, flip=False):
    s = scale
    cv.poly([(bx - 40 * s, by), (bx + 40 * s, by),
             (bx + 30 * s, by + 16 * s), (bx - 30 * s, by + 16 * s)], hull_col)
    cv.poly([(bx - 40 * s, by), (bx + 40 * s, by),
             (bx + 38 * s, by + 5 * s), (bx - 38 * s, by + 5 * s)], hull_dk)
    cv.rect(bx - 40 * s, by - 3 * s, bx + 40 * s, by, BOAT_TRIM)
    cv.rrect(bx - 15 * s, by - 20 * s, bx + 15 * s, by, 3 * s, BOAT_CABIN)
    cv.rect(bx - 8 * s, by - 15 * s, bx + 8 * s, by - 7 * s, BOAT_WIN)
    cv.rect(bx - 1 * s, by - 15 * s, bx + 1 * s, by - 7 * s, BOAT_CABIN)
    cv.rect(bx - 2 * s, by - 70 * s, bx + 2 * s, by - 20 * s, BOAT_MAST)
    if not flip:
        cv.poly([(bx + 2 * s, by - 65 * s), (bx + 2 * s, by - 25 * s),
                 (bx + 28 * s, by - 30 * s)], sail_col)
        cv.poly([(bx + 2 * s, by - 65 * s), (bx + 2 * s, by - 25 * s),
                 (bx + 24 * s, by - 28 * s)], BOAT_SAIL_DK)
    else:
        cv.poly([(bx - 2 * s, by - 65 * s), (bx - 2 * s, by - 25 * s),
                 (bx - 28 * s, by - 30 * s)], sail_col)
        cv.poly([(bx - 2 * s, by - 65 * s), (bx - 2 * s, by - 25 * s),
                 (bx - 24 * s, by - 28 * s)], BOAT_SAIL_DK)
    cv.ellipse(bx, by + 22 * s, 35 * s, 4 * s, mix(SEA_TOP, hull_col, 0.25))


def draw_zzz(cv, x, y, size, col):
    s = size
    cv.line(x, y, x + s, y, 3, col)
    cv.line(x + s, y, x, y + s, 3, col)
    cv.line(x, y + s, x + s, y + s, 3, col)


def draw_boats(cv):
    draw_boat(cv, 200, 830, 0.9, BOAT_HULL, BOAT_HULL_DK, BOAT_SAIL)
    draw_zzz(cv, 235, 735, 14, ZZZ)
    draw_zzz(cv, 262, 705, 10, ZZZ_DIM)
    draw_zzz(cv, 283, 683, 7, ZZZ_DIM)

    draw_boat(cv, 880, 880, 0.7, BOAT2_HULL, BOAT2_HULL_DK, BOAT_SAIL, flip=True)
    draw_zzz(cv, 845, 805, 11, ZZZ)
    draw_zzz(cv, 822, 783, 8, ZZZ_DIM)

    # Tiny distant boat on the horizon
    cv.poly([(380, 668), (420, 668), (415, 676), (385, 676)],
            mix(SEA_TOP, BOAT_HULL, 0.4))
    cv.rect(398, 652, 402, 668, mix(SEA_TOP, BOAT_MAST, 0.4))


def render():
    cv = Canvas(W * SS, H * SS)
    draw_sky(cv)
    draw_sky_glow(cv)
    draw_beam(cv)
    draw_stars(cv)
    draw_moon(cv)
    draw_sea(cv)
    draw_light_path(cv)
    draw_island(cv)
    draw_lighthouse(cv)
    draw_stool(cv)
    draw_penguin(cv)
    draw_pole(cv)
    draw_mug(cv)
    draw_boats(cv)

    rgb = cv.downsample()
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, "entry.png")
    n = save_png(path, rgb, W, H)
    print(f"Wrote {path} ({n} bytes)")


if __name__ == "__main__":
    render()
