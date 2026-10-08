"""Industry movers and an in-page comparison picker, separate from price search."""
from __future__ import annotations

import tkinter as tk
from datetime import date
from decimal import Decimal
from tkinter import ttk

from .. import catalogs, market, market_periods
from .i18n import tr
from .icons import photo
from .theme import DANGER, MUTED, SELECTION, TEAL

FREQUENCIES = {"daily": ("日報價", "Daily quotes"), "W": ("週報價", "Weekly quotes"),
               "M": ("月報價", "Monthly quotes")}
INDUSTRY_TABS_EN = ("Petrochemicals", "Oleochemicals", "Coal chemicals", "Fertilizers",
                    "Chlor-alkali", "Battery / solar", "Inorganics")


def industry_options(tx) -> dict[str, str]:
    return {tx("全部產業", "All industries"): "",
            **{tr(catalogs.book(k).label): k for k in market.INDUSTRY_ORDER}}


def quote_name(q, language) -> str:
    return q.series.names.english if language == "en" else q.series.names.chinese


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
    return tuple(photo(master, "star", "#CB9418" if selected else "#6F8895", size=22, selected=selected)
                 for selected in (False, True))


class Rankings(ttk.Frame):
    def __init__(self, parent, tx, language, open_quote):
        super().__init__(parent)
        self.tx, self.language, self.open_quote = tx, language, open_quote
        self.quotes = []
        self.averages = {"W": [], "M": []}
        self.industry = "petrochem"
        self.groups = {}
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 10))
        ttk.Label(toolbar, text=tx("報價頻率", "Quote frequency")).pack(side="left", padx=(0, 8))
        self.frequency = tk.StringVar(value="daily")
        self.primary_frequencies = {}
        for key in ("daily", "W", "M"):
            button = ttk.Button(toolbar, text=tx(*FREQUENCIES[key]),
                                command=lambda k=key: self.set_frequency(k))
            button.pack(side="left", padx=(0, 6))
            self.primary_frequencies[key] = button
        self.method = tk.StringVar()
        ttk.Label(toolbar, textvariable=self.method, style="Muted.TLabel").pack(side="right")
        industries = ttk.Frame(self)
        industries.pack(fill="x", pady=(0, 14))
        self.buttons = {}
        for i, key in enumerate(market.INDUSTRY_ORDER):
            industries.columnconfigure(i, weight=1, uniform="industry")
            button = ttk.Button(industries, command=lambda k=key: self.choose(k))
            button.grid(row=0, column=i, sticky="ew", padx=(0, 5), pady=4)
            self.buttons[key] = button
        self.heading = tk.StringVar()
        self.heading_label = ttk.Label(self, textvariable=self.heading, style="SectionTitle.TLabel")
        self.heading_label.pack(anchor="w")
        self.period_heading = tk.StringVar()
        self.period_label = ttk.Label(self, textvariable=self.period_heading, style="Muted.TLabel")
        lists = ttk.Frame(self)
        lists.pack(fill="both", expand=True, pady=(12, 0))
        self.lists = lists
        for axis in range(2):
            lists.rowconfigure(axis, weight=1, uniform="ranking-row")
            lists.columnconfigure(axis, weight=1, uniform="ranking-column")
        self.tables, self.empty_notes, self.list_titles, self.list_frames = [], [], [], []
        for i, title in enumerate((tx("上漲榜單", "Gainers"), tx("下跌榜單", "Decliners"),
                                   tx("持平報價", "Unchanged prices"), tx("前期報價（前日）", "Previous daily prices"))):
            frame = ttk.Frame(lists, style="Card.TFrame", padding=12)
            frame.grid(row=i // 2, column=i % 2, sticky="nsew",
                       padx=(0, 6) if i % 2 == 0 else (6, 0), pady=(0, 6) if i < 2 else (6, 0))
            self.list_frames.append(frame)
            label = ttk.Label(frame, text=title, style="CardTitle.TLabel")
            label.pack(anchor="w", pady=(0, 10))
            self.list_titles.append(label)
            body = ttk.Frame(frame, style="Card.TFrame")
            body.pack(fill="both", expand=True)
            columns = (("rank", "#", "#", 28), ("name", "產品", "Product", 160),
                       ("change", "漲跌", "Change", 78), ("price", "價格", "Price", 75),
                       ("unit", "單位", "Unit", 85), ("date", "報價日", "Quote date", 100))
            table = ttk.Treeview(body, columns=[c[0] for c in columns], show="headings",
                                 height=5, selectmode="browse", style="Ranking.Treeview")
            if i == 3:
                table.configure(displaycolumns=("rank", "name", "price", "unit", "date"))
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
            table.tag_configure("flat", foreground=MUTED, background="#F3F7F8")
            table.bind("<ButtonRelease-1>", lambda e, t=table: self._open(e, t))
            note = tk.StringVar()
            note_label = ttk.Label(frame, textvariable=note, style="Card.TLabel", wraplength=420)
            note_label.pack(side="bottom", fill="x", anchor="w", pady=(8, 0), before=body)
            frame.bind("<Configure>", lambda event, label=note_label:
                       label.configure(wraplength=max(100, event.width - 24)))
            self.tables.append(table)
            self.empty_notes.append(note)
        self.update_quotes([])

    def update_quotes(self, quotes, averages=None):
        self.quotes = quotes
        self.today = date.today()
        if averages is not None:
            self.averages = averages
        selected = self.frequency.get()
        if selected == "daily":
            movers = market.rankings(quotes, today=self.today)
            candidates = market.ranking_candidates(quotes, today=self.today)
            self.groups = {key: (*rows, [q for q in candidates[key] if q.change_pct == 0])
                           for key, rows in movers.items()}
        else:
            self.groups = market_periods.groups(self.averages.get(selected, []))
        for _gains, _losses, others in self.groups.values():
            others.sort(key=lambda q: quote_name(q, self.language))
        for i, button in enumerate(self.buttons.values()):
            button.configure(text=self.tx(catalogs.book(market.INDUSTRY_ORDER[i]).label, INDUSTRY_TABS_EN[i]))
        self.choose(self.industry)

    def set_frequency(self, frequency):
        self.frequency.set(frequency)
        self.update_quotes(self.quotes)

    def choose(self, industry):
        self.industry = industry
        selected = self.frequency.get()
        if selected not in FREQUENCIES:
            self.set_frequency("daily")
            return
        for key, button in self.primary_frequencies.items():
            button.configure(style="IndustryActive.TButton" if key == selected else "Industry.TButton")
        gains, losses, unchanged = self.groups[industry]
        current, previous = market_periods.completed_periods(selected, self.today) if selected != "daily" else (None, None)
        period = self.tx(" · 近三天", " · Past three days") if selected == "daily" else " · " + current.label
        self.method.set(self.tx("價格與前一實際報價日比較", "Price vs. previous actual quote") if selected == "daily" else
                        self.tx("期間平均價與前一期平均價比較", "Period average vs. previous period"))
        self.list_titles[2].configure(text=self.tx("持平報價", "Unchanged prices") if selected == "daily" else
                                      self.tx("持平與待比較", "Unchanged / awaiting comparison"))
        self.list_titles[3].configure(text=self.tx(*{
            "daily": ("前期報價（前日）", "Previous daily prices"),
            "W": ("前期報價（前週）", "Previous weekly prices"),
            "M": ("前期報價（前月）", "Previous monthly prices"),
        }[selected]))
        counts = self.tx(
            f" · 上漲 {len(gains)} / 下跌 {len(losses)} / 持平 {len(unchanged)}",
            f" · {len(gains)} gainers / {len(losses)} decliners / {len(unchanged)} unchanged")
        title = tr(catalogs.book(industry).label) + " · " + self.tx(*FREQUENCIES[selected])
        if selected == "daily":
            self.heading.set(title + period + counts)
            self.period_label.pack_forget()
        else:
            self.heading.set(title)
            self.period_heading.set(current.label + self.tx(
                f" · 上漲 {len(gains)} / 下跌 {len(losses)} / 持平與待比較 {len(unchanged)}",
                f" · {len(gains)} gainers / {len(losses)} decliners / {len(unchanged)} unchanged or awaiting comparison"))
            self.period_label.pack(anchor="w", pady=(4, 0), after=self.heading_label)
        for key, button in self.buttons.items():
            button.configure(style="IndustryActive.TButton" if key == industry else "Industry.TButton")
        prior_rows = sorted((q for rows in self.groups[industry] for q in rows),
                            key=lambda q: (quote_name(q, self.language), q.series.key))
        for i, (table, quotes) in enumerate(zip(self.tables, (*self.groups[industry], prior_rows), strict=True)):
            table.heading("price", text=self.tx("價格", "Price") if selected == "daily" else self.tx("平均價", "Average price"))
            table.column("price", width=75 if selected == "daily" else 100, minwidth=75 if selected == "daily" else 100)
            table.heading("date", text=self.tx("報價日", "Quote date") if selected == "daily" else self.tx("報價區間", "Quote period"))
            table.column("date", width=100 if selected == "daily" else 195, minwidth=100 if selected == "daily" else 195)
            table.delete(*table.get_children())
            for n, q in enumerate(quotes, 1):
                p = q.previous if i == 3 else q.latest
                change = None if i == 3 else q.change_pct
                quote_day = (p.display_day if selected == "daily" else p.period.label) if p else (
                    previous.label if previous else "—")
                table.insert("", "end", iid=q.series.key, values=(n, quote_name(q, self.language),
                    "—" if change is None else f"{change:+.2f}%" if change else "0.00%",
                    number(p.value if p else None), display_unit(p.unit) if p else "—", quote_day),
                    tags=(("gain", "loss", "flat", "flat")[i],))
            if selected == "daily":
                note = (self.tx("對應本期商品的前一實際報價；休市不補價。",
                                "Prior actual quote for each current commodity; no closed-day filling.") if i == 3 else
                        self.tx("與前一實際報價日比較，使用同幣別、同單位價格。",
                                "Change vs. the previous actual quote, in the same currency and unit."))
            else:
                note = (self.tx(f"{previous.label} 的平均價；無資料為 —。",
                                f"Mean for {previous.label}; — means no prior data.") if i == 3 else
                        self.tx(f"漲跌比較 {previous.label}；無同口徑前期價格為 —。",
                                f"Change vs. {previous.label}; — means no comparable prior price."))
            if not quotes:
                note = self.tx(("本期間沒有上漲報價。", "本期間沒有下跌報價。", "本期間沒有持平報價。", "本期間沒有可對照的前期報價。")[i],
                               ("No gainers in this period.", "No decliners in this period.",
                                "No unchanged quotes in this period.", "No prior prices for this period.")[i])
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
        self.selection_icons = photo(self, "plus", MUTED, size=18), photo(self, "check", TEAL, size=18)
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
            self.table.insert("", "end", iid=q.series.key, image=self.selection_icons[chosen],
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
