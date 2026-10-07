"""Small native Tk controls with platform-independent icons."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .theme import (
    BORDER,
    DANGER,
    DANGER_BG,
    DANGER_HOVER,
    DISABLED,
    DISABLED_TEXT,
    NAVY,
    PAPER,
    TEAL,
    TEAL_HOVER,
    WHITE,
)


def remove_button(master, command) -> tk.Button:
    return tk.Button(master, text="×", command=command, font=("Arial", 16, "bold"),
                     foreground=DANGER, background=DANGER_BG, activeforeground=DANGER,
                     activebackground=DANGER_HOVER, highlightbackground=DANGER_BG,
                     highlightcolor=DANGER, borderwidth=0, relief="flat", cursor="hand2",
                     takefocus=True, disabledforeground=DISABLED_TEXT)


def icon(master, kind: str, color: str = NAVY) -> tk.PhotoImage:
    """Draw calendar rings/grid or a circled plus without font glyph fallbacks."""
    image = tk.PhotoImage(master=master, width=28, height=28)
    for y in range(28):
        for x in range(28):
            px, py = x + .5, y + .5
            if kind == "add":
                distance = (px - 14) ** 2 + (py - 14) ** 2
                marked = 10 ** 2 <= distance <= 12 ** 2 or (
                    (7 <= px <= 21 and 13 <= py <= 15) or (13 <= px <= 15 and 7 <= py <= 21))
            elif kind == "calendar":
                marked = ((5 <= px <= 23 and (6 <= py <= 8 or 23 <= py <= 25))
                          or (5 <= py <= 25 and (5 <= px <= 7 or 21 <= px <= 23))
                          or (3 <= py <= 10 and (9 <= px <= 11 or 17 <= px <= 19))
                          or (7 <= px <= 21 and 11 <= py <= 13)
                          or any(a <= px <= a + 2 and b <= py <= b + 2
                                 for a in (9, 14, 18) for b in (15, 19)))
            else:
                raise ValueError(f"Unknown control icon: {kind}")
            if marked:
                image.put(color, (x, y))
    return image


class Switch(ttk.Checkbutton):
    """A pill and sliding knob; its BooleanVar and keyboard behavior are native."""
    def __init__(self, master, *, variable, command=None):
        root = master.winfo_toplevel()
        # Settings uses a Toplevel; Tcl image/element lifetime belongs to the app root.
        app_root = root._root()
        if not hasattr(app_root, "feedstock_switch_images"):
            images = {}
            for selected in (False, True):
                for state in ("normal", "active", "disabled"):
                    fill = (TEAL_HOVER if state == "active" else TEAL) if selected else BORDER
                    if state == "disabled":
                        fill = DISABLED
                    image = tk.PhotoImage(master=app_root, width=46, height=28)
                    cx = 32 if selected else 14
                    for y in range(28):
                        for x in range(46):
                            px, py = x + .5, y + .5
                            nearest = min(max(px, 14), 32)
                            if (px - nearest) ** 2 + (py - 14) ** 2 <= 12 ** 2:
                                image.put(fill, (x, y))
                            if (px - cx) ** 2 + (py - 14) ** 2 <= 9 ** 2:
                                image.put(WHITE, (x, y))
                    images[selected, state] = image
            app_root.feedstock_switch_images = images
            style = ttk.Style(master)
            style.element_create("MateriaSwitch.indicator", "image", images[False, "normal"],
                                 ("disabled", "selected", images[True, "disabled"]),
                                 ("disabled", images[False, "disabled"]),
                                 ("active", "selected", images[True, "active"]),
                                 ("selected", images[True, "normal"]),
                                 ("active", images[False, "active"]))
            style.layout("Switch.TCheckbutton", [("Checkbutton.padding", {
                "sticky": "nswe", "children": [("Checkbutton.focus", {
                    "sticky": "nswe", "children": [("MateriaSwitch.indicator", {"sticky": ""})]})]})])
            style.configure("Switch.TCheckbutton", padding=(0, 2), background=PAPER)
            style.map("Switch.TCheckbutton", background=[("active", PAPER)])
        super().__init__(master, variable=variable, command=command, text="",
                         style="Switch.TCheckbutton", cursor="hand2", takefocus=True)


class AddTimeButton(tk.Button):
    def __init__(self, master, command):
        self.normal_image = icon(master, "add", TEAL)
        self.disabled_image = icon(master, "add", DISABLED_TEXT)
        super().__init__(master, image=self.normal_image, command=command, borderwidth=0,
                         relief="flat", background=PAPER, activebackground=PAPER,
                         cursor="hand2", takefocus=True, padx=4, pady=4)

    def set_enabled(self, enabled: bool):
        self.configure(state="normal" if enabled else "disabled",
                       image=self.normal_image if enabled else self.disabled_image)
