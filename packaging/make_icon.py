"""Draw the app icon (same motif as web/public/favicon.svg) into app.ico."""

from pathlib import Path

from PIL import Image, ImageDraw


def draw(size: int) -> Image.Image:
    s = size / 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4 * s, 10 * s, 60 * s, 50 * s], radius=6 * s, fill="#141a24")
    d.rounded_rectangle([12 * s, 34 * s, 52 * s, 43 * s], radius=2 * s, fill="#ffd23f")
    d.rounded_rectangle([18 * s, 37 * s, 46 * s, 40 * s], radius=1.5 * s, fill="#141a24")
    d.ellipse([46 * s, 14 * s, 54 * s, 22 * s], fill="#e5484d")
    return img


def main() -> None:
    out = Path(__file__).with_name("app.ico")
    big = draw(256)
    big.save(
        out.open("wb"),
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(out)


if __name__ == "__main__":
    main()
