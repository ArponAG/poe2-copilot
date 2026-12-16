"""Draws the installer's pictures: the side banner (installer/wizard.bmp) and the small corner logo
(installer/wizard-small.png, see-through), each at 100% and 200% size, in Copilot's dark and gold look."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
GOLD, GOLD2, BG1, BG2 = (222, 184, 100), (250, 232, 180), (13, 14, 18), (31, 34, 43)


def mark(size: int) -> Image.Image:
    """The Copilot mark (web/icons/copilot.svg): a gold hexagon with a compass needle, on transparent."""
    k = size / 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    hexagon = [(32 * k, 8 * k), (52 * k, 19.5 * k), (52 * k, 44.5 * k), (32 * k, 56 * k), (12 * k, 44.5 * k), (12 * k, 19.5 * k)]
    d.line(hexagon + hexagon[:2], fill=GOLD + (255,), width=max(2, int(3.5 * k)), joint="curve")
    d.polygon([(43 * k, 21 * k), (35.5 * k, 35.5 * k), (21 * k, 43 * k), (28.5 * k, 28.5 * k)], fill=(214, 170, 82, 255))
    d.polygon([(43 * k, 21 * k), (28.5 * k, 28.5 * k), (35.5 * k, 35.5 * k)], fill=GOLD2 + (255,))
    r = 2.6 * k
    d.ellipse([32 * k - r, 32 * k - r, 32 * k + r, 32 * k + r], fill=(0, 0, 0, 0))
    return img


def font(size: int, bold: bool = True):
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), "arialbd.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def banner(scale: int) -> Image.Image:
    w, h = 164 * scale, 314 * scale
    img = Image.new("RGB", (w, h), BG1)
    px = img.load()
    for y in range(h):  # a soft top-to-bottom gradient
        t = y / h
        c = tuple(int(BG2[i] * (1 - t) + BG1[i] * t) for i in range(3))
        for x in range(w):
            px[x, y] = c
    # a faint teal mist and a warm glow behind the mark
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse([w * .05, h * .18, w * .95, h * .52], fill=(201, 162, 74, 70))
    g.ellipse([-w * .3, h * .62, w * .9, h * 1.05], fill=(90, 230, 205, 38))
    glow = glow.filter(ImageFilter.GaussianBlur(22 * scale))
    img = Image.alpha_composite(img.convert("RGBA"), glow)
    m = mark(96 * scale)
    img.alpha_composite(m, ((w - m.width) // 2, int(h * .2)))
    d = ImageDraw.Draw(img)
    for text, f, y, col in (("PoE2 Copilot", font(17 * scale), h * .55, GOLD2), ("Your guide, live", font(10 * scale, False), h * .62, (163, 160, 154))):
        tw = d.textlength(text, font=f)
        d.text(((w - tw) / 2, y), text, font=f, fill=col)
    return img.convert("RGB")


def small(scale: int) -> Image.Image:
    return mark(55 * scale)  # no background: the page shows through


for sc, suffix in ((1, ""), (2, "@2x")):
    banner(sc).save(HERE / f"wizard{suffix}.bmp")
    small(sc).save(HERE / f"wizard-small{suffix}.png")
print("installer art saved")
