"""Draw the Copilot mark (web/icons/copilot.svg) as a Windows icon with no background: installer/copilot.ico."""

from pathlib import Path

from PIL import Image, ImageDraw

S = 1024  # draw big, then shrink for smooth edges
k = S / 64


def P(x, y):
    return (x * k, y * k)


img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
hexagon = [P(32, 8), P(52, 19.5), P(52, 44.5), P(32, 56), P(12, 44.5), P(12, 19.5)]
d.line(hexagon + [hexagon[0], hexagon[1]], fill=(222, 184, 100, 255), width=int(3.5 * k), joint="curve")
d.polygon([P(43, 21), P(35.5, 35.5), P(21, 43), P(28.5, 28.5)], fill=(214, 170, 82, 255))
d.polygon([P(43, 21), P(28.5, 28.5), P(35.5, 35.5)], fill=(250, 232, 180, 255))
r = 2.6 * k
d.ellipse([32 * k - r, 32 * k - r, 32 * k + r, 32 * k + r], fill=(0, 0, 0, 0))  # a see-through centre, like the rest of the background

out = Path(__file__).parent / "copilot.ico"
img.resize((256, 256), Image.LANCZOS).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.resize((64, 64), Image.LANCZOS).save(Path(__file__).parent / "tray.png")
print(out)
