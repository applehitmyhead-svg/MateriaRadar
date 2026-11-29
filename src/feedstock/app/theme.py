"""Live day/night palettes shared by widgets, charts and transparent artwork."""
from __future__ import annotations

import contextlib
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

LIGHT = {
    "NAVY": "#071E2E", "NAVY_ELEVATED": "#10364D",
    "PRIMARY": "#0868C9", "PRIMARY_HOVER": "#0759AC", "PRIMARY_PRESSED": "#054884",
    "TEAL": "#087B74", "TEAL_HOVER": "#08736D", "INK": "#173A4D", "MUTED": "#5B707E",
    "PAPER": "#EEF3F7", "WHITE": "#FFFFFF", "SURFACE": "#F7FAFC", "SURFACE_TINT": "#E7F0F8",
    "BUTTON": "#D9E7F2", "BUTTON_HOVER": "#C4DDF0", "BUTTON_PRESSED": "#AFCFE8",
    "BORDER": "#AAC4D5", "DISABLED": "#E3E9ED", "DISABLED_TEXT": "#90A1AA",
    "SELECTION": "#D8ECF7", "DANGER": "#9D3141", "DANGER_BG": "#F8E1E5",
    "DANGER_HOVER": "#F3CDD4", "ON_ACCENT": "#FFFFFF", "NAV_TEXT": "#DDE7ED",
    "NAV_MUTED": "#A2BAC8", "NAV_ACCENT": "#81D3CA", "HEADER_SUBTITLE": "#C9DDE7",
    "ROW_ALT": "#F3F7F8", "ROW_GAIN": "#FFF6F7", "ROW_LOSS": "#F1FAF9",
    "SPINE": "#DCE5E9", "GRID": "#EAF0F3", "TOOLTIP_BORDER": "#CADADB",
    "STAR": "#CB9418", "STAR_EMPTY": "#6F8895",
    "CHART_ORANGE": "#D38328", "CHART_PURPLE": "#8651A7",
    "PRIMARY_DISABLED": "#A9BDD0", "PRIMARY_DISABLED_TEXT": "#EFF4F7", "PRIMARY_TEXT": "#0868C9",
    "CHART_BLUE": "#0868C9", "ON_TEAL": "#FFFFFF",
}
# Discord-inspired neutral gray surfaces; accents remain recognizable in both modes.
DARK = {
    **LIGHT,
    "NAVY": "#1E1F22", "NAVY_ELEVATED": "#35373C",
    "PRIMARY": "#4752C4", "PRIMARY_HOVER": "#5865F2", "PRIMARY_PRESSED": "#3C45A5",
    "TEAL": "#42CDB0", "TEAL_HOVER": "#269E89", "INK": "#F2F3F5", "MUTED": "#B5BAC1",
    "PAPER": "#2B2D31", "WHITE": "#313338", "SURFACE": "#2F3136", "SURFACE_TINT": "#383A40",
    "BUTTON": "#45474F", "BUTTON_HOVER": "#545762", "BUTTON_PRESSED": "#606474",
    "BORDER": "#626670", "DISABLED": "#3A3C43", "DISABLED_TEXT": "#8C919C",
    "SELECTION": "#434B65", "DANGER": "#FF9BA6", "DANGER_BG": "#49343B",
    "DANGER_HOVER": "#583B43", "NAV_TEXT": "#DBDEE1", "NAV_MUTED": "#A9AEB8",
    "NAV_ACCENT": "#76E2CD", "HEADER_SUBTITLE": "#BCBEC8",
    "ROW_ALT": "#36383E", "ROW_GAIN": "#42323A", "ROW_LOSS": "#293F3B",
    "SPINE": "#626670", "GRID": "#44464E", "TOOLTIP_BORDER": "#737985",
    "STAR": "#F0C76B", "STAR_EMPTY": "#AEB2BA",
    "CHART_ORANGE": "#F0BD76", "CHART_PURPLE": "#C4A5EF",
    "PRIMARY_DISABLED": "#3F4359", "PRIMARY_DISABLED_TEXT": "#A7AABA", "PRIMARY_TEXT": "#A8B4FF",
    "CHART_BLUE": "#98ADFF", "ON_TEAL": "#071E2E",
}
MODE = "light"
NAVY: str = LIGHT["NAVY"]
NAVY_ELEVATED: str = LIGHT["NAVY_ELEVATED"]
PRIMARY: str = LIGHT["PRIMARY"]
PRIMARY_HOVER: str = LIGHT["PRIMARY_HOVER"]
PRIMARY_PRESSED: str = LIGHT["PRIMARY_PRESSED"]
TEAL: str = LIGHT["TEAL"]
TEAL_HOVER: str = LIGHT["TEAL_HOVER"]
INK: str = LIGHT["INK"]
MUTED: str = LIGHT["MUTED"]
PAPER: str = LIGHT["PAPER"]
WHITE: str = LIGHT["WHITE"]
SURFACE: str = LIGHT["SURFACE"]
SURFACE_TINT: str = LIGHT["SURFACE_TINT"]
BUTTON: str = LIGHT["BUTTON"]
BUTTON_HOVER: str = LIGHT["BUTTON_HOVER"]
BUTTON_PRESSED: str = LIGHT["BUTTON_PRESSED"]
BORDER: str = LIGHT["BORDER"]
DISABLED: str = LIGHT["DISABLED"]
DISABLED_TEXT: str = LIGHT["DISABLED_TEXT"]
SELECTION: str = LIGHT["SELECTION"]
DANGER: str = LIGHT["DANGER"]
DANGER_BG: str = LIGHT["DANGER_BG"]
DANGER_HOVER: str = LIGHT["DANGER_HOVER"]
ON_ACCENT: str = LIGHT["ON_ACCENT"]
NAV_TEXT: str = LIGHT["NAV_TEXT"]
NAV_MUTED: str = LIGHT["NAV_MUTED"]
NAV_ACCENT: str = LIGHT["NAV_ACCENT"]
HEADER_SUBTITLE: str = LIGHT["HEADER_SUBTITLE"]
ROW_ALT: str = LIGHT["ROW_ALT"]
ROW_GAIN: str = LIGHT["ROW_GAIN"]
ROW_LOSS: str = LIGHT["ROW_LOSS"]
SPINE: str = LIGHT["SPINE"]
GRID: str = LIGHT["GRID"]
TOOLTIP_BORDER: str = LIGHT["TOOLTIP_BORDER"]
STAR: str = LIGHT["STAR"]
STAR_EMPTY: str = LIGHT["STAR_EMPTY"]
CHART_ORANGE: str = LIGHT["CHART_ORANGE"]
CHART_PURPLE: str = LIGHT["CHART_PURPLE"]
PRIMARY_DISABLED: str = LIGHT["PRIMARY_DISABLED"]
PRIMARY_DISABLED_TEXT: str = LIGHT["PRIMARY_DISABLED_TEXT"]
PRIMARY_TEXT: str = LIGHT["PRIMARY_TEXT"]
CHART_BLUE: str = LIGHT["CHART_BLUE"]
ON_TEAL: str = LIGHT["ON_TEAL"]
CHART_COLORS: tuple[str, ...] = ()

STYLES = (
    ".", "TFrame", "TLabel", "Muted.TLabel", "Card.TFrame", "Card.TLabel", "CardTitle.TLabel",
    "Caption.TLabel", "Value.TLabel", "Panel.TFrame", "Panel.TLabel", "Chart.TFrame",
    "ChartTitle.TLabel", "PageTitle.TLabel", "SectionTitle.TLabel", "TButton", "Primary.TButton",
    "ChartAction.TButton", "Industry.TButton", "IndustryActive.TButton", "DetailTab.TButton",
    "DetailTabActive.TButton", "TMenubutton", "TCombobox", "TEntry", "TRadiobutton",
    "Panel.TRadiobutton", "Card.TRadiobutton", "Comparison.TRadiobutton", "TNotebook",
    "TNotebook.Tab", "Treeview", "Treeview.Heading", "Horizontal.TProgressbar",
    "Large.TCheckbutton", "Calendar.TButton", "Selected.Calendar.TButton", "Calendar.TCombobox",
    "Date.TEntry", "Date.TButton",
)


def palette(mode):
    if mode not in {"light", "dark"}:
        raise ValueError("Unsupported appearance.")
    return dict(DARK if mode == "dark" else LIGHT)


def set_mode(mode):
    global MODE, CHART_COLORS
    values = palette(mode)
    globals().update(values)
    CHART_COLORS = tuple(values[k] for k in ("TEAL", "CHART_BLUE", "CHART_ORANGE", "CHART_PURPLE"))
    MODE = mode


def recolor(value, option, old):
    """Translate a known surface/foreground without touching arbitrary user colors."""
    text = str(value)
    foreground = option in {"foreground", "activeforeground", "disabledforeground", "selectforeground",
                            "insertbackground", "arrowcolor", "fill"}
    if foreground and text.lower() == old["NAVY"].lower():
        return INK
    if foreground and text.lower() == old["ON_ACCENT"].lower():
        return ON_ACCENT
    if option in {"background", "highlightbackground"} and text in {"SystemButtonFace", "#d9d9d9", "#f0f0f0"}:
        return PAPER
    for name, color in old.items():
        if text.lower() == color.lower():
            return globals()[name]
    return text


def widgets(root):
    yield root
    for child in root.winfo_children():
        yield from widgets(child)


def figure_theme(canvas, old):
    """Recolor the existing figure in place, preserving data, zoom and hover state."""
    fig = canvas.figure
    fig.set_facecolor(WHITE)
    for ax in fig.axes:
        ax.set_facecolor(WHITE)
        ax.tick_params(colors=INK)
        for spine in ax.spines.values():
            spine.set_color(SPINE)
        ax.xaxis.label.set_color(INK)
        ax.yaxis.label.set_color(INK)
        ax.title.set_color(INK)
        ax.xaxis.get_offset_text().set_color(INK)
        ax.yaxis.get_offset_text().set_color(INK)
        for line in ax.get_xgridlines() + ax.get_ygridlines():
            line.set_color(GRID)
        for line in ax.lines:
            old_lines = [old[k] for k in ("TEAL", "CHART_BLUE", "CHART_ORANGE", "CHART_PURPLE")]
            color = line.get_color()
            line.set_color(CHART_COLORS[old_lines.index(color)] if color in old_lines else
                           recolor(color, "foreground", old))
        for text in ax.texts:
            text.set_color(INK)
            if patch := text.get_bbox_patch():
                patch.set_facecolor(WHITE)
                patch.set_edgecolor(TOOLTIP_BORDER)
    canvas.draw_idle()


def apply(root, mode):
    """Refresh styles, live widgets and shared images without recreating the UI."""
    old = palette(getattr(root, "feedstock_theme", MODE))
    set_mode(mode)
    root.feedstock_theme = mode
    live = list(widgets(root))
    style = ttk.Style(root)
    names = set(STYLES)
    for widget in live:
        if isinstance(widget, ttk.Widget):
            with contextlib.suppress(tk.TclError):
                names.add(str(widget.cget("style") or widget.winfo_class()))
    for name in names:
        options = style.configure(name) or {}
        colors = {key: recolor(value, key, old) for key, value in options.items()
                  if "color" in key or key in {"background", "foreground", "fieldbackground",
                                             "troughcolor", "lightcolor", "darkcolor"}}
        if colors:
            style.configure(name, **colors)
        for key, specs in style.map(name).items():
            if "color" in key or key in {"background", "foreground", "fieldbackground"}:
                style.map(name, **{key: [(*spec[:-1], recolor(spec[-1], key, old)) for spec in specs]})
    style.configure("Treeview", bordercolor=WHITE, lightcolor=WHITE, darkcolor=WHITE)
    style.configure(".", background=PAPER, foreground=INK, fieldbackground=WHITE,
                    selectbackground=SELECTION, selectforeground=INK)
    for name in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(name, background=BUTTON, troughcolor=PAPER, arrowcolor=INK,
                        bordercolor=PAPER, lightcolor=BUTTON, darkcolor=BUTTON)
        style.map(name, background=[("active", BUTTON_HOVER)])
    for name in ("TRadiobutton", "Panel.TRadiobutton", "Card.TRadiobutton", "Comparison.TRadiobutton"):
        style.map(name, foreground=[("disabled", DISABLED_TEXT), ("selected", PRIMARY_TEXT)])
    for name in ("IndustryActive.TButton", "DetailTabActive.TButton"):
        style.configure(name, foreground=ON_TEAL)
        style.map(name, foreground=[("pressed", ON_TEAL), ("active", ON_TEAL)])
    for key, value in {"background": WHITE, "foreground": INK,
                       "selectBackground": SELECTION, "selectForeground": INK}.items():
        root.option_add(f"*TCombobox*Listbox.{key}", value)
    for widget in live:
        if not isinstance(widget, ttk.Widget):
            options = widget.keys()
            colors = {}
            for key in ("background", "foreground", "activebackground", "activeforeground",
                        "disabledforeground", "highlightbackground", "highlightcolor",
                        "selectbackground", "selectforeground", "insertbackground"):
                if key in options:
                    colors[key] = recolor(widget.cget(key), key, old)
            if colors:
                with contextlib.suppress(tk.TclError):
                    widget.configure(**colors)
        if isinstance(widget, ttk.Treeview):
            for tag in widget.tk.splitlist(widget.tk.call(widget._w, "tag", "names")):
                options = widget.tag_configure(tag)
                widget.tag_configure(tag, **{key: recolor(value, key, old)
                    for key, value in options.items() if key in {"foreground", "background"} and value})
        if isinstance(widget, tk.Canvas):
            for item in widget.find_all():
                for key in ("fill", "outline"):
                    with contextlib.suppress(tk.TclError):
                        value = widget.itemcget(item, key)
                        if value:
                            widget.itemconfigure(item, **{key: recolor(value, "foreground", old)})
    for widget in reversed(live):
        if hasattr(widget, "refresh_theme"):
            widget.refresh_theme(old)
    from .icons import raster
    for attribute, kind in (("feedstock_switch_images", "switch"),
                            ("feedstock_checkbox_images", "checkbox"),
                            ("feedstock_radio_images", "radio")):
        for key, picture in getattr(root, attribute, {}).items():
            if isinstance(key, tuple):
                selected, state = key
            else:
                selected, state = key.endswith("on"), "disabled" if key.startswith("disabled") else "active" if key.startswith("active") else "normal"
            bitmap = raster(kind, (picture.width(), picture.height()), selected=selected, state=state)
            picture.paste(bitmap)
            picture.raster = bitmap
    for (kind, state), picture in getattr(root, "feedstock_job_images", {}).items():
        color = MUTED if state == "disabled" else DANGER if kind == "stop" else INK
        bitmap = raster(kind, (picture.width(), picture.height()), color=color)
        picture.paste(bitmap)
        picture.raster = bitmap
    for canvas in list(getattr(root, "feedstock_charts", ())):
        with contextlib.suppress(tk.TclError):
            if canvas.get_tk_widget().winfo_exists():
                figure_theme(canvas, old)




FONT_SCALES = {"small": 0.9, "medium": 1.0, "large": 1.15}
ROW_HEIGHTS = {"Treeview": 39, "Compact.Treeview": 30, "Picker.Treeview": 56,
               "Commodity.Treeview": 58, "Ranking.Treeview": 26}


def font_points(points: int, level: str) -> int:
    if level not in FONT_SCALES:
        raise ValueError("Unsupported font size.")
    size = max(1, round(abs(points) * FONT_SCALES[level]))
    return -size if points < 0 else size


def initialize_fonts(root, level: str) -> None:
    if level not in FONT_SCALES:
        raise ValueError("Unsupported font size.")
    root.feedstock_font_size = level
    root.feedstock_named_fonts = {}
    root.feedstock_font_bases = {}
    root.feedstock_system_fonts = {}
    for name in tkfont.names(root):
        if name.startswith("Tk"):
            picture = tkfont.nametofont(name, root=root)
            base = picture.actual()
            root.feedstock_system_fonts[name] = picture
            root.feedstock_font_bases[name] = base
            picture.configure(size=font_points(base["size"], level))


def font(master, family: str, size: int, *options):
    root = master._root()
    if not hasattr(root, "feedstock_named_fonts"):
        initialize_fonts(root, "medium")
    # Use the selected language's glyph coverage for all UI text, including
    # controls that formerly requested a Latin-only font.
    family = getattr(root, "feedstock_ui_font", None) or family
    base = {"family": family or root.feedstock_font_bases["TkDefaultFont"]["family"], "size": size,
            "weight": "bold" if "bold" in options else "normal",
            "slant": "italic" if "italic" in options else "roman",
            "underline": "underline" in options, "overstrike": "overstrike" in options}
    key = tuple(base.items())
    if key not in root.feedstock_named_fonts:
        picture = tkfont.Font(root=root, **{**base, "size": font_points(size, root.feedstock_font_size)})
        root.feedstock_named_fonts[key] = picture
        root.feedstock_font_bases[picture.name] = base
    return root.feedstock_named_fonts[key]


def bold_font(master, definition):
    root = master._root()
    base = getattr(root, "feedstock_font_bases", {}).get(str(definition))
    if base is None:
        base = tkfont.Font(root=root, font=definition).actual()
    return font(master, base["family"], base["size"], "bold",
                *("italic",) if base["slant"] == "italic" else ())


def figure_fonts(canvas):
    from matplotlib.text import Text

    level = getattr(canvas.get_tk_widget()._root(), "feedstock_font_size", "medium")
    for text in canvas.figure.findobj(Text):
        if not hasattr(text, "feedstock_base_font_size"):
            text.feedstock_base_font_size = text.get_fontsize()
        text.set_fontsize(text.feedstock_base_font_size * FONT_SCALES[level])
    canvas.draw_idle()


def apply_font_size(root, level: str):
    if level not in FONT_SCALES:
        raise ValueError("Unsupported font size.")
    if not hasattr(root, "feedstock_named_fonts"):
        initialize_fonts(root, level)
    root.feedstock_font_size = level
    for name, picture in root.feedstock_system_fonts.items():
        picture.configure(size=font_points(root.feedstock_font_bases[name]["size"], level))
    for picture in root.feedstock_named_fonts.values():
        picture.configure(size=font_points(root.feedstock_font_bases[picture.name]["size"], level))
    style = ttk.Style(root)
    heights = dict(ROW_HEIGHTS)
    if "Sources.Treeview" in style.theme_names() or style.lookup("Sources.Treeview", "rowheight"):
        if not hasattr(root, "feedstock_source_row_height"):
            root.feedstock_source_row_height = int(style.lookup("Sources.Treeview", "rowheight"))
        heights["Sources.Treeview"] = root.feedstock_source_row_height
    for name, height in heights.items():
        style.configure(name, rowheight=max(18, round(height * FONT_SCALES[level])))
    for canvas in list(getattr(root, "feedstock_charts", ())):
        with contextlib.suppress(tk.TclError):
            if canvas.get_tk_widget().winfo_exists():
                figure_fonts(canvas)
    # Let the normal Tk event loop redraw; never re-enter it while a dialog is destroyed.

set_mode("light")
