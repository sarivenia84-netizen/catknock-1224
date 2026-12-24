#!/usr/bin/env python3
"""catknock-1224 — "Who, Me?"

A grey-and-white house cat sits beside a freshly knocked-over coffee mug:
a spreading coffee pool, drifting steam wisps, and one very innocent face.
Flat vector-poster style, no text. Pure stdlib — hand-rolled zlib+struct
PNG encoder plus a small 2x-supersampled rasterizer. Deterministic output.
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2                              # supersampling factor
CW, CH = W * SS, H * SS

# palette ------------------------------------------------------------------
WALL       = (233, 214, 172)        # warm sand wall
FLOOR      = (192, 138, 82)         # terracotta floor
FLOOR_EDGE = (160, 110, 60)
SHADOW     = (154, 108, 59)
COFFEE     = (90, 56, 34)
COFFEE_HI  = (124, 81, 47)
MUG        = (217, 91, 67)          # tomato-red mug
MUG_INNER  = (247, 240, 225)
MUG_COFFEE = (71, 44, 24)
CAT_GREY   = (142, 148, 155)
CAT_GREY_D = (107, 113, 120)
CAT_WHITE  = (248, 244, 236)
CAT_PINK   = (233, 162, 148)
BLUSH      = (240, 179, 164)
OUT        = (41, 36, 31)           # soft-black poster outline
STEAM      = (255, 255, 255)
SHINE      = (255, 255, 255)

buf = bytearray(CW * CH * 3)


# -------------------------------------------------------------- rasterizer
def span(y, x0, x1, c):
    if y < 0 or y >= CH or x0 > x1:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x0 > x1:
        return
    n = x1 - x0 + 1
    i = (y * CW + x0) * 3
    buf[i:i + n * 3] = bytes(c) * n


def disc(cx, cy, r, c):
    """Filled circle in supersampled coordinates."""
    if r <= 0:
        return
    y0 = max(0, int(cy - r))
    y1 = min(CH - 1, int(cy + r))
    r2 = r * r
    for y in range(y0, y1 + 1):
        dy = y + 0.5 - cy
        d2 = r2 - dy * dy
        if d2 <= 0:
            continue
        w = math.sqrt(d2)
        span(y, int(cx - w) - 1, int(cx + w) + 1, c)


def circle(cx, cy, r, c):
    disc(cx * SS, cy * SS, r * SS, c)


def stroke(x1, y1, x2, y2, r, c):
    """Round-capped thick line, final-space coordinates."""
    x1 *= SS; y1 *= SS; x2 *= SS; y2 *= SS; r *= SS
    L = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(L / max(1.0, r * 0.45)))
    for i in range(steps + 1):
        t = i / steps
        disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, c)


def fill_poly(pts, c):
    """Even-odd scanline fill; supports multi-subpath points (annulus)."""
    P = [(x * SS, y * SS) for (x, y) in pts]
    ys = [p[1] for p in P]
    y0 = max(0, int(min(ys)))
    y1 = min(CH - 1, int(max(ys)) + 1)
    n = len(P)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            ax, ay = P[i]
            bx, by = P[(i + 1) % n]
            if ay == by:
                continue
            if (yc >= ay and yc < by) or (yc >= by and yc < ay):
                t = (yc - ay) / (by - ay)
                xs.append(ax + t * (bx - ax))
        if len(xs) < 2:
            continue
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            span(y, int(math.ceil(xs[k] - 0.5)), int(math.floor(xs[k + 1] - 0.5)), c)


def poly(pts, fill=None, outline=None, t=7.0):
    """Flat shape with bold poster outline (fill covers inner half of stroke)."""
    if outline is not None:
        r = t * 0.5
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            stroke(x1, y1, x2, y2, r, outline)
    if fill is not None:
        fill_poly(pts, fill)


# -------------------------------------------------------- shape generators
def ellipse_pts(cx, cy, rx, ry, n=96):
    return [(cx + rx * math.cos(2 * math.pi * i / n),
             cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


def blob(cx, cy, rx, ry, rot=0.0, wob=0.0, phase=0.0, n=120):
    """Soft organic ellipse (puddles, drips)."""
    cr, sr = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        w = 1.0 + wob * math.sin(3 * a + phase) + wob * 0.6 * math.sin(5 * a + 2.1 * phase)
        x, y = rx * math.cos(a) * w, ry * math.sin(a) * w
        pts.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
    return pts


def capsule_pts(x0, y0, x1, y1, r):
    """Axis-aligned rounded rectangle / capsule outline path."""
    pts = []

    def arc(cx, cy, a0, a1):
        steps = max(2, int(abs(a1 - a0) / (math.pi / 12)))
        for i in range(steps):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))

    arc(x1 - r, y0 + r, -math.pi / 2, 0.0)
    arc(x1 - r, y1 - r, 0.0, math.pi / 2)
    arc(x0 + r, y1 - r, math.pi / 2, math.pi)
    arc(x0 + r, y0 + r, math.pi, 1.5 * math.pi)
    return pts


def steam(x0, y0, height, amp, waves, r0, r1):
    """Wavy tapering wisp rising from (x0, y0)."""
    steps = 34
    for i in range(steps + 1):
        t = i / steps
        circle(x0 + amp * math.sin(t * waves * 2 * math.pi + 0.9),
               y0 - height * t, r0 + (r1 - r0) * t, STEAM)


# -------------------------------------------------------------------- scene
def render():
    # backdrop: wall + floor
    fill_poly([(0, 0), (W, 0), (W, H), (0, H)], WALL)
    fill_poly([(0, 680), (W, 680), (W, H), (0, H)], FLOOR)
    fill_poly([(0, 680), (W, 680), (W, 692), (0, 692)], FLOOR_EDGE)

    # flat contact shadows
    poly(ellipse_pts(270, 872, 168, 24), fill=SHADOW)
    poly(ellipse_pts(786, 804, 132, 20), fill=SHADOW)

    # spreading coffee pool + glossy highlights + stray drips
    poly(blob(596, 778, 195, 62, wob=0.055, phase=1.3), fill=COFFEE, outline=OUT, t=6)
    poly(blob(556, 792, 112, 24, rot=-0.05, wob=0.09, phase=0.4), fill=COFFEE_HI)
    poly(blob(668, 756, 34, 10, rot=-0.16), fill=COFFEE_HI)
    poly(blob(408, 818, 32, 11, rot=0.12, wob=0.06, phase=2.0), fill=COFFEE)
    poly(blob(806, 816, 24, 8, rot=-0.1), fill=COFFEE)

    # steam wisps (mug drawn next covers their bases)
    steam(648, 742, 300, 26, 1.15, 15, 5)
    steam(706, 742, 340, 30, 0.9, 17, 6)
    steam(760, 738, 250, 20, 1.4, 12, 4)

    # knocked-over mug, lying on its side
    handle = ellipse_pts(858, 668, 40, 40, n=72) + ellipse_pts(858, 668, 22, 22, n=72)[::-1]
    poly(handle, fill=MUG, outline=OUT, t=6)
    poly(capsule_pts(690, 700, 884, 792, 46), fill=MUG, outline=OUT, t=7)
    poly(blob(664, 770, 44, 15, rot=-0.18, wob=0.08, phase=0.7), fill=MUG_COFFEE)
    poly(ellipse_pts(710, 746, 24, 46), fill=OUT)
    poly(ellipse_pts(710, 746, 19, 41), fill=MUG_INNER)
    poly(ellipse_pts(710, 746, 13, 34), fill=MUG_COFFEE)
    circle(748, 692, 5, COFFEE)          # fresh splash droplets
    circle(764, 668, 4, COFFEE)
    circle(736, 652, 3, COFFEE)

    # ---- the cat -----------------------------------------------------------
    # tail curling away from the mess
    tail = [(170, 792), (112, 818), (104, 868), (158, 888)]
    for i in range(len(tail) - 1):
        stroke(tail[i][0], tail[i][1], tail[i + 1][0], tail[i + 1][1], 17, OUT)
    for i in range(len(tail) - 1):
        stroke(tail[i][0], tail[i][1], tail[i + 1][0], tail[i + 1][1], 13, CAT_GREY)
    circle(158, 888, 12, CAT_WHITE)

    # hind paw peeking out beside the body
    poly(ellipse_pts(338, 864, 28, 16), fill=CAT_WHITE, outline=OUT, t=5)

    # sitting body + white chest blaze
    poly(ellipse_pts(270, 722, 126, 150, n=120), fill=CAT_GREY, outline=OUT, t=7)
    poly(ellipse_pts(270, 772, 78, 92), fill=CAT_WHITE)

    # front paws with toe lines
    poly(ellipse_pts(232, 858, 36, 20), fill=CAT_WHITE, outline=OUT, t=5)
    poly(ellipse_pts(308, 858, 36, 20), fill=CAT_WHITE, outline=OUT, t=5)
    for x in (220, 244, 296, 320):
        stroke(x, 848, x, 862, 1.5, OUT)

    # ears (behind the head) + head
    poly([(188, 480), (166, 368), (256, 438)], fill=CAT_GREY, outline=OUT, t=6)
    poly([(352, 480), (374, 368), (284, 438)], fill=CAT_GREY, outline=OUT, t=6)
    poly([(192, 452), (178, 392), (232, 428)], fill=CAT_PINK)
    poly([(348, 452), (362, 392), (308, 428)], fill=CAT_PINK)
    poly(ellipse_pts(270, 540, 108, 108, n=120), fill=CAT_GREY, outline=OUT, t=7)

    # forehead stripes
    for x1, y1, x2, y2 in ((252, 440, 246, 472), (270, 436, 270, 470), (288, 440, 294, 472)):
        stroke(x1, y1, x2, y2, 4, CAT_GREY_D)

    # muzzle, nose, tiny mouth, blush
    poly(ellipse_pts(270, 588, 60, 42), fill=CAT_WHITE)
    poly([(258, 568), (282, 568), (270, 584)], fill=CAT_PINK)
    stroke(270, 584, 258, 598, 1.6, OUT)
    stroke(270, 584, 282, 598, 1.6, OUT)
    poly(ellipse_pts(186, 574, 13, 8), fill=BLUSH)
    poly(ellipse_pts(354, 574, 13, 8), fill=BLUSH)

    # big glossy innocent eyes, gazing up and away from the spill
    poly(ellipse_pts(222, 528, 27, 33), fill=OUT)
    poly(ellipse_pts(318, 528, 27, 33), fill=OUT)
    circle(213, 514, 9, SHINE)
    circle(229, 539, 4, SHINE)
    circle(309, 514, 9, SHINE)
    circle(325, 539, 4, SHINE)

    # whiskers
    for x1, y1, x2, y2 in ((210, 570, 140, 556), (210, 584, 136, 584), (210, 598, 142, 612),
                           (330, 570, 400, 556), (330, 584, 404, 584), (330, 598, 398, 612)):
        stroke(x1, y1, x2, y2, 1.6, OUT)


# ---------------------------------------------------------- encode + write
def encode_png(pix, w, h):
    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data
                + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += pix[y * w * 3:(y + 1) * w * 3]
    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(bytes(raw), 9))
            + chunk(b'IEND', b''))


def main():
    render()
    out = bytearray(W * H * 3)
    for oy in range(H):
        r0 = oy * 2 * CW
        r1 = r0 + CW
        o = oy * W * 3
        for ox in range(W):
            x0 = ox * 6
            i0 = r0 * 3 + x0
            i2 = r1 * 3 + x0
            out[o]     = (buf[i0]     + buf[i0 + 3] + buf[i2]     + buf[i2 + 3]) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i2 + 1] + buf[i2 + 4]) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i2 + 2] + buf[i2 + 5]) >> 2
            o += 3
    outdir = os.environ.get('MAKEFUN_OUTPUT_DIR', '/output')
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, 'entry.png')
    data = encode_png(out, W, H)
    with open(path, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    print('wrote %s: %dx%d, %d bytes' % (path, W, H, len(data)))


if __name__ == '__main__':
    main()
