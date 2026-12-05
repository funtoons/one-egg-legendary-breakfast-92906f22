#!/usr/bin/env python3
"""Sunrise Summit: one fried egg stretched over a golden breakfast mound.

Original procedural illustration, drawn pixel by pixel with the Python
standard library only. Deterministic: a fixed seed drives every grain,
leaf and crumb, so two runs produce byte-identical PNG output.
"""

import math
import os
import random
import struct
import sys
import zlib

W = H = 1024
RNG = random.Random(92906)


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def shade(c, f):
    return tuple(clamp(v * f, 0, 255) for v in c)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def blend(self, x, y, color, alpha=1.0):
        if alpha <= 0.0 or x < 0 or y < 0 or x >= W or y >= H:
            return
        i = (y * W + x) * 3
        if alpha >= 1.0:
            self.px[i] = int(clamp(color[0], 0, 255))
            self.px[i + 1] = int(clamp(color[1], 0, 255))
            self.px[i + 2] = int(clamp(color[2], 0, 255))
        else:
            inv = 1.0 - alpha
            self.px[i] = int(self.px[i] * inv + color[0] * alpha)
            self.px[i + 1] = int(self.px[i + 1] * inv + color[1] * alpha)
            self.px[i + 2] = int(self.px[i + 2] * inv + color[2] * alpha)

    def span(self, y, xa, xb, color, alpha=1.0):
        """Fill a horizontal run; slice assignment when opaque."""
        xa = max(0, xa)
        xb = min(W - 1, xb)
        if xb < xa or y < 0 or y >= H or alpha <= 0.003:
            return
        i = (y * W + xa) * 3
        n = xb - xa + 1
        if alpha >= 1.0:
            self.px[i:i + n * 3] = bytes(
                (int(clamp(color[0], 0, 255)), int(clamp(color[1], 0, 255)),
                 int(clamp(color[2], 0, 255)))) * n
        else:
            inv = 1.0 - alpha
            px = self.px
            r, g, b = color[0] * alpha, color[1] * alpha, color[2] * alpha
            for j in range(i, i + n * 3, 3):
                px[j] = int(px[j] * inv + r)
                px[j + 1] = int(px[j + 1] * inv + g)
                px[j + 2] = int(px[j + 2] * inv + b)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, rot=0.0,
                inner=None, soft=1.6):
        """Filled ellipse, optionally a radial gradient inner->color."""
        if rot == 0.0:
            y0 = max(0, int(cy - ry - soft))
            y1 = min(H - 1, int(cy + ry + soft) + 1)
            solid = bytes((int(clamp(color[0], 0, 255)),
                           int(clamp(color[1], 0, 255)),
                           int(clamp(color[2], 0, 255))))
            for y in range(y0, y1 + 1):
                v = (y - cy) / ry
                if v * v >= 1.0:
                    continue
                half = rx * math.sqrt(1.0 - v * v)
                xa, xb = int(math.ceil(cx - half)), int(math.floor(cx + half))
                if inner is None and alpha >= 1.0:
                    self.span(y, xa, xb, color)
                    self.blend(xa - 1, y, color, 0.45)
                    self.blend(xb + 1, y, color, 0.45)
                elif inner is None:
                    fade = clamp((1.0 - abs(v)) * ry / soft + 0.5) \
                        if soft > 3 else 1.0
                    self.span(y, xa, xb, color, alpha * fade)
                else:
                    px = self.px
                    base = y * W * 3
                    v2 = v * v
                    for x in range(max(0, xa), min(W - 1, xb) + 1):
                        u = (x - cx) / rx
                        t = u * u + v2
                        if t > 1.0:
                            continue
                        i = base + x * 3
                        px[i] = int(inner[0] + (color[0] - inner[0]) * t)
                        px[i + 1] = int(inner[1] + (color[1] - inner[1]) * t)
                        px[i + 2] = int(inner[2] + (color[2] - inner[2]) * t)
            return
        ex = math.hypot(rx * math.cos(rot), ry * math.sin(rot)) + 3
        ey = math.hypot(rx * math.sin(rot), ry * math.cos(rot)) + 3
        x0, x1 = max(0, int(cx - ex)), min(W - 1, int(cx + ex) + 1)
        y0, y1 = max(0, int(cy - ey)), min(H - 1, int(cy + ey) + 1)
        cosr, sinr = math.cos(rot), math.sin(rot)
        edge = min(rx, ry)
        for y in range(y0, y1 + 1):
            dy = y - cy
            for x in range(x0, x1 + 1):
                dx = x - cx
                u = (dx * cosr + dy * sinr) / rx
                v = (-dx * sinr + dy * cosr) / ry
                q2 = u * u + v * v
                if q2 > 1.0:
                    continue
                a = alpha * clamp((1.0 - math.sqrt(q2)) * edge / soft + 0.5)
                if a <= 0.003:
                    continue
                c = mix(inner, color, q2) if inner else color
                self.blend(x, y, c, a)

    def ring(self, cx, cy, rx, ry, width, color, alpha=1.0, rot=0.0):
        if rot == 0.0:
            hw = width * 0.5
            y0 = max(0, int(cy - ry - hw - 2))
            y1 = min(H - 1, int(cy + ry + hw + 2) + 1)
            for y in range(y0, y1 + 1):
                vo = (y - cy) / (ry + hw)
                if vo * vo >= 1.0:
                    continue
                outer = (rx + hw) * math.sqrt(1.0 - vo * vo)
                vi = (y - cy) / max(1.0, ry - hw)
                inner = (rx - hw) * math.sqrt(1.0 - vi * vi) \
                    if vi * vi < 1.0 else 0.0
                self.span(y, int(cx - outer), int(cx - inner), color, alpha)
                self.span(y, int(cx + inner), int(cx + outer), color, alpha)
            return
        reach = max(rx, ry) + width + 3
        x0, x1 = max(0, int(cx - reach)), min(W - 1, int(cx + reach) + 1)
        y0, y1 = max(0, int(cy - reach)), min(H - 1, int(cy + reach) + 1)
        cosr, sinr = math.cos(rot), math.sin(rot)
        edge = min(rx, ry)
        for y in range(y0, y1 + 1):
            dy = y - cy
            for x in range(x0, x1 + 1):
                dx = x - cx
                u = (dx * cosr + dy * sinr) / rx
                v = (-dx * sinr + dy * cosr) / ry
                d = abs(math.sqrt(u * u + v * v) - 1.0) * edge
                a = alpha * clamp((width * 0.5 - d) / 1.6 + 0.5)
                if a > 0.003:
                    self.blend(x, y, color, a)

    def capsule(self, x1, y1, x2, y2, width, color, alpha=1.0):
        r = width * 0.5
        x0 = max(0, int(min(x1, x2) - r - 2))
        x1b = min(W - 1, int(max(x1, x2) + r + 2))
        y0 = max(0, int(min(y1, y2) - r - 2))
        y1b = min(H - 1, int(max(y1, y2) + r + 2))
        vx, vy = x2 - x1, y2 - y1
        length2 = vx * vx + vy * vy or 1.0
        px = self.px
        for y in range(y0, y1b + 1):
            base = y * W * 3
            for x in range(x0, x1b + 1):
                t = clamp(((x - x1) * vx + (y - y1) * vy) / length2)
                dx = x - (x1 + vx * t)
                dy = y - (y1 + vy * t)
                d2 = dx * dx + dy * dy
                if d2 > (r + 1.0) * (r + 1.0):
                    continue
                a = alpha * clamp((r - math.sqrt(d2)) / 1.6 + 0.5)
                if a <= 0.003:
                    continue
                i = base + x * 3
                if a >= 1.0:
                    px[i] = int(clamp(color[0], 0, 255))
                    px[i + 1] = int(clamp(color[1], 0, 255))
                    px[i + 2] = int(clamp(color[2], 0, 255))
                else:
                    inv = 1.0 - a
                    px[i] = int(px[i] * inv + color[0] * a)
                    px[i + 1] = int(px[i + 1] * inv + color[1] * a)
                    px[i + 2] = int(px[i + 2] * inv + color[2] * a)

    def polyline(self, pts, width, color, alpha=1.0, taper=1.0):
        n = len(pts) - 1
        for i in range(n):
            w = width * (1.0 - (1.0 - taper) * (i / max(1, n - 1)))
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0],
                         pts[i + 1][1], w, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        ys = [p[1] for p in pts]
        y0, y1 = max(0, int(min(ys))), min(H - 1, int(max(ys)) + 1)
        n = len(pts)
        for y in range(y0, y1 + 1):
            hits = []
            for i in range(n):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % n]
                if (ay <= y < by) or (by <= y < ay):
                    hits.append(ax + (y - ay) * (bx - ax) / (by - ay))
            hits.sort()
            for i in range(0, len(hits) - 1, 2):
                self.span(y, int(math.ceil(hits[i])),
                          int(math.floor(hits[i + 1])), color, alpha)
        # soften the silhouette with a same-colour outline pass
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            self.capsule(ax, ay, bx, by, 2.2, color, alpha * 0.85)

    def blob(self, cx, cy, rx, ry, color, alpha=1.0, wobble=0.08,
             seed=1, rot=0.0):
        r = random.Random(seed)
        harm = [(k, r.uniform(0.3, 1.0), r.uniform(0, 6.283))
                for k in (2, 3, 5, 8)]
        pts = []
        for i in range(72):
            th = i / 72.0 * math.tau
            f = 1.0 + wobble * sum(a * math.sin(k * th + p)
                                   for k, a, p in harm) / 2.2
            lx, ly = math.cos(th) * rx * f, math.sin(th) * ry * f
            pts.append((cx + lx * math.cos(rot) - ly * math.sin(rot),
                        cy + lx * math.sin(rot) + ly * math.cos(rot)))
        self.polygon(pts, color, alpha)
        return pts

    def rounded_rect(self, cx, cy, w, h, radius, color, alpha=1.0,
                     rot=0.0):
        cosr, sinr = math.cos(rot), math.sin(rot)
        ex = abs(w * 0.5 * cosr) + abs(h * 0.5 * sinr) + 3
        ey = abs(w * 0.5 * sinr) + abs(h * 0.5 * cosr) + 3
        x0, x1 = max(0, int(cx - ex)), min(W - 1, int(cx + ex) + 1)
        y0, y1 = max(0, int(cy - ey)), min(H - 1, int(cy + ey) + 1)
        hw, hh = w * 0.5 - radius, h * 0.5 - radius
        px = self.px
        for y in range(y0, y1 + 1):
            dy = y - cy
            base = y * W * 3
            for x in range(x0, x1 + 1):
                dx = x - cx
                u = abs(dx * cosr + dy * sinr) - hw
                v = abs(-dx * sinr + dy * cosr) - hh
                if u > radius or v > radius:
                    continue
                d = math.hypot(max(u, 0.0), max(v, 0.0)) + min(max(u, v), 0.0)
                a = alpha * clamp((radius - d) / 1.6 + 0.5)
                if a <= 0.003:
                    continue
                i = base + x * 3
                if a >= 1.0:
                    px[i] = int(clamp(color[0], 0, 255))
                    px[i + 1] = int(clamp(color[1], 0, 255))
                    px[i + 2] = int(clamp(color[2], 0, 255))
                else:
                    inv = 1.0 - a
                    px[i] = int(px[i] * inv + color[0] * a)
                    px[i + 1] = int(px[i + 1] * inv + color[1] * a)
                    px[i + 2] = int(px[i + 2] * inv + color[2] * a)


# ---------------------------------------------------------------- scene parts

def wood_table(cv):
    for y in range(H):
        plank = (y // 176) % 2
        base = (128 + plank * 13, 84 + plank * 8, 50 + plank * 5)
        for x in range(0, W, 4):
            light = 1.12 - 0.34 * (x * 0.55 + y * 0.45) / W
            grain = math.sin((y + 22 * math.sin(x * 0.004 + y * 0.008))
                             * 0.16) * 6
            grain += math.sin(y * 0.035 + x * 0.0016) * 9
            cv.span(y, x, x + 3,
                    shade(tuple(v + grain for v in base), light))
    # plank seams and knots
    for y in range(176, H, 176):
        cv.capsule(0, y, W, y + 6, 3.5, (74, 46, 26), 0.55)
        cv.capsule(0, y + 4, W, y + 10, 2.0, (176, 124, 78), 0.35)
    for cx, cy in ((150, 120), (905, 250), (210, 760), (860, 905)):
        for r in (26, 18, 11, 5):
            cv.ring(cx, cy, r * 1.5, r, 2.4, (92, 58, 32), 0.4)
    # warm window light falling from the top-left
    cv.polygon([(-40, -40), (620, -40), (240, 700), (-40, 520)],
               (255, 214, 150), 0.13)
    cv.polygon([(-40, -40), (380, -40), (60, 460), (-40, 380)],
               (255, 228, 180), 0.12)


def linen(cv):
    # deep teal napkin tucked under the lower-left of the plate
    cv.rounded_rect(150, 868, 470, 270, 24, (28, 84, 88), 1.0, rot=0.30)
    cv.rounded_rect(150, 868, 434, 236, 20, (34, 98, 102), 1.0, rot=0.30)
    for i in range(-3, 4):
        dx, dy = math.cos(0.30), math.sin(0.30)
        px, py = -dy, dx
        cv.capsule(150 - dx * 205 + px * i * 32, 868 - dy * 205 + py * i * 32,
                   150 + dx * 205 + px * i * 32, 868 + dy * 205 + py * i * 32,
                   2.0, (22, 66, 70), 0.35)


def plate(cv):
    cx, cy = 512, 502
    cv.ellipse(cx + 16, cy + 30, 424, 404, (46, 26, 14), 0.42, soft=26)
    cv.ellipse(cx, cy, 424, 404, (214, 205, 188), inner=(246, 240, 226))
    cv.ellipse(cx, cy, 398, 378, (196, 208, 210), inner=(232, 236, 228))
    cv.ring(cx, cy, 382, 362, 5, (120, 152, 160), 0.75)
    cv.ring(cx, cy, 366, 347, 2.5, (150, 176, 182), 0.6)
    cv.ellipse(cx, cy + 6, 348, 328, (226, 224, 210),
               inner=(252, 248, 238))
    # soft sheen on the rim, upper left
    arc = [(cx + 392 * math.cos(a), cy + 372 * math.sin(a))
           for a in [math.radians(d * 0.5) for d in range(370, 524)]]
    cv.polyline(arc, 13, (255, 255, 250), 0.28)
    arc = [(cx + 404 * math.cos(a), cy + 384 * math.sin(a))
           for a in [math.radians(d * 0.5) for d in range(40, 156)]]
    cv.polyline(arc, 9, (170, 160, 140), 0.26)


def mound(cv):
    cx, cy = 498, 540
    cv.ellipse(cx + 8, cy + 20, 308, 262, (90, 52, 20), 0.35, soft=22)
    cv.blob(cx, cy, 306, 260, (196, 128, 52), wobble=0.045, seed=11)
    cv.blob(cx - 14, cy - 26, 272, 222, (222, 156, 66), wobble=0.05, seed=12)
    cv.blob(cx - 30, cy - 58, 222, 172, (238, 182, 88), wobble=0.05, seed=13)
    # hundreds of rice grains and crisp potato shreds
    grains = [(250, 214, 140), (242, 196, 112), (230, 170, 84),
              (214, 146, 64), (252, 228, 168), (198, 124, 52)]
    cv.ellipse(cx, cy + 196, 252, 74, (146, 88, 34), 0.34, soft=30)
    for _ in range(2300):
        th = RNG.uniform(0, math.tau)
        rr = RNG.uniform(0, 1) ** 0.42
        x = cx + math.cos(th) * rr * 296
        y = cy + math.sin(th) * rr * 250
        lift = 1.12 - rr * 0.34
        c = shade(RNG.choice(grains), lift * RNG.uniform(0.86, 1.08))
        cv.ellipse(x, y, RNG.uniform(7, 12), RNG.uniform(2.6, 4.2), c,
                   rot=RNG.uniform(0, math.pi))
    # golden potato cubes with browned faces
    for _ in range(90):
        th = RNG.uniform(0, math.tau)
        rr = math.sqrt(RNG.uniform(0.05, 1))
        x = cx + math.cos(th) * rr * 282
        y = cy + math.sin(th) * rr * 236
        s = RNG.uniform(13, 24)
        rot = RNG.uniform(0, math.pi)
        cv.rounded_rect(x, y + 2, s, s * 0.8, 4, (150, 92, 36), 0.9, rot=rot)
        cv.rounded_rect(x, y, s, s * 0.8, 4,
                        shade((232, 172, 82), RNG.uniform(0.85, 1.1)),
                        1.0, rot=rot)
        cv.ellipse(x - s * 0.16, y - s * 0.14, s * 0.24, s * 0.13,
                   (252, 220, 150), 0.7, rot=rot)
    # peas, carrot dice, onion slivers mixed through
    for _ in range(120):
        th = RNG.uniform(0, math.tau)
        rr = math.sqrt(RNG.uniform(0, 1))
        x = cx + math.cos(th) * rr * 288
        y = cy + math.sin(th) * rr * 242
        kind = RNG.random()
        if kind < 0.42:
            r = RNG.uniform(6, 9.5)
            cv.ellipse(x, y, r, r * 0.92, (74, 140, 52),
                       inner=(140, 196, 92))
            cv.ellipse(x - r * 0.3, y - r * 0.35, r * 0.3, r * 0.2,
                       (220, 245, 190), 0.85)
        elif kind < 0.78:
            s = RNG.uniform(9, 15)
            cv.rounded_rect(x, y, s, s * 0.75, 3,
                            shade((238, 118, 38), RNG.uniform(0.85, 1.1)),
                            1.0, rot=RNG.uniform(0, math.pi))
        else:
            cv.ellipse(x, y, RNG.uniform(8, 13), 3.2, (246, 232, 205),
                       0.9, rot=RNG.uniform(0, math.pi))
    for _ in range(650):
        th = RNG.uniform(0.1, math.pi - 0.1)
        rr = RNG.uniform(0.78, 1.0)
        x = cx + math.cos(th) * rr * 296
        y = cy + math.sin(th) * rr * 250
        cv.ellipse(x, y, RNG.uniform(7, 12), RNG.uniform(2.6, 4.2),
                   shade(RNG.choice(grains), RNG.uniform(0.62, 0.92)),
                   rot=RNG.uniform(0, math.pi))
    # crisp browned shreds, densest on the front slope
    for _ in range(340):
        th = RNG.uniform(0.15, math.pi - 0.15)
        rr = RNG.uniform(0.45, 1.0)
        x = cx + math.cos(th) * rr * 294
        y = cy + math.sin(th) * rr * 248
        a = RNG.uniform(0, math.pi)
        ln = RNG.uniform(12, 26)
        cv.capsule(x - math.cos(a) * ln / 2, y - math.sin(a) * ln / 2,
                   x + math.cos(a) * ln / 2, y + math.sin(a) * ln / 2,
                   RNG.uniform(3.5, 6),
                   shade((172, 106, 42), RNG.uniform(0.8, 1.25)), 0.9)


def leaf(cv, cx, cy, length, width, angle, base=(46, 116, 54)):
    pts = []
    for i in range(25):
        t = i / 24.0
        w = math.sin(t * math.pi) * width * (1 - 0.25 * t)
        lx, ly = (t - 0.5) * length, -w
        pts.append((cx + lx * math.cos(angle) - ly * math.sin(angle),
                    cy + lx * math.sin(angle) + ly * math.cos(angle)))
    for i in range(24, -1, -1):
        t = i / 24.0
        w = math.sin(t * math.pi) * width * (1 - 0.25 * t)
        lx, ly = (t - 0.5) * length, w
        pts.append((cx + lx * math.cos(angle) - ly * math.sin(angle),
                    cy + lx * math.sin(angle) + ly * math.cos(angle)))
    cv.polygon(pts, shade(base, 0.82))
    inner = [(cx + (p[0] - cx) * 0.82, cy + (p[1] - cy) * 0.82) for p in pts]
    cv.polygon(inner, base)
    tip = (cx + math.cos(angle) * length * 0.46,
           cy + math.sin(angle) * length * 0.46)
    heel = (cx - math.cos(angle) * length * 0.46,
            cy - math.sin(angle) * length * 0.46)
    cv.capsule(heel[0], heel[1], tip[0], tip[1], 3.4,
               shade(base, 1.45), 0.8)
    for s in (-1, 1):
        for t in (0.22, 0.42, 0.62):
            bx = cx + math.cos(angle) * length * (t - 0.5)
            by = cy + math.sin(angle) * length * (t - 0.5)
            ex = bx + math.cos(angle + s * 0.85) * width * 0.75
            ey = by + math.sin(angle + s * 0.85) * width * 0.75
            cv.capsule(bx, by, ex, ey, 2.0, shade(base, 1.3), 0.55)


def tomato(cv, cx, cy, r, rot=0.0):
    cv.ellipse(cx + 4, cy + 7, r, r * 0.94, (90, 30, 18), 0.35, soft=10)
    cv.ellipse(cx, cy, r, r * 0.94, (196, 44, 30), inner=(232, 84, 52),
               rot=rot)
    cv.ellipse(cx, cy, r * 0.84, r * 0.78, (238, 106, 70),
               inner=(248, 140, 96), rot=rot)
    for k in range(6):
        a = rot + k * math.tau / 6 + 0.3
        px, py = cx + math.cos(a) * r * 0.5, cy + math.sin(a) * r * 0.46
        cv.ellipse(px, py, r * 0.30, r * 0.19, (250, 168, 116), 0.95,
                   rot=a)
        for s in (-0.35, 0.05, 0.42):
            sx = px + math.cos(a + s) * r * 0.16
            sy = py + math.sin(a + s) * r * 0.14
            cv.ellipse(sx, sy, r * 0.075, r * 0.045, (252, 226, 168),
                       rot=a + s)
    cv.ellipse(cx, cy, r * 0.20, r * 0.17, (250, 176, 128), rot=rot)
    cv.ellipse(cx - r * 0.42, cy - r * 0.48, r * 0.34, r * 0.13,
               (255, 220, 200), 0.5, rot=-0.6)


def cucumber(cv, cx, cy, r, rot=0.0):
    cv.ellipse(cx + 3, cy + 6, r, r * 0.94, (40, 60, 30), 0.32, soft=9)
    cv.ellipse(cx, cy, r, r * 0.94, (52, 116, 58), inner=(86, 150, 84),
               rot=rot)
    cv.ellipse(cx, cy, r * 0.86, r * 0.80, (196, 226, 168),
               inner=(226, 242, 198), rot=rot)
    for k in range(9):
        a = rot + k * math.tau / 9
        px, py = cx + math.cos(a) * r * 0.48, cy + math.sin(a) * r * 0.44
        cv.ellipse(px, py, r * 0.13, r * 0.075, (244, 250, 220), rot=a)
    cv.ellipse(cx, cy, r * 0.24, r * 0.20, (232, 246, 204), rot=rot)


def toast_soldier(cv, cx, cy, length, width, rot):
    cv.rounded_rect(cx + 6, cy + 10, length, width, width * 0.42,
                    (70, 40, 18), 0.35, rot=rot)
    cv.rounded_rect(cx, cy, length, width, width * 0.42,
                    (158, 88, 36), rot=rot)
    cv.rounded_rect(cx, cy, length - 16, width - 16, width * 0.34,
                    (226, 170, 96), rot=rot)
    cv.rounded_rect(cx, cy, length - 34, width - 30, width * 0.26,
                    (244, 206, 140), rot=rot)
    for _ in range(46):
        t = RNG.uniform(-0.44, 0.44) * length
        s = RNG.uniform(-0.34, 0.34) * width
        x = cx + t * math.cos(rot) - s * math.sin(rot)
        y = cy + t * math.sin(rot) + s * math.cos(rot)
        cv.ellipse(x, y, RNG.uniform(2.5, 5), RNG.uniform(1.6, 3),
                   shade((206, 148, 76), RNG.uniform(0.8, 1.15)), 0.8,
                   rot=rot + RNG.uniform(-0.5, 0.5))
    # melted butter gloss
    gx = cx - math.cos(rot) * length * 0.18
    gy = cy - math.sin(rot) * length * 0.18
    cv.ellipse(gx, gy, length * 0.20, width * 0.20, (255, 240, 180),
               0.55, rot=rot)


def landscape(cv):
    """Plain kitchen ingredients ringing the mound like foothills."""
    for cx, cy, ln, wd, ang in (
            (252, 318, 138, 40, -0.7), (212, 472, 146, 42, -1.35),
            (788, 336, 138, 40, 0.65), (818, 512, 142, 41, 1.25),
            (336, 798, 146, 42, 0.45), (684, 800, 146, 42, -0.4),
            (500, 228, 138, 38, 0.08)):
        leaf(cv, cx, cy, ln, wd, ang, base=(56, 132, 62))
    tomato(cv, 222, 624, 70, rot=0.4)
    tomato(cv, 330, 764, 60, rot=1.2)
    tomato(cv, 748, 256, 56, rot=2.0)
    cucumber(cv, 786, 648, 54, rot=0.7)
    cucumber(cv, 696, 756, 48, rot=1.9)
    cucumber(cv, 278, 256, 46, rot=0.2)
    toast_soldier(cv, 806, 452, 208, 80, 1.12)
    toast_soldier(cv, 758, 572, 198, 76, 1.28)


def egg(cv):
    cx, cy = 498, 452
    # lacy white stretched wide over the summit, crisped at the edges
    cv.blob(cx + 8, cy + 20, 256, 188, (120, 74, 34), 0.32,
            wobble=0.09, seed=21)
    white = cv.blob(cx, cy, 252, 184, (250, 244, 228), wobble=0.095,
                    seed=21)
    cv.blob(cx - 12, cy - 14, 212, 150, (255, 252, 242), wobble=0.07,
            seed=22)
    # frilly lace: small bubbles all around the rim
    for i in range(120):
        th = i / 120.0 * math.tau + RNG.uniform(-0.03, 0.03)
        rr = RNG.uniform(0.92, 1.04)
        x = cx + math.cos(th) * 252 * rr
        y = cy + math.sin(th) * 184 * rr
        r = RNG.uniform(6, 15)
        crisp = RNG.random() < 0.30
        c = shade((222, 168, 96), RNG.uniform(0.88, 1.08)) if crisp \
            else (252, 246, 230)
        cv.ellipse(x, y, r, r * 0.72, c, 0.95, rot=th)
    for i in range(70):
        th = RNG.uniform(0, math.tau)
        rr = RNG.uniform(0.55, 0.95)
        x = cx + math.cos(th) * 242 * rr
        y = cy + math.sin(th) * 176 * rr
        if math.hypot(x - cx, (y - cy) * 1.25) < 120:
            continue
        cv.ellipse(x, y, RNG.uniform(5, 12), RNG.uniform(3, 6),
                   (240, 228, 200), 0.55, rot=th)
    # yolk: the rising sun, glossy and domed
    cv.ellipse(cx + 5, cy + 12, 118, 104, (170, 96, 30), 0.4, soft=14)
    cv.ellipse(cx, cy, 116, 102, (232, 118, 22), inner=(255, 186, 52))
    cv.ellipse(cx - 16, cy - 22, 82, 67, (255, 196, 70), 0.75,
               inner=(255, 222, 120))
    cv.ellipse(cx - 40, cy - 45, 32, 17, (255, 252, 238), 0.92, rot=-0.55)
    cv.ellipse(cx + 42, cy + 49, 38, 14, (214, 96, 18), 0.45, rot=0.5)
    # runny yolk spilling down the front of the mound
    drip = [(cx + 30, cy + 84), (cx + 54, cy + 132), (cx + 44, cy + 182),
            (cx + 62, cy + 232), (cx + 48, cy + 280)]
    cv.polyline([(x + 5, y + 6) for x, y in drip], 38, (168, 84, 22), 0.35)
    cv.polyline(drip, 35, (246, 148, 32), 0.96, taper=0.62)
    cv.polyline([(x - 7, y) for x, y in drip], 10, (255, 206, 96), 0.85,
                taper=0.55)
    cv.ellipse(cx + 46, cy + 292, 24, 15, (248, 156, 38), 0.95)
    cv.ellipse(cx + 38, cy + 287, 9, 5, (255, 224, 150), 0.9, rot=-0.4)
    return white


def garnish(cv):
    # chilli-oil drizzle: short broken sweeps, never a closed ring
    for base_r, start, sweep in ((224, 2.7, 1.5), (196, 5.6, 1.2),
                                 (288, 0.4, 1.1), (262, 3.9, 0.9),
                                 (172, 1.1, 0.8)):
        pts = []
        for i in range(25):
            a = start + i / 24.0 * sweep
            wob = 1.0 + 0.018 * math.sin(i * 0.5 + start)
            pts.append((498 + math.cos(a) * base_r * wob,
                        502 + math.sin(a) * base_r * 0.78 * wob))
        cv.polyline(pts, 5.0, (198, 52, 24), 0.48)
        cv.polyline([(x - 1.5, y - 1.5) for x, y in pts], 1.8,
                    (255, 140, 84), 0.5)
    # chilli rings
    for cx, cy in ((330, 420), (664, 392), (612, 668), (372, 664),
                   (498, 300), (700, 540), (300, 540)):
        cv.ring(cx, cy, 15, 13, 7, (206, 40, 28), 0.95)
        cv.ring(cx, cy, 15, 13, 2.4, (255, 120, 88), 0.8)
        for k in range(5):
            a = k * math.tau / 5 + cx
            cv.ellipse(cx + math.cos(a) * 8, cy + math.sin(a) * 7,
                       2.6, 1.8, (252, 226, 170), rot=a)
    # chopped spring onion and fried shallots scattered generously
    for _ in range(105):
        th = RNG.uniform(0, math.tau)
        rr = math.sqrt(RNG.uniform(0, 1))
        x = 498 + math.cos(th) * rr * 330
        y = 520 + math.sin(th) * rr * 272
        if math.hypot(x - 498, (y - 452) * 1.2) < 120:
            continue
        on_white = ((x - 498) / 252) ** 2 + ((y - 452) / 184) ** 2 < 0.92
        if on_white and RNG.random() < 0.72:
            continue
        if RNG.random() < 0.55:
            cv.ring(x, y, RNG.uniform(4.5, 7), RNG.uniform(3.6, 5.6), 3.0,
                    shade((86, 168, 70), RNG.uniform(0.8, 1.2)), 0.9)
        else:
            cv.ellipse(x, y, RNG.uniform(6, 11), RNG.uniform(2.4, 4),
                       shade((196, 124, 54), RNG.uniform(0.8, 1.15)),
                       0.95, rot=RNG.uniform(0, math.pi))
    # oil droplets catching the light
    for _ in range(60):
        th = RNG.uniform(0, math.tau)
        rr = math.sqrt(RNG.uniform(0, 1))
        x = 498 + math.cos(th) * rr * 320
        y = 520 + math.sin(th) * rr * 262
        cv.ellipse(x, y, RNG.uniform(2.5, 5), RNG.uniform(1.8, 3.4),
                   (255, 236, 190), 0.65)


def fork(cv):
    x = 948
    cv.capsule(x + 8, 360, x + 14, 880, 30, (52, 34, 20), 0.35)
    cv.capsule(x, 470, x + 4, 872, 26, (168, 172, 178))
    cv.capsule(x - 5, 480, x - 1, 860, 8, (226, 230, 234), 0.9)
    cv.rounded_rect(x, 438, 54, 84, 20, (182, 186, 192))
    for i, dx in enumerate((-20, -7, 7, 20)):
        cv.capsule(x + dx, 300, x + dx, 412, 9, (188, 192, 198))
        cv.capsule(x + dx - 2, 306, x + dx - 2, 406, 3,
                   (238, 242, 246), 0.9)


def eggshell(cv, cx, cy, scale, flip):
    """One empty half-shell: proof a single egg was used."""
    cv.ellipse(cx + 6, cy + 34 * scale, 74 * scale, 20 * scale,
               (46, 26, 14), 0.4, soft=12)
    pts = []
    for i in range(13):
        t = i / 12.0
        jag = (8 if i % 2 else -3) * scale
        pts.append((cx + flip * (t - 0.5) * 138 * scale,
                    cy - 26 * scale + jag - math.sin(t * math.pi) * 8 * scale))
    for i in range(20, -1, -1):
        a = i / 20.0 * math.pi
        pts.append((cx + flip * math.cos(a) * 69 * scale,
                    cy - 18 * scale + math.sin(a) * 58 * scale))
    cv.polygon(pts, (238, 226, 204))
    inner = [(cx + (p[0] - cx) * 0.84, cy + (p[1] - cy) * 0.8 - 6 * scale)
             for p in pts]
    cv.polygon(inner, (250, 244, 230))
    cv.ellipse(cx, cy + 8 * scale, 44 * scale, 22 * scale,
               (226, 208, 182), 0.8)
    cv.ellipse(cx - 18 * scale, cy - 2 * scale, 20 * scale, 9 * scale,
               (255, 252, 244), 0.8, rot=-0.4)
    for _ in range(26):
        x = cx + RNG.uniform(-58, 58) * scale
        y = cy + RNG.uniform(-16, 34) * scale
        cv.ellipse(x, y, 2.2, 1.6, (206, 188, 158), 0.6)


def steam(cv):
    for cx, phase, height in ((408, 0.0, 210), (512, 1.7, 250),
                              (612, 3.4, 196)):
        for width, alpha in ((26, 0.07), (16, 0.10), (8, 0.13)):
            pts = []
            for i in range(25):
                t = i / 24.0
                pts.append((cx + math.sin(t * 5.2 + phase) * 30 * t,
                            372 - t * height))
            cv.polyline(pts, width, (255, 252, 246), alpha)


def crumbs(cv):
    for _ in range(90):
        x = RNG.uniform(30, 994)
        y = RNG.uniform(30, 994)
        if math.hypot(x - 512, (y - 502) * 1.05) < 440:
            continue
        cv.ellipse(x, y, RNG.uniform(2, 5.5), RNG.uniform(1.5, 3.5),
                   shade((222, 178, 112), RNG.uniform(0.75, 1.1)), 0.9,
                   rot=RNG.uniform(0, math.pi))


def finish(cv):
    # gentle vignette so the plate holds the eye
    for r in range(540, 800, 26):
        cv.ring(512, 500, r, r * 0.97, 30, (38, 20, 10),
                0.028 + (r - 540) * 0.00012)


def render():
    cv = Canvas()
    wood_table(cv)
    linen(cv)
    fork(cv)
    plate(cv)
    mound(cv)
    landscape(cv)
    egg(cv)
    garnish(cv)
    eggshell(cv, 128, 896, 1.0, 1)
    eggshell(cv, 252, 936, 0.82, -1)
    crumbs(cv)
    steam(cv)
    finish(cv)
    return cv


def write_png(cv, path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += cv.px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main(argv):
    out = argv[1] if len(argv) > 1 else "/output/entry.png"
    size = write_png(render(), out)
    print("wrote %s (%d bytes, %dx%d)" % (out, size, W, H))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
