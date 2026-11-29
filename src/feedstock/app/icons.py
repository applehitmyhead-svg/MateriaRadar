"""Transparent, antialiased control artwork sized for the current Tk display."""
from __future__ import annotations

from math import cos, pi, sin

from PIL import Image, ImageDraw, ImageTk

from . import theme


def pixels(master, value: float) -> int:
    return max(1, round(value * max(1.0, min(3.0, master.winfo_fpixels("1i") / 96))))


def raster(kind: str, size: tuple[int, int], color=None, *, selected=False, state="normal") -> Image.Image:
    """Draw at four times device resolution, then preserve alpha while downsampling."""
    color = color or theme.INK
    image = Image.new("RGBA", (size[0] * 4, size[1] * 4))
    draw = ImageDraw.Draw(image)
    sx, sy = image.width / 32, image.height / 32

    def box(values):
        return tuple(v * (sx if i % 2 == 0 else sy) for i, v in enumerate(values))

    def line(points, width=2.3, fill=color):
        coords = [(x * sx, y * sy) for x, y in points]
        thick = max(1, round(width * min(sx, sy)))
        draw.line(coords, fill=fill, width=thick, joint="curve")
        radius = thick / 2
        for x, y in (coords[0], coords[-1]):
            draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=fill)

    if kind == "switch":
        fill = (theme.TEAL_HOVER if state == "active" else theme.TEAL) if selected else theme.BORDER
        if state == "disabled":
            fill = theme.DISABLED
        unit = image.height / 22
        draw.rounded_rectangle((unit, unit, image.width-unit, image.height-unit),
                               radius=10*unit, fill=fill)
        diameter = image.height - 6*unit
        left = image.width-3*unit-diameter if selected else 3*unit
        draw.ellipse((left, 3*unit, left+diameter, image.height-3*unit), fill=theme.ON_ACCENT)
    elif kind in {"checkbox", "radio"}:
        fill = theme.TEAL if selected else theme.WHITE
        if state == "active" and selected:
            fill = theme.TEAL_HOVER
        if state == "disabled":
            fill = theme.DISABLED
        shape = box((3, 3, 29, 29))
        stroke = theme.TEAL if selected else theme.DISABLED_TEXT if state == "disabled" else theme.BORDER
        if kind == "checkbox":
            draw.rounded_rectangle(shape, radius=5 * sx, fill=fill, outline=stroke, width=round(1.5*sx))
            if selected:
                line([(9, 16), (14, 21), (24, 10)], width=2.6, fill=theme.ON_TEAL)
        else:
            draw.ellipse(shape, fill=theme.WHITE, outline=stroke, width=round(1.7*sx))
            if selected:
                draw.ellipse(box((9, 9, 23, 23)), fill=fill)
    elif kind == "sun":
        draw.ellipse(box((10, 10, 22, 22)), outline=color, width=round(2*sx))
        for angle in range(8):
            theta = angle*pi/4
            line([(16+10*cos(theta), 16+10*sin(theta)),
                  (16+13*cos(theta), 16+13*sin(theta))], width=2)
    elif kind == "moon":
        draw.ellipse(box((5, 4, 28, 28)), fill=color)
        draw.ellipse(box((13, 0, 33, 21)), fill=(0, 0, 0, 0))
    elif kind == "settings":
        points = []
        for i in range(48):
            theta = -pi/2+i*pi/24
            radius = 13 if i % 6 in (1, 2, 3, 4) else 10
            points.append(((16+radius*cos(theta))*sx, (16+radius*sin(theta))*sy))
        draw.polygon(points, fill=color)
        draw.ellipse(box((11, 11, 21, 21)), fill=(0, 0, 0, 0))
    elif kind == "nav_market":
        for shape in ((5, 17, 10, 26), (13, 11, 18, 26), (21, 5, 26, 26)):
            draw.rounded_rectangle(box(shape), radius=1.1*sx, fill=color)
    elif kind == "nav_search":
        draw.ellipse(box((5, 4, 23, 22)), outline=color, width=round(2.3*sx))
        line([(21, 21), (28, 28)], width=2.8)
    elif kind == "nav_compare":
        line([(4, 24), (11, 17), (18, 20), (28, 7)], width=2.3)
        line([(4, 8), (12, 12), (20, 9), (28, 16)], width=2.1)
    elif kind == "nav_reports":
        draw.rounded_rectangle(box((5, 4, 27, 28)), radius=2*sx,
                               outline=color, width=round(2*sx))
        line([(6, 11), (26, 11)], width=1.8)
        for x in (12, 20):
            line([(x, 12), (x, 27)], width=1.6)
        for y in (17, 23):
            line([(6, y), (26, y)], width=1.6)
    elif kind == "nav_suppliers":
        line([(4, 26), (4, 14), (12, 9), (12, 15), (19, 11), (19, 16),
              (24, 16), (24, 5), (28, 5), (28, 26), (4, 26)], width=2)
        for x in (9, 15, 21):
            line([(x, 21), (x + 2, 21)], width=2)
    elif kind == "nav_sources":
        for endpoint in ((7, 7), (25, 7), (16, 26)):
            line([(16, 16), endpoint], width=2)
        for x, y, radius in ((7, 7, 3.2), (25, 7, 3.2), (16, 26, 3.2), (16, 16, 4)):
            draw.ellipse(box((x-radius, y-radius, x+radius, y+radius)), fill=color)
    elif kind == "calendar":
        draw.rounded_rectangle(box((5, 7, 27, 28)), radius=2*sx, outline=color, width=round(2*sx))
        line([(6, 13), (26, 13)], width=1.8)
        for x in (10, 22):
            line([(x, 4), (x, 10)])
        for x in (10, 16, 22):
            for y in (18, 23):
                draw.ellipse(box((x-1, y-1, x+1, y+1)), fill=color)
    elif kind == "add":
        draw.ellipse(box((3, 3, 29, 29)), outline=color, width=round(2*sx))
        line([(9, 16), (23, 16)], width=2)
        line([(16, 9), (16, 23)], width=2)
    elif kind in {"remove", "close"}:
        line([(9, 9), (23, 23)], width=3)
        line([(23, 9), (9, 23)], width=3)
    elif kind == "pause":
        for x in (8, 19):
            draw.rounded_rectangle(box((x, 7, x+5, 25)), radius=sx, fill=color)
    elif kind == "play":
        draw.polygon([(10*sx, 6*sy), (26*sx, 16*sy), (10*sx, 26*sy)], fill=color)
    elif kind == "stop":
        draw.rounded_rectangle(box((7, 7, 25, 25)), radius=2*sx, fill=color)
    elif kind == "price_swap":
        line([(10, 25), (10, 7)], width=2.2)
        line([(5, 12), (10, 7), (15, 12)], width=2.2)
        line([(22, 7), (22, 25)], width=2.2)
        line([(17, 20), (22, 25), (27, 20)], width=2.2)
    elif kind == "expand":
        line([(7, 25), (25, 7)])
        line([(15, 7), (25, 7), (25, 17)])
    elif kind == "magnify":
        draw.ellipse(box((4, 4, 22, 22)), outline=color, width=round(2.3*sx))
        line([(20, 20), (28, 28)], width=3)
        line([(9, 13), (17, 13)], width=1.8)
        line([(13, 9), (13, 17)], width=1.8)
    elif kind == "down":
        line([(7, 12), (16, 21), (25, 12)], width=2.3)
    elif kind in {"previous", "next"}:
        line([(20, 7), (11, 16), (20, 25)] if kind == "previous" else [(12, 7), (21, 16), (12, 25)])
    elif kind == "plus":
        line([(7, 16), (25, 16)])
        line([(16, 7), (16, 25)])
    elif kind == "check":
        line([(7, 16), (13, 22), (25, 9)], width=2.8)
    elif kind == "star":
        points = [(16 + (13 if i % 2 == 0 else 5.9) * cos(-pi/2+i*pi/5),
                   16 + (13 if i % 2 == 0 else 5.9) * sin(-pi/2+i*pi/5)) for i in range(10)]
        coords = [(x*sx, y*sy) for x, y in points]
        if selected:
            draw.polygon(coords, fill=color)
        else:
            draw.line(coords + coords[:1], fill=color, width=round(1.8*sx), joint="curve")
    else:
        raise ValueError(f"Unknown icon: {kind}")
    return image.resize(size, Image.Resampling.LANCZOS)


def photo(master, kind, color=None, *, size=20, selected=False, state="normal"):
    logical = size if isinstance(size, tuple) else (size, size)
    bitmap = raster(kind, tuple(pixels(master, x) for x in logical), color, selected=selected, state=state)
    result = ImageTk.PhotoImage(bitmap, master=master)
    result.raster = bitmap
    return result
