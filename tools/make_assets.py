import math, random, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

SRC = sys.argv[1]; OUT = sys.argv[2]
W, H = 720, 1000
CARD = 600; CX, CY = 60, 150; R = 38
SS = 2

def vgrad(stops, w=W, h=H):
    ys = np.linspace(0, 1, h)
    pos = [s[0] for s in stops]
    cols = np.array([s[1] for s in stops], float)
    out = np.stack([np.interp(ys, pos, cols[:, c]) for c in range(3)], 1)
    return Image.fromarray(np.repeat(out[:, None, :], w, 1).astype("uint8"))

def hexc(h): h = h.lstrip("#"); return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def glow(size, center, radius, color, strength):
    yy, xx = np.mgrid[0:size[1], 0:size[0]]
    d = np.hypot(xx - center[0], yy - center[1]) / radius
    a = np.clip(1 - d, 0, 1) ** 2 * strength
    layer = np.zeros((size[1], size[0], 3)); layer[:] = color
    return layer, a

def screen_glow(img, center, radius, color, strength):
    layer, a = glow(img.size, center, radius, color, strength)
    base = np.asarray(img, float)
    out = base + (layer - base) * a[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype("uint8"))

def grade(photo, mode):
    arr = np.asarray(photo.convert("RGB"), float)
    lum = (arr @ np.array([0.299, 0.587, 0.114]))[..., None]
    if mode == "warm":
        tone = lum * np.array([1.26, 0.98, 0.68])
        out = 0.42 * arr + 0.58 * tone
        out = (out - 128) * 1.06 + 134
        out *= np.array([1.04, 1.0, 0.94])
    else:
        tone = lum * np.array([0.72, 0.90, 1.18])
        out = 0.32 * arr + 0.68 * tone
        out = (out - 128) * 1.08 + 112
        out *= np.array([0.92, 0.98, 1.06])
    return Image.fromarray(np.clip(out, 0, 255).astype("uint8"))

def rounded(img, radius):
    m = Image.new("L", (img.width * SS, img.height * SS), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, m.width - 1, m.height - 1], radius * SS, fill=255)
    return img, m.resize(img.size, Image.LANCZOS)

def layer_draw(fn):
    big = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    fn(ImageDraw.Draw(big), SS)
    return big.resize((W, H), Image.LANCZOS)

def wave_poly(d, s, base, amp, freq, phase, color, x0=0, x1=W):
    pts = [(x * s, (base + amp * math.sin(x * freq + phase) + 0.4 * amp * math.sin(x * freq * 2.3 + phase * 1.7)) * s)
           for x in range(x0, x1 + 1, 4)]
    pts += [(x1 * s, H * s), (x0 * s, H * s)]
    d.polygon(pts, fill=color)

def build(mode):
    if mode == "warm":
        img = vgrad([(0, hexc("#ffc982")), (0.45, hexc("#ff9a6c")), (0.8, hexc("#ffcf9a")), (1, hexc("#ffe2bd"))])
        img = screen_glow(img, (560, 100), 420, (255, 236, 160), 0.85)
    else:
        img = vgrad([(0, hexc("#070d26")), (0.45, hexc("#16365f")), (0.8, hexc("#245582")), (1, hexc("#2e6a96"))])
        img = screen_glow(img, (560, 100), 380, (150, 205, 255), 0.55)
    rnd = random.Random(7)

    def sky(d, s):
        if mode == "warm":
            cx, cy = 560, 100
            for i in range(14):  # лучи
                a = i * math.pi / 7
                d.line([(cx * s + math.cos(a) * 62 * s, cy * s + math.sin(a) * 62 * s),
                        (cx * s + math.cos(a) * 92 * s, cy * s + math.sin(a) * 92 * s)], fill=(255, 244, 200, 190), width=5 * s)
            d.ellipse([(cx - 46) * s, (cy - 46) * s, (cx + 46) * s, (cy + 46) * s], fill=(255, 236, 160, 255))
            for _ in range(26):  # искорки тепла
                x, y = rnd.randint(20, 700), rnd.randint(20, 130)
                r = rnd.choice([2, 3, 3, 4])
                if math.hypot(x - cx, y - cy) > 110:
                    d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill=(255, 238, 190, 200))
        else:
            for _ in range(70):  # звёзды
                x, y = rnd.randint(10, 710), rnd.randint(10, 140)
                r = rnd.choice([1, 1, 2, 2, 3])
                if math.hypot(x - 560, y - 100) > 90:
                    d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill=(225, 240, 255, rnd.randint(140, 255)))
            cx, cy = 560, 100
            pass
    img = Image.alpha_composite(img.convert("RGBA"), layer_draw(sky))
    if mode == "cold":
        cx, cy = 560, 100
        full = Image.new("L", (W * SS, H * SS), 0)
        ImageDraw.Draw(full).ellipse([(cx - 46) * SS, (cy - 46) * SS, (cx + 46) * SS, (cy + 46) * SS], fill=255)
        cut = Image.new("L", (W * SS, H * SS), 0)
        ImageDraw.Draw(cut).ellipse([(cx - 20) * SS, (cy - 58) * SS, (cx + 64) * SS, (cy + 26) * SS], fill=255)
        crescent = ImageChops.subtract(full, cut).resize((W, H), Image.LANCZOS)
        moon = Image.new("RGBA", (W, H), (236, 246, 255, 0)); moon.putalpha(crescent)
        img = Image.alpha_composite(img, moon)

    # карточка с барсом
    photo = Image.open(SRC).convert("RGB").resize((CARD, CARD), Image.LANCZOS)
    photo = grade(photo, mode)
    _, mask = rounded(photo, R)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sm = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sm).rounded_rectangle([CX, CY + 14, CX + CARD, CY + CARD + 14], R, fill=130)
    sm = sm.filter(ImageFilter.GaussianBlur(22))
    shadow.putalpha(sm)
    shadow_col = Image.new("RGBA", (W, H), (60, 20, 0, 0) if mode == "warm" else (0, 5, 20, 0))
    shadow_col.putalpha(sm)
    img = Image.alpha_composite(img, shadow_col)
    full_mask = Image.new("L", (W, H), 0); full_mask.paste(mask, (CX, CY))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); layer.paste(photo, (CX, CY)); layer.putalpha(full_mask)
    img = Image.alpha_composite(img, layer)
    ring = layer_draw(lambda d, s: d.rounded_rectangle([CX * s, CY * s, (CX + CARD) * s, (CY + CARD) * s], R * s,
                      outline=(255, 244, 220, 235) if mode == "warm" else (190, 225, 255, 215), width=4 * s))
    img = Image.alpha_composite(img, ring)

    # передний план
    def ground(d, s):
        if mode == "warm":
            wave_poly(d, s, 790, 12, 0.012, 0.4, hexc("#f4b06a") + (255,))
            wave_poly(d, s, 835, 16, 0.010, 2.0, hexc("#e5893f") + (255,))
            wave_poly(d, s, 885, 14, 0.014, 4.1, hexc("#c3652b") + (255,))
            wave_poly(d, s, 940, 12, 0.011, 1.2, hexc("#8f4320") + (255,))
        else:
            wave_poly(d, s, 790, 8, 0.030, 0.0, hexc("#173f66") + (255,))
            wave_poly(d, s, 828, 9, 0.026, 1.7, hexc("#12345a") + (255,))
            wave_poly(d, s, 870, 10, 0.022, 3.1, hexc("#0c2748") + (255,))
            for k, (b, ph, fr) in enumerate([(790, 0.0, 0.030), (828, 1.7, 0.026), (870, 3.1, 0.022)]):  # пена
                pts = [(x * s, (b + (8 + k) * math.sin(x * fr + ph) + 0.4 * (8 + k) * math.sin(x * fr * 2.3 + ph * 1.7)) * s)
                       for x in range(0, W + 1, 4)]
                d.line(pts, fill=(235, 246, 255, 170), width=3 * s)
            for i in range(9):  # лунная дорожка
                y = 800 + i * 17
                w = 30 - i * 2
                d.line([((560 - w) * s, y * s), ((560 + w) * s, y * s)], fill=(214, 236, 255, 200 - i * 14), width=3 * s)
            rock = (8, 16, 32, 255)
            d.polygon([(0, 700 * s), (60 * s, 740 * s), (96 * s, 800 * s), (150 * s, 850 * s), (200 * s, H * s), (0, H * s)], fill=rock)
            d.polygon([(W * s, 760 * s), (W * s, H * s), (470 * s, H * s), (520 * s, 900 * s), (590 * s, 850 * s), (650 * s, 800 * s)], fill=rock)
    img = Image.alpha_composite(img, layer_draw(ground))

    # лёгкая виньетка
    arr = np.asarray(img.convert("RGB"), float)
    yy, xx = np.mgrid[0:H, 0:W]
    v = 1 - 0.22 * (np.hypot(xx - W / 2, yy - H / 2) / math.hypot(W / 2, H / 2)) ** 2
    arr *= v[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype("uint8"))

for mode, name in (("warm", "bars_warm.jpg"), ("cold", "bars_cold.jpg")):
    build(mode).save(f"{OUT}/{name}", quality=88, optimize=True)
    print("saved", name)
