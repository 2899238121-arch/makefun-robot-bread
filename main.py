#!/usr/bin/env python3
"""A Friendly Robot Trying to Bake Bread.

The whole illustration is drawn procedurally with the Python standard
library only -- no image assets, no external services. A tiny supersampling
rasterizer (2x) renders flat shapes with alpha blending, then the result is
downsampled to 1024x1024 and encoded as PNG by hand (zlib + struct).

Run:  python3 main.py
Writes ./output/entry.png and, when permitted, /output/entry.png.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2                      # supersampling factor for anti-aliasing
W = H = SIZE * SS


def C(hexstr, a=255):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def blend(self, x, y, color):
        if 0 <= x < W and 0 <= y < H:
            r, g, b, a = color
            i = (y * W + x) * 3
            if a >= 255:
                self.px[i], self.px[i + 1], self.px[i + 2] = r, g, b
            elif a > 0:
                inv = 255 - a
                self.px[i] = (r * a + self.px[i] * inv) // 255
                self.px[i + 1] = (g * a + self.px[i + 1] * inv) // 255
                self.px[i + 2] = (b * a + self.px[i + 2] * inv) // 255

    def fill_where(self, x0, y0, x1, y1, test, color):
        """Fill pixels in a bbox (in 1024-space) where test(x, y) is true."""
        for yy in range(max(0, int(y0 * SS)), min(H, int(y1 * SS) + 1)):
            y = yy / SS
            for xx in range(max(0, int(x0 * SS)), min(W, int(x1 * SS) + 1)):
                if test(xx / SS, y):
                    self.blend(xx, yy, color)

    # ---- primitives (coordinates in 1024-space) ----
    def rect(self, x0, y0, x1, y1, color):
        self.fill_where(x0, y0, x1, y1, lambda x, y: True, color)

    def rrect(self, x0, y0, x1, y1, rad, color):
        def test(x, y):
            cx = min(max(x, x0 + rad), x1 - rad)
            cy = min(max(y, y0 + rad), y1 - rad)
            return (x - cx) ** 2 + (y - cy) ** 2 <= rad * rad
        self.fill_where(x0, y0, x1, y1, test, color)

    def ellipse(self, cx, cy, rx, ry, color):
        self.fill_where(cx - rx, cy - ry, cx + rx, cy + ry,
                        lambda x, y: ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1,
                        color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def ring(self, cx, cy, r, thick, color, a0=0.0, a1=360.0):
        def test(x, y):
            d = math.hypot(x - cx, y - cy)
            if abs(d - r) > thick / 2:
                return False
            ang = math.degrees(math.atan2(y - cy, x - cx)) % 360
            return a0 <= ang <= a1 if a0 <= a1 else (ang >= a0 or ang <= a1)
        self.fill_where(cx - r - thick, cy - r - thick,
                        cx + r + thick, cy + r + thick, test, color)

    def line(self, x0, y0, x1, y1, thick, color):
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy or 1.0
        pad = thick / 2 + 1

        def test(x, y):
            t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / length2))
            return math.hypot(x - (x0 + t * dx), y - (y0 + t * dy)) <= thick / 2
        self.fill_where(min(x0, x1) - pad, min(y0, y1) - pad,
                        max(x0, x1) + pad, max(y0, y1) + pad, test, color)

    def poly(self, pts, color):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        n = len(pts)

        def test(x, y):
            inside = False
            j = n - 1
            for i in range(n):
                xi, yi = pts[i]
                xj, yj = pts[j]
                if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                    inside = not inside
                j = i
            return inside
        self.fill_where(min(xs), min(ys), max(xs), max(ys), test, color)

    def vgradient(self, top, bottom, y0=0, y1=SIZE, x0=0, x1=SIZE):
        xa, xb = int(x0 * SS), int(x1 * SS)
        for yy in range(int(y0 * SS), int(y1 * SS)):
            t = (yy / SS - y0) / max(1.0, (y1 - y0))
            col = bytes(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            start = (yy * W + xa) * 3
            self.px[start:start + (xb - xa) * 3] = col * (xb - xa)

    def glow(self, cx, cy, r, color):
        steps = 24
        for i in range(steps, 0, -1):
            a = int(color[3] * (1 - i / steps) ** 2)
            if a > 0:
                self.circle(cx, cy, r * i / steps, color[:3] + (a,))


def loaf(cv, cx, cy, w, h, body="#E8A24B", crust="#C97A2B", score="#F7D9A0"):
    """A bread loaf: shadow, body, top highlight, diagonal scores."""
    cv.ellipse(cx, cy + h * 0.52, w * 0.52, h * 0.16, C("#000000", 38))
    cv.ellipse(cx, cy, w / 2, h / 2, C(body))
    cv.ellipse(cx, cy + h * 0.18, w / 2, h * 0.34, C(crust, 90))
    cv.ellipse(cx - w * 0.08, cy - h * 0.16, w * 0.36, h * 0.26, C("#F4BE6E"))
    for i, dx in enumerate((-0.26, -0.09, 0.09, 0.26)):
        sx = cx + dx * w
        sy = cy - h * 0.20 + abs(dx) * h * 0.35
        cv.line(sx - w * 0.045, sy + h * 0.07, sx + w * 0.045, sy - h * 0.07,
                max(4.0, h * 0.09), C(score))


def steam(cv, cx, cy, scale=1.0):
    for dx in (-46, 0, 46):
        pts = [(cx + dx * scale + 14 * scale * math.sin(t / 26.0),
                cy - t * scale) for t in range(0, 96, 8)]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            cv.line(x0, y0, x1, y1, 10 * scale, C("#B9CBD6", 170))


def sparkle(cv, cx, cy, r, color="#FFC94D"):
    cv.poly([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
             (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
             (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
             (cx - r * 0.28, cy - r * 0.28)], C(color))


def heart(cv, cx, cy, s, color="#F27D72"):
    cv.circle(cx - s * 0.42, cy - s * 0.18, s * 0.46, C(color))
    cv.circle(cx + s * 0.42, cy - s * 0.18, s * 0.46, C(color))
    cv.poly([(cx - s * 0.82, cy), (cx + s * 0.82, cy), (cx, cy + s * 0.95)], C(color))


def draw():
    cv = Canvas()

    # ---------- kitchen background ----------
    cv.vgradient(C("#FFF3DC"), C("#F6D9AE"), 0, 760)
    cv.glow(210, 210, 330, C("#FFE9B8", 150))
    # wall tiles
    for gx in range(0, SIZE + 1, 128):
        cv.line(gx, 0, gx, 760, 3, C("#EBC79A", 70))
    for gy in range(0, 761, 128):
        cv.line(0, gy, SIZE, gy, 3, C("#EBC79A", 70))

    # window with morning sun (left)
    cv.rrect(64, 84, 330, 420, 26, C("#B5793F"))
    cv.rrect(84, 104, 310, 400, 18, C("#BFE3F2"))
    cv.vgradient(C("#DFF3FB"), C("#FFF0C4"), 104, 400, 84, 310)
    cv.rect(84, 104, 310, 400, C("#000000", 0))
    cv.circle(150, 176, 44, C("#FFD95E"))
    cv.glow(150, 176, 96, C("#FFE98A", 130))
    for (x, y, r) in [(238, 150, 30), (272, 158, 24), (206, 162, 22),
                      (150, 300, 26), (188, 308, 20)]:
        cv.ellipse(x, y, r * 1.5, r * 0.62, C("#FFFFFF", 225))
    cv.ellipse(148, 392, 62, 32, C("#9CCB7E"))
    cv.ellipse(272, 394, 52, 34, C("#7FB95F"))
    cv.rect(84, 388, 310, 400, C("#7FB95F"))
    cv.rrect(84, 104, 310, 400, 18, C("#000000", 0))
    cv.line(197, 104, 197, 400, 12, C("#B5793F"))
    cv.line(84, 252, 310, 252, 12, C("#B5793F"))
    cv.rrect(48, 414, 346, 440, 10, C("#9C6633"))
    # plant on the sill
    cv.poly([(262, 414), (306, 414), (298, 374), (270, 374)], C("#D96F4E"))
    for ang in (-50, -25, 0, 25, 50):
        ex = 284 + 40 * math.sin(math.radians(ang))
        ey = 374 - 46 * math.cos(math.radians(ang))
        cv.line(284, 376, ex, ey, 7, C("#5E9C4C"))
        cv.ellipse(ex, ey, 15, 9, C("#74B45C"))

    # shelf with jars (right)
    for sy in (196, 356):
        cv.rrect(700, sy, 972, sy + 20, 8, C("#9C6633"))
        cv.rrect(700, sy, 972, sy + 8, 4, C("#B5793F"))
    jars = [(748, 196, "#F2B880", "#C97A2B"), (826, 196, "#F7E3B8", "#D9A441"),
            (904, 196, "#E88F6D", "#B5542F"), (756, 356, "#BFE3F2", "#5B93B5"),
            (836, 356, "#F6C6C6", "#C46A6A"), (916, 356, "#CFE8B8", "#7CA653")]
    for (jx, base, fill, lid) in jars:
        cv.rrect(jx - 30, base - 86, jx + 30, base, 12, C("#FFFFFF", 150))
        cv.rrect(jx - 25, base - 62, jx + 25, base - 4, 9, C(fill))
        cv.rrect(jx - 32, base - 100, jx + 32, base - 82, 7, C(lid))
        cv.rrect(jx - 20, base - 78, jx - 12, base - 16, 4, C("#FFFFFF", 120))

    # hanging lamp
    cv.line(512, 0, 512, 66, 6, C("#8A5A33"))
    cv.poly([(452, 128), (572, 128), (540, 66), (484, 66)], C("#E8833A"))
    cv.ellipse(512, 128, 60, 12, C("#C96A24"))
    cv.circle(512, 140, 17, C("#FFE9A8"))
    cv.glow(512, 150, 150, C("#FFDF8E", 90))

    # bunting
    cv.line(340, 60, 700, 60, 4, C("#C98F5A"))
    flag_cols = ["#F27D72", "#FFC94D", "#74B45C", "#6FB3D9", "#F2A65A"]
    for i in range(7):
        fx = 356 + i * 50
        sag = 16 * math.sin(math.pi * i / 6)
        cv.poly([(fx, 60 + sag), (fx + 38, 60 + sag + 3), (fx + 19, 102 + sag)],
                C(flag_cols[i % len(flag_cols)]))

    # ---------- counter ----------
    cv.rect(0, 756, SIZE, SIZE, C("#A9713D"))
    cv.vgradient(C("#C08547"), C("#8A5A33"), 756, SIZE)
    cv.rect(0, 756, SIZE, 782, C("#D9A05E"))
    for gy in (830, 902, 966):
        cv.line(0, gy, SIZE, gy, 4, C("#7C4F2A", 130))
    for gx in (150, 420, 700, 920):
        cv.line(gx, 800, gx - 26, SIZE, 4, C("#7C4F2A", 80))

    # loaves and props on the counter
    loaf(cv, 168, 856, 220, 118)
    loaf(cv, 862, 866, 196, 106, body="#D98E3B", crust="#B56A24")
    # rolling pin
    cv.rrect(96, 950, 330, 986, 18, C("#E3B87E"))
    cv.rrect(64, 958, 100, 978, 9, C("#B5793F"))
    cv.rrect(326, 958, 362, 978, 9, C("#B5793F"))
    # flour sack
    cv.rrect(806, 918, 916, 1006, 20, C("#F7ECD4"))
    cv.rrect(806, 918, 916, 952, 16, C("#E8D3AC"))
    cv.ellipse(861, 952, 40, 13, C("#FFFFFF"))
    heart(cv, 861, 976, 17, "#E8A24B")
    # wheat stalks in a vase
    cv.poly([(918, 1006), (972, 1006), (962, 928), (928, 928)], C("#6FB3D9"))
    for ang in (-34, -16, 0, 16, 34):
        ex = 945 + 74 * math.sin(math.radians(ang))
        ey = 930 - 118 * math.cos(math.radians(ang))
        cv.line(945, 934, ex, ey, 5, C("#D9A441"))
        for t in (0.55, 0.72, 0.89, 1.0):
            gx = 945 + (ex - 945) * t
            gy = 934 + (ey - 934) * t
            cv.ellipse(gx, gy, 7, 13, C("#EFC25E"))

    # ---------- robot ----------
    cx = 512
    cv.ellipse(cx, 972, 238, 34, C("#000000", 52))          # floor shadow

    # legs / feet
    cv.rrect(cx - 118, 884, cx - 38, 946, 26, C("#7FA8B8"))
    cv.rrect(cx + 38, 884, cx + 118, 946, 26, C("#7FA8B8"))
    cv.rrect(cx - 136, 930, cx - 24, 966, 17, C("#4E7284"))
    cv.rrect(cx + 24, 930, cx + 136, 966, 17, C("#4E7284"))

    # body
    cv.rrect(cx - 196, 566, cx + 196, 916, 92, C("#F4EFE4"))
    cv.rrect(cx - 196, 566, cx + 196, 916, 92, C("#000000", 0))
    cv.ellipse(cx, 892, 170, 34, C("#DCD2BE", 130))          # bottom shade
    cv.ellipse(cx - 150, 720, 30, 150, C("#FFFFFF", 90))

    # apron
    cv.poly([(cx - 128, 640), (cx + 128, 640), (cx + 152, 892), (cx - 152, 892)],
            C("#F6B352"))
    cv.poly([(cx - 128, 640), (cx + 128, 640), (cx + 136, 716), (cx - 136, 716)],
            C("#F9C476"))
    cv.line(cx - 96, 640, cx - 60, 572, 17, C("#E8833A"))     # straps
    cv.line(cx + 96, 640, cx + 60, 572, 17, C("#E8833A"))
    cv.rrect(cx - 66, 838, cx + 66, 892, 16, C("#E8833A"))   # pocket
    cv.rrect(cx - 66, 838, cx + 66, 860, 12, C("#F09A4E"))
    heart(cv, cx, 728, 30, "#E4572E")
    for (fx, fy, fr) in [(cx - 104, 830, 13), (cx + 112, 762, 10), (cx + 92, 856, 8)]:
        cv.circle(fx, fy, fr, C("#FFFFFF", 150))              # flour dust

    # arms reaching forward to the tray
    for side in (-1, 1):
        sx, sy = cx + side * 182, 648
        ex, ey = cx + side * 238, 742
        hx, hy = cx + side * 168, 796
        cv.line(sx, sy, ex, ey, 64, C("#9DBECC"))
        cv.line(ex, ey, hx, hy, 56, C("#AECDD9"))
        cv.circle(sx, sy, 40, C("#7FA8B8"))                   # shoulder joint
        cv.circle(sx, sy, 17, C("#F6B352"))
        cv.circle(hx, hy, 34, C("#F4EFE4"))                   # mitten hand
        cv.circle(hx, hy, 34, C("#000000", 0))

    # tray with the hero loaf
    cv.ellipse(cx, 812, 252, 40, C("#000000", 40))
    cv.ellipse(cx, 796, 258, 44, C("#8A97A3"))
    cv.ellipse(cx, 788, 258, 44, C("#C3CED6"))
    cv.ellipse(cx, 786, 228, 36, C("#DFE7ED"))
    loaf(cv, cx, 724, 330, 168)
    steam(cv, cx, 664, 0.72)
    for side in (-1, 1):
        cv.circle(cx + side * 196, 800, 30, C("#F4EFE4"))
        cv.circle(cx + side * 196, 800, 30, C("#000000", 0))

    # neck + head
    cv.rrect(cx - 44, 516, cx + 44, 580, 16, C("#7FA8B8"))
    cv.rrect(cx - 44, 532, cx + 44, 546, 6, C("#5E8799"))
    cv.rrect(cx - 216, 252, cx + 216, 540, 108, C("#F4EFE4"))
    cv.ellipse(cx, 516, 182, 32, C("#DCD2BE", 120))
    cv.ellipse(cx - 182, 396, 22, 110, C("#FFFFFF", 90))
    # ears / antenna
    for side in (-1, 1):
        cv.circle(cx + side * 216, 404, 34, C("#F6B352"))
        cv.circle(cx + side * 216, 404, 17, C("#E8833A"))
    # face screen
    cv.rrect(cx - 168, 308, cx + 168, 492, 76, C("#274156"))
    cv.rrect(cx - 168, 308, cx + 168, 392, 42, C("#33536E"))
    cv.ellipse(cx - 96, 344, 74, 24, C("#FFFFFF", 46))        # screen gloss
    # happy closed eyes (arcs) + smile
    cv.ring(cx - 78, 408, 34, 15, C("#BFEFFF"), 180, 360)
    cv.ring(cx + 78, 408, 34, 15, C("#BFEFFF"), 180, 360)
    cv.ring(cx, 420, 42, 15, C("#BFEFFF"), 25, 155)
    cv.circle(cx - 14, 452, 6, C("#FF9D8A"))                  # tongue hint
    # blush + flour on cheek
    cv.ellipse(cx - 128, 446, 30, 17, C("#F49A8A", 190))
    cv.ellipse(cx + 128, 446, 30, 17, C("#F49A8A", 190))
    cv.circle(cx + 138, 428, 11, C("#FFFFFF", 170))
    cv.circle(cx + 152, 444, 7, C("#FFFFFF", 150))

    # chef hat
    cv.ellipse(cx, 268, 196, 40, C("#000000", 30))
    for (hx, hy, hr) in [(cx - 128, 214, 78), (cx, 176, 96), (cx + 128, 214, 78),
                         (cx - 62, 196, 80), (cx + 62, 196, 80)]:
        cv.circle(hx, hy, hr, C("#FFFFFF"))
    cv.ellipse(cx, 238, 190, 54, C("#F1E9DA", 170))
    cv.rrect(cx - 172, 238, cx + 172, 302, 26, C("#FFFFFF"))
    cv.rrect(cx - 172, 278, cx + 172, 302, 12, C("#E4DAC6"))
    heart(cv, cx, 262, 15, "#F6B352")

    # sparkles + hearts in the air
    sparkle(cv, 338, 520, 26)
    sparkle(cv, 700, 492, 20)
    sparkle(cv, 648, 618, 15, "#F2A65A")
    sparkle(cv, 372, 640, 14, "#F2A65A")
    heart(cv, 700, 588, 20, "#F49A8A")
    heart(cv, 326, 452, 16, "#F49A8A")

    return cv


def downsample(cv):
    """Box-downsample the supersampled canvas to SIZE x SIZE RGB rows."""
    rows = []
    px = cv.px
    for y in range(SIZE):
        row = bytearray(SIZE * 3)
        for x in range(SIZE):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += px[i]
                    g += px[i + 1]
                    b += px[i + 2]
            n = SS * SS
            o = x * 3
            row[o], row[o + 1], row[o + 2] = r // n, g // n, b // n
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + row for row in rows)
    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)  # 8-bit RGB
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def main():
    data = png_bytes(downsample(draw()))
    written = []
    for path in (os.path.join("output", "entry.png"), "/output/entry.png"):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            written.append(path)
        except OSError:
            pass
    if not written:
        raise SystemExit("could not write entry.png")
    print("wrote", ", ".join(written), f"({len(data)} bytes, {SIZE}x{SIZE})")


if __name__ == "__main__":
    main()
