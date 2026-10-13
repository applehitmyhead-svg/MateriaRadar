"""Shared percentage bar and elapsed time for report and source pages."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from . import theme
from .controls import surface_color
from .icons import pixels


class ProgressView(ttk.Frame):
    def __init__(self, master, value, elapsed, *, width=240):
        super().__init__(master)
        self.value = value
        height = pixels(self, 22)
        self.canvas = tk.Canvas(self, width=width, height=height, borderwidth=0,
                                highlightthickness=0, background=surface_color(self))
        self.canvas.pack(fill="x")
        self.image_id = self.canvas.create_image(0, 0, anchor="nw")
        self.outlines = [self.canvas.create_text(0, 0, font=theme.font(self, "Arial", 9, "bold"), fill=theme.WHITE)
                         for _ in range(4)]
        self.text_id = self.canvas.create_text(0, 0, font=theme.font(self, "Arial", 9, "bold"), fill=theme.INK)
        self.elapsed_label = ttk.Label(self, textvariable=elapsed, style="Muted.TLabel")
        self.elapsed_label.pack(anchor="e", pady=(3, 0))
        self.trace = value.trace_add("write", lambda *_: self.redraw())
        self.canvas.bind("<Configure>", lambda _: self.redraw())
        self.bind("<Destroy>", self._destroy, add=True)
        self.redraw()

    def refresh_theme(self, old):
        self.canvas.configure(background=surface_color(self))
        for item in self.outlines:
            self.canvas.itemconfigure(item, fill=theme.WHITE)
        self.canvas.itemconfigure(self.text_id, fill=theme.INK)
        self.redraw()

    def redraw(self):
        width, height = max(20, self.canvas.winfo_width()), int(self.canvas.cget("height"))
        percent = max(0, min(100, self.value.get()))
        image = Image.new("RGBA", (width*4, height*4))
        draw = ImageDraw.Draw(image)
        bounds = (0, 0, width*4-1, height*4-1)
        draw.rounded_rectangle(bounds, radius=height*2, fill=theme.BUTTON)
        mask = Image.new("L", image.size)
        ImageDraw.Draw(mask).rounded_rectangle(bounds, radius=height*2, fill=255)
        fill = Image.new("RGBA", image.size)
        if percent:
            ImageDraw.Draw(fill).rectangle((0, 0, width*4*percent/100, height*4), fill=theme.PRIMARY)
        fill.putalpha(Image.composite(fill.getchannel("A"), Image.new("L", image.size), mask))
        image.alpha_composite(fill)
        self.bar_image = ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS), master=self)
        self.canvas.itemconfigure(self.image_id, image=self.bar_image)
        text = f"{int(percent)}%"
        for item, (dx, dy) in zip(self.outlines, ((-1, 0), (1, 0), (0, -1), (0, 1)), strict=True):
            self.canvas.coords(item, width/2+dx, height/2+dy)
            self.canvas.itemconfigure(item, text=text)
        self.canvas.coords(self.text_id, width/2, height/2)
        self.canvas.itemconfigure(self.text_id, text=text)

    def _destroy(self, event):
        if event.widget is self:
            self.value.trace_remove("write", self.trace)
