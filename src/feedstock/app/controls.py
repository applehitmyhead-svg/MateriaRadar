"""Native keyboard-operable controls with transparent, display-scaled artwork."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .icons import photo
from .theme import DANGER, DISABLED_TEXT, NAVY, PAPER, TEAL


def surface_color(master):
    try:
        return master.cget("background")
    except tk.TclError:
        return ttk.Style(master).lookup(master.cget("style") or master.winfo_class(), "background") or PAPER


def icon(master, kind, color=NAVY):
    return photo(master, kind, color, size=18 if kind == "calendar" else 20)


class IconButton(tk.Button):
    def __init__(self, master, *, kind, command, color=NAVY, size=20, text="", state="normal"):
        self.kind = kind
        self.normal_image = photo(master, kind, color, size=size)
        self.disabled_image = photo(master, kind, DISABLED_TEXT, size=size)
        bg = surface_color(master)
        super().__init__(master, image=self.normal_image, text=text, compound="none", command=command,
                         state=state, borderwidth=0, highlightthickness=0, relief="flat",
                         background=bg, activebackground=bg, cursor="hand2", takefocus=True,
                         padx=4, pady=3)
        self.configure(state=state)

    def configure(self, cnf=None, **kwargs):
        if cnf is not None:
            return super().configure(cnf, **kwargs)
        if "state" in kwargs:
            kwargs["image"] = self.disabled_image if kwargs["state"] == "disabled" else self.normal_image
        return super().configure(**kwargs)

    config = configure

    def set_background(self, color):
        self.configure(background=color, activebackground=color)


def remove_button(master, command):
    return IconButton(master, kind="remove", command=command, color=DANGER, size=20, text="×")


class Switch(ttk.Checkbutton):
    def __init__(self, master, *, variable, command=None, background=None):
        root = master._root()
        if not hasattr(root, "feedstock_switch_images"):
            images = {(selected, state): photo(root, "switch", size=(38, 22), selected=selected, state=state)
                      for selected in (False, True) for state in ("normal", "active", "disabled")}
            root.feedstock_switch_images = images
            style = ttk.Style(master)
            style.element_create("MateriaSwitch.indicator", "image", images[False, "normal"],
                                 ("disabled", "selected", images[True, "disabled"]),
                                 ("disabled", images[False, "disabled"]),
                                 ("active", "selected", images[True, "active"]),
                                 ("selected", images[True, "normal"]),
                                 ("active", images[False, "active"]))
            style.layout("Switch.TCheckbutton", [("Checkbutton.padding", {
                "sticky": "nswe", "children": [("MateriaSwitch.indicator", {"sticky": ""})]})])
        super().__init__(master, variable=variable, command=command, text="", cursor="hand2", takefocus=True)
        self.set_background(background or surface_color(master))

    def set_background(self, color):
        name = color.replace("#", "") + ".Switch.TCheckbutton"
        style = ttk.Style(self)
        style.configure(name, padding=(0, 2), background=color, borderwidth=0)
        style.map(name, background=[("active", color), ("disabled", color)])
        self.configure(style=name)


class AddTimeButton(IconButton):
    def __init__(self, master, command):
        super().__init__(master, kind="add", command=command, color=TEAL, size=22)

    def set_enabled(self, enabled):
        self.configure(state="normal" if enabled else "disabled")
