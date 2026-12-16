"""Draws the installer's pictures: the side banner (installer/wizard.bmp) and the small corner logo
(installer/wizard-small.png, see-through), each at 100% and 200% size, in Copilot's dark and gold look."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
GOLD, GOLD2, BG1, BG2 = (222, 184, 100), (250, 232, 180), (13, 14, 18), (31, 34, 43)


from make_icon import mark  # the same hexagon mark as the app icon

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
    return mark(55 * scale)  # see-through outside the hexagon


for sc, suffix in ((1, ""), (2, "@2x")):
    banner(sc).save(HERE / f"wizard{suffix}.bmp")
    small(sc).save(HERE / f"wizard-small{suffix}.png")
print("installer art saved")
