"""Industry movers and an in-page comparison picker, separate from price search."""
from __future__ import annotations

import tkinter as tk
from datetime import date
from decimal import Decimal
from math import cos, pi, sin
from tkinter import ttk

from .. import catalogs, market
from .i18n import tr
from .theme import DANGER, MUTED, SELECTION, TEAL

FREQUENCIES = {"daily": ("日報價", "Daily quotes"), "M": ("月報價", "Monthly quotes"),
               "I": ("旬報價", "Ten-day quotes"), "W": ("週報價", "Weekly quotes"),
               "Q": ("季報價", "Quarterly quotes")}
INDUSTRY_TABS_EN = ("Petrochemicals", "Oleochemicals", "Coal chemicals", "Fertilizers",
                    "Chlor-alkali", "Battery / solar", "Inorganics")


def industry_options(tx) -> dict[str, str]:
    return {tx("全部產業", "All industries"): "",
            **{tr(catalogs.book(k).label): k for k in market.INDUSTRY_ORDER}}


def quote_name(q, language) -> str:
    return q.series.english if language == "en" else q.series.name


def series_label(q, language) -> str:
    """Disambiguate identical product names by market, type and source."""
    return " · ".join((quote_name(q, language), market.label(market.REGIONS, q.series.region, language),
                       market.label(market.QUOTE_TYPES, q.series.quote_type, language),
                       market.label(market.SOURCE_NAMES, q.source, language)))


def number(value: Decimal | None) -> str:
    return "—" if value is None else f"{value:,.4f}".rstrip("0").rstrip(".")


def display_unit(unit: str) -> str:
    """Use Taiwan's UI currency label without changing the stored quote unit."""
    return "NTD" + unit[3:] if unit.startswith("TWD") else unit


def star_images(master) -> tuple[tk.PhotoImage, tk.PhotoImage]:
    """Large, transparent vector-shaped stars; independent of installed symbol fonts."""
    points = [(12 + (11 if i % 2 == 0 else 4.7) * cos(-pi / 2 + i * pi / 5),
               12 + (11 if i % 2 == 0 else 4.7) * sin(-pi / 2 + i * pi / 5)) for i in range(10)]
    images = []
    for filled in (False, True):
        im = tk.PhotoImage(master=master, width=24, height=24)
        for y in range(24):
            for x in range(24):
                inside, distance = False, float("inf")
                for a, b in zip(points, points[1:] + points[:1], strict=True):
                    if (a[1] > y + .5) != (b[1] > y + .5) and x + .5 < (b[0] - a[0]) * (y + .5 - a[1]) / (b[1] - a[1]) + a[0]:
                        inside = not inside
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    t = max(0, min(1, ((x + .5 - a[0]) * dx + (y + .5 - a[1]) * dy) / (dx * dx + dy * dy)))
                    distance = min(distance, (x + .5 - a[0] - t * dx) ** 2 + (y + .5 - a[1] - t * dy) ** 2)
                if inside and (filled or distance < 1.8):
                    im.put("#CB9418" if filled else "#6F8895", (x, y))
        images.append(im)
    return tuple(images)


class Rankings(ttk.Frame):
    def __init__(self, parent, tx, language, open_quote):
        super().__init__(parent)
        self.tx, self.language, self.open_quote = tx, language, open_quote
        self.quotes = []
        self.industry = "petrochem"
        self.groups = {}
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Label(toolbar, text=tx("報價頻率", "Quote frequency")).pack(side="left", padx=(0, 8))
        self.frequency = tk.StringVar(value="daily")
        self.primary_frequencies = {}
        for key in ("daily", "M"):
            button = ttk.Button(toolbar, text=tx(*FREQUENCIES[key]),
                                command=lambda k=key: self.set_frequency(k))
            button.pack(side="left", padx=(0, 6))
            self.primary_frequencies[key] = button
        self.other_label = tk.StringVar(value=tx("其他頻率 ▾", "Other frequencies ▾"))
        self.other_button = ttk.Menubutton(toolbar, textvariable=self.other_label)
        self.other_menu = tk.Menu(self.other_button, tearoff=False)
        self.other_button.configure(menu=self.other_menu)
        ttk.Label(toolbar, text=tx("原幣最新價 vs. 上次報價 · 點選產品查看詳情",
                                  "Latest vs. previous native quote · Click a product for details"),
                  style="Muted.TLabel").pack(side="right")
        industries = ttk.Frame(self)
        industries.pack(fill="x", pady=(0, 14))
        self.buttons = {}
        for i, key in enumerate(market.INDUSTRY_ORDER):
            industries.columnconfigure(i, weight=1, uniform="industry")
            button = ttk.Button(industries, command=lambda k=key: self.choose(k))
            button.grid(row=0, column=i, sticky="ew", padx=(0, 5), pady=4)
            self.buttons[key] = button
        self.heading = tk.StringVar()
        ttk.Label(self, textvariable=self.heading, style="SectionTitle.TLabel").pack(anchor="w")
        lists = ttk.Frame(self)
        lists.pack(fill="both", expand=True, pady=(12, 0))
        lists.rowconfigure(0, weight=1)
        self.tables, self.empty_notes = [], []
        for i, title in enumerate((tx("上漲前十", "Top 10 gainers"), tx("下跌前十", "Top 10 decliners"))):
            frame = ttk.Frame(lists, style="Card.TFrame", padding=12)
            lists.columnconfigure(i, weight=1, uniform="ranking")
            frame.grid(row=0, column=i, sticky="nsew", padx=(0, 12 if i == 0 else 0))
            ttk.Label(frame, text=title, style="CardTitle.TLabel").pack(anchor="w", pady=(0, 10))
            body = ttk.Frame(frame, style="Card.TFrame")
            body.pack(fill="both", expand=True)
            columns = (("rank", "#", "#", 28), ("name", "產品", "Product", 160),
                       ("change", "漲跌", "Change", 78), ("price", "價格", "Price", 75),
                       ("unit", "單位", "Unit", 85), ("date", "報價日", "Quote date", 100))
            table = ttk.Treeview(body, columns=[c[0] for c in columns], show="headings",
                                 height=10, selectmode="browse", style="Ranking.Treeview")
            for key, zh, en, width in columns:
                table.heading(key, text=tx(zh, en))
                table.column(key, width=width, minwidth=100 if key == "name" else width, stretch=key == "name",
                             anchor="e" if key == "price" else "center" if key == "change" else "w")
            xbar = ttk.Scrollbar(body, orient="horizontal", command=table.xview)
            ybar = ttk.Scrollbar(body, command=table.yview)
            table.configure(xscrollcommand=xbar.set, yscrollcommand=ybar.set)
            ybar.pack(side="right", fill="y")
            xbar.pack(side="bottom", fill="x")
            table.pack(fill="both", expand=True)
            table.tag_configure("gain", foreground=DANGER, background="#FFF6F7")
            table.tag_configure("loss", foreground=TEAL, background="#F1FAF9")
            table.bind("<ButtonRelease-1>", lambda e, t=table: self._open(e, t))
            note = tk.StringVar()
            ttk.Label(frame, textvariable=note, style="Card.TLabel", wraplength=420).pack(anchor="w", pady=(10, 0))
            self.tables.append(table)
            self.empty_notes.append(note)
        self.update_quotes([])

    def update_quotes(self, quotes):
        self.quotes = quotes
        self.today = date.today()
        self.groups = market.rankings(quotes, self.frequency.get(), today=self.today)
        counts = market.rankings(quotes, self.frequency.get(), limit=max(10, len(quotes)), today=self.today)
        self.counts = counts
        for i, button in enumerate(self.buttons.values()):
            button.configure(text=self.tx(catalogs.book(market.INDUSTRY_ORDER[i]).label, INDUSTRY_TABS_EN[i]))
        self.choose(self.industry)

    def set_frequency(self, frequency):
        self.frequency.set(frequency)
        self.update_quotes(self.quotes)

    def choose(self, industry):
        self.industry = industry
        available = market.ranking_frequencies(self.quotes, industry)
        other = [key for key in ("I", "W", "Q") if key in available]
        self.other_menu.delete(0, "end")
        for key in other:
            self.other_menu.add_command(label=self.tx(*FREQUENCIES[key]),
                                        command=lambda k=key: self.set_frequency(k))
        if other:
            self.other_button.pack(side="left", padx=(0, 6))
        else:
            self.other_button.pack_forget()
        selected = self.frequency.get()
        if selected not in ("daily", "M") and selected not in other:
            self.set_frequency("daily")
            return
        for key, button in self.primary_frequencies.items():
            button.configure(style="IndustryActive.TButton" if key == selected else "Industry.TButton")
        self.other_label.set(self.tx(*FREQUENCIES[selected]) + " ▾" if selected in other
                             else self.tx("其他頻率 ▾", "Other frequencies ▾"))
        gains, losses = self.counts[industry]
        period = self.tx(" · 近兩個月", " · Past two months") if selected == "M" else ""
        self.heading.set(tr(catalogs.book(industry).label) + " · " + self.tx(*FREQUENCIES[selected]) + period + self.tx(
            f" · 上漲 {len(gains)} / 下跌 {len(losses)}", f" · {len(gains)} gainers / {len(losses)} decliners"))
        for key, button in self.buttons.items():
            button.configure(style="IndustryActive.TButton" if key == industry else "Industry.TButton")
        for i, (table, quotes) in enumerate(zip(self.tables, self.groups.get(industry, ([], [])), strict=True)):
            table.delete(*table.get_children())
            for n, q in enumerate(quotes, 1):
                p = q.latest
                table.insert("", "end", iid=q.series.key, values=(n, quote_name(q, self.language),
                    f"{q.change_pct:+.2f}%", number(p.value), display_unit(p.unit),
                    p.day if selected == "M" else p.display_day),
                    tags=("gain" if i == 0 else "loss",))
            if selected == "M":
                cutoff = market.monthly_ranking_cutoff(self.today).isoformat()
                note = self.tx(f"僅列 {cutoff} 起的月報價；以最後兩筆同口徑原幣報價計算。",
                               f"Monthly quotes dated {cutoff} or later; changes use the last two comparable native quotes.")
                if not quotes:
                    note = self.tx("近兩個月沒有可比較的上漲月報價。" if i == 0 else "近兩個月沒有可比較的下跌月報價。",
                                   "No comparable monthly gainers in the past two months." if i == 0 else
                                   "No comparable monthly decliners in the past two months.")
            else:
                note = self.tx("本頻率目前沒有可比較的上漲報價。" if i == 0 else "本頻率目前沒有可比較的下跌報價。",
                               "No comparable gainers at this frequency." if i == 0 else "No comparable decliners at this frequency.")
                if quotes:
                    note = self.tx("以各產品最後兩筆同口徑報價計算；報價日期可能不同。",
                                   "Changes use each product's last two comparable quotes; dates may differ.")
            self.empty_notes[i].set(note)

    def _open(self, event, table):
        key = table.identify_row(event.y)
        if key:
            self.open_quote(key)


class ComparisonPicker(ttk.Frame):
    def __init__(self, parent, tx, language, toggle):
        super().__init__(parent, padding=(0, 0, 14, 0))
        self.tx, self.language, self.toggle = tx, language, toggle
        self.quotes, self.selected, self.favorites = [], [], set()
        self.by_key = {}
        ttk.Label(self, text=tx("選擇比較商品", "Choose commodities"), font=("Arial", 14, "bold")).pack(anchor="w")
        self.search = tk.StringVar()
        self.entry = ttk.Entry(self, textvariable=self.search)
        self.entry.pack(fill="x", ipady=5, pady=(10, 4))
        ttk.Label(self, text=tx("搜尋名稱、品項、地區或來源", "Search names, items, markets or sources"), style="Muted.TLabel").pack(anchor="w")
        self.industry_map = industry_options(tx)
        self.industry = tk.StringVar(value=next(iter(self.industry_map)))
        combo = ttk.Combobox(self, textvariable=self.industry, values=list(self.industry_map), state="readonly")
        combo.pack(fill="x", pady=(10, 4))
        combo.bind("<<ComboboxSelected>>", self.fill)
        self.only_favorites = tk.BooleanVar()
        self.favorites_check = ttk.Checkbutton(
            self, text=tx("顯示收藏", "Show favorites"),
            variable=self.only_favorites, command=self.fill, style="Large.TCheckbutton", cursor="hand2",
        )
        self.favorites_check.pack(anchor="w")
        self.count = tk.StringVar()
        ttk.Label(self, textvariable=self.count, style="Muted.TLabel").pack(anchor="w", pady=8)
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(frame, columns=("name",), show="tree headings", selectmode="browse", style="Picker.Treeview")
        for key, title, width in (("#0", tx("選取", "Add"), 40), ("name", tx("商品與報價", "Commodity & quote"), 285)):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=160 if key == "name" else width, stretch=key == "name")
        ybar = ttk.Scrollbar(frame, command=self.table.yview)
        xbar = ttk.Scrollbar(frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        ybar.pack(side="right", fill="y")
        xbar.pack(side="bottom", fill="x")
        self.table.pack(fill="both", expand=True)
        self.table.tag_configure("chosen", foreground=TEAL, background=SELECTION)
        self.table.tag_configure("empty", foreground=MUTED)
        self.table.bind("<ButtonRelease-1>", self._toggle)
        self.table.bind("<space>", self._toggle)
        self.preview = tk.StringVar(value=tx("游標指向商品，可查看完整名稱與來源。", "Point at an item to see its full name and source."))
        self.table.bind("<Motion>", self._preview)
        self.search.trace_add("write", self.fill)
        ttk.Label(self, text=tx("點選一列加入或移除，最多四項。", "Click a row to add or remove, up to four."),
                  style="Muted.TLabel", wraplength=320).pack(anchor="w", pady=(10, 0))
        ttk.Label(self, textvariable=self.preview, style="Muted.TLabel", wraplength=320).pack(anchor="w", pady=(6, 0))

    def update_quotes(self, quotes, selected, favorites):
        self.quotes, self.selected, self.favorites = quotes, selected, set(favorites)
        self.by_key = {q.series.key: q for q in quotes}
        self.fill()

    def fill(self, *_):
        rows = market.filter_quotes(self.quotes, search=self.search.get(),
            industry=self.industry_map.get(self.industry.get(), ""),
            favorites=self.favorites if self.only_favorites.get() else None)
        rows.sort(key=lambda q: (q.series.key not in self.selected, q.latest is None, quote_name(q, self.language)))
        scroll = self.table.yview()
        self.table.delete(*self.table.get_children())
        for q in rows:
            p, chosen = q.latest, q.series.key in self.selected
            info = (f"{number(p.value)} {display_unit(p.unit)} · {p.display_day}" if p else
                    market.label(market.STATES, q.state, self.language))
            self.table.insert("", "end", iid=q.series.key, text="✓" if chosen else "+",
                values=(quote_name(q, self.language) + "\n" + info,),
                tags=("chosen" if chosen else "empty" if not p else "available",))
        if scroll:
            self.table.yview_moveto(scroll[0])
        self.count.set(self.tx(f"{len(rows)} 項商品 · 已選 {len(self.selected)}/4", f"{len(rows)} commodities · {len(self.selected)}/4 selected"))

    def _toggle(self, event):
        key = self.table.identify_row(event.y) if event.keysym != "space" else next(iter(self.table.selection()), "")
        if key:
            self.toggle(key)
        return "break"

    def _preview(self, event):
        q = self.by_key.get(self.table.identify_row(event.y))
        if q:
            self.preview.set(series_label(q, self.language) + "\n" +
                             market.label(market.STATES, q.state, self.language) + " · " + q.series.frequency)
