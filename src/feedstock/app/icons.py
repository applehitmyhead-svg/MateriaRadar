"""Transparent, antialiased control artwork sized for the current Tk display."""
from __future__ import annotations

from math import cos, pi, sin

from PIL import Image, ImageDraw, ImageTk

from .theme import BORDER, DISABLED, DISABLED_TEXT, NAVY, TEAL, TEAL_HOVER, WHITE


def pixels(master, value: float) -> int:
    return max(1, round(value * max(1.0, min(3.0, master.winfo_fpixels("1i") / 96))))


def raster(kind: str, size: tuple[int, int], color=NAVY, *, selected=False, state="normal") -> Image.Image:
    """Draw at four times device resolution, then preserve alpha while downsampling."""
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
        fill = (TEAL_HOVER if state == "active" else TEAL) if selected else BORDER
        if state == "disabled":
            fill = DISABLED
        unit = image.height / 22
        draw.rounded_rectangle((unit, unit, image.width-unit, image.height-unit),
                               radius=10*unit, fill=fill)
        diameter = image.height - 6*unit
        left = image.width-3*unit-diameter if selected else 3*unit
        draw.ellipse((left, 3*unit, left+diameter, image.height-3*unit), fill=WHITE)
    elif kind in {"checkbox", "radio"}:
        fill = TEAL if selected else WHITE
        if state == "active" and selected:
            fill = TEAL_HOVER
        if state == "disabled":
            fill = DISABLED
        shape = box((3, 3, 29, 29))
        stroke = TEAL if selected else DISABLED_TEXT if state == "disabled" else BORDER
        if kind == "checkbox":
            draw.rounded_rectangle(shape, radius=5 * sx, fill=fill, outline=stroke, width=round(1.5*sx))
            if selected:
                line([(9, 16), (14, 21), (24, 10)], width=2.6, fill=WHITE)
        else:
            draw.ellipse(shape, fill=WHITE, outline=stroke, width=round(1.7*sx))
            if selected:
                draw.ellipse(box((9, 9, 23, 23)), fill=fill)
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
        for x in (9, 20):
            draw.rounded_rectangle(box((x, 7, x+4, 25)), radius=sx, fill=color)
    elif kind == "play":
        draw.polygon([(10*sx, 6*sy), (26*sx, 16*sy), (10*sx, 26*sy)], fill=color)
    elif kind == "expand":
        line([(7, 25), (25, 7)])
        line([(15, 7), (25, 7), (25, 17)])
    elif kind == "magnify":
        draw.ellipse(box((4, 4, 22, 22)), outline=color, width=round(2.3*sx))
        line([(20, 20), (28, 28)], width=3)
        line([(9, 13), (17, 13)], width=1.8)
        line([(13, 9), (13, 17)], width=1.8)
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


def photo(master, kind, color=NAVY, *, size=20, selected=False, state="normal"):
    logical = size if isinstance(size, tuple) else (size, size)
    bitmap = raster(kind, tuple(pixels(master, x) for x in logical), color, selected=selected, state=state)
    result = ImageTk.PhotoImage(bitmap, master=master)
    result.raster = bitmap
    return result
