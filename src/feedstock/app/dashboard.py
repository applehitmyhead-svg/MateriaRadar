"""The everyday price dashboard. Data work runs in a separate read-only worker."""
from __future__ import annotations

import queue
import re
import threading
import tkinter as tk
import weakref
from contextlib import closing
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from tkinter import font as tkfont
from tkinter import messagebox, simpledialog, ttk

from .. import catalogs, db, market, market_periods, market_settings, paths, product_identifiers
from ..market import usd_unit
from . import theme
from .controls import IconButton, Switch, remove_button
from .date_picker import DateBounds, DateEntry
from .i18n import tr, translate_pair
from .icons import photo, pixels
from .market_views import ComparisonPicker, Rankings, display_unit, series_label, star_images
from .preset_picker import PresetPicker
from .progress_view import ProgressView
from .supplier_view import QuoteProducers, SupplierPage


def number(value: Decimal | None) -> str:
    return "—" if value is None else f"{value:,.4f}".rstrip("0").rstrip(".")


def item_label(value: str) -> str:
    """Hide the workbook's family marker in the interactive item filter."""
    return value.removeprefix("★").lstrip()


def fx_label(basis: str, tx) -> str:
    """Turn the internal FX trace into a concise user-facing exchange rate."""
    if not basis or basis == "original":
        return ""
    if basis == "100 UScent = 1 USD":
        return tx("換算: 100 UScent = 1 USD", "Conversion: 100 US cents = 1 USD")
    match = re.fullmatch(r"intl\.fx\.(usd([a-z]{3})|eurusd) \d{4}-\d{2}-\d{2} = (.+)", basis)
    if not match:
        return ""
    key, quote, rate = match.groups()
    pair = "EUR/USD" if key == "eurusd" else f"USD/{display_unit(quote.upper())}"
    return tx(f"匯率: {pair} = {rate}", f"Exchange rate: {pair} = {rate}")


class Dashboard(ttk.Frame):
    def __init__(self, parent, owner):
        super().__init__(parent)
        self.owner = owner
        self.language = owner.language
        self.quotes: list[market.Quote] = []
        self.by_key: dict[str, market.Quote] = {}
        self.history_limits: dict[str, tuple[str, str]] = {}
        self.detail_key = None
        self.detail_display_usd = False
        self.detail_payload = None
        self.compare_payload = None
        self.compare_display_usd = False
        self.detail_native_point = None
        self.detail_converted_price = None
        self.quote_fx = {}
        self.price_scrolls = []
        self.comparison_custom_dates = False
        self.source_health = {}
        self.summary_file_state = tk.StringVar()
        self.selected: list[str] = []
        self.results = queue.Queue()
        self.generation = 0
        self.detail_generation = 0
        self.compare_generation = 0
        self.sort_column, self.sort_reverse = "name", False
        self.chart_canvas = None
        self.detail_canvas = None
        self._filter_timer = None
        self.prefs = market_settings.Preferences()
        self.current_page = ""
        if not owner.smoke:
            try:
                self.prefs = market_settings.load()
            except (OSError, ValueError) as exc:
                self.prefs = market_settings.disabled_preferences()
                self.after(100, lambda error=str(exc): messagebox.showerror(self.owner.app_name, error, parent=self))
        self.nav = tk.Frame(self, background=theme.NAVY, width=185)
        self.nav.pack(side="left", fill="y")
        self.nav.pack_propagate(False)
        tk.Label(self.nav, text="MARKETS", background=theme.NAVY, foreground=theme.NAV_ACCENT,
                 font=theme.font(self, "Arial", 10, "bold"), anchor="w", padx=19, pady=21).pack(fill="x")
        content = ttk.Frame(self, padding=(20, 16))
        content.pack(side="left", fill="both", expand=True)
        self.pages = {name: ttk.Frame(content) for name in ("market", "search", "compare", "reports", "suppliers", "sources")}
        self.report_page = self.pages["reports"]
        ttk.Label(self.report_page, textvariable=self.summary_file_state, style="Muted.TLabel").pack(anchor="w")
        self.nav_buttons = {}
        self.nav_icons = {key: photo(self, "nav_" + key, theme.NAV_TEXT, size=18)
                          for key in ("market", "search", "compare", "reports", "suppliers", "sources")}
        for key, zh, en in (("market", "市場總覽", "Market overview"),
                            ("search", "商品查詢", "Find commodities"),
                            ("compare", "走勢比較", "Compare trends"),
                            ("reports", "產業報表", "Industry reports"),
                            ("suppliers", "供應商", "Suppliers"),
                            ("sources", "來源管理", "Source management")):
            b = tk.Button(self.nav, text=self.tx(zh, en), command=lambda k=key: self.show(k),
                          background=theme.NAVY, foreground=theme.NAV_TEXT, activebackground=theme.PRIMARY,
                          activeforeground=theme.ON_ACCENT, anchor="w", padx=14, pady=15,
                          image=self.nav_icons[key], compound="left",
                          relief="flat", borderwidth=0, cursor="hand2")
            b.pack(fill="x", padx=8, pady=3)
            b.bind("<Enter>", lambda _event, k=key: self._nav_hover(k, True))
            b.bind("<Leave>", lambda _event, k=key: self._nav_hover(k, False))
            self.nav_buttons[key] = b
        # Accommodate translated labels and display scaling without clipping icons/text.
        self.nav.configure(width=max(185, max(b.winfo_reqwidth() for b in self.nav_buttons.values()) + 16))
        self.sidebar_footer = tk.Frame(self.nav, background=theme.NAVY)
        self.sidebar_footer.pack(side="bottom", fill="x")
        self.settings_icon = photo(self, "settings", theme.NAV_TEXT, size=20)
        self.settings_button = tk.Button(
            self.sidebar_footer, text=self.tx("設定", "Settings"), command=self.owner._settings,
            background=theme.NAVY_ELEVATED, foreground=theme.NAV_TEXT, activebackground=theme.PRIMARY,
            activeforeground=theme.ON_ACCENT, anchor="w", padx=14, pady=11,
            relief="flat", borderwidth=0, cursor="hand2",
            image=self.settings_icon, compound="left",
        )
        self.settings_button.pack(fill="x", padx=8, pady=(3, 12))
        self.owner.settings_button = self.settings_button
        self.nav.bind("<Configure>", self._fit_navigation)
        self.supplier_page = SupplierPage(self.pages["suppliers"], self.language, lambda: self.show("search"))
        self.supplier_page.pack(fill="both", expand=True)
        self._market_page()
        self._search_page()
        self._comparison_page()
        self._sources_page()
        self.show("market")
        self.after(90, self._poll)

    def _fit_navigation(self, event):
        # Keep every page and Settings reachable on short, highly scaled screens.
        heading = self.nav.winfo_children()[0]
        buttons = list(self.nav_buttons.values())
        text_height = sum(button.winfo_reqheight() - 2 * int(button.cget("pady")) for button in buttons)
        available = event.height - heading.winfo_reqheight() - self.sidebar_footer.winfo_reqheight()
        padding = max(3, min(15, (available - text_height - 6 * len(buttons)) // (2 * len(buttons))))
        for button in buttons:
            if int(button.cget("pady")) != padding:
                button.configure(pady=padding)

    def refresh_theme(self, old):
        previous_icons = self.nav_icons
        self.nav_icons = {key: photo(self, "nav_" + key, theme.NAV_TEXT, size=18)
                          for key in self.nav_buttons}
        for key, button in self.nav_buttons.items():
            button.configure(image=self.nav_icons[key])
        del previous_icons
        self.settings_icon = photo(self, "settings", theme.NAV_TEXT, size=20)
        self.settings_button.configure(image=self.settings_icon)
        self.stars = star_images(self.table)
        for key in self.table.get_children():
            self.table.item(key, image=self.stars[key in self.prefs.favorites])
        for i, color in enumerate(theme.CHART_COLORS):
            self.compare_details.tag_configure(f"line{i}", foreground=color)
        picker = self.compare_picker
        picker.selection_icons = photo(picker, "plus", theme.MUTED, size=18), photo(picker, "check", theme.TEAL, size=18)
        for key in picker.table.get_children():
            picker.table.item(key, image=picker.selection_icons[key in picker.selected])

    def refresh_font_size(self):
        self.nav.configure(width=max(185, max(b.winfo_reqwidth() for b in self.nav_buttons.values()) + 16))
        sidebar_extra = max(0, self.nav.winfo_reqwidth() - 185)
        width = max(270, 340 - sidebar_extra) if self.owner.root.winfo_screenwidth() <= 1440 else 340
        self.compare_picker.configure(width=width)
        self._fit_navigation(type("Dimensions", (), {"height": self.nav.winfo_height()})())
        self._layout_comparison_modes()

    def _layout_comparison_modes(self, _event=None):
        row = self.comparison_date_row
        if not row.winfo_ismapped() or row.winfo_width() <= 1:
            return
        modes = self.comparison_modes
        children = [child for child in row.winfo_children() if child is not modes]
        gap = pixels(self, 16)
        required = modes.winfo_reqwidth() + gap
        for child in children:
            padding = child.pack_info().get("padx", 0)
            values = child.tk.splitlist(padding)
            extra = sum(int(v) for v in values) if len(values) > 1 else 2 * int(values[0]) if values else 0
            required += child.winfo_reqwidth() + extra
        wrap = row.winfo_width() < required
        if wrap == getattr(self, "_comparison_modes_wrapped", None):
            return
        self._comparison_modes_wrapped = wrap
        modes.pack_forget()
        if wrap:
            modes.pack(side="bottom", anchor="w", before=children[0], pady=(8, 0), padx=(gap, 0))
        else:
            modes.pack(side="left", padx=(gap, 0))

    def tx(self, zh: str, en: str) -> str:
        return translate_pair(zh, en, self.language)

    def show(self, page: str) -> None:
        if hasattr(self, "preset_combo"):
            self.preset_combo.close()
        if hasattr(self.winfo_toplevel(), "feedstock_calendars"):
            self.winfo_toplevel().feedstock_calendars.close()
        self.current_page = page
        for frame in self.pages.values():
            frame.pack_forget()
        self.pages[page].pack(fill="both", expand=True)
        for key, button in self.nav_buttons.items():
            button.configure(background=theme.PRIMARY if key == page else theme.NAVY)
        if page == "search":
            self.search_entry.focus_set()
        elif page == "compare":
            self.after_idle(self._position_remove_buttons)
        elif page == "sources":
            self._render_sources()
        elif page == "suppliers":
            self.supplier_page.show_list()

    def _open_quote_producer(self, producer_id):
        self.show("suppliers")
        self.supplier_page.open_profile(producer_id, from_quote=True)

    def _nav_hover(self, page: str, entered: bool) -> None:
        if page == self.current_page:
            return
        self.nav_buttons[page].configure(background=theme.NAVY_ELEVATED if entered else theme.NAVY)

    def _market_page(self):
        page = self.pages["market"]
        title = ttk.Frame(page)
        title.pack(fill="x")
        ttk.Label(title, text=self.tx("市場總覽", "Market overview"), style="PageTitle.TLabel").pack(side="left")
        ttk.Button(title, text=self.tx("立即更新", "Update prices"), style="Primary.TButton",
                   command=self.update_all).pack(side="right")
        self.last_success = tk.StringVar()
        ttk.Label(title, textvariable=self.last_success, style="Muted.TLabel").pack(
            side="right", padx=(0, 14))
        self.rankings = Rankings(page, self.tx, self.language, self._open_quote)
        self.rankings.pack(fill="both", expand=True, pady=(14, 0))

    def _search_page(self):
        page = self.pages["search"]
        title = ttk.Frame(page)
        title.pack(fill="x", pady=(0, 6))
        ttk.Label(title, text=self.tx("商品查詢", "Find commodities"), style="PageTitle.TLabel").pack(side="left")
        self.search = tk.StringVar()
        self.search_entry = ttk.Entry(title, textvariable=self.search)
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(14, 0), ipady=4)
        self.search.trace_add("write", self._debounce)
        filters = ttk.Frame(page)
        filters.pack(fill="x", pady=(0, 6))
        self.filters = {}
        self.filter_values = {}
        for key, zh, en in (("industry", "產業", "Industry"), ("region", "地區", "Region"),
                            ("source", "來源", "Source"), ("kind", "價格類型", "Quote type"),
                            ("grade", "品項", "Item")):
            frame = ttk.Frame(filters)
            frame.pack(side="left", fill="x", expand=True, padx=(0, 8))
            ttk.Label(frame, text=self.tx(zh, en), style="Muted.TLabel").pack(anchor="w")
            var = tk.StringVar(value=self.tx("全部", "All"))
            combo = ttk.Combobox(frame, textvariable=var, state="readonly", width=12)
            combo.pack(fill="x", pady=(4, 0))
            combo.bind("<<ComboboxSelected>>", self._filter)
            self.filters[key] = (var, combo)
        self.favorites_only = tk.BooleanVar()
        self.favorites_check = ttk.Checkbutton(
            filters, text=self.tx("顯示收藏", "Show favorites"),
            variable=self.favorites_only, command=self._filter, style="Large.TCheckbutton", cursor="hand2",
        )
        self.favorites_check.pack(side="right", anchor="s", pady=4)
        split = ttk.Panedwindow(page, orient="horizontal")
        self.search_split = split
        self._search_width_set = False
        split.pack(fill="both", expand=True)
        table_frame = ttk.Frame(split, width=664)
        table_frame.pack_propagate(False)
        detail_shell = ttk.Frame(split, style="Card.TFrame", width=574)
        detail_shell.pack_propagate(False)
        self.detail_scroll = tk.Canvas(
            detail_shell, background=theme.WHITE, borderwidth=0, highlightthickness=0)
        self.price_scrolls.append(self.detail_scroll)
        detail_bar = ttk.Scrollbar(detail_shell, command=self.detail_scroll.yview)
        self.detail_scroll.configure(yscrollcommand=detail_bar.set)
        detail_bar.pack(side="right", fill="y")
        self.detail_scroll.pack(side="left", fill="both", expand=True)
        detail = ttk.Frame(self.detail_scroll, style="Card.TFrame", padding=14)
        detail_window = self.detail_scroll.create_window(0, 0, anchor="nw", window=detail)
        detail.bind("<Configure>", lambda _event:
                    self.detail_scroll.configure(scrollregion=self.detail_scroll.bbox("all")))
        self.detail_scroll.bind("<Configure>", lambda event:
                                self.detail_scroll.itemconfigure(detail_window, width=event.width))
        for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.detail_scroll.bind_all(event, self._scroll_price_panel, add="+")
        split.add(table_frame, weight=0)
        split.add(detail_shell, weight=1)
        cols = (("name", "商品\n品項", "Commodity\nItem", 180),
                ("price", "價格", "Price", 110), ("unit", "單位", "Unit", 100),
                ("date", "報價日期", "Quote date", 105), ("change", "漲跌", "Change", 90),
                ("type", "價格類型", "Quote type", 125), ("state", "更新狀態", "Status", 170),
                ("source", "來源", "Source", 125))
        self.table = ttk.Treeview(table_frame, columns=[c[0] for c in cols], show="tree headings",
                                  selectmode="browse", style="Commodity.Treeview")
        self.stars = star_images(self.table)
        self.table.heading("#0", text=self.tx("收藏", "Save"), command=lambda: self._sort("star"))
        self.table.column("#0", width=60, minwidth=60, stretch=False, anchor="center")
        for key, zh, en, width in cols:
            self.table.heading(key, text=self.tx(zh, en), command=lambda k=key: self._sort(k))
            self.table.column(key, width=width, minwidth=90 if key == "name" else min(width, 60), stretch=False,
                              anchor="e" if key == "price" else "center" if key == "change" else "w")
        ybar = ttk.Scrollbar(table_frame, command=self.table.yview)
        xbar = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        ybar.pack(side="right", fill="y")
        xbar.pack(side="bottom", fill="x")
        self.table.pack(fill="both", expand=True)
        self.search_ybar = ybar
        split.bind("<Configure>", self._initial_search_width)
        self.table.tag_configure("even", background=theme.WHITE)
        self.table.tag_configure("odd", background=theme.ROW_ALT)
        self.table.tag_configure("up", foreground=theme.DANGER)
        self.table.tag_configure("down", foreground=theme.TEAL)
        self.table.bind("<<TreeviewSelect>>", self._select)
        self.table.bind("<Button-1>", self._star_clicked)
        self.table.bind("<space>", lambda _: self._favorite())
        self.detail_title = tk.StringVar(value=self.tx("選取商品查看走勢", "Select a commodity"))
        self.detail_title_label = ttk.Label(
            detail, textvariable=self.detail_title, style="Value.TLabel", wraplength=325)
        self.detail_title_label.pack(fill="x", anchor="w")
        self.detail_title_label.bind("<Configure>", lambda event:
                                     self.detail_title_label.configure(wraplength=max(80, event.width)))
        self.detail_price = tk.StringVar(value="—")
        price_row = ttk.Frame(detail, style="Card.TFrame")
        price_row.pack(fill="x", pady=(6, 2))
        price_row.columnconfigure(0, weight=1)
        price_group = ttk.Frame(price_row, style="Card.TFrame")
        price_group.grid(row=0, column=0, sticky="w")
        self.detail_price_label = ttk.Label(
            price_group, textvariable=self.detail_price, style="Value.TLabel", wraplength=280)
        self.detail_price_label.grid(row=0, column=0, sticky="w")
        self.detail_price_switch = IconButton(
            price_group, kind="price_swap", command=self._toggle_detail_price,
            color=theme.TEAL, size=20, text=self.tx("切換價格幣別", "Switch price currency"), state="disabled")
        self.detail_price_switch.grid(row=0, column=1, sticky="w", padx=(4, 0))
        self.detail_compare_button = ttk.Button(
            price_row, text=self.tx("加入比較", "Compare"), width=8, command=self._add_compare)
        self.detail_compare_button.grid(row=0, column=1, sticky="e", padx=(8, 0))
        price_row.bind("<Configure>", lambda event: self.detail_price_label.configure(
            wraplength=max(80, event.width - self.detail_price_switch.winfo_reqwidth()
                           - self.detail_compare_button.winfo_reqwidth() - 16)))
        self.detail_identifiers = tk.StringVar()
        self.detail_identifiers_label = ttk.Frame(detail, style="Card.TFrame")
        self.detail_identifiers_label.pack(fill="x", anchor="w", pady=(8, 4))
        self.detail_identifiers_label.columnconfigure(1, weight=1)
        self.detail_identifier_values = {}
        self.detail_identifier_labels = {}
        self.detail_hs_font = theme.bold_font(self, ttk.Style(self).lookup("Card.TLabel", "font"))
        headings = []
        for row, (field, heading) in enumerate((("hs8", "HS CODE:"), ("cas", "CAS:"), ("un", "UN:"))):
            label = ttk.Label(self.detail_identifiers_label, text=heading, style="Card.TLabel")
            label.grid(row=row, column=0, sticky="nw", pady=1)
            headings.append(label)
            value = tk.StringVar()
            label = ttk.Label(
                self.detail_identifiers_label, textvariable=value, style="Card.TLabel",
                justify="left", wraplength=250)
            if field == "hs8":
                label.configure(font=self.detail_hs_font)
            label.grid(row=row, column=1, sticky="ew", padx=(6, 0), pady=1)
            self.detail_identifier_values[field] = value
            self.detail_identifier_labels[field] = label

        def resize_identifiers(event):
            width = max(80, event.width - max(label.winfo_reqwidth() for label in headings) - 6)
            for label in self.detail_identifier_labels.values():
                label.configure(wraplength=width)

        self.detail_identifiers_label.bind("<Configure>", resize_identifiers)
        tabs = ttk.Frame(detail, style="Card.TFrame")
        tabs.pack(fill="x", pady=(6, 0))
        self.detail_tab_buttons = {}
        for col, (key, zh, en) in enumerate((("trend", "價格走勢", "Trend"),
                                            ("source", "報價與來源", "Quote & source"))):
            tabs.columnconfigure(col, weight=1, uniform="detail-tab")
            button = ttk.Button(tabs, text=self.tx(zh, en), width=18,
                                command=lambda k=key: self._detail_tab(k))
            button.grid(row=0, column=col, sticky="ew", padx=(0, 4 if col == 0 else 0))
            self.detail_tab_buttons[key] = button
        stack = ttk.Frame(detail, style="Card.TFrame")
        stack.pack(fill="both", expand=True)
        stack.rowconfigure(0, weight=1)
        stack.columnconfigure(0, weight=1)
        trend = ttk.Frame(stack, style="Card.TFrame", padding=6)
        provenance = ttk.Frame(stack, style="Card.TFrame", padding=12)
        self.detail_pages = {"trend": trend, "source": provenance}
        for frame in self.detail_pages.values():
            frame.grid(row=0, column=0, sticky="nsew")
        self._detail_tab("trend")
        self.detail_period = tk.StringVar(value="90")
        self.detail_start = tk.StringVar()
        self.detail_end = tk.StringVar()
        period_row = ttk.Frame(trend, style="Card.TFrame")
        period_row.pack(fill="x", pady=(6, 2))
        for period in ("30", "90", "365"):
            ttk.Radiobutton(period_row, text=period + self.tx(" 日", " days"), value=period,
                            variable=self.detail_period, command=self._detail_period_changed,
                            style="Card.TRadiobutton").pack(side="left")
        custom = ttk.Frame(trend, style="Card.TFrame")
        custom.pack(fill="x", pady=(4, 2))
        self.detail_dates = []
        for col, (var, zh, en) in enumerate(((self.detail_start, "開始", "From"),
                                            (self.detail_end, "結束", "To"))):
            custom.columnconfigure(col, weight=1, uniform="detail-dates")
            group = ttk.Frame(custom, style="Card.TFrame")
            group.grid(row=0, column=col, sticky="ew", padx=(0, 6 if col == 0 else 0))
            ttk.Label(group, text=self.tx(zh, en), style="Card.TLabel").pack(side="left", padx=(0, 5))
            picker = DateEntry(group, var, self.tx, self._select, style="Card.TFrame", auto_apply=True)
            picker.pack(side="left", fill="x", expand=True, pady=2)
            self.detail_dates.append(picker)
        self.detail_plot = ttk.Frame(trend, style="Card.TFrame", height=210)
        self.detail_plot.pack(fill="both", expand=True, pady=5)
        self.detail_plot.pack_propagate(False)
        self.detail_info = tk.StringVar()
        ttk.Label(provenance, textvariable=self.detail_info, style="Card.TLabel", wraplength=310,
                  justify="left").pack(anchor="w", pady=8)
        self.quote_producers = QuoteProducers(provenance, self.supplier_page, self._open_quote_producer)
        self.quote_producers.pack(fill="x", pady=(0, 8))
        self.detail_identifier_note = tk.StringVar()
        ttk.Label(provenance, textvariable=self.detail_identifier_note, style="Card.TLabel",
                  wraplength=310, justify="left").pack(anchor="w", pady=(0, 8))

    def _scroll_price_panel(self, event):
        widget = str(event.widget)
        for panel in self.price_scrolls:
            canvas = str(panel)
            if widget != canvas and not widget.startswith(canvas + "."):
                continue
            delta = getattr(event, "delta", 0)
            if delta:
                steps = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
            else:
                steps = -1 if getattr(event, "num", 0) == 4 else 1 if getattr(event, "num", 0) == 5 else 0
            if steps:
                panel.yview_scroll(steps * 3, "units")
                return "break"
        return None

    def _comparison_page(self):
        page = self.pages["compare"]
        title = ttk.Frame(page)
        title.pack(fill="x")
        ttk.Label(title, text=self.tx("走勢比較", "Compare trends"), style="PageTitle.TLabel").pack(side="left")
        ttk.Label(page, text=self.tx("直接選商品，最多四項；不同單位使用起點＝100。", "Choose up to four commodities. Different units use Start = 100."),
                  style="Muted.TLabel").pack(anchor="w", pady=(8, 14))
        split = ttk.Panedwindow(page, orient="horizontal")
        split.pack(fill="both", expand=True)
        self.compare_picker = ComparisonPicker(split, self.tx, self.language, self._toggle_compare)
        # Keep the date/mode row usable when scaled navigation labels need more room.
        sidebar_extra = max(0, self.nav.winfo_reqwidth() - 185)
        picker_width = max(270, 340 - sidebar_extra) if self.owner.root.winfo_screenwidth() <= 1440 else 340
        self.compare_picker.configure(width=picker_width)
        self.compare_picker.pack_propagate(False)
        split.add(self.compare_picker, weight=1)
        compare_shell = ttk.Frame(split, width=760)
        compare_shell.pack_propagate(False)
        self.compare_scroll = tk.Canvas(
            compare_shell, background=theme.PAPER, borderwidth=0, highlightthickness=0)
        self.price_scrolls.append(self.compare_scroll)
        compare_bar = ttk.Scrollbar(compare_shell, command=self.compare_scroll.yview)
        self.compare_scroll.configure(yscrollcommand=compare_bar.set)
        compare_bar.pack(side="right", fill="y")
        self.compare_scroll.pack(side="left", fill="both", expand=True)
        body = ttk.Frame(self.compare_scroll)
        body_window = self.compare_scroll.create_window(0, 0, anchor="nw", window=body)
        body.bind("<Configure>", lambda _event:
                  self.compare_scroll.configure(scrollregion=self.compare_scroll.bbox("all")))
        self.compare_scroll.bind("<Configure>", lambda event:
                                 self.compare_scroll.itemconfigure(body_window, width=event.width))
        split.add(compare_shell, weight=3)
        controls = ttk.Frame(body, style="Panel.TFrame", padding=(12, 8))
        controls.pack(fill="x", pady=(0, 8))
        row = ttk.Frame(controls, style="Panel.TFrame")
        row.pack(fill="x", pady=(0, 4))
        self.period = tk.StringVar(value="365")
        for days, zh, en in (("30", "30 日", "30 days"), ("90", "90 日", "90 days"),
                            ("365", "1 年", "1 year"), ("1095", "3 年", "3 years")):
            ttk.Radiobutton(row, text=self.tx(zh, en), value=days, variable=self.period,
                            command=self._period_changed, style="Panel.TRadiobutton").pack(side="left", padx=(0, 8))
        self.start = tk.StringVar()
        self.end = tk.StringVar()
        dates = ttk.Frame(controls, style="Panel.TFrame")
        dates.pack(fill="x", pady=(4, 6))
        self.comparison_dates = []
        for var, zh, en in ((self.start, "開始", "From"), (self.end, "結束", "To")):
            ttk.Label(dates, text=self.tx(zh, en), style="Panel.TLabel").pack(side="left", padx=(0, 4))
            picker = DateEntry(dates, var, self.tx, self._comparison_dates_changed, style="Panel.TFrame", auto_apply=True)
            picker.pack(side="left", padx=(0, 8))
            self.comparison_dates.append(picker)
        self.preferred_comparison_mode = "absolute"
        self.mode = tk.StringVar(value="absolute")
        self.comparison_date_row = dates
        modes = ttk.Frame(dates, style="Panel.TFrame")
        modes.pack(side="left", padx=(pixels(self, 16), 0))
        self.comparison_modes = modes
        self.comparison_price_mode = ttk.Radiobutton(
            modes, text=self.tx("原價走勢", "Native prices"), value="absolute", variable=self.mode,
            command=self._comparison_mode_changed, style="Comparison.TRadiobutton")
        self.comparison_price_mode.pack(side="left")
        self.compare_currency_switch = IconButton(
            modes, kind="price_swap", command=self._toggle_comparison_currency, color=theme.TEAL,
            size=20, text=self.tx("切換價格幣別", "Switch price currency"), state="disabled")
        self.compare_currency_switch.pack(side="left", padx=(4, 4))
        self.comparison_index_mode = ttk.Radiobutton(modes, text=self.tx("起點＝100", "Start = 100"), value="indexed", variable=self.mode,
                        command=self._comparison_mode_changed, style="Comparison.TRadiobutton")
        self.comparison_index_mode.pack(side="left")
        dates.bind("<Configure>", self._layout_comparison_modes, add="+")
        actions = ttk.Frame(controls, style="Panel.TFrame")
        actions.pack(fill="x")
        self.preset = tk.StringVar()
        self.preset_combo = PresetPicker(
            actions, variable=self.preset, values=[p.name for p in self.prefs.comparisons],
            command=self._load_comparison, remove=self._delete_preset, tx=self.tx, width=18)
        self.preset_combo.pack(side="left")
        self.save_comparison_button = ttk.Button(
            actions, text=self.tx("儲存組合", "Save group"), command=self._save_comparison)
        self.save_comparison_button.pack(side="left", padx=(8, 0))
        self.clear_comparison_button = ttk.Button(
            actions, text=self.tx("清空選取", "Clear selection"), command=self._clear_compare)
        self.clear_comparison_button.pack(side="right")
        self.compare_details = ttk.Treeview(body, columns=("name", "market", "count", "base", "unit", "remove"),
                                            show="headings", height=4, selectmode="browse", style="Compact.Treeview")
        for key, zh, en, width in (("name", "已選商品", "Commodity", 230),
                                  ("market", "地區／類型", "Market / type", 145),
                                  ("count", "筆數", "Count", 55), ("base", "起點日期／狀態", "Base / status", 140),
                                  ("unit", "單位", "Unit", 95), ("remove", "移除", "Remove", 60)):
            self.compare_details.heading(key, text=self.tx(zh, en))
            self.compare_details.column(key, width=width, minwidth=100 if key == "name" else width, stretch=key == "name")
        self.compare_details.pack(fill="x", pady=(0, 8))
        self.remove_buttons = {}
        self.compare_details.bind("<ButtonRelease-1>", self._remove_clicked)
        self.compare_details.bind("<Delete>", self._remove_clicked)
        self.compare_details.bind("<Configure>", self._position_remove_buttons, add="+")
        self.compare_details.bind("<<TreeviewSelect>>", self._position_remove_buttons, add="+")
        self.compare_details.bind("<Motion>", self._compare_preview)
        self.compare_details.bind("<Leave>", lambda _: self.compare_info.set(getattr(self, "compare_note", "")))
        self.compare_details.tag_configure("unavailable", foreground=theme.DANGER)
        self.compare_info = tk.StringVar()
        self.compare_info_label = ttk.Label(
            body, textvariable=self.compare_info, wraplength=730, style="Muted.TLabel")
        self.compare_info_label.pack(fill="x", anchor="w")
        self.compare_info_label.bind("<Configure>", lambda event:
                                     self.compare_info_label.configure(wraplength=max(80, event.width)))
        self.compare_card = ttk.Frame(body, style="Chart.TFrame", padding=(14, 10, 14, 14))
        self.compare_card.pack(fill="both", expand=True, pady=(12, 0))
        chart_header = ttk.Frame(self.compare_card, style="Chart.TFrame")
        chart_header.pack(fill="x", pady=(0, 8))
        ttk.Label(chart_header, text=self.tx("價格走勢", "Price trend"),
                  style="ChartTitle.TLabel").pack(side="left")
        self.zoom_button = IconButton(chart_header, kind="magnify", size=24, color=theme.PRIMARY,
                                      text=self.tx("放大圖表", "Expand chart"),
                                      command=self._zoom_comparison, state="disabled")
        self.zoom_icon = self.zoom_button.normal_image
        self.zoom_button.pack(side="right")
        self.compare_plot = ttk.Frame(self.compare_card, style="Card.TFrame", height=300)
        self.compare_plot.pack_propagate(False)
        self.compare_plot.pack(fill="both", expand=True)
        self._comparison_empty()

    def _sources_page(self):
        page = self.pages["sources"]
        row = ttk.Frame(page)
        row.pack(fill="x")
        ttk.Label(row, text=self.tx("來源管理", "Source management"), style="PageTitle.TLabel").pack(side="left")
        ttk.Label(page, text=self.tx("直接切換來源；檢查來源會重新檢查全部已啟用來源，並重建 Excel。排程請到設定。",
                  "Switch sources below. Check sources rechecks all enabled sources and rebuilds Excel. Configure schedules in Settings."),
                  style="Muted.TLabel", wraplength=980).pack(anchor="w", pady=14)
        source_table = ttk.Frame(page)
        source_table.pack(fill="both", expand=True)
        self.sources = ttk.Treeview(source_table, columns=("source", "count", "success", "failed", "state"),
                                    show="headings", selectmode="browse", style="Sources.Treeview")
        ttk.Style(self).configure("Sources.Treeview", rowheight=max(39, pixels(self, 22) + 10))
        self.source_controls = {}
        self.source_specs = {}
        self._sources_busy = True
        self._source_position_pending = False
        for key, zh, en, width in (("source", "來源", "Source", 210), ("count", "序列數", "Series", 75),
                                  ("success", "最近成功抓取（UTC）", "Last successful fetch (UTC)", 220),
                                  ("failed", "失敗序列", "Failed series", 95), ("state", "啟用狀態", "Enabled", 190)):
            self.sources.heading(key, text=self.tx(zh, en))
            if key == "state":
                width = pixels(self, width)
            self.sources.column(key, width=width, anchor="w", stretch=key != "state")
        scrollbar = ttk.Scrollbar(source_table, command=self.sources.yview)
        scrollbar.pack(side="right", fill="y")
        def scrolled(first, last):
            scrollbar.set(first, last)
            self._schedule_source_positions()
        self.sources.configure(yscrollcommand=scrolled)
        self.sources.pack(side="left", fill="both", expand=True)
        footer = ttk.Frame(page)
        # Reserve the controls before the expanding table, including on short screens.
        footer.pack(side="bottom", fill="x", before=source_table)
        actions = ttk.Frame(footer)
        actions.pack(fill="x", pady=12)
        self.check_sources_button = ttk.Button(actions, text=self.tx("檢查來源", "Check sources"),
                                               command=self.check_all, style="Primary.TButton")
        self.check_sources_button.pack(side="left")
        self.source_pause_button, self.source_cancel_button = self.owner.job_controls(actions)
        progress_row = ttk.Frame(footer)
        progress_row.pack(fill="x", pady=(0, 10))
        ttk.Label(progress_row, textvariable=self.owner.status_text, font=theme.font(self, "Arial", 11, "bold")).pack(side="left")
        self.source_progress = ProgressView(progress_row, self.owner.progress_value, self.owner.elapsed_text)
        self.source_progress.pack(side="right", padx=(20, 0))
        self.source_note = tk.StringVar()
        ttk.Label(footer, textvariable=self.source_note, wraplength=980, style="Muted.TLabel").pack(anchor="w")
        self.sources.bind("<<TreeviewSelect>>", self._source_selected)
        self.sources.bind("<Configure>", lambda _: self._schedule_source_positions())

    def update_all(self):
        self.owner.scope.set(tr("全套報表"))
        self.owner._start_job("refresh", True)

    def check_all(self):
        self.owner.scope.set(tr("全套報表"))
        self.owner._start_job("refresh", False)

    def reload(self):
        if self.owner.smoke:
            return
        self.generation += 1
        generation = self.generation

        def work():
            with closing(db.connect(readonly=True)) as conn:
                conn.execute("BEGIN")
                data = market.MarketData(conn)
                quotes = data.quotes()
                quote_fx = {q.series.key: (q.latest, *data.fx(q.latest)) for q in quotes if q.latest}
                return (quotes, data.snapshot_id, data.source_health, data.history_bounds(),
                        data.period_averages(quotes), quote_fx)
        self._work("quotes", generation, work)

    def _work(self, kind, generation, operation):
        def run():
            try:
                self.results.put((kind, generation, operation(), None))
            except Exception as exc:
                self.results.put((kind, generation, None, str(exc)))
        threading.Thread(target=run, name=f"feedstock-read-{kind}", daemon=True).start()

    def _poll(self):
        try:
            self._drain_results()
        finally:
            # Tk reports callback errors; keep later worker results reachable.
            if self.winfo_exists():
                self.after(90, self._poll)

    def _drain_results(self):
        while not self.results.empty():
            kind, generation, value, error = self.results.get_nowait()
            expected = {"quotes": self.generation, "compare": self.compare_generation,
                        "detail": self.detail_generation}[kind]
            if generation != expected:
                continue
            if error:
                message = self._error_message(error)
                if kind == "quotes":
                    self.owner.stage_text.set(message)
                else:
                    variable = self.compare_info if kind == "compare" else self.detail_info
                    variable.set(message)
                    container = self.compare_plot if kind == "compare" else self.detail_plot
                    self._empty_plot(container, message)
                continue
            if kind == "quotes":
                self.quotes, self.snapshot_id, self.source_health, self.history_limits, averages, self.quote_fx = value
                self.by_key = {q.series.key: q for q in self.quotes}
                self._fill_filters()
                self._filter()
                self.rankings.update_quotes(self.quotes, averages)
                self.compare_picker.update_quotes(self.quotes, self.selected, self.prefs.favorites)
                if self.selected:
                    self._draw_comparison()
                self._render_sources()
            else:
                self._plot(value, detail=kind == "detail")

    def _initial_search_width(self, _event=None):
        # Set the default once, through Change. Subsequent refreshes leave the
        # user's column widths and movable divider alone.
        if self._search_width_set or not self.search_split.winfo_ismapped():
            return
        if self.search_split.winfo_width() < 400:
            return
        width = sum(self.table.column(key, "width") for key in ("#0", "name", "price", "unit", "date", "change"))
        # Keep both date fields visible on small screens; the table can scroll.
        dates_width = self.detail_dates[0].master.master.winfo_reqwidth()
        available = max(200, self.search_split.winfo_width() - dates_width - 72)
        self.search_split.sashpos(0, min(width + self.search_ybar.winfo_reqwidth() + 4, available))
        self._search_width_set = True

    def _fill_filters(self):
        searchable = market.searchable_quotes(self.quotes)
        values = {"industry": {q.series.industry for q in searchable}, "region": {q.series.region for q in searchable},
                  "source": {q.source for q in searchable}, "kind": {q.series.quote_type for q in searchable},
                  "grade": {q.series.names.abbreviation for q in searchable if q.series.names.abbreviation}}
        for key, identifiers in values.items():
            mapping = {self.tx("全部", "All"): ""}
            if key in {"source", "grade"}:
                grouped = {}
                for value in identifiers:
                    display = (market.label(market.SOURCE_NAMES, value, self.language)
                               if key == "source" else item_label(value))
                    grouped.setdefault(display, []).append(value)
                mapping.update({display: tuple(sorted(grouped[display]))
                                for display in sorted(grouped, key=str.casefold)})
            else:
                ordered = market.INDUSTRY_ORDER if key == "industry" else sorted(identifiers)
                for value in ordered:
                    display = (tr(catalogs.book(value).label) if key == "industry" else
                               market.label(market.REGIONS if key == "region" else market.QUOTE_TYPES,
                                            value, self.language))
                    mapping[display] = value
            self.filter_values[key] = mapping
            self.filters[key][1].configure(values=list(mapping))

    def _debounce(self, *_):
        if self._filter_timer:
            self.after_cancel(self._filter_timer)
        self._filter_timer = self.after(160, self._filter)

    def _filter(self, *_):
        self._filter_timer = None
        selected = {key: self.filter_values.get(key, {}).get(var.get(), "")
                    for key, (var, _) in self.filters.items()}
        source_values, grade_values = selected.pop("source", ""), selected.pop("grade", "")
        rows = market.filter_quotes(market.searchable_quotes(self.quotes), search=self.search.get(),
            favorites=set(self.prefs.favorites) if self.favorites_only.get() else None,
            **selected)
        if source_values:
            rows = [q for q in rows if q.source in source_values]
        if grade_values:
            rows = [q for q in rows if q.series.names.abbreviation in grade_values]
        def sort_value(q):
            p = q.latest
            fields = {"star": q.series.key in self.prefs.favorites, "name": self._quote_name(q),
                      "price": p.value if p else None, "unit": p.unit if p else "",
                      "date": p.display_day if p else "", "change": q.change_pct,
                      "type": q.series.quote_type, "state": q.state, "source": q.source}
            value = fields.get(self.sort_column, self._quote_name(q))
            return (value is None, value if value is not None else "")
        rows.sort(key=sort_value, reverse=self.sort_reverse)
        selected = self.table.selection()
        scroll = self.table.yview()
        self.table.delete(*self.table.get_children())
        for i, q in enumerate(rows):
            p = q.latest
            pct = q.change_pct
            self.table.insert("", "end", iid=q.series.key, image=self.stars[q.series.key in self.prefs.favorites], values=(
                self._quote_name(q) + "\n" + q.series.names.abbreviation,
                number(p.value if p else None), display_unit(p.unit) if p else "—", p.display_day if p else "—",
                f"{pct:+.2f}%" if pct is not None else "—",
                market.label(market.QUOTE_TYPES, q.series.quote_type, self.language),
                market.label(market.STATES, q.state, self.language), market.label(market.SOURCE_NAMES, q.source, self.language)),
                tags=("even" if i % 2 == 0 else "odd", "up" if pct and pct > 0 else "down" if pct and pct < 0 else "flat"))
        if selected and self.table.exists(selected[0]):
            self.table.selection_set(selected)
        if scroll:
            self.table.yview_moveto(scroll[0])

    def _sort(self, key):
        self.sort_reverse = not self.sort_reverse if key == self.sort_column else False
        self.sort_column = key
        self._filter()

    def _quote_name(self, q):
        return q.series.names.english if self.language != "zh-TW" else q.series.names.chinese

    def _detail_tab(self, key):
        for name, button in self.detail_tab_buttons.items():
            button.configure(style="DetailTabActive.TButton" if name == key else "DetailTab.TButton")
        for name, page in self.detail_pages.items():
            if name == key:
                page.grid(row=0, column=0, sticky="nsew")
            else:
                page.grid_remove()

    def _date_bounds(self, keys):
        limits = [self.history_limits[k] for k in keys if k in self.history_limits]
        if not limits:
            return None
        return DateBounds(date.fromisoformat(min(r[0] for r in limits)),
                          date.fromisoformat(max(r[1] for r in limits)))

    def _sync_dates(self, keys, controls, start, end, days, *, reset=False):
        bounds = self._date_bounds(keys)
        previous = controls[0].bounds
        for control in controls:
            control.set_bounds(bounds)
        if not bounds:
            start.set("")
            end.set("")
        elif reset or previous is None:
            a, b = bounds.period(int(days))
            start.set(a)
            end.set(b)
        elif previous != bounds:
            try:
                a, b = date.fromisoformat(start.get()), date.fromisoformat(end.get())
                if a > bounds.last or b < bounds.first:
                    raise ValueError("No overlapping dates")
                start.set(bounds.clamp(a).isoformat())
                end.set(bounds.clamp(b).isoformat())
            except ValueError:
                a, b = bounds.period(int(days))
                start.set(a)
                end.set(b)
        return bounds

    def _detail_period_changed(self):
        q = self._current()
        if q:
            self._sync_dates([q.series.key], self.detail_dates, self.detail_start, self.detail_end,
                             self.detail_period.get(), reset=True)
        self._select()

    def _current(self):
        selected = self.table.selection()
        return self.by_key.get(selected[0]) if selected else None

    def _open_quote(self, key):
        self.search.set("")
        self.favorites_only.set(False)
        for var, _ in self.filters.values():
            var.set(self.tx("全部", "All"))
        self._filter()
        if self.table.exists(key):
            self.table.selection_set(key)
            self.table.see(key)
            self.show("search")
            self._select()

    def _select(self, *_):
        self.detail_payload = None
        self.detail_canvas = None
        q = self._current()
        if not q:
            self.detail_key = None
            self.detail_generation += 1
            self._sync_dates([], self.detail_dates, self.detail_start, self.detail_end, self.detail_period.get())
            self.detail_title.set(self.tx("選取商品查看走勢", "Select a commodity"))
            self.detail_native_point = None
            self.detail_converted_price = None
            self.detail_display_usd = False
            self._render_detail_price()
            self.detail_identifiers.set("")
            for value in self.detail_identifier_values.values():
                value.set("")
            self.detail_identifier_note.set("")
            self.detail_info.set("")
            self.quote_producers.display(None)
            self._empty_plot(self.detail_plot, self.detail_title.get())
            return
        p = q.latest
        if self.detail_key != q.series.key:
            self.detail_scroll.yview_moveto(0)
        bounds = self._sync_dates([q.series.key], self.detail_dates, self.detail_start, self.detail_end,
                                  self.detail_period.get(), reset=self.detail_key != q.series.key)
        self._set_detail_price_context(q.series.key, p)
        self.detail_title.set(self._quote_name(q))
        identifiers = product_identifiers.for_series(q.series)
        self.detail_identifiers.set(identifiers.caption(self.language, compact=True))
        for field, value in self.detail_identifier_values.items():
            value.set(identifiers.transport_display(self.language) if field == "un" else identifiers.text(field) or "—")
        self.detail_identifier_note.set(
            identifiers.caption(self.language) + "\n\n" + identifiers.description(self.language))
        basis = market.trade_basis(p, q.series) if p else q.series.basis
        if not isinstance(basis, str):
            basis = "—"  # Structured metadata cannot be presented as a verified trade term.
        if self.language != "zh-TW" and any("\u4e00" <= c <= "\u9fff" for c in basis):
            terms = " / ".join(t for t in ("EXW", "FOB", "CFR", "CIF", "DAP") if t in basis)
            basis = market.label(market.REGIONS, q.series.region, self.language) + " " + terms
        lines = [basis, market.label(market.QUOTE_TYPES, q.series.quote_type, self.language),
                 market.label(market.STATES, q.state, self.language)]
        if p:
            lines += [self.tx(f"報價日期：{p.day}", f"Quote date: {p.day}"),
                      self.tx(f"有效期間至：{p.valid_through or '—'}", f"Valid through: {p.valid_through or '—'}"),
                      self.tx("來源：", "Source: ") + market.label(market.SOURCE_NAMES, q.source, self.language)]
            if p.confirmed_on:
                lines += [self.tx(f"不調價公告確認：{p.confirmed_on}", f"Unchanged-price confirmation: {p.confirmed_on}")]
        cached = self.quote_fx.get(q.series.key)
        if p and cached and cached[0] == p and cached[1] is not None:
            lines.append(f"USD: {number(cached[1])} {usd_unit(p.unit)}")
            if rate := fx_label(cached[2], self.tx):
                lines.append(rate)
        self.detail_info.set("\n".join(lines))
        self.quote_producers.display(q)
        self.detail_generation += 1
        generation = self.detail_generation
        start, end = self.detail_start.get(), self.detail_end.get()
        if not bounds:
            self._empty_plot(self.detail_plot, self.tx("尚無歷史報價。", "No historical quotes yet."))
            return
        try:
            bounds.validate(start, end)
        except ValueError as exc:
            self._empty_plot(self.detail_plot, self._error_message(str(exc)))
            return
        self._empty_plot(self.detail_plot, self.tx("正在讀取走勢…", "Loading trend…"))
        def work():
            if date.fromisoformat(start) > date.fromisoformat(end):
                raise ValueError("Start date must precede end date")
            with closing(db.connect(readonly=True)) as conn:
                conn.execute("BEGIN")
                data = market.MarketData(conn)
                native = market.compare(data, [q.series.key], start, end)
                usd = market.compare(data, [q.series.key], start, end, currency="USD")
                converted, fx = data.fx(p) if p else (None, "")
                return native, fx, converted, p.unit if p else "", usd
        if not self.owner.smoke:
            self._work("detail", generation, work)

    def _set_detail_price_context(self, key, point):
        if self.detail_key != key or self.detail_native_point != point:
            self.detail_display_usd = False
            self.detail_converted_price = None
        self.detail_key = key
        self.detail_native_point = point
        cached = self.quote_fx.get(key)
        if cached and cached[0] == point:
            self.detail_converted_price = cached[1]
        self._render_detail_price()

    def _render_detail_price(self):
        p = self.detail_native_point
        can_convert = bool(p and (p.currency != "USD" or p.unit.startswith("UScent/"))
                           and self.detail_converted_price is not None)
        self.detail_price_switch.configure(state="normal" if can_convert else "disabled")
        if not can_convert:
            self.detail_display_usd = False
        value = self.detail_converted_price if self.detail_display_usd else p.value if p else None
        unit = usd_unit(p.unit) if self.detail_display_usd else display_unit(p.unit) if p else ""
        self.detail_price.set(f"{number(value)}  {unit}" if p else "—")

    def _toggle_detail_price(self):
        if str(self.detail_price_switch.cget("state")) == "disabled":
            return
        self.detail_display_usd = not self.detail_display_usd
        self._render_detail_price()
        if self.detail_payload is not None:
            self._plot(self.detail_payload, detail=True)

    def _star_clicked(self, event):
        key = self.table.identify_row(event.y)
        if key and self.table.identify_column(event.x) == "#0":
            self.table.selection_set(key)
            self._favorite(key)
            return "break"
        return None

    def _favorite(self, key=None):
        q = self.by_key.get(key) if key else self._current()
        if not q:
            return
        keys = list(self.prefs.favorites)
        keys.remove(q.series.key) if q.series.key in keys else keys.append(q.series.key)
        try:
            self._save_preferences(replace(self.prefs, favorites=tuple(keys)))
        except (OSError, ValueError) as exc:
            messagebox.showerror(self.owner.app_name, str(exc), parent=self)
            return
        self._filter()
        self.compare_picker.update_quotes(self.quotes, self.selected, self.prefs.favorites)

    def _save_preferences(self, preferences):
        if not self.owner.smoke:
            market_settings.save(preferences)
        self.prefs = preferences

    def _add_compare(self):
        q = self._current()
        if q:
            self._toggle_compare(q.series.key, add_only=True)
        self.show("compare")

    def _toggle_compare(self, key, *, add_only=False):
        if key in self.selected:
            if not add_only:
                self.selected.remove(key)
        elif len(self.selected) < 4:
            self.selected.append(key)
        else:
            self.compare_info.set(self.tx("已選四項，請先點選「移除」再加入另一項。",
                                          "Four series selected. Remove one before adding another."))
            return
        self._draw_comparison()

    def _remove_clicked(self, event):
        key = self.compare_details.identify_row(event.y) if event.keysym != "Delete" else next(iter(self.compare_details.selection()), "")
        if key and (event.keysym == "Delete" or self.compare_details.identify_column(event.x) == "#6"):
            self._remove_comparison(key)
            return "break"
        return None

    def _remove_comparison(self, key):
        if key in self.selected:
            self.selected.remove(key)
            self._draw_comparison()

    def _refresh_remove_buttons(self):
        for button in self.remove_buttons.values():
            button.destroy()
        self.remove_buttons = {}
        for key in self.selected:
            self.remove_buttons[key] = remove_button(
                self.compare_details, command=lambda item=key: self._remove_comparison(item))
        self.after_idle(self._position_remove_buttons)

    def _position_remove_buttons(self, _event=None):
        for key, button in self.remove_buttons.items():
            bounds = self.compare_details.bbox(key, "remove")
            if not bounds:
                button.place_forget()
                continue
            x, y, width, height = bounds
            button.set_background(theme.SELECTION if key in self.compare_details.selection() else theme.WHITE)
            button.place(x=x + 2, y=y + 2, width=width - 4, height=height - 4)

    def _compare_preview(self, event):
        q = self.by_key.get(self.compare_details.identify_row(event.y))
        if q:
            self.compare_info.set(series_label(q, self.language))

    def _empty_plot(self, container, message):
        for child in container.winfo_children():
            child.destroy()
        ttk.Label(container, text=message, style="Card.TLabel", justify="center",
                  wraplength=480).pack(expand=True, padx=18, pady=16)

    def _comparison_empty(self):
        self.compare_display_usd = False
        self._render_comparison_currency()
        self.mode.set(self.preferred_comparison_mode)
        self.compare_info.set(self.tx("在左側點選商品即可開始，選取清單可逐項移除。",
                                      "Click commodities on the left to begin. Remove individual items from the selection."))
        self.compare_note = self.compare_info.get()
        self._empty_plot(self.compare_plot, self.tx("選擇商品，查看市場走勢\n支援日價、月價與季價，最多四條線。",
                                                   "Choose commodities to explore trends\nDaily, monthly and quarterly quotes, up to four lines."))

    def _error_message(self, error):
        if "Invalid isoformat" in error:
            return self.tx("請輸入有效日期，格式為 YYYY-MM-DD。", "Enter a valid date in YYYY-MM-DD format.")
        if error.startswith("Available dates: "):
            return self.tx("日期必須在現有資料範圍內：", "Available dates: ") + error.removeprefix("Available dates: ")
        if error == "day is out of range for month" or error == "month must be in 1..12":
            return self.tx("請輸入有效的年月日。", "Enter a valid calendar date.")
        return self.tx("開始日期必須早於或等於結束日期。", "Start date must precede end date.") if error == "Start date must precede end date" else error

    def _clear_compare(self):
        self.selected.clear()
        self._draw_comparison()

    def _period_changed(self):
        self.comparison_custom_dates = False
        self._sync_dates(self.selected, self.comparison_dates, self.start, self.end, self.period.get(), reset=True)
        self._draw_comparison()

    def _comparison_dates_changed(self):
        self.comparison_custom_dates = True
        self._draw_comparison()

    def _comparison_mode_changed(self):
        self.preferred_comparison_mode = self.mode.get()
        self._draw_comparison()

    def _render_comparison_currency(self):
        payload = self.compare_payload
        usd = payload[4] if payload and len(payload) > 4 else None
        convertible = bool(usd and any(
            p.currency != "USD" or p.unit.startswith("UScent/")
            for values in usd.series.values() for p, _ in values))
        self.compare_currency_switch.configure(
            state="normal" if convertible or self.compare_display_usd else "disabled")
        self.comparison_price_mode.configure(
            text=self.tx("美金走勢", "USD prices") if self.compare_display_usd else
            self.tx("原價走勢", "Native prices"))

    def _toggle_comparison_currency(self):
        if str(self.compare_currency_switch.cget("state")) == "disabled":
            return
        self.compare_display_usd = not self.compare_display_usd
        self._render_comparison_currency()
        if self.compare_payload is not None:
            self._plot(self.compare_payload, detail=False)

    def _displayed_comparison(self, payload, *, detail):
        usd = self.detail_display_usd if detail else self.compare_display_usd
        return payload[4] if usd and len(payload) > 4 else payload[0]

    def _draw_comparison(self):
        self.compare_generation += 1
        self.compare_payload = None
        self.chart_canvas = None
        self.zoom_button.configure(state="disabled")
        self.compare_currency_switch.configure(state="disabled")
        self.compare_picker.update_quotes(self.quotes, self.selected, self.prefs.favorites)
        self._comparison_rows()
        bounds = self._sync_dates(self.selected, self.comparison_dates, self.start, self.end, self.period.get(),
                                  reset=not self.comparison_custom_dates
                                  and self.comparison_dates[0].bounds != self._date_bounds(self.selected))
        if not self.selected:
            self._comparison_empty()
            return
        if not bounds:
            self.compare_info.set(self.tx("所選商品尚無歷史報價。", "No historical quotes for the selected commodities."))
            self.compare_note = self.compare_info.get()
            self._empty_plot(self.compare_plot, self.compare_info.get())
            return
        keys, start, end, mode = self.selected[:], self.start.get(), self.end.get(), self.preferred_comparison_mode
        try:
            bounds.validate(start, end)
        except ValueError as exc:
            message = self._error_message(str(exc))
            self._comparison_rows(market.Comparison(mode, {}, None,
                                  unavailable={k: "invalid_period" for k in keys}))
            self.compare_info.set(message)
            self.compare_note = message
            self._empty_plot(self.compare_plot, message)
            return
        self.compare_info.set(self.tx("正在讀取走勢…", "Loading trends…"))
        self.compare_note = self.compare_info.get()
        self._empty_plot(self.compare_plot, self.tx("正在讀取走勢…", "Loading trends…"))
        def work():
            with closing(db.connect(readonly=True)) as conn:
                conn.execute("BEGIN")
                data = market.MarketData(conn)
                native = market.compare(data, keys, start, end, mode)
                usd = market.compare(data, keys, start, end, mode, currency="USD")
                return native, "", None, "", usd
        if not self.owner.smoke:
            self._work("compare", self.compare_generation, work)

    def _comparison_rows(self, result=None):
        reasons = {"no_observations": self.tx("本期間無報價", "No period quotes"),
                   "unknown_series": self.tx("來源已移除", "Series unavailable"),
                   "basis_changed": self.tx("報價口徑改變", "Basis changed"),
                   "invalid_period": self.tx("期間無效", "Invalid dates"),
                   "zero_base": self.tx("起點價格為零", "Zero base price"),
                   "missing_fx": self.tx("無對應歷史匯率", "No historical exchange rate")}
        self.compare_details.delete(*self.compare_details.get_children())
        for i, key in enumerate(self.selected):
            q = self.by_key.get(key)
            points = result.series.get(key, []) if result else []
            status = reasons.get(result.unavailable.get(key), "") if result else self.tx("讀取中…", "Loading…")
            base = result.base_dates.get(key, "") if result else ""
            if result and points and not base:
                base = points[0][0].day
            tag = f"line{i}"
            self.compare_details.tag_configure(tag, foreground=theme.CHART_COLORS[i])
            self.compare_details.insert("", "end", iid=key, values=(
                f"{i + 1}. " + (self._quote_name(q) if q else key),
                (market.label(market.REGIONS, q.series.region, self.language) + " / " +
                 market.label(market.QUOTE_TYPES, q.series.quote_type, self.language)) if q else "—",
                len(points) if result else "…",
                status or base,
                display_unit(result.unit(key)) if result and points else
                display_unit(usd_unit(q.latest.unit) if self.compare_display_usd else q.latest.unit)
                if q and q.latest else "—", ""),
                tags=("unavailable" if status and result else tag,))
        self._refresh_remove_buttons()

    def _plot(self, payload, *, detail, target=None):
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        from matplotlib.dates import AutoDateLocator, ConciseDateFormatter, date2num
        from matplotlib.figure import Figure

        native, fx, converted = payload[:3]
        if detail and target is None:
            self.detail_payload = payload
            self.detail_canvas = None
            self.detail_converted_price = converted
            self._render_detail_price()
        elif not detail and target is None:
            self.compare_payload = payload
            self.chart_canvas = None
            self.zoom_button.configure(state="disabled")
            self._render_comparison_currency()
        result = self._displayed_comparison(payload, detail=detail)
        native_unit = payload[3] if len(payload) > 3 else next(
            (p.unit for pp in native.series.values() for p, _ in pp), "")
        container = target if target is not None else self.detail_plot if detail else self.compare_plot
        if not detail and target is None:
            self._comparison_rows(result)
            # Reflect the actual chart while retaining the user's native-price
            # preference, so removing the incompatible series restores prices.
            self.mode.set(result.mode)
        if not any(result.series.values()):
            message = self.tx("所選期間沒有可繪製的同口徑報價。\n請延長期間，或移除清單中無資料的商品。",
                              "No comparable quotes to plot in this period.\nExtend the period or remove unavailable commodities.")
            if result.missing_fx:
                message = self.tx("所選期間缺少對應歷史匯率，無法繪製美金走勢。",
                                  "Historical exchange rates are unavailable for USD prices in this period.")
            self._empty_plot(container, message)
            if not detail:
                self.compare_info.set(message)
                self.compare_note = message
                ttk.Button(container, text=self.tx("查看近三年", "Show last 3 years"),
                           command=lambda: (self.period.set("1095"), self._period_changed())).pack(pady=(0, 15))
            return
        for child in container.winfo_children():
            child.destroy()
        fig = Figure(figsize=(4, 2.6) if detail else (9, 4.5), dpi=100, facecolor=theme.WHITE,
                     layout="constrained")
        ax = fig.add_subplot(facecolor=theme.WHITE)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["left", "bottom"]].set_color(theme.SPINE)
        ax.grid(axis="y", color=theme.GRID)
        hover = []
        for i, (key, values) in enumerate(result.series.items()):
            if not values:
                continue
            x = [date.fromisoformat(p.day) for p, _ in values]
            y = [float(v) for _, v in values]
            # Plot actual quote dates only. Monthly/quarterly data retains its cadence.
            index = self.selected.index(key) if not detail and key in self.selected else i
            q = self.by_key.get(key)
            name = series_label(q, "en") if q else key
            ax.plot(x, y, color=theme.CHART_COLORS[index], linewidth=1.8, label=f"{index + 1}. {name}",
                    marker="o" if len(x) < 25 else None, markersize=4)
            for j, (d, v, (p, _)) in enumerate(zip(x, y, values, strict=True)):
                unit = display_unit(result.unit(key))
                price = result.quote_price(key, j)
                hover.append((date2num(d), v, p.day, f"{number(price)} {unit}".strip()))
        locator = AutoDateLocator(minticks=3, maxticks=5 if detail else 9)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(ConciseDateFormatter(locator))
        ax.tick_params(labelsize=8 if detail else 10, colors=theme.INK)
        ax.set_ylabel(self.tx("指數（起點＝100）", "Index (start = 100)") if result.mode == "indexed" else
                      display_unit(next((result.unit(key) for key, pp in result.series.items() if pp), "Price")), fontsize=9, color=theme.INK)
        # The colored, numbered selection table is the legend and stays readable
        # even when several markets have identical commodity names.
        tooltip_width = max((len(line) for point in hover for line in point[2:]), default=0)
        annotation = ax.annotate("", xy=(0, 0), xytext=(10, 10), textcoords="offset points",
                                 bbox={"boxstyle": "round,pad=0.4", "fc": theme.WHITE, "ec": theme.TOOLTIP_BORDER},
                                 fontsize=8, color=theme.INK, fontfamily="monospace", zorder=10)
        annotation.set_visible(False)
        # Hover text must not participate in constrained-layout measurements. A changing
        # text box would otherwise resize the axes while the pointer crosses data points.
        annotation.set_in_layout(False)
        canvas = FigureCanvasTkAgg(fig, master=container)
        root = self._root()
        if not hasattr(root, "feedstock_charts"):
            root.feedstock_charts = weakref.WeakSet()
        root.feedstock_charts.add(canvas)
        if self.language in {"zh-TW", "ja", "ko"}:
            from matplotlib import font_manager
            family = getattr(root, "feedstock_ui_font", "")
            alternatives = {"zh-TW": ["Microsoft JhengHei", "PingFang TC", "Noto Sans CJK TC"],
                            "ja": ["Yu Gothic", "Hiragino Sans", "Noto Sans CJK JP"],
                            "ko": ["Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans CJK KR"]}
            candidate = font_manager.findfont(font_manager.FontProperties(
                family=[family, *alternatives[self.language], "DejaVu Sans"]))
            ax.yaxis.label.set_fontproperties(font_manager.FontProperties(fname=candidate, size=9))
        theme.figure_fonts(canvas)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)
        hover_state = {"point": None, "position": None}

        def motion(event):
            if event.inaxes is not ax or event.xdata is None or not hover or event.x is None or event.y is None:
                if not annotation.get_visible():
                    return
                annotation.set_visible(False)
                hover_state.update(point=None, position=None)
            else:
                def distance(entry):
                    px, py = ax.transData.transform(entry[:2])
                    return (px - event.x) ** 2 + (py - event.y) ** 2

                point_index, (x, y, day, price) = min(enumerate(hover), key=lambda item: distance(item[1]))
                position = (event.x > ax.bbox.x0 + ax.bbox.width / 2,
                            event.y > ax.bbox.y0 + ax.bbox.height / 2)
                if (annotation.get_visible() and hover_state["point"] == point_index
                        and hover_state["position"] == position):
                    return
                annotation.xy = (x, y)
                annotation.set_text(f"{day:<{tooltip_width}}\n{price:<{tooltip_width}}")
                annotation.set_position((-10 if position[0] else 10, -10 if position[1] else 10))
                annotation.set_horizontalalignment("right" if position[0] else "left")
                annotation.set_verticalalignment("top" if position[1] else "bottom")
                annotation.set_visible(True)
                hover_state.update(point=point_index, position=position)
            canvas.draw_idle()

        canvas.mpl_connect("motion_notify_event", motion)
        canvas.feedstock_hover = {"annotation": annotation, "motion": motion, "points": hover}
        if target is not None:
            return canvas
        if detail:
            self.detail_canvas = canvas
            if fx and converted is not None and not self.quote_fx.get(self.detail_key):
                details = [f"USD: {number(converted)} {usd_unit(native_unit)}"]
                if rate := fx_label(fx, self.tx):
                    details.append(rate)
                self.detail_info.set(self.detail_info.get() + "\n" + "\n".join(details))
        else:
            self.chart_canvas = canvas
            self.compare_payload = payload
            self.zoom_button.configure(state="normal")
            note = self.tx("僅畫實際報價；表格顏色與編號對應各條線。", "Actual quotes only; table colors and numbers identify each line.")
            if result.mode == "indexed":
                note += self.tx(" 每項首筆報價＝100，起點日期列於上表。", " Each first quote = 100; baseline dates are listed above.")
            else:
                note += (self.tx(" 美金價格同單位疊圖；不同規格或條件不計價差。",
                                 " USD prices share units; different specifications or terms have no spread.")
                         if result.currency == "USD" else
                         self.tx(" 原價同單位疊圖；不同規格或條件不計價差。",
                                 " Native prices share units; different specifications or terms have no spread."))
            if result.native_fallback:
                note = self.tx("單位或幣別不同，已自動改用起點＝100。 ", "Different units or currencies: switched to Start = 100. ") + note
            if any(len(pp) == 1 for pp in result.series.values()):
                note += self.tx(" 單筆報價以圓點表示，可延長期間。", " A single quote appears as a dot; extend the period for more history.")
            if result.missing_fx:
                count = sum(result.missing_fx.values())
                note += self.tx(f" {count} 筆缺少對應歷史匯率，未納入美金走勢。",
                                f" {count} quotes without historical exchange rates are omitted from USD trends.")
            if result.spread:
                note += self.tx(f"  價差（前者－後者）：{number(result.spread[1])} · {result.spread[0]}",
                                f"  Spread (first − second): {number(result.spread[1])} · {result.spread[0]}")
            self.compare_info.set(note)
            self.compare_note = note
        return canvas

    def _zoom_comparison(self):
        from matplotlib.backends.backend_tkagg import NavigationToolbar2Tk

        if self.compare_payload is None:
            return None
        window = tk.Toplevel(self)
        window.title(self.tx("走勢比較圖表", "Trend comparison chart"))
        window.configure(background=theme.PAPER)
        window.geometry(f"{min(1150, window.winfo_screenwidth() - 80)}x{min(760, window.winfo_screenheight() - 100)}")
        window.minsize(720, 480)
        legend = ttk.Frame(window, padding=12)
        legend.pack(fill="x")
        result = self._displayed_comparison(self.compare_payload, detail=False)
        for i, key in enumerate(self.selected):
            if key in result.series:
                q = self.by_key.get(key)
                ttk.Label(legend, text=f"{i + 1}. " + (series_label(q, self.language) if q else key),
                          foreground=theme.CHART_COLORS[i], wraplength=1050).pack(anchor="w")
        plot = ttk.Frame(window, style="Card.TFrame")
        plot.pack(fill="both", expand=True)
        canvas = self._plot(self.compare_payload, detail=False, target=plot)

        class Toolbar(NavigationToolbar2Tk):
            toolitems = tuple(t for t in NavigationToolbar2Tk.toolitems if t[0] in {"Home", "Pan", "Zoom", "Save"})

            def save_figure(self, *args):
                # The screen legend is a Tk widget; include its information in
                # exported images, then restore the uncluttered interactive plot.
                labels = [line.get_label() for line in self.canvas.figure.axes[0].lines]
                dates = [result.base_dates.get(key, "") for key, values in result.series.items() if values]
                if result.mode == "indexed":
                    labels = [f"{label} · start {day}" for label, day in zip(labels, dates, strict=True)]
                image_legend = self.canvas.figure.legend(labels=labels, loc="outside lower left",
                                                         fontsize=8, frameon=False)
                try:
                    return super().save_figure(*args)
                finally:
                    image_legend.remove()
                    self.canvas.draw_idle()

        toolbar = Toolbar(canvas, window, pack_toolbar=False)
        toolbar.configure(background=theme.SURFACE, borderwidth=0)
        translations = {"Home": self.tx("重設", "Reset"), "Pan": self.tx("移動", "Pan"),
                        "Zoom": self.tx("縮放", "Zoom"), "Save": self.tx("存圖", "Save image")}
        for child in toolbar.winfo_children():
            options = child.keys()
            if "text" in options and child.cget("text") in translations:
                child.configure(text=translations[child.cget("text")])
            if "background" in options:
                child.configure(background=theme.BUTTON)
            if "activebackground" in options:
                child.configure(activebackground=theme.BUTTON_HOVER)
            if "highlightbackground" in options:
                child.configure(highlightbackground=theme.BORDER)
            if "relief" in options:
                child.configure(relief="flat")
        toolbar.pack(side="bottom", fill="x")
        window.canvas = canvas
        window.toolbar = toolbar
        return window

    def _save_comparison(self):
        if not self.selected:
            return
        name = simpledialog.askstring(self.owner.app_name, self.tx("比較名稱", "Comparison name"), parent=self)
        if not name:
            return
        try:
            days = int(self.period.get())
            bounds = self._date_bounds(self.selected)
            if not bounds:
                return
            bounds.validate(self.start.get(), self.end.get())
            rolling = (self.start.get(), self.end.get()) == bounds.period(days)
            preset = market_settings.Preset(name.strip(), tuple(self.selected), self.preferred_comparison_mode, days,
                                            "" if rolling else self.start.get(), "" if rolling else self.end.get())
            comparisons = (*(p for p in self.prefs.comparisons if p.name != preset.name), preset)
            self._save_preferences(replace(self.prefs, comparisons=comparisons))
            self.preset_combo.set_values([p.name for p in comparisons])
            self.preset.set(preset.name)
        except (ValueError, OSError) as exc:
            messagebox.showerror(self.owner.app_name, str(exc), parent=self)

    def _delete_preset(self, name):
        comparisons = tuple(p for p in self.prefs.comparisons if p.name != name)
        if comparisons == self.prefs.comparisons:
            return
        try:
            self._save_preferences(replace(self.prefs, comparisons=comparisons))
        except (ValueError, OSError) as exc:
            messagebox.showerror(self.owner.app_name, str(exc), parent=self)
            return
        if self.preset.get() == name:
            self.preset.set("")
        self.preset_combo.set_values([p.name for p in comparisons])
        # Removing a saved name does not change the active selection or its chart.

    def _load_comparison(self, *_):
        preset = next((p for p in self.prefs.comparisons if p.name == self.preset.get()), None)
        if preset:
            self.selected = list(preset.keys)
            self.preferred_comparison_mode = preset.mode
            self.mode.set(preset.mode)
            self.period.set(str(preset.days))
            self.comparison_custom_dates = bool(preset.start and preset.end)
            bounds = self._sync_dates(self.selected, self.comparison_dates, self.start, self.end,
                                      preset.days, reset=True)
            if bounds and preset.start and preset.end:
                self.start.set(bounds.clamp(date.fromisoformat(preset.start)).isoformat())
                self.end.set(bounds.clamp(date.fromisoformat(preset.end)).isoformat())
            self._draw_comparison()

    def _render_sources(self):
        from ..config import load, load_secrets
        specs = load().series
        keys = {key for key, value in load_secrets().items() if value}
        groups = {}
        for spec in specs:
            if spec.active:
                groups.setdefault(spec.source, []).append(spec)
        selected, scroll = self.sources.selection(), self.sources.yview()
        for frame, *_ in self.source_controls.values():
            frame.destroy()
        self.source_controls.clear()
        self.source_specs = groups
        self.sources.delete(*self.sources.get_children())
        for source, group in sorted(groups.items()):
            health = self.source_health.get(source, {})
            last = health.get("last_success", "")
            enabled = market_settings.source_enabled(source, specs, set(keys), self.prefs)
            self.sources.insert("", "end", iid=source, values=(market.label(market.SOURCE_NAMES, source, self.language), len(group), last[:19] or "—",
                                                               health.get("failed", 0), ""))
            frame = tk.Frame(self.sources, background=theme.WHITE, borderwidth=0, highlightthickness=0)
            variable = tk.BooleanVar(master=self, value=enabled)
            switch = Switch(frame, variable=variable, command=lambda key=source: self._toggle_source(key))
            switch.pack(side="left", padx=(8, 4))
            label = tk.Label(frame, text=self.tx("(需要金鑰)", "(API key required)")
                             if any(s.adapter_config.get("api_key_name") for s in group) else "",
                             background=theme.WHITE, foreground=theme.INK, borderwidth=0, font=theme.font(self, "Arial", 9))
            label.pack(side="left")
            self.source_controls[source] = frame, variable, switch, label
        if selected and self.sources.exists(selected[0]):
            self.sources.selection_set(selected)
        if scroll:
            self.sources.yview_moveto(scroll[0])
        self.set_sources_busy(self._sources_busy)
        self._schedule_source_positions()

    def set_sources_busy(self, busy):
        self._sources_busy = busy
        for source, (_, _, switch, _) in self.source_controls.items():
            incomplete = all(s.adapter_config.get("setup_required") for s in self.source_specs[source])
            switch.configure(state="disabled" if busy or incomplete else "normal")

    def _schedule_source_positions(self):
        if not self._source_position_pending:
            self._source_position_pending = True
            self.after_idle(self._position_source_controls)

    def _position_source_controls(self):
        self._source_position_pending = False
        selected = set(self.sources.selection())
        for source, (frame, _, switch, label) in self.source_controls.items():
            bounds = self.sources.bbox(source, "state")
            if not bounds:
                frame.place_forget()
                continue
            x, y, width, height = bounds
            background = theme.SELECTION if source in selected else theme.WHITE
            frame.configure(background=background)
            label.configure(background=background)
            switch.set_background(background)
            frame.place(x=x+1, y=y+1, width=width-2, height=height-2)

    def _source_selected(self, *_):
        self._schedule_source_positions()
        from ..config import load, load_secrets
        selected = self.sources.selection()
        if selected:
            failed = self.source_health.get(selected[0], {}).get("errors", [])
            secrets = {key for key, value in load_secrets().items() if value}
            problems = {market_settings.source_problem(s, secrets) for s in load().series
                        if s.source == selected[0] and s.active} - {""}
            note = self.tx("來源金鑰僅儲存在此電腦。", "API keys are stored only on this computer.")
            if problems:
                note = self.tx("開啟此來源時會要求金鑰；尚待設定的管道需先完成設定。",
                               "Turning on this source requests an API key. Incomplete connections must be configured first.")
            self.source_note.set("\n".join(dict.fromkeys(failed))[:600] or note)

    def _toggle_source(self, source):
        from ..config import load, load_secrets
        _, variable, _, _ = self.source_controls[source]
        if self._sources_busy or self.owner.controller.busy:
            self._render_sources()
            return
        enabled = variable.get()
        self.sources.selection_set(source)
        specs = load().series
        group = [s for s in specs if s.source == source and s.active]
        try:
            if enabled:
                if not any(not s.adapter_config.get("setup_required") for s in group):
                    return
                secrets = load_secrets()
                names = {key for s in group if isinstance(key := s.adapter_config.get("api_key_name"), str) and key}
                if all(market_settings.source_problem(s, set(secrets)) == "setup_required" for s in group):
                    return
                for name in sorted(names):
                    title = market.label(market.SOURCE_NAMES, source, self.language)
                    value = simpledialog.askstring(title, self.tx("API KEY（儲存後開啟來源）", "API KEY (save to enable source)"),
                                                   initialvalue=secrets.get(name, ""), show="•", parent=self)
                    if not value or not value.strip():
                        return
                    if not self.owner.smoke:
                        market_settings.save_source_key(name, value)
            self._save_preferences(replace(self.prefs, sources={**self.prefs.sources,
                source: enabled}))
        except (OSError, ValueError):
            messagebox.showerror(self.owner.app_name,
                self.tx("無法儲存來源設定，請確認本機資料夾可寫入後再試。",
                        "Cannot save source settings. Check that your local data folder is writable and try again."), parent=self)
        finally:
            self._render_sources()
        self.reload()

    def open_summary(self):
        target = self.owner.preferences.resolved_output_dir() / "原物料價格總表.xlsx"
        if target.is_file():
            paths.open_path(target)
        else:
            messagebox.showinfo(self.owner.app_name, self.tx("請先重建全套 Excel。", "Rebuild all Excel reports first."), parent=self)

    def verify_widgets(self):
        """Exercise real table callbacks and TkAgg in explicit installer smoke mode.

        Synthetic points never enter SQLite or an ordinary application session.
        """
        if not self.owner.smoke:
            raise RuntimeError("Widget verification requires smoke mode")
        self.update_idletasks()
        if (self.owner.settings_button is not self.settings_button
                or self.settings_button.master is not self.sidebar_footer):
            raise ValueError("Settings must be in the sidebar")
        if len(self.sidebar_footer.winfo_children()) != 1:
            raise ValueError("The note below Settings must stay removed")
        if hasattr(self, "summary") or hasattr(self, "search_summary"):
            raise ValueError("Overview and search count subtitles must stay removed")
        if self.mode.get() != "absolute" or self.preferred_comparison_mode != "absolute":
            raise ValueError("Comparisons must initially use native prices")
        if any(isinstance(child, ttk.Button) for child in self.search_entry.master.winfo_children()):
            raise ValueError("Commodity search header must not contain an update button")
        self.show("suppliers")
        page = self.supplier_page
        if (len(page.table.get_children()) != len(page.directory.by_id)
                or len(page.directory.search(scope="major")) != 200 or not page.table.exists("formosa-plastics-corporation")):
            raise ValueError("Bundled supplier directory must contain 200 major producers")
        producer = page.directory.by_id["formosa-plastics-corporation"]
        if not any(c.email and c.products for c in producer.sales_contacts):
            raise ValueError("Product sales contacts and their evidence are missing")
        # Exercise the shipped map and data offline, including the map-to-profile path.
        page.switch("map")
        atlas = page.map
        if (not atlas.data["ports"] or not atlas.data["land"] or
                len(atlas.records) != sum(len(p.plants) for p in page.directory.by_id.values())):
            raise ValueError("World map data or plant records missing")
        atlas.show()
        self.update_idletasks()
        if not atlas.markers or not atlas.canvas.find_all():
            raise ValueError("World map did not draw factory markers")
        atlas.hide()  # Do not request live map tiles during an offline installer check.
        from io import BytesIO

        from PIL import Image

        from .map_tiles import validate_png

        tile = BytesIO()
        Image.new("RGB", (256, 256), "#e1ebec").save(tile, format="PNG")
        validate_png(tile.getvalue())
        if tk.PhotoImage(master=atlas.canvas, data=tile.getvalue()).width() != 256:
            raise ValueError("Map tile PNG cannot be displayed")
        page.country.set(next(label for label, code in page.country_options.items() if code == "TW"))
        if not atlas.records or any(g.country != "TW" for _, g in atlas.records.values()):
            raise ValueError("Plant map country filter did not select Taiwan")
        key = next(k for k, (p, g) in atlas.records.items() if p.id == "cpc-taiwan" and g.precision == "site")
        atlas.focus_record(key)
        if atlas.zoom != 15:
            raise ValueError("Factory map did not focus the verified site")
        atlas.profile()
        if page.detail_id != "cpc-taiwan":
            raise ValueError("Factory map could not open supplier profile")
        page.show_list()
        page.country.set(next(label for label, code in page.country_options.items() if not code))
        page.switch("list")
        self._open_quote_producer(producer.id)
        if page.detail_id != producer.id:
            raise ValueError("Supplier profile failed to open")
        page.show_list()
        self.show("market")
        dry_fibre = product_identifiers.lookup("cn.spot.carbon_fiber_t700_12k_guotai")
        stabilised = product_identifiers.lookup("cn.spot.dcpd_98_chuanheyuan_cb")
        if dry_fibre.transport_status != "non_dangerous" or stabilised.un != ("2048",):
            raise ValueError("Bundled UN identifiers failed grade verification")
        today = date.today()
        today_iso = today.isoformat()
        previous_iso = (today - timedelta(days=1)).isoformat()
        quotes = []
        chart = {}
        sources = ("baiinfo_lead", "mysteel_hot", "mysteel_tip", "fixture")
        grades = ("★Shared item", "Shared item", "★Steel item", "Plain item")
        for n in range(4):
            key = f"smoke.series.{n}"
            unit, currency = ("TWD/MT", "TWD") if n == 0 else ("USD/bbl", "USD")
            s = market.Series(key, n, f"Sample {n}", f"Sample {n}", "petrochem", "", grades[n],
                              "us", "Test", sources[n], "Fixture", "B", "spot", True, {})
            a = market.Point(key, previous_iso, Decimal(100+n), unit, currency, "B", "spot",
                             "", 1, today_iso + "T00:00:00Z", "", "", None, n, {})
            b = replace(a, day=today_iso,
                         value=a.value + (Decimal("1000.25") if n == 0 else Decimal(10)))
            quotes.append(market.Quote(s, b, a, "current"))
            chart[key] = [(a, Decimal(100)), (b, b.value / a.value * 100)]
        self.quotes = quotes
        self.by_key = {q.series.key: q for q in quotes}
        self.history_limits = {q.series.key: (previous_iso, today_iso) for q in quotes}
        self._fill_filters()
        source_options = tuple(self.filters["source"][1]["values"])
        grade_options = tuple(self.filters["grade"][1]["values"])
        mysteel = market.label(market.SOURCE_NAMES, "mysteel_hot", self.language)
        if (any("(" in value or "baiinfo_lead" in value for value in source_options)
                or self.filter_values["source"].get(mysteel) != ("mysteel_hot", "mysteel_tip")
                or any(value.startswith("★") for value in grade_options)
                or self.filter_values["grade"].get("Shared item") != ("Shared item",)):
            raise ValueError("Source and item filters must hide internal codes and family stars")
        probe_series = replace(quotes[0].series, key="cn.spot.hdpe_cngold",
                               name="HDPE 5000S", english="HDPE 5000S", grade="★聚乙烯")
        probe = replace(quotes[0], series=probe_series)
        self.quotes = [probe]
        self.by_key[probe_series.key] = probe
        self._fill_filters()
        self._filter()
        first_cell = self.table.item(probe_series.key, "values")[0]
        expected = self.tx("高密度聚乙烯（5000S）", "High-Density Polyethylene (5000S)")
        style = ttk.Style(self)
        row_font = tkfont.Font(self, font=style.lookup("Commodity.Treeview", "font"))
        if (first_cell.splitlines() != [expected, "HDPE"]
                or self.table.heading("name", "text") != self.tx("商品\n品項", "Commodity\nItem")
                or int(style.lookup("Commodity.Treeview", "rowheight")) < row_font.metrics("linespace") * 2 + 8
                or self.table.column("name", "width") != 180
                or self.filter_values["grade"].get("HDPE") != ("HDPE",)):
            raise ValueError("Commodity table must show a complete localized name above its English abbreviation")
        self.table.column("name", width=260)
        self._fill_filters()
        if self.table.column("name", "width") != 260:
            raise ValueError("Refreshing commodities must preserve the user's column widths")
        self.table.column("name", width=180)
        self.filters["grade"][0].set("HDPE")
        self._filter()
        if self.table.get_children() != (probe_series.key,):
            raise ValueError("Abbreviation filter did not select its commodity")
        self.filters["grade"][0].set(self.tx("全部", "All"))
        self.quotes, self.by_key = quotes, {q.series.key: q for q in quotes}
        self._fill_filters()
        self._filter()
        self.rankings.update_quotes(quotes)
        if tuple(self.rankings.buttons) != market.INDUSTRY_ORDER or len(self.rankings.tables[0].get_children()) != 4:
            raise ValueError("Industry rankings failed")
        first_ranking = self.rankings.tables[0].item(self.rankings.tables[0].get_children()[0], "values")
        if (self.rankings.tables[0].heading("price", "text") != self.tx("價格", "Price")
                or self.rankings.tables[0].heading("change", "text") != self.tx("漲跌", "Change")
                or str(self.rankings.tables[0].column("change", "anchor")) != "center"
                or first_ranking[4] != "NTD/MT"):
            raise ValueError(
                "Overview price headings, alignment or NTD unit are incorrect: "
                f"price={self.rankings.tables[0].heading('price', 'text')!r}, "
                f"change={self.rankings.tables[0].heading('change', 'text')!r}, "
                f"anchor={self.rankings.tables[0].column('change', 'anchor')!r}, "
                f"unit={first_ranking[4]!r}"
            )
        if tuple(self.rankings.primary_frequencies) != ("daily", "W", "M"):
            raise ValueError("Overview must expose only daily, weekly and monthly frequencies")
        for frequency in ("W", "M"):
            current, previous = market_periods.completed_periods(frequency, today)
            period_quotes, histories = [], {}
            for n, value in enumerate(("110", "90", "100")):
                key = f"smoke.average.{frequency}.{n}"
                period_quotes.append(replace(quotes[0], series=replace(quotes[0].series, key=key)))
                histories[key] = [replace(quotes[0].latest, key=key, day=current.first.isoformat(),
                                           value=Decimal(value), confirmed_on=None)]
                if n < 2:
                    histories[key].append(replace(quotes[0].previous, key=key, day=previous.first.isoformat(),
                                                   value=Decimal(100), confirmed_on=None))
            averages = market_periods.average_quotes(period_quotes, histories, frequency, today)
            self.rankings.update_quotes(quotes, {frequency: averages})
            self.rankings.primary_frequencies[frequency].invoke()
            table = self.rankings.tables[0]
            if (table.get_children() != (period_quotes[0].series.key,)
                    or self.rankings.tables[1].get_children() != (period_quotes[1].series.key,)
                    or tuple(map(len, self.rankings.groups["petrochem"])) != (1, 1, 1)
                    or table.item(period_quotes[0].series.key, "values")[-1] != current.label
                    or table.heading("price", "text") != self.tx("平均價", "Average price")
                    or self.rankings.tables[2].item(period_quotes[2].series.key, "values")[2] != "—"):
                raise ValueError("Previous-period averages must use daily history, show ranges and retain missing comparisons")
            prior_table = self.rankings.tables[3]
            prior = prior_table.item(period_quotes[0].series.key, "values")
            missing = prior_table.item(period_quotes[2].series.key, "values")
            if (len(prior_table.get_children()) != 3 or prior[3] != "100" or prior[-1] != previous.label
                    or missing[3] != "—" or missing[-1] != previous.label
                    or "change" in prior_table.cget("displaycolumns")):
                raise ValueError("Prior-period table must show the exact comparison mean, range and missing prices")
            self.rankings.choose("inorganic")
            if any(table.get_children() for table in self.rankings.tables):
                raise ValueError("Empty industry rankings must stay empty")
            self.rankings.choose("petrochem")
        self.rankings.update_quotes(quotes)
        self.rankings.primary_frequencies["daily"].invoke()
        stale_day = (market.daily_ranking_cutoff(today) - timedelta(days=1)).isoformat()
        stale = replace(quotes[0], series=replace(quotes[0].series, key="smoke.stale.daily"),
                        latest=replace(quotes[0].latest, key="smoke.stale.daily", day=stale_day),
                        previous=replace(quotes[0].previous, key="smoke.stale.daily",
                                         day=(date.fromisoformat(stale_day) - timedelta(days=1)).isoformat()))
        self.rankings.update_quotes([*quotes, stale])
        if ("smoke.stale.daily" in self.rankings.tables[0].get_children()
                or self.tx("近三天", "Past three days") not in self.rankings.heading.get()):
            raise ValueError("Daily rankings must exclude quotes older than three days")
        self.rankings.update_quotes(quotes)
        all_industries = []
        for industry in market.INDUSTRY_ORDER:
            for n, value in enumerate([*range(101, 117), *range(84, 100), 100]):
                key = f"smoke.unlimited.{industry}.{n}"
                all_industries.append(replace(quotes[0], series=replace(quotes[0].series, key=key, industry=industry),
                    latest=replace(quotes[0].latest, key=key, value=Decimal(value)),
                    previous=replace(quotes[0].previous, key=key, value=Decimal(100))))
        self.rankings.update_quotes(all_industries)
        for industry in market.INDUSTRY_ORDER:
            self.rankings.choose(industry)
            if tuple(len(t.get_children()) for t in self.rankings.tables) != (16, 16, 1, 33):
                raise ValueError("Every industry must show all gainers, decliners and unchanged quotes")
            flat = self.rankings.tables[2].item(self.rankings.tables[2].get_children()[0], "values")
            if flat[2] != "0.00%":
                raise ValueError("Unchanged quotes must not be presented as gains or losses")
            for key in self.rankings.tables[3].get_children():
                prior = self.rankings.tables[3].item(key, "values")
                if prior[3] != "100" or prior[-1] != quotes[0].previous.display_day:
                    raise ValueError("Daily prior prices must match the actual quote used by percentage changes")
        self.show("market")
        self.update_idletasks()
        frames = self.rankings.list_frames
        if (len(frames) != 4 or any(int(frame.grid_info().get("columnspan", 1)) != 1 for frame in frames)
                or max(frame.winfo_width() for frame in frames) - min(frame.winfo_width() for frame in frames) > 1
                or frames[3].winfo_x() <= frames[2].winfo_x()):
            raise ValueError("Overview must show four equal-width cards with prior prices to the right of unchanged")
        if any(len(frame.winfo_children()) != 2 for frame in frames):
            raise ValueError("Ranking cards must contain only the title and table, without footer descriptions")
        self.rankings.choose("petrochem")
        tick = 10000

        def click_ranking(table, key, *, double=False):
            nonlocal tick
            table.see(key)
            self.update_idletasks()
            x, y, width, height = table.bbox(key, "name")
            tick += 1000
            position = {"x": x + min(20, width // 2), "y": y + height // 2}
            table.event_generate("<ButtonPress-1>", **position, time=tick)
            table.event_generate("<ButtonRelease-1>", **position, time=tick + 20)
            self.winfo_toplevel().update()
            if double:
                table.event_generate("<ButtonPress-1>", **position, time=tick + 100)
                table.event_generate("<ButtonRelease-1>", **position, time=tick + 120)
                self.winfo_toplevel().update()

        opened, open_quote = [], self.rankings.open_quote
        prior_table = self.rankings.tables[3]
        try:
            self.rankings.open_quote = opened.append
            for table in self.rankings.tables[:3]:
                for origin, key in ((table, table.get_children()[-1]),
                                    (prior_table, table.get_children()[0])):
                    click_ranking(origin, key)
                    for linked in self.rankings.tables:
                        expected = (key,) if linked.exists(key) else ()
                        if linked.selection() != expected or (expected and not linked.bbox(key)):
                            raise ValueError("A single ranking click must highlight and reveal the matching series in both tables")
                    if opened or self.current_page != "market":
                        raise ValueError("Single ranking clicks must keep the overview visible")
                    counterpart = prior_table if origin is table else table
                    counterpart.yview_moveto(0 if counterpart.index(key) > len(counterpart.get_children()) // 2 else 1)
                    self.winfo_toplevel().update()
                    click_ranking(origin, key)
                    if not counterpart.bbox(key):
                        raise ValueError("Clicking an already selected commodity must reveal a manually scrolled-away counterpart")
            key = self.rankings.tables[0].get_children()[0]
            click_ranking(self.rankings.tables[0], key, double=True)
            if opened != [key]:
                raise ValueError("Double-click must open the selected commodity exactly once")
            self.rankings.choose("inorganic")
            self.winfo_toplevel().update()
            if any(table.selection() for table in self.rankings.tables):
                raise ValueError("Switching industries must clear unrelated highlights")
        finally:
            self.rankings.open_quote = open_quote
        self.rankings.choose("petrochem")
        self.rankings.update_quotes(quotes)
        key = self.rankings.tables[0].get_children()[0]
        click_ranking(self.rankings.tables[3], key, double=True)
        if self.current_page != "search" or self.table.selection() != (key,):
            raise ValueError("Double-click in prior prices must retain navigation to the exact commodity")
        self.show("market")
        actions, start_job = [], self.owner._start_job
        try:
            self.owner._start_job = lambda kind, daily: actions.append((kind, daily))
            self.update_all()
            self.check_all()
        finally:
            self.owner._start_job = start_job
        if actions != [("refresh", True), ("refresh", False)]:
            raise ValueError("Routine update and full check must use different refresh modes")
        self.show("sources")
        self.update_idletasks()
        if "census_trade" in self.sources.get_children():
            raise ValueError("Removed source must not appear in source management")
        source = self.sources.get_children()[0]
        self.sources.see(source)
        self.update_idletasks()
        self._position_source_controls()
        frame, variable, switch, _label = self.source_controls[source]
        if not frame.winfo_ismapped() or switch.cget("text"):
            raise ValueError("Source needs a visible inline switch")
        self.set_sources_busy(True)
        if not switch.instate(("disabled",)):
            raise ValueError("Source switches must be locked while updating")
        self.set_sources_busy(False)
        self.sources.yview_moveto(0)
        self.update_idletasks()
        self._position_source_controls()
        if any(frame.winfo_ismapped() and not self.sources.bbox(source, "state")
               for source, (frame, *_) in self.source_controls.items()):
            raise ValueError("Scrolled source switches must follow their rows")
        if self.pages["market"] is self.pages["search"]:
            raise ValueError("Overview and commodity search must be separate pages")
        source_var = self.filters["source"][0]
        source_var.set(mysteel)
        self._filter()
        if set(self.table.get_children()) != {quotes[1].series.key, quotes[2].series.key}:
            raise ValueError("Grouped source filter dropped identically named source adapters")
        source_var.set(self.tx("全部", "All"))
        grade_var = self.filters["grade"][0]
        grade_var.set("Shared item")
        self._filter()
        if set(self.table.get_children()) != {quotes[0].series.key, quotes[1].series.key}:
            raise ValueError("Clean item filter did not retain all matching family values")
        grade_var.set(self.tx("全部", "All"))
        self.search.set("Sample")
        self._filter()
        if len(self.table.get_children()) != 4:
            raise ValueError("Dashboard search did not render four rows")
        first_search = self.table.item(quotes[0].series.key, "values")
        if (self.table.heading("price", "text") != self.tx("價格", "Price")
                or self.table.heading("change", "text") != self.tx("漲跌", "Change")
                or str(self.table.column("change", "anchor")) != "center"
                or first_search[2] != "NTD/MT"
                or self.favorites_check.cget("text") != self.tx("顯示收藏", "Show favorites")
                or self.compare_picker.favorites_check.cget("text") != self.tx("顯示收藏", "Show favorites")):
            raise ValueError("Search price headings, alignment, NTD unit or favorite copy are incorrect")
        for control, variable in (
            (self.favorites_check, self.favorites_only),
            (self.compare_picker.favorites_check, self.compare_picker.only_favorites),
        ):
            if control.cget("style") != "Large.TCheckbutton":
                raise ValueError("Favorite filters must use the large tick checkbox style")
            control.invoke()
            if not variable.get():
                raise ValueError("Large favorite checkbox did not select")
            control.invoke()
            if variable.get():
                raise ValueError("Large favorite checkbox did not clear")
        self._sort("price")
        self.table.selection_set(quotes[0].series.key)
        self._select()
        info_lines = self.detail_info.get().splitlines()
        if (self.detail_price.get() != f"{number(quotes[0].latest.value)}  NTD/MT"
                or info_lines[3:] != [self.tx(f"報價日期：{today_iso}", f"Quote date: {today_iso}"),
                                      self.tx(f"有效期間至：{today_iso}", f"Valid through: {today_iso}"),
                                      self.tx("來源：百川盈孚", "Source: Baiinfo")]
                or any(word in self.detail_info.get() for word in ("修訂", "revision", "資料取得", "Retrieved"))):
            raise ValueError("Quote details must use the concise date, validity and source order")
        self.show("search")
        self.update_idletasks()
        if any(not field.auto_apply or not field.entry.bind("<KeyRelease>")
               for field in self.detail_dates):
            raise ValueError("Commodity chart dates must apply automatically")
        if any(isinstance(child, ttk.Button) for child in self.detail_dates[0].master.master.winfo_children()):
            raise ValueError("Commodity chart must not have a date Apply button")
        self._initial_search_width()
        change_edge = sum(self.table.column(key, "width") for key in ("#0", "name", "price", "unit", "date", "change"))
        initial_sash = self.search_split.sashpos(0)
        dates_width = self.detail_dates[0].master.master.winfo_reqwidth()
        full_table = change_edge + self.search_ybar.winfo_reqwidth() + 4
        if (self.search_split.winfo_width() >= full_table + dates_width + 72
                and abs(initial_sash - full_table) > 2):
            raise ValueError("The initial commodity table must include Change percent")
        manual_sash = max(200, initial_sash - 32)
        self.search_split.sashpos(0, manual_sash)
        self._fill_filters()
        if self.search_split.sashpos(0) != manual_sash:
            raise ValueError("Refreshing filters must preserve the user's table divider")
        self.search_split.sashpos(0, initial_sash)
        self.update_idletasks()
        tab_sizes = [(b.winfo_width(), b.winfo_height()) for b in self.detail_tab_buttons.values()]
        for key in ("source", "trend", "source", "trend"):
            self.detail_tab_buttons[key].invoke()
            self.update_idletasks()
            if tab_sizes != [(b.winfo_width(), b.winfo_height()) for b in self.detail_tab_buttons.values()]:
                raise ValueError("Detail tab buttons changed dimensions when selected")
        if (self.detail_dates[0].winfo_rooty() != self.detail_dates[1].winfo_rooty()
                or any(field.winfo_width() < field.winfo_reqwidth() for field in self.detail_dates)):
            raise ValueError("Detail date entries must be fully visible on one row")
        for field in self.detail_dates:
            if (field.button.cget("text") or field.calendar_icon.width() != pixels(field, 18)
                    or field.calendar_icon.height() != pixels(field, 18)):
                raise ValueError("Date pickers must use a calendar image")
            popup = field.open()
            if popup is None or popup.bounds != DateBounds(date.fromisoformat(previous_iso), today):
                raise ValueError("Product calendars must follow the selected commodity's actual history")
            allowed = [b for b in popup.days if not b.instate(("disabled",))]
            if not allowed:
                raise ValueError("A calendar with history must offer selectable dates")
            self.update_idletasks()
            if popup.winfo_width() >= pixels(self, 310) or popup.winfo_height() >= pixels(self, 275):
                raise ValueError("Calendars must use compact controls")
            popup.destroy()
        first = self.detail_dates[0].open()
        if self.detail_dates[0].open() is not None or first.winfo_exists():
            raise ValueError("Second calendar click must dismiss the popup")
        first = self.detail_dates[0].open()
        second = self.detail_dates[1].open()
        if first.winfo_exists() or not second.winfo_exists():
            raise ValueError("Only one calendar may be open")
        self.winfo_toplevel().event_generate("<ButtonPress-1>", x=10, y=10)
        if second.winfo_exists():
            raise ValueError("Outside clicks must dismiss calendars")
        from types import SimpleNamespace
        bounds = self.table.bbox(quotes[0].series.key, "#0")
        if not bounds:
            raise ValueError("Favorite star is not visible")
        x, y, w, h = bounds
        self._star_clicked(SimpleNamespace(x=x+w//2, y=y+h//2))
        if quotes[0].series.key not in self.prefs.favorites or self.table.bind("<Double-1>"):
            raise ValueError("Single-click favorite failed")
        self._toggle_compare(quotes[0].series.key)
        self._toggle_compare(quotes[1].series.key)
        self._toggle_compare(quotes[0].series.key)
        if self.selected != [quotes[1].series.key]:
            raise ValueError("Individual comparison removal failed")
        self.show("compare")
        self.update_idletasks()
        if (any(not field.auto_apply for field in self.comparison_dates)
                or any(isinstance(child, ttk.Button) for child in self.comparison_dates[0].master.winfo_children())):
            raise ValueError("Comparison chart dates must apply automatically without an Apply button")
        if any(field.button.cget("text") or field.calendar_icon.width() != pixels(field, 18) for field in self.comparison_dates):
            raise ValueError("Comparison date pickers must use calendar images")
        button_styles = ttk.Style(self)
        button_backgrounds = {
            name: str(button_styles.lookup(name, "background")).lower()
            for name in ("TButton", "Primary.TButton", "Industry.TButton", "TMenubutton")
        }
        zoom_pack = self.zoom_button.pack_info()
        if (self.zoom_button.master.master is not self.compare_card
                or self.compare_plot.master is not self.compare_card
                or zoom_pack.get("side") != "right"
                or self.zoom_button.cget("text") != self.tx("放大圖表", "Expand chart")
                or self.zoom_button.kind != "magnify" or self.zoom_button.cget("compound") != "none"
                or int(self.zoom_button.cget("borderwidth")) or int(self.zoom_button.cget("highlightthickness"))
                or any(value in {"", "#ffffff", "white"} for value in button_backgrounds.values())):
            raise ValueError(
                "Chart expansion control or global button contrast is incorrect: "
                f"zoom_parent={self.zoom_button.master.master!r}, "
                f"chart={self.compare_card!r}, pack={zoom_pack!r}, "
                f"text={self.zoom_button.cget('text')!r}, backgrounds={button_backgrounds!r}"
            )
        self._position_remove_buttons()
        self.update_idletasks()
        remove_button = self.remove_buttons.get(quotes[1].series.key)
        if (remove_button is None or remove_button.cget("text") != "×"
                or remove_button.normal_image.width() != pixels(remove_button, 20)
                or int(remove_button.cget("borderwidth")) or int(remove_button.cget("highlightthickness"))
                or not remove_button.winfo_ismapped()):
            raise ValueError(
                "Comparison remove control must be a visible borderless image button: "
                f"button={remove_button is not None}, "
                f"text={remove_button.cget('text') if remove_button else None!r}, "
                f"mapped={remove_button.winfo_ismapped() if remove_button else None}, "
                f"manager={remove_button.winfo_manager() if remove_button else None!r}, "
                f"tree_mapped={self.compare_details.winfo_ismapped()}, "
                f"page_mapped={self.pages['compare'].winfo_ismapped()}, "
                f"bounds={self.compare_details.bbox(quotes[1].series.key, 'remove')!r}"
            )
        remove_button.invoke()
        if self.selected:
            raise ValueError("Comparison remove button did not remove its item")
        self.selected = [q.series.key for q in quotes]
        self.compare_picker.update_quotes(quotes, self.selected, self.prefs.favorites)
        self._draw_comparison()
        for field in self.comparison_dates:
            popup = field.open()
            if popup is None or popup.bounds != DateBounds(date.fromisoformat(previous_iso), today):
                raise ValueError("Comparison calendars must follow the selected histories")
            popup.destroy()
        self._comparison_dates_changed()
        self.history_limits[quotes[1].series.key] = ((today - timedelta(days=100)).isoformat(), today_iso)
        self._draw_comparison()
        if (self.start.get(), self.end.get()) != (previous_iso, today_iso):
            raise ValueError("Expanding available history must preserve a user's custom dates")
        self.period.set("30")
        self._period_changed()
        if self.start.get() != (today - timedelta(days=30)).isoformat():
            raise ValueError("A relative period must use the selected histories' latest available date")
        self.history_limits[quotes[1].series.key] = (previous_iso, today_iso)
        self.period.set("365")
        self._period_changed()
        self.start.set((today - timedelta(days=2)).isoformat())
        self._draw_comparison()
        if self.tx("日期必須在現有資料範圍內：", "Available dates: ") not in self.compare_info.get():
            raise ValueError("Manually typed dates must also obey history bounds")
        self._period_changed()
        self._plot((market.Comparison("indexed", chart, "2026-09-01", native_fallback=True), "", None), detail=False)
        if self.mode.get() != "indexed" or self.preferred_comparison_mode != "absolute":
            raise ValueError("Automatic indexing must keep the native-price preference")
        compatible = {q.series.key: chart[q.series.key] for q in quotes[1:3]}
        self._plot((market.Comparison("absolute", compatible, None), "", None), detail=False)
        if self.mode.get() != "absolute":
            raise ValueError("Compatible units must restore native prices after automatic indexing")
        self._plot((market.Comparison("indexed", chart, "2026-09-01"), "", None), detail=False)
        if len(self.chart_canvas.figure.axes[0].lines) != 4:
            raise ValueError("Four-series chart failed")
        self.results.put(("compare", self.compare_generation,
                          (market.Comparison("indexed", chart, "2026-09-01"), "", None), None))
        self._select()
        self._poll()
        if len(self.chart_canvas.figure.axes[0].lines) != 4:
            raise ValueError("Detail query cancelled the comparison chart")
        zoom = self._zoom_comparison()
        if zoom is None or len(zoom.canvas.figure.axes[0].lines) != 4:
            raise ValueError("Expanded comparison chart failed")
        zoom.destroy()
        self._plot((market.Comparison("absolute", {quotes[0].series.key: chart[quotes[0].series.key]}, None),
                    "intl.fx.usdtwd 2026-09-15 = 30", Decimal("36.675"), "TWD/MT"), detail=True)
        expected_rate = self.tx("匯率: USD/NTD = 30", "Exchange rate: USD/NTD = 30")
        if ("USD: 36.675 USD/MT" not in self.detail_info.get()
                or expected_rate not in self.detail_info.get()
                or "intl.fx" in self.detail_info.get()
                or fx_label("intl.fx.usdcny 2026-09-15 = 6.7125", self.tx)
                != self.tx("匯率: USD/CNY = 6.7125", "Exchange rate: USD/CNY = 6.7125")):
            raise ValueError("USD quote and exchange rate details are not user-facing")
        hover = self.detail_canvas.feedstock_hover
        annotation = hover["annotation"]
        if annotation.get_in_layout():
            raise ValueError("Chart tooltip must not resize the axes")
        axes = self.detail_canvas.figure.axes[0]
        self.update_idletasks()
        self.detail_canvas.draw()
        point = hover["points"][0]
        pixel = axes.transData.transform(point[:2])
        event = SimpleNamespace(inaxes=axes, xdata=point[0], ydata=point[1],
                                x=pixel[0], y=pixel[1])
        redraws, draw_idle = [], self.detail_canvas.draw_idle
        try:
            self.detail_canvas.draw_idle = lambda: redraws.append(True)
            hover["motion"](event)
            hover["motion"](event)
        finally:
            self.detail_canvas.draw_idle = draw_idle
        tooltip_lines = [line.rstrip() for line in annotation.get_text().splitlines()]
        if tooltip_lines != [point[2], point[3]] or not tooltip_lines[1].endswith("NTD/MT") or len(redraws) != 1:
            raise ValueError("Chart tooltip must show only date and price without redundant redraws")
        self.detail_canvas.draw()
        axes_bounds = axes.get_position().bounds
        first_size = annotation.get_window_extent(self.detail_canvas.get_renderer()).size
        other = hover["points"][1]
        other_pixel = axes.transData.transform(other[:2])
        hover["motion"](SimpleNamespace(inaxes=axes, xdata=other[0], ydata=other[1],
                                        x=other_pixel[0], y=other_pixel[1]))
        self.detail_canvas.draw()
        other_size = annotation.get_window_extent(self.detail_canvas.get_renderer()).size
        if (any(abs(a - b) > 1e-9 for a, b in zip(axes_bounds, axes.get_position().bounds, strict=True))
                or any(abs(a - b) > 0.1 for a, b in zip(first_size, other_size, strict=True))):
            raise ValueError(f"Chart and tooltip dimensions changed between hover points: "
                             f"axes={axes_bounds}/{axes.get_position().bounds}, "
                             f"tooltip={tuple(first_size)}/{tuple(other_size)}")
        return ["supplier_directory", "supplier_country_filter", "supplier_world_map", "supplier_sales_contacts", "un_transport_status",
                "search", "sorting", "quote-details", "four-series-chart", "TkAgg",
                "industry-rankings", "completed-period-averages", "simplified-quote-frequencies", "due-update-action", "full-update-action",
                "single-click-favorite", "comparison-picker", "individual-removal", "expanded-chart", "independent-chart-queries",
                "large-remove-button", "large-tick-checkboxes", "sidebar-settings", "clean-page-headings",
                "stable-chart-hover", "concise-price-copy", "chart-corner-expand", "high-contrast-buttons",
                "unlimited-industry-rankings", "unchanged-quotes", "four-equal-overview-tables",
                "previous-period-prices", "percentage-comparison-period", "stable-detail-tabs", "bounded-calendars",
                "linked-ranking-highlights", "single-click-overview", "double-click-commodity-navigation",
                "clean-ranking-footers",
                "compact-single-calendar", "same-row-detail-dates", "source-management",
                "full-commodity-names", "two-line-commodity-items", "abbreviation-filter",
                "compact-commodity-table", "resizable-commodity-columns", "bracketed-name-qualifiers",
                "calendar-image-buttons", "price-table-change-column", "inline-source-switches",
                "key-required-switch-note", "source-switch-scroll", "source-switch-busy-lock",
                "magnifier-chart-button", "auto-apply-detail-dates", "auto-apply-comparison-dates", "clean-search-actions",
                "native-comparison-default", "automatic-index-fallback", "native-restored-after-fallback"]
