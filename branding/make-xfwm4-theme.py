#!/usr/bin/env python3
"""Generates the FramTab xfwm4 (window border) theme for FT Desk.

  python3 branding/make-xfwm4-theme.py [out-dir] [--preview preview.ppm]

Default out-dir: live-build/config/includes.chroot/usr/share/themes/FramTab/xfwm4
Pure Python (no dependencies): shapes are rendered with 4x4 supersampling and
written as XPM files with as many colours as needed, so edges are antialiased.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, "..", "live-build", "config", "includes.chroot",
                           "usr", "share", "themes", "FramTab", "xfwm4")

TITLE_H = 30      # title bar height
BORDER = 4        # left/right/bottom border width
CORNER = 8        # width of the rounded top corners
RADIUS = 7        # top corner radius
LINE = 2          # accent line height at the top
BTN_W = 28        # button width
SS = 4            # supersampling factor

COL = {
    "bg_active": (0x06, 0x0B, 0x10),
    "bg_inactive": (0x0A, 0x0F, 0x14),
    "line_active": (0x19, 0xC9, 0x5A),
    "line_inactive": (0x16, 0x1C, 0x21),
    "edge": (0x16, 0x1C, 0x21),
    "glyph_active": (0xC9, 0xCD, 0xD0),
    "glyph_inactive": (0x4A, 0x51, 0x58),
    "green": (0x19, 0xC9, 0x5A),
    "green_dark": (0x14, 0xA9, 0x4B),
    "on_green": (0x04, 0x12, 0x0A),
    "red": (0xE5, 0x48, 0x4D),
    "red_dark": (0xB8, 0x3A, 0x3E),
    "white": (0xFF, 0xFF, 0xFF),
}
NONE = None  # transparent pixel


# ------------------------------------------------------------------ geometry
def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def rect_outline_dist(px, py, x0, y0, x1, y1):
    """Distance from a point to the outline of an axis-aligned rectangle."""
    inside = x0 <= px <= x1 and y0 <= py <= y1
    if inside:
        return min(px - x0, x1 - px, py - y0, y1 - py)
    dx = max(x0 - px, 0, px - x1)
    dy = max(y0 - py, 0, py - y1)
    return math.hypot(dx, dy)


def glyph_fn(name):
    """Returns f(x, y) -> True if the point (relative to the glyph centre) is ink."""
    t = 0.85  # half line thickness
    if name == "close":
        return lambda x, y: min(seg_dist(x, y, -4, -4, 4, 4), seg_dist(x, y, -4, 4, 4, -4)) <= t
    if name == "hide":
        return lambda x, y: seg_dist(x, y, -4.5, 4, 4.5, 4) <= t
    if name == "maximize":
        return lambda x, y: rect_outline_dist(x, y, -4.5, -4.5, 4.5, 4.5) <= t * 0.9 or (
            -4.5 <= x <= 4.5 and -4.5 - t <= y <= -3.0)
    if name == "maximize-toggled":
        def f(x, y):
            front = rect_outline_dist(x, y, -4.5, -2.0, 2.0, 4.5) <= t * 0.9
            in_front = -4.5 < x < 2.0 and -2.0 < y < 4.5
            back = rect_outline_dist(x, y, -2.0, -4.5, 4.5, 2.0) <= t * 0.9 and not in_front
            return front or back
        return f
    if name == "menu":
        return lambda x, y: math.hypot(x, y) <= 2.6
    if name == "shade":
        return lambda x, y: min(seg_dist(x, y, -4.5, 2, 0, -2.5), seg_dist(x, y, 0, -2.5, 4.5, 2)) <= t
    if name == "shade-toggled":
        return lambda x, y: min(seg_dist(x, y, -4.5, -2, 0, 2.5), seg_dist(x, y, 0, 2.5, 4.5, -2)) <= t
    if name == "stick":
        return lambda x, y: abs(math.hypot(x, y) - 3.6) <= t
    if name == "stick-toggled":
        return lambda x, y: math.hypot(x, y) <= 4.2
    raise ValueError(name)


# ------------------------------------------------------------------ rendering
def mix(a, b, k):
    return tuple(int(round(a[i] * (1 - k) + b[i] * k)) for i in range(3))


def render(w, h, layers):
    """layers: list of (coverage_fn(x, y) -> bool, colour). First layer is the base.
    Returns rows of RGB tuples (or None for transparent)."""
    img = []
    n = SS * SS
    for py in range(h):
        row = []
        for px in range(w):
            acc = [0.0, 0.0, 0.0]
            opaque = 0
            for sy in range(SS):
                for sx in range(SS):
                    x = px + (sx + 0.5) / SS
                    y = py + (sy + 0.5) / SS
                    c = None
                    for fn, col in layers:
                        if fn(x, y):
                            c = col
                    if c is not None:
                        opaque += 1
                        for i in range(3):
                            acc[i] += c[i]
            if opaque * 2 < n:
                row.append(NONE)
            else:
                row.append(tuple(int(round(v / opaque)) for v in acc))
        img.append(row)
    return img


def write_xpm(path, img, name="ft"):
    colours = {}
    for row in img:
        for c in row:
            if c not in colours:
                colours[c] = None
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#$%&*+-=<>"
    cpp = 1 if len(colours) <= len(chars) else 2
    codes = []
    for i in range(len(colours)):
        codes.append(chars[i] if cpp == 1 else chars[i // len(chars)] + chars[i % len(chars)])
    for c, code in zip(list(colours), codes):
        colours[c] = code
    h, w = len(img), len(img[0])
    out = ["/* XPM */", "static char * %s[] = {" % name.replace("-", "_"), '"%d %d %d %d",' % (w, h, len(colours), cpp)]
    for c, code in colours.items():
        out.append('"%s c %s",' % (code, "None" if c is None else "#%02X%02X%02X" % c))
    for i, row in enumerate(img):
        out.append('"%s"%s' % ("".join(colours[c] for c in row), "," if i < h - 1 else ""))
    out.append("};")
    with open(path, "w") as f:
        f.write("\n".join(out) + "\n")


def always(x, y):
    return True


def frame_parts(state):
    bg = COL["bg_" + state]
    line = COL["line_" + state]
    edge = COL["edge"]
    top = lambda x, y: y < LINE  # noqa: E731
    parts = {}
    # title-1..5: tileable vertical strips
    for i in range(1, 6):
        parts["title-%d" % i] = render(8, TITLE_H, [(always, bg), (top, line)])

    def corner(left):
        def inside(x, y):
            cx = RADIUS if left else CORNER - RADIUS
            if y < RADIUS and ((left and x < RADIUS) or (not left and x > CORNER - RADIUS)):
                return math.hypot(x - cx, y - RADIUS) <= RADIUS
            return True
        outer = (lambda x, y: x < 1) if left else (lambda x, y: x >= CORNER - 1)
        return render(CORNER, TITLE_H, [(inside, bg),
                                        (lambda x, y: inside(x, y) and y >= RADIUS and outer(x, y), edge),
                                        (lambda x, y: inside(x, y) and (top(x, y) or (
                                            y < RADIUS and math.hypot(x - (RADIUS if left else CORNER - RADIUS), y - RADIUS) >= RADIUS - LINE)), line)])
    parts["top-left"] = corner(True)
    parts["top-right"] = corner(False)
    parts["left"] = render(BORDER, 8, [(always, bg), (lambda x, y: x < 1, edge)])
    parts["right"] = render(BORDER, 8, [(always, bg), (lambda x, y: x >= BORDER - 1, edge)])
    parts["bottom"] = render(8, BORDER, [(always, bg), (lambda x, y: y >= BORDER - 1, edge)])
    parts["bottom-left"] = render(BORDER, BORDER, [(always, bg), (lambda x, y: x < 1 or y >= BORDER - 1, edge)])
    parts["bottom-right"] = render(BORDER, BORDER, [(always, bg), (lambda x, y: x >= BORDER - 1 or y >= BORDER - 1, edge)])
    return parts


def button(name, state):
    bg = COL["bg_inactive" if state == "inactive" else "bg_active"]
    line = COL["line_inactive" if state == "inactive" else "line_active"]
    cx, cy = BTN_W / 2.0, LINE + (TITLE_H - LINE) / 2.0
    g = glyph_fn(name)
    ink = lambda x, y: g(x - cx, y - cy)  # noqa: E731
    circle = lambda x, y: math.hypot(x - cx, y - cy) <= 10.5  # noqa: E731
    top = lambda x, y: y < LINE  # noqa: E731
    close = name == "close"
    if state == "active":
        layers = [(always, bg), (ink, COL["glyph_active"])]
    elif state == "inactive":
        layers = [(always, bg), (ink, COL["glyph_inactive"])]
    elif state == "prelight":
        layers = [(always, bg), (circle, COL["red"] if close else COL["green"]),
                  (ink, COL["white"] if close else COL["on_green"])]
    else:  # pressed
        layers = [(always, bg), (circle, COL["red_dark"] if close else COL["green_dark"]),
                  (ink, COL["white"] if close else COL["on_green"])]
    layers.append((top, line))
    return render(BTN_W, TITLE_H, layers)


THEMERC = """# FramTab xfwm4 theme for FT Desk (generated by branding/make-xfwm4-theme.py)
active_text_color=#FFFFFF
inactive_text_color=#91969A
active_text_shadow_color=#000000
inactive_text_shadow_color=#000000
title_shadow_active=false
title_shadow_inactive=false
full_width_title=true
title_horizontal_offset=4
title_vertical_offset_active=1
title_vertical_offset_inactive=1
button_offset=4
button_spacing=0
show_app_icon=true
"""


def main():
    args = [a for a in sys.argv[1:] if a != "--preview"]
    preview = None
    if "--preview" in sys.argv:
        preview = sys.argv[sys.argv.index("--preview") + 1]
        args.remove(preview)
    out = os.path.abspath(args[0] if args else DEFAULT_OUT)
    os.makedirs(out, exist_ok=True)
    images = {}
    for state in ("active", "inactive"):
        for part, img in frame_parts(state).items():
            images["%s-%s" % (part, state)] = img
    for name in ("close", "hide", "maximize", "maximize-toggled", "menu",
                 "shade", "shade-toggled", "stick", "stick-toggled"):
        for state in ("active", "inactive", "prelight", "pressed"):
            images["%s-%s" % (name, state)] = button(name, state)
    for key, img in images.items():
        write_xpm(os.path.join(out, key + ".xpm"), img, key)
    with open(os.path.join(out, "themerc"), "w") as f:
        f.write(THEMERC)
    print("wrote %d images + themerc to %s" % (len(images), out))
    if preview:
        write_preview(preview, images)


def write_preview(path, images):
    """A fake active + inactive title bar strip (PPM), for eyeballing the theme."""
    W = 420
    rows = []
    for state in ("active", "inactive"):
        bar = [[None] * W for _ in range(TITLE_H)]

        def blit(img, x0):
            for y, row in enumerate(img):
                for x, c in enumerate(row):
                    if 0 <= x0 + x < W:
                        bar[y][x0 + x] = c
        x = 0
        blit(images["top-left-" + state], 0)
        x = CORNER
        while x < W - CORNER:
            blit(images["title-3-" + state], x)
            x += 8
        blit(images["top-right-" + state], W - CORNER)
        bx = W - CORNER - 4 - BTN_W
        for name, st in (("close", "prelight" if state == "active" else state),
                         ("maximize", state), ("hide", "prelight" if state == "active" else state)):
            blit(images["%s-%s" % (name, st)], bx)
            bx -= BTN_W
        blit(images["menu-" + state], CORNER + 4)
        rows.extend(bar)
        rows.extend([[(0x30, 0x34, 0x38)] * W for _ in range(6)])
    with open(path, "wb") as f:
        f.write(b"P6 %d %d 255\n" % (W, len(rows)))
        for row in rows:
            for c in row:
                f.write(bytes(c or (0x30, 0x34, 0x38)))
    print("preview:", path)


if __name__ == "__main__":
    main()
