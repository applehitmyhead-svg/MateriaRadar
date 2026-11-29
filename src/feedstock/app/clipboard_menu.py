"""Context menu for copying contact values in the supplier views."""
import tkinter as tk

from .i18n import tr


def bind_copy_menu(widget, values):
    """Build the menu for the clicked value, independently of the current selection."""
    menu = tk.Menu(widget, tearoff=False)

    def popup(event):
        items = tuple(dict.fromkeys(value for value in values(event) if value and value != "—"))
        if not items:
            return "break"
        menu.delete(0, "end")

        def copy(value):
            widget.clipboard_clear()
            widget.clipboard_append(value)

        for item in items:
            label = tr("複製") if len(items) == 1 else f"{tr('複製')} {item}"
            menu.add_command(label=label, command=lambda value=item: copy(value))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    widget.bind("<Button-3>", popup)
    if widget.tk.call("tk", "windowingsystem") == "aqua":
        widget.bind("<Button-2>", popup)
        widget.bind("<Control-Button-1>", popup)
        widget.bind("<Control-ButtonRelease-1>", lambda _e: "break")
