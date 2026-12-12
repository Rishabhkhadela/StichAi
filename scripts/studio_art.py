"""Public synthetic landscape mark for the Studio walkthrough."""

from pathlib import Path

from PIL import Image, ImageDraw


def mark():
    # Deliberately stepped rows keep all features at least one grid cell wide.
    colors = {
        "Y": "#f5ae46",
        "O": "#ef7645",
        "G": "#00625c",
        "T": "#28b3a2",
        "B": "#162e45",
        "W": "#e5cf9a",
    }
    rows = [
        "            YYYY     ",
        "           YYYYYY    ",
        "          YYYYYYYY   ",
        "      WW  OOOOOOOO   ",
        "     WWWW  OOOOOO    ",
        "    WWGWWW  OOOO     ",
        "   GGGGGGGG    TT    ",
        "  GGGGGGGGGG  TTTT   ",
        " GGGGGGGGGGGGTTTTTT  ",
        "GGGGGGGGGGGGTTTTTTTT ",
        "BBBBBBBBBBBBBBBBBBBB ",
        " BBBBBBBBBBBBBBBBBB  ",
        "   TTTTTTTTTTTTTT    ",
        "     TTTTTTTTTT      ",
        "       GGGGGG        ",
    ]
    im = Image.new("RGBA", (160, 120))
    d = ImageDraw.Draw(im)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in colors:
                d.rectangle((8 * x, 8 * y, 8 * x + 7, 8 * y + 7), fill=colors[ch])
    return im


if __name__ == "__main__":
    from stitchai_api.config import Design, Settings
    from stitchai_api.pipeline import png, process

    path = Path("apps/web/public")
    mark().save(path / "summit.png")
    r, f = process(
        png(mark()), Design(width_mm=48, size=900, strategy="tatami"), Settings()
    )
    print(r["quality"], r["stitches"], r["regions"])
    if r["stitches"]:
        (path / "thread.png").write_bytes(f["transparent.png"])
