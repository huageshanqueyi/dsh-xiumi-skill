"""Render assets/icon.png from the same geometry as icon.svg.

The community catalog only accepts a raster icon hosted on GitHub, so this
mirrors icon.svg (36x36 viewBox) at 8x supersampling and downsamples to a
crisp 144px PNG.
"""

from pathlib import Path

from PIL import Image, ImageDraw

SCALE = 8
VIEW = 36
SIZE = 144

STROKE = "#5B6673"
ACCENT = "#C0000A"
LINE_W = 2


def scaled(value: float) -> int:
    return round(value * SCALE)


def main() -> None:
    px = VIEW * SCALE
    image = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Document body: rounded rectangle outline.
    draw.rounded_rectangle(
        [scaled(8), scaled(4.5), scaled(28), scaled(31.5)],
        radius=scaled(2.5),
        outline=STROKE,
        width=scaled(LINE_W),
    )

    # Two text rules.
    for y, x0, x1 in ((11.5, 12.5, 23.5), (16.0, 12.5, 20.0)):
        draw.line(
            [scaled(x0), scaled(y), scaled(x1), scaled(y)],
            fill=STROKE,
            width=scaled(LINE_W),
        )
        radius = scaled(LINE_W) / 2
        for x in (x0, x1):
            draw.ellipse(
                [
                    scaled(x) - radius,
                    scaled(y) - radius,
                    scaled(x) + radius,
                    scaled(y) + radius,
                ],
                fill=STROKE,
            )

    # Accent block: the sentence that gets highlighted.
    draw.rounded_rectangle(
        [scaled(12), scaled(21), scaled(23), scaled(27.5)],
        radius=scaled(1.5),
        fill=ACCENT,
    )

    icon = image.resize((SIZE, SIZE), Image.LANCZOS)
    target = Path(__file__).resolve().parent.parent / "assets" / "icon.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    icon.save(target, "PNG", optimize=True)
    print(f"{target} {target.stat().st_size} bytes {icon.width}x{icon.height}")


if __name__ == "__main__":
    main()
