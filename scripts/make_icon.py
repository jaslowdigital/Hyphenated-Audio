"""Builds the app icons from the logo (assets/logo.png, transparent PNG) into assets/.
The results are committed, so this only needs re-running after changing the logo:  python scripts/make_icon.py"""

from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def square(img: Image.Image) -> Image.Image:
    """Trim the empty border, then centre the logo on a transparent square with a little margin."""
    img = img.convert("RGBA")
    box = img.getchannel("A").getbbox() or (0, 0, *img.size)
    img = img.crop(box)
    side = int(max(img.size) * 1.06)
    out = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    out.paste(img, ((side - img.width) // 2, (side - img.height) // 2), img)
    return out


if __name__ == "__main__":
    logo = square(Image.open(ASSETS / "logo.png"))
    logo.resize((256, 256), Image.LANCZOS).save(ASSETS / "hyphenated-audio.png", optimize=True)
    logo.resize((64, 64), Image.LANCZOS).save(ASSETS / "logo-64.png", optimize=True)
    logo.save(ASSETS / "hyphenated-audio.ico",
              sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("Wrote", ASSETS / "hyphenated-audio.ico")
