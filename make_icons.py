#!/usr/bin/env python3
"""wifiauto ikonlarini (assets/*.png) sadece stdlib ile uretir."""
import math
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "app", "assets")


def write_png(path, w, h, pixels):
    """pixels: list of rows; each row = bytes of RGB triples."""
    raw = b"".join(b"\x00" + bytes(row) for row in pixels)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    open(path, "wb").write(sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def draw_icon(size, ss=4):
    """Koyu mavi zemin + beyaz wifi yaylari. ss = supersampling."""
    N = size * ss
    cx, cy = N / 2.0, N * 0.70
    t = max(1.0, N * 0.035)  # yay kalinligi
    dots = []
    arcs = []
    for k in (1, 2, 3):
        arcs.append((N * 0.085 + k * N * 0.135, N * 0.21))

    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            # supersample al
            r = g = b = 0
            for sy in range(ss):
                for sx in range(ss):
                    px = x * ss + sx + 0.5
                    py = y * ss + sy + 0.5
                    # arka plan: dikey gradyan (ust koyu mavi -> alt teal)
                    f = (py / N) ** 1.1
                    br = 18 + (13 - 18) * f
                    bg = 42 + (110 - 42) * f
                    bb = 96 + (160 - 96) * f
                    # kose yuvarlatma karartmasi (disarisi yok -> koyu)
                    rad = N * 0.19
                    inx = min(px, N - px)
                    iny = min(py, N - py)
                    if inx < rad and iny < rad:
                        dx = rad - inx
                        dy = rad - iny
                        if dx * dx + dy * dy > rad * rad:
                            br, bg, bb = 11, 18, 32
                    col = (int(br), int(bg), int(bb))
                    # nokta
                    dx, dy = px - cx, py - cy
                    d2 = dx * dx + dy * dy
                    white = False
                    if d2 <= (dots_r := N * 0.062) ** 2:
                        white = True
                    if not white:
                        dist = math.sqrt(d2)
                        if py <= cy + 1:
                            ang = math.degrees(math.atan2(abs(dx), cy - py))
                            if ang <= 46:
                                for (ar, at) in arcs:
                                    if abs(dist - ar) <= at / 2.0:
                                        white = True
                                        break
                    if white:
                        col = (255, 255, 255)
                    r += col[0]; g += col[1]; b += col[2]
            n = ss * ss
            row += bytes((r // n, g // n, b // n))
        rows.append(row)
    return rows


def draw_splash(w=960, h=540):
    """Koyu zemin, ortada buyuk wifi ikonu."""
    ic = draw_icon(180, ss=3)
    iw = len(ic[0]) // 3
    ih = len(ic)
    ox = (w - iw) // 2
    oy = (h - ih) // 2
    rows = []
    for y in range(h):
        row = bytearray()
        f = y / float(h)
        bg = (int(11 + 4 * f), int(18 + 6 * f), int(32 + 10 * f))
        row += bytes(bg) * w
        if oy <= y < oy + ih:
            src = ic[y - oy]
            row[ox * 3:(ox + iw) * 3] = src
        rows.append(row)
    return rows


if __name__ == "__main__":
    os.makedirs(ASSETS, exist_ok=True)
    for name, size in (("icon80.png", 80), ("icon130.png", 130)):
        rows = draw_icon(size)
        write_png(os.path.join(ASSETS, name), size, size, rows)
        print("yazildi", name)
    sw, sh = 960, 540
    rows = draw_splash(sw, sh)
    write_png(os.path.join(ASSETS, "splash.png"), sw, sh, rows)
    print("yazildi splash.png")
