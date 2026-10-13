"""Saved comparisons with a separate removal control in each dropdown row."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from . import theme
from .controls import IconButton, remove_button
from .icons import pixels


class PresetPicker(ttk.Frame):
    def __init__(self, parent, *, variable, values, command, remove, tx, width=18):
        super().__init__(parent)
        self.variable, self.command, self.remove, self.tx = variable, command, remove, tx
        self.values = tuple(values)
        self.popup = None
        self.rows = {}
        self.root = self.winfo_toplevel()
        self.tag = f"MateriaPresets{id(self)}"
        self.root.bind_class(self.tag, "<ButtonPress-1>", self._outside)
        self.entry = ttk.Entry(self, textvariable=variable, state="readonly", width=width, cursor="hand2")
        self.entry.pack(side="left", fill="x", expand=True)
        self.button = IconButton(self, kind="down", size=18, command=self.toggle,
                                 text=tx("已儲存組合", "Saved comparisons"))
        self.button.pack(side="left", padx=(2, 0))
        self.entry.bind("<ButtonPress-1>", lambda _: self._open_from_key())
        for widget in (self.entry, self.button):
            widget.bind("<Down>", self._open_from_key)
            widget.bind("<Escape>", lambda _: self.close())
        self.bind("<Destroy>", self._destroy, add=True)

    def set_values(self, values):
        self.values = tuple(values)
        if self.popup and self.popup.winfo_exists():
            self._render()

    def _install_tag(self, widget):
        tags = widget.bindtags()
        if self.tag not in tags:
            widget.bindtags((self.tag, *tags))
        for child in widget.winfo_children():
            self._install_tag(child)

    def _outside(self, event):
        if not self.popup:
            return
        if event.widget in (self.entry, self.button) or str(event.widget).startswith(str(self.popup)):
            return
        self.close()

    def _open_from_key(self, _event=None):
        self.toggle()
        return "break"

    def toggle(self):
        if self.popup and self.popup.winfo_exists():
            self.close()
            return None
        if hasattr(self.root, "feedstock_calendars"):
            self.root.feedstock_calendars.close()
        self.popup = tk.Toplevel(self)
        self.popup.withdraw()
        self.popup.overrideredirect(True)
        self.popup.transient(self.root)
        self.popup.configure(background=theme.BORDER)
        self.popup.bind("<Escape>", lambda _: self.close())
        self.viewport = tk.Canvas(self.popup, background=theme.WHITE, highlightthickness=0, borderwidth=0)
        self.bar = ttk.Scrollbar(self.popup, command=self.viewport.yview)
        self.viewport.configure(yscrollcommand=self.bar.set)
        self.viewport.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        self.body = tk.Frame(self.viewport, background=theme.WHITE)
        self.body_window = self.viewport.create_window(0, 0, anchor="nw", window=self.body)
        self.body.bind("<Configure>", lambda _: self.viewport.configure(scrollregion=self.viewport.bbox("all")))
        self.viewport.bind("<Configure>", lambda e: self.viewport.itemconfigure(self.body_window, width=e.width))
        self.popup.bind("<MouseWheel>", self._wheel)
        self.popup.bind("<Button-4>", self._wheel)
        self.popup.bind("<Button-5>", self._wheel)
        self._render()
        self._install_tag(self.root)
        self.popup.deiconify()
        selected = self.rows.get(self.variable.get()) or next(iter(self.rows.values()), None)
        if selected:
            selected[0].focus_set()
        return self.popup

    def _wheel(self, event):
        self.viewport.yview_scroll(-1 if event.delta > 0 or event.num == 4 else 1, "units")
        return "break"

    def _render(self):
        for child in self.body.winfo_children():
            child.destroy()
        self.rows.clear()
        font = tkfont.Font(root=self, font=theme.font(self, "", 10))
        label_width = min(pixels(self, 500), max(pixels(self, 210),
                                               max((font.measure(name) for name in self.values), default=0)))
        width = min(self.root.winfo_screenwidth() - pixels(self, 24),
                    max(self.winfo_width(), label_width + pixels(self, 60)))
        for name in self.values:
            row = tk.Frame(self.body, background=theme.WHITE)
            row.pack(fill="x")
            label = tk.Button(row, text=name, command=lambda value=name: self.choose(value),
                              font=theme.font(self, "", 10), background=theme.WHITE, foreground=theme.INK,
                              activebackground=theme.SELECTION, activeforeground=theme.INK,
                              anchor="w", justify="left", wraplength=width-pixels(self, 65),
                              borderwidth=0, highlightthickness=0, padx=10, pady=7, cursor="hand2")
            delete = remove_button(row, lambda value=name: self.remove(value))
            delete.pack(side="right", padx=(2, 5))
            label.pack(side="left", fill="x", expand=True)
            self.rows[name] = label, delete
            label.bind("<Delete>", lambda _, value=name: self._remove_from_key(value))
            label.bind("<Down>", lambda _, value=name: self._focus(value, 1))
            label.bind("<Up>", lambda _, value=name: self._focus(value, -1))
            if self.variable.get() == name:
                label.configure(background=theme.SELECTION)
        if not self.values:
            tk.Label(self.body, text=self.tx("尚無儲存組合", "No saved comparisons"), padx=12, pady=12,
                     font=theme.font(self, "", 10), background=theme.WHITE, foreground=theme.MUTED).pack(fill="x")
        self.popup.update_idletasks()
        desired = self.body.winfo_reqheight()+2
        x = min(self.winfo_rootx(), self.root.winfo_screenwidth()-width-pixels(self, 8))
        below = self.winfo_rooty()+self.winfo_height()
        room_below = self.root.winfo_screenheight()-below-pixels(self, 12)
        room_above = self.winfo_rooty()-pixels(self, 12)
        room = max(room_below, room_above)
        height = max(pixels(self, 30), min(desired, pixels(self, 320), room))
        y = below if room_below >= height else self.winfo_rooty()-height
        if desired > height:
            self.bar.pack(side="right", fill="y")
        else:
            self.bar.pack_forget()
        self.popup.geometry(f"{width}x{height}+{max(0,x)}+{max(0,y)}")
        self.viewport.configure(scrollregion=self.viewport.bbox("all"))
        self._install_tag(self.popup)

    def _remove_from_key(self, name):
        self.remove(name)
        return "break"

    def _focus(self, name, offset):
        names = list(self.rows)
        if names:
            selected = names[(names.index(name)+offset) % len(names)]
            label = self.rows[selected][0]
            label.focus_set()
            self.viewport.yview_moveto(max(0, label.master.winfo_y()) / max(1, self.body.winfo_height()))
        return "break"

    def choose(self, name):
        if name not in self.values:
            return
        self.variable.set(name)
        self.close()
        self.command()

    def close(self):
        popup, self.popup = self.popup, None
        self.rows.clear()
        if popup and popup.winfo_exists():
            popup.destroy()
        if popup and self.entry.winfo_exists() and self.entry.winfo_ismapped():
            self.entry.focus_set()

    def _destroy(self, event):
        if event.widget is self:
            if self.popup and self.popup.winfo_exists():
                self.popup.destroy()
            self.root.unbind_class(self.tag, "<ButtonPress-1>")
