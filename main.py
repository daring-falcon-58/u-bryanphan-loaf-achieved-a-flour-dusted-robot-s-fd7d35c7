#!/usr/bin/env python3
"""Loaf Achieved - a flour-dusted robot's first sourdough.

Pure-stdlib procedural illustration. Every shape is rasterised from a
signed-distance field with 1px analytic anti-aliasing, so the picture is
identical on every run and needs no image library, font or network.
Writes /output/entry.png (falling back to ./output/entry.png locally).
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
buf = bytearray(W * H * 3)


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def blend(x, y, col, a):
    if a <= 0.0 or x < 0 or y < 0 or x >= W or y >= H:
        return
    i = (y * W + x) * 3
    if a >= 1.0:
        buf[i], buf[i + 1], buf[i + 2] = col
    else:
        buf[i] = int(buf[i] * (1 - a) + col[0] * a)
        buf[i + 1] = int(buf[i + 1] * (1 - a) + col[1] * a)
        buf[i + 2] = int(buf[i + 2] * (1 - a) + col[2] * a)


def paint(bbox, sdf, col, alpha=1.0, soft=1.2):
    x0, y0, x1, y1 = bbox
    x0, y0 = max(0, int(x0)), max(0, int(y0))
    x1, y1 = min(W - 1, int(x1) + 1), min(H - 1, int(y1) + 1)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            d = sdf(x + 0.5, y + 0.5)
            a = clamp(0.5 - d / soft) * alpha
            if a > 0.003:
                blend(x, y, col, a)


def ellipse(cx, cy, rx, ry, col, rot=0.0, alpha=1.0, soft=1.2):
    c, s = math.cos(rot), math.sin(rot)
    R = max(rx, ry) + 3

    def sdf(x, y):
        dx, dy = x - cx, y - cy
        u = (dx * c + dy * s) / rx
        v = (-dx * s + dy * c) / ry
        return (math.hypot(u, v) - 1.0) * min(rx, ry)

    paint((cx - R, cy - R, cx + R, cy + R), sdf, col, alpha, soft)


def circle(cx, cy, r, col, alpha=1.0, soft=1.2):
    ellipse(cx, cy, r, r, col, 0.0, alpha, soft)


def rrect(cx, cy, w, h, r, col, rot=0.0, alpha=1.0, soft=1.2):
    c, s = math.cos(rot), math.sin(rot)
    hw, hh = w / 2 - r, h / 2 - r
    R = math.hypot(w, h) / 2 + 3

    def sdf(x, y):
        dx, dy = x - cx, y - cy
        u = abs(dx * c + dy * s) - hw
        v = abs(-dx * s + dy * c) - hh
        return math.hypot(max(u, 0), max(v, 0)) + min(max(u, v), 0) - r

    paint((cx - R, cy - R, cx + R, cy + R), sdf, col, alpha, soft)


def capsule(x1, y1, x2, y2, r, col, alpha=1.0, soft=1.2):
    vx, vy = x2 - x1, y2 - y1
    L2 = vx * vx + vy * vy or 1.0

    def sdf(x, y):
        t = clamp(((x - x1) * vx + (y - y1) * vy) / L2)
        return math.hypot(x - (x1 + t * vx), y - (y1 + t * vy)) - r

    paint((min(x1, x2) - r - 3, min(y1, y2) - r - 3,
           max(x1, x2) + r + 3, max(y1, y2) + r + 3), sdf, col, alpha, soft)


def poly(points, col, alpha=1.0):
    ys = [p[1] for p in points]
    for y in range(max(0, int(min(ys))), min(H - 1, int(max(ys)) + 1)):
        xs = []
        n = len(points)
        for i in range(n):
            ax, ay = points[i]
            bx, by = points[(i + 1) % n]
            if (ay <= y + 0.5 < by) or (by <= y + 0.5 < ay):
                xs.append(ax + (y + 0.5 - ay) * (bx - ax) / (by - ay))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            for x in range(max(0, int(xs[i])), min(W - 1, int(xs[i + 1]) + 1)):
                blend(x, y, col, alpha)


def arc(cx, cy, r, a0, a1, width, col, alpha=1.0, ry=None):
    steps = max(8, int(abs(a1 - a0) * r / 4))
    prev = None
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        p = (cx + r * math.cos(t), cy + (ry or r) * math.sin(t))
        if prev:
            capsule(prev[0], prev[1], p[0], p[1], width / 2, col, alpha)
        prev = p


def curve(points, width, col, alpha=1.0):
    """Smooth stroke through points (Catmull-Rom)."""
    pts = [points[0]] + list(points) + [points[-1]]
    prev = None
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for j in range(17):
            t = j / 16
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t * t +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t ** 3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t * t +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t ** 3)
            if prev:
                capsule(prev[0], prev[1], x, y, width / 2, col, alpha)
            prev = (x, y)


def vgrad(top, bottom, y0=0, y1=H):
    for y in range(y0, y1):
        t = (y - y0) / max(1, y1 - y0 - 1)
        col = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        row = bytes(col) * W
        buf[y * W * 3:(y + 1) * W * 3] = row


# palette -----------------------------------------------------------------
CREAM = (250, 231, 199)
WALL_LO = (240, 203, 158)
WOOD = (166, 106, 62)
WOOD_D = (128, 76, 42)
TEAL = (64, 145, 140)
TEAL_D = (42, 102, 100)
TEAL_L = (128, 196, 188)
SHELL = (252, 244, 226)
INK = (58, 42, 38)
AMBER = (255, 176, 66)
CRUST = (196, 116, 48)
CRUST_D = (150, 78, 32)
CRUST_L = (232, 164, 92)
FLOUR = (255, 252, 244)
APRON = (250, 247, 238)
RED = (198, 84, 66)
PINK = (244, 150, 128)

rng = random.Random(20261214)


def flour_splotch(cx, cy, scale, n=14, alpha=0.85):
    for _ in range(n):
        a = rng.uniform(0, 6.283)
        d = rng.uniform(0, scale)
        r = rng.uniform(scale * 0.10, scale * 0.30)
        ellipse(cx + d * math.cos(a), cy + d * math.sin(a) * 0.7,
                r, r * 0.72, FLOUR, rng.uniform(0, 3),
                alpha * rng.uniform(0.3, 0.7), soft=7)


def kitchen():
    vgrad(CREAM, WALL_LO)
    # warm radial glow behind the hero
    for r, a in [(520, 0.10), (400, 0.12), (290, 0.14)]:
        circle(512, 470, r, (255, 240, 205), a, soft=90)
    # arched window, left, morning light
    rrect(168, 300, 236, 400, 110, (255, 248, 224))
    rrect(168, 300, 206, 370, 96, (255, 214, 150))
    circle(128, 205, 44, (255, 236, 175), 0.95, soft=24)
    ellipse(175, 428, 58, 26, (246, 183, 110), 0, 0.55, soft=10)
    capsule(168, 122, 168, 478, 7, WOOD)
    capsule(72, 300, 264, 300, 7, WOOD)
    rrect(168, 300, 236, 400, 110, (0, 0, 0), 0, 0.0)  # no-op keeps order clear
    # light spill
    poly([(250, 180), (560, 640), (300, 700), (90, 430)], (255, 226, 165), 0.13)
    # one small shelf high right, clear of the loaf (kitchen stays quiet)
    rrect(896, 238, 200, 18, 9, WOOD)
    for x, h, col in [(848, 58, (214, 150, 96)), (916, 76, (232, 196, 140)),
                      (972, 50, (196, 120, 84))]:
        rrect(x, 229 - h / 2, 44, h, 12, col, 0, 0.92)
        rrect(x, 229 - h - 6, 50, 14, 6, WOOD_D, 0, 0.95)
    # hanging lamp, tucked in the top-right corner clear of the shelf
    capsule(952, 0, 952, 54, 4, INK)
    poly([(912, 104), (992, 104), (970, 54), (934, 54)], RED)
    circle(952, 112, 14, (255, 214, 130))
    circle(952, 114, 48, (255, 214, 130), 0.16, soft=36)
    # counter
    poly([(0, 806), (1024, 806), (1024, 1024), (0, 1024)], WOOD)
    poly([(0, 806), (1024, 806), (1024, 836), (0, 836)], (190, 128, 76))
    for y in (884, 940, 992):
        capsule(0, y, 1024, y, 3, WOOD_D, 0.35)
    for x in (140, 420, 700, 930):
        capsule(x, 850, x - 30, 1024, 3, WOOD_D, 0.22)


def flour_bag():
    # tipped-over bag at the robot's feet: the opponent it lost to
    ellipse(212, 884, 150, 34, (90, 55, 30), 0, 0.28, soft=18)
    rrect(196, 800, 168, 196, 34, (226, 196, 150), rot=0.42)
    rrect(196, 800, 168, 196, 34, (240, 216, 176), rot=0.42, alpha=0.55)
    # folded cuff + spilling mouth
    ellipse(272, 726, 74, 40, (214, 178, 126), rot=0.42)
    ellipse(280, 722, 58, 30, FLOUR, rot=0.42)
    # label: a little wheat sprig, no words needed
    capsule(176, 858, 196, 776, 5, (176, 124, 62))
    for i in range(4):
        yy = 842 - i * 20
        ellipse(168 - i * 2, yy, 17, 8, (196, 144, 74), rot=-0.7)
        ellipse(202 + i * 2, yy - 8, 17, 8, (196, 144, 74), rot=0.7)
    # spilled pile + drifting cloud
    ellipse(330, 896, 118, 30, FLOUR, 0, 0.95)
    ellipse(300, 876, 74, 26, FLOUR, 0, 0.95)
    flour_splotch(345, 838, 66, 16, 0.55)
    flour_splotch(150, 700, 52, 12, 0.4)


def robot():
    cx = 470
    # soft ground shadow
    ellipse(cx + 10, 920, 215, 36, (90, 55, 30), 0, 0.30, soft=20)
    # stubby legs, one tiptoeing with effort
    capsule(cx - 62, 812, cx - 78, 892, 30, TEAL_D)
    capsule(cx + 66, 812, cx + 92, 872, 30, TEAL_D)
    ellipse(cx - 86, 902, 52, 22, RED)          # flat shoe
    ellipse(cx + 104, 884, 50, 21, RED, rot=-0.35)  # tiptoe shoe
    ellipse(cx - 86, 894, 52, 12, (222, 120, 96))
    # round body
    ellipse(cx, 688, 168, 158, TEAL)
    ellipse(cx - 52, 622, 96, 74, TEAL_L, 0, 0.55, soft=30)
    ellipse(cx, 700, 168, 150, (0, 0, 0), 0, 0.0)
    # belly panel + heart light
    ellipse(cx, 716, 96, 104, SHELL)
    circle(cx, 664, 15, AMBER)
    circle(cx, 664, 30, AMBER, 0.25, soft=16)
    # apron: red gingham so the white flour dusting actually reads,
    # with a shaded edge, hem stitching and one flour handprint
    poly([(cx - 88, 600), (cx + 88, 600), (cx + 128, 824), (cx - 128, 824)],
         (214, 96, 80))
    ellipse(cx, 824, 128, 26, (214, 96, 80))
    for gx in range(cx - 102, cx + 103, 34):          # gingham checks,
        capsule(gx, 612, gx + (gx - cx) // 5, 812, 9,  # kept inside the skirt
                (255, 226, 205), 0.38)
    for gy in range(624, 812, 34):
        half = 92 + (gy - 600) // 6
        capsule(cx - half, gy, cx + half, gy, 9, (255, 226, 205), 0.30)
    capsule(cx - 88, 600, cx - 128, 824, 7, (172, 66, 54), 0.8)
    capsule(cx + 88, 600, cx + 128, 824, 7, (172, 66, 54), 0.8)
    arc(cx, 800, 122, math.pi * 0.08, math.pi * 0.92, 5, (255, 240, 220), 0.85, ry=30)
    rrect(cx, 588, 150, 44, 18, (214, 96, 80))
    capsule(cx - 62, 566, cx - 96, 612, 10, (214, 96, 80))   # straps
    capsule(cx + 62, 566, cx + 96, 612, 10, (214, 96, 80))
    # pocket with a wooden spoon poking out
    rrect(cx + 52, 756, 76, 62, 14, (188, 74, 60))
    rrect(cx + 52, 752, 68, 54, 12, (226, 116, 96))
    capsule(cx + 66, 726, cx + 92, 664, 8, WOOD)
    ellipse(cx + 96, 652, 17, 24, (196, 140, 84), rot=0.4)
    flour_splotch(cx - 40, 690, 78, 20, 0.9)
    flour_splotch(cx + 58, 792, 56, 14, 0.85)
    flour_splotch(cx - 6, 606, 44, 10, 0.8)
    # handprint on the apron
    hx, hy = cx - 62, 752
    ellipse(hx, hy, 20, 24, FLOUR, 0.2, 0.95)
    for dx, dy in [(-20, -26), (-7, -32), (7, -32), (19, -24), (26, -6)]:
        capsule(hx, hy - 8, hx + dx, hy + dy, 6, FLOUR, 0.95)
    # neck + head
    rrect(cx, 548, 64, 44, 16, TEAL_D)
    ellipse(cx, 428, 158, 142, SHELL)
    ellipse(cx - 56, 362, 84, 52, (255, 252, 240), -0.4, 0.8, soft=26)
    # ear caps
    circle(cx - 158, 446, 34, TEAL)
    circle(cx + 158, 446, 34, TEAL)
    circle(cx - 158, 446, 16, AMBER)
    circle(cx + 158, 446, 16, AMBER)
    # antenna bent sideways under the board, ball still glowing with pride
    capsule(cx - 40, 300, cx - 118, 262, 8, TEAL_D)
    circle(cx - 126, 258, 17, RED)
    circle(cx - 132, 252, 6, (255, 190, 160))
    # tilted mini chef hat, squashed by the effort, flour on its brim
    ellipse(cx + 88, 316, 62, 40, FLOUR, rot=0.35)
    ellipse(cx + 52, 330, 46, 32, FLOUR, rot=0.35)
    rrect(cx + 74, 344, 108, 30, 13, (240, 234, 220), rot=0.35)
    # face screen
    ellipse(cx, 436, 122, 104, (46, 52, 66))
    ellipse(cx - 40, 378, 62, 30, (96, 112, 130), -0.35, 0.5, soft=20)
    # glowing eyes: left wide with hope, right squinting with pride
    circle(cx - 48, 428, 27, AMBER)
    circle(cx - 48, 428, 46, AMBER, 0.28, soft=22)
    circle(cx - 57, 418, 9, (255, 246, 220))
    arc(cx + 52, 436, 30, math.pi * 1.08, math.pi * 1.92, 13, AMBER)  # squint ^ ^
    circle(cx + 52, 428, 44, AMBER, 0.18, soft=22)
    # raised proud brows
    arc(cx - 48, 392, 34, math.pi * 1.15, math.pi * 1.8, 9, (255, 220, 170))
    arc(cx + 52, 396, 32, math.pi * 1.2, math.pi * 1.85, 9, (255, 220, 170))
    # tiny open smile
    arc(cx + 2, 478, 30, math.pi * 0.12, math.pi * 0.88, 11, (255, 220, 170))
    ellipse(cx + 2, 494, 17, 10, (255, 150, 120), 0, 0.9)
    # rosy cheeks, one half-buried in flour
    ellipse(cx - 88, 478, 24, 15, PINK, 0, 0.75, soft=8)
    ellipse(cx + 92, 478, 24, 15, PINK, 0, 0.55, soft=8)
    # flour all over the face: cap, cheek smear, nose dab
    flour_splotch(cx + 66, 352, 62, 16, 0.95)
    flour_splotch(cx - 104, 470, 40, 12, 0.9)
    flour_splotch(cx + 8, 316, 54, 12, 0.85)
    flour_splotch(cx - 84, 404, 36, 12, 0.75)   # smear across the screen
    flour_splotch(cx + 96, 500, 34, 10, 0.8)
    circle(cx + 2, 458, 11, FLOUR, 0.95)
    # arms hoisting the board high: left steady, right straining higher,
    # elbows bent so the effort reads before the loaf does
    capsule(cx - 138, 640, cx - 224, 500, 34, TEAL)
    capsule(cx - 224, 500, cx - 206, 348, 30, TEAL)
    capsule(cx + 138, 636, cx + 250, 492, 34, TEAL)
    capsule(cx + 250, 492, cx + 252, 342, 30, TEAL)
    ellipse(cx - 150, 648, 40, 40, TEAL_D)   # shoulder joints
    ellipse(cx + 150, 644, 40, 40, TEAL_D)
    circle(cx - 224, 500, 30, TEAL_D)        # elbow joints
    circle(cx + 250, 492, 30, TEAL_D)
    flour_splotch(cx - 216, 430, 34, 10, 0.8)
    flour_splotch(cx + 266, 412, 34, 10, 0.8)
    # mitt hands gripping under the board, ringed so they read against
    # the arms, fingers curled up over the board's edge
    circle(cx - 206, 352, 37, TEAL_D)
    circle(cx + 248, 338, 37, TEAL_D)
    circle(cx - 206, 350, 33, SHELL)
    circle(cx + 248, 336, 33, SHELL)
    for dx in (-22, 0, 22):
        capsule(cx - 206 + dx, 304, cx - 206 + dx, 344, 9, SHELL)
        capsule(cx + 248 + dx, 290, cx + 248 + dx, 330, 9, SHELL)
    flour_splotch(cx - 206, 348, 28, 8, 0.85)
    flour_splotch(cx + 248, 334, 28, 8, 0.85)


def loaf_and_board():
    # board hoisted clear above the head, tilted: right side lifted,
    # so the loaf is visibly sliding toward the low left end
    bx, by, ang = 512, 296, -0.085
    capsule(bx - 330, by + 26, bx - 398, by + 44, 17, WOOD_D)   # handle
    circle(bx - 404, by + 46, 13, WOOD_D)
    rrect(bx, by + 15, 660, 38, 17, WOOD_D, rot=ang)
    rrect(bx, by, 660, 40, 18, (196, 140, 84), rot=ang)
    rrect(bx, by - 8, 640, 16, 8, (220, 170, 110), rot=ang, alpha=0.8)
    for gx in (-240, -80, 90, 250):                            # wood grain
        capsule(bx + gx, by + 8 - gx * 0.085, bx + gx + 90, by + 1 - gx * 0.085,
                3, WOOD_D, 0.35)
    flour_splotch(bx - 210, by - 18, 56, 12, 0.7)
    flour_splotch(bx + 230, by - 34, 48, 10, 0.65)
    # THE LOAF: tall proud dome on the left, heavy end sagging over the
    # right edge of the board like a tired seal about to slide off
    ellipse(486, 208, 238, 104, CRUST, rot=-0.07)          # main dome
    ellipse(676, 238, 124, 88, CRUST, rot=0.42)            # drooping heavy end
    ellipse(738, 304, 66, 70, CRUST, rot=0.45)             # sag past the edge
    ellipse(726, 356, 40, 34, CRUST, rot=0.3)              # the drip of dough
    ellipse(322, 224, 96, 72, CRUST_L, rot=-0.2)           # pale floury left end
    ellipse(470, 156, 178, 60, CRUST_L, rot=-0.06, alpha=0.85, soft=18)
    ellipse(404, 140, 104, 36, (246, 198, 132), -0.1, 0.8, soft=16)
    ellipse(688, 286, 62, 44, CRUST_L, rot=0.5, alpha=0.55, soft=14)
    # toasted underside shadow where it meets the board
    ellipse(520, 282, 222, 30, CRUST_D, -0.06, 0.5, soft=14)
    # scoring slashes, opening pale, marching down the dome
    for (x, y, r) in [(368, 178, -0.55), (478, 152, -0.5), (586, 168, -0.42)]:
        ellipse(x, y, 54, 16, (250, 226, 178), rot=r)
        ellipse(x, y - 5, 45, 8, (255, 242, 210), rot=r)
        capsule(x - 40, y + 16, x + 44, y - 18, 4, CRUST_D, 0.45)
    # flour dusting on top, light enough to stay bread, not soap
    flour_splotch(430, 150, 66, 18, 0.65)
    flour_splotch(620, 196, 50, 12, 0.55)
    # a bubble blister + a crack: character flaws
    circle(648, 222, 16, CRUST_L)
    circle(642, 216, 6, (250, 214, 160))
    curve([(292, 238), (322, 260), (312, 284)], 6, CRUST_D, 0.7)
    # wobble arcs by the sagging end: it is going, any second now
    arc(800, 330, 44, -0.7, 0.9, 6, (196, 130, 80), 0.65)
    arc(800, 330, 68, -0.6, 0.8, 6, (196, 130, 80), 0.4)
    # steam curls: it is fresh, whatever it looks like
    for x, s in [(410, 0.95), (532, 1.2), (642, 0.85)]:
        curve([(x, 96), (x - 24 * s, 64), (x + 20 * s, 36), (x - 6 * s, 8)],
              11, (255, 250, 238), 0.5)
    # crumbs escaping off the sagging end
    for (x, y, r) in [(792, 408, 10), (826, 462, 8), (784, 500, 7),
                      (846, 534, 6), (238, 392, 8), (214, 448, 6)]:
        circle(x, y, r, CRUST_L)
        circle(x - r * 0.3, y - r * 0.3, r * 0.4, (250, 220, 170))


def sparkles():
    # pride sparkles + flour motes in the light
    for (x, y, r) in [(196, 250, 16), (838, 300, 13), (760, 150, 11),
                      (262, 120, 10), (884, 470, 12)]:
        poly([(x, y - r), (x + r * 0.28, y - r * 0.28), (x + r, y),
              (x + r * 0.28, y + r * 0.28), (x, y + r),
              (x - r * 0.28, y + r * 0.28), (x - r, y),
              (x - r * 0.28, y - r * 0.28)], (255, 206, 110), 0.9)
    for _ in range(70):
        x = rng.uniform(60, 964)
        y = rng.uniform(60, 760)
        circle(x, y, rng.uniform(1.6, 3.6), FLOUR, rng.uniform(0.25, 0.6))


def vignette():
    for r, a in [(760, 0.10), (880, 0.12)]:
        # ring: paint outside a big soft circle via inverted sdf
        def sdf(x, y, r=r):
            return r - math.hypot(x - 512, y - 512)
        paint((0, 0, W, H), sdf, (120, 66, 34), a, soft=160)


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += buf[y * W * 3:(y + 1) * W * 3]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    kitchen()
    flour_bag()
    robot()
    loaf_and_board()
    sparkles()
    vignette()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if out_dir:
        out = os.path.join(out_dir, "entry.png")
    elif os.path.isdir("/output"):
        out = "/output/entry.png"
    else:
        os.makedirs("output", exist_ok=True)
        out = os.path.join("output", "entry.png")
    n = write_png(out)
    os.chmod(out, 0o644)
    print(f"wrote {out} {W}x{H} {n} bytes")


if __name__ == "__main__":
    main()
