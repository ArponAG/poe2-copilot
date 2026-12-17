"""Draw the Copilot mark (web/icons/copilot.svg): a dark hexagon with a gold edge and the compass, see-through
outside the hexagon. Saves installer/copilot.ico and installer/tray.png. make_installer_art.py uses mark() too."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

GOLD_A, GOLD_B = (243, 214, 138), (184, 137, 47)
HEX = [(32, 4.2), (56.2, 18.1), (56.2, 45.9), (32, 59.8), (7.8, 45.9), (7.8, 18.1)]


def _gradient(size: int, a, b) -> Image.Image:
    """A top-left to bottom-right gradient from colour a to b."""
    g = Image.linear_gradient("L").rotate(-45, expand=True).resize((size, size))
    return Image.composite(Image.new("RGBA", (size, size), b + (255,)), Image.new("RGBA", (size, size), a + (255,)), g)


def mark(size: int) -> Image.Image:
    S = size * 4  # draw big, then shrink for smooth edges
    k = S / 64
    pts = [(x * k, y * k) for x, y in HEX]
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # the dark hexagon, a little lighter towards the top
    fill = Image.radial_gradient("L").resize((S, S)).point(lambda v: v * 0.85)
    dark = Image.composite(Image.new("RGBA", (S, S), (15, 16, 20, 255)), Image.new("RGBA", (S, S), (34, 37, 46, 255)), fill)
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    out.paste(dark, (0, 0), m)
    # the gold edge
    edge = Image.new("L", (S, S), 0)
    ImageDraw.Draw(edge).line(pts + pts[:2], fill=255, width=int(4 * k), joint="curve")
    out.paste(_gradient(S, GOLD_A, GOLD_B), (0, 0), edge)
    # the compass, scaled up around the centre like the svg
    c, z = 32, 1.22
    P = lambda x, y: ((c + (x - c) * z) * k, (c + (y - c) * z) * k)
    d = ImageDraw.Draw(out)
    d.line([P(32, 18), P(46, 26), P(46, 38)], fill=(201, 162, 74, 64), width=int(2 * z * k))
    needle = Image.new("L", (S, S), 0)
    ImageDraw.Draw(needle).polygon([P(43, 21), P(35.5, 35.5), P(21, 43), P(28.5, 28.5)], fill=255)
    out.paste(_gradient(S, GOLD_A, GOLD_B), (0, 0), needle)
    d.polygon([P(43, 21), P(28.5, 28.5), P(35.5, 35.5)], fill=(250, 236, 196, 200))
    r = 2.6 * z * k
    d.ellipse([c * k - r, c * k - r, c * k + r, c * k + r], fill=(13, 14, 18, 255))
    return out.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    here = Path(__file__).parent
    big = mark(256)
    # classic bitmaps inside the .ico: older Windows icon calls (Chrome downloads, some dialogs) fail on PNG entries
    big.save(here / "copilot.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)], bitmap_format="bmp")
    mark(64).save(here / "tray.png")
    print(here / "copilot.ico")
