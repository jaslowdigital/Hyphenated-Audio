"""Draws the Hyphenated-Audio icon (the coloured level bars from the page header) into assets/.
The results are committed, so this only needs re-running to change the icon:  python scripts/make_icon.py"""

from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parents[1] / "assets"
BARS = [(0.42, "#1ec8ff"), (0.78, "#b14cff"), (0.58, "#ff3fa4"), (0.92, "#39ff6a")]   # height, colour


def draw(size: int = 256) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = size * 0.06
    d.rounded_rectangle([pad, pad, size - pad, size - pad], radius=size * 0.2, fill="#0b0f1a",
                        outline="#1ec8ff", width=max(1, size // 40))
    inner, n = size - 2 * pad, len(BARS)
    gap = inner * 0.07
    w = (inner - gap * (n + 1)) / n
    floor = size - pad - inner * 0.14
    top_space = inner * 0.72
    for i, (h, col) in enumerate(BARS):
        x0 = pad + gap + i * (w + gap)
        d.rounded_rectangle([x0, floor - top_space * h, x0 + w, floor], radius=w * 0.25, fill=col)
    return img


if __name__ == "__main__":
    ASSETS.mkdir(exist_ok=True)
    big = draw(256)
    big.save(ASSETS / "hyphenated-audio.png")
    big.save(ASSETS / "hyphenated-audio.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("Wrote", ASSETS / "hyphenated-audio.ico")
