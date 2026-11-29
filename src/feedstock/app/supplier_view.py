"""Producer profiles and links from the quote provenance panel."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk
from urllib.parse import urlsplit

from .. import suppliers
from ..supplier_geo import PRECISION, country_name
from .clipboard_menu import bind_copy_menu
from .i18n import tr
from .supplier_map import PlantAtlas

_BASIS_LABELS = {"capacity": "產能名錄", "underlying": "實體油種生產商",
                "domestic_report": "境內製造申報", "production_record": "歷史生產紀錄"}


def _open(url):
    if suppliers.public_link(url):
        webbrowser.open(url)


def _table(parent, columns, *, height=9):
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    tree = ttk.Treeview(frame, show="headings", selectmode="browse", height=height,
                        columns=[key for key, _, _ in columns])
    for key, caption, width in columns:
        tree.heading(key, text=tr(caption), anchor="w")
        tree.column(key, width=width, minwidth=60, stretch=False, anchor="w")
    vertical = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    horizontal = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    return tree


def _copy_cells(tree, resolve):
    def values(event):
        row = tree.identify_row(event.y)
        col = tree.identify_column(event.x)
        if tree.identify_region(event.x, event.y) != "cell" or not row or not col:
            return ()
        return resolve(row, tree.column(col, "id"))
    bind_copy_menu(tree, values)


class _ProfileTabs(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.bar = ttk.Frame(self)
        self.bar.pack(fill="x", pady=(0, 6))
        self.buttons = []
        self.panels = []

    def add(self, panel, *, text):
        index = len(self.panels)
        button = ttk.Button(self.bar, text=text, style="Industry.TButton", command=lambda: self.select(index))
        button.grid(row=0, column=index, sticky="ew", padx=(0, 3))
        self.bar.columnconfigure(index, weight=1, uniform="profile_tabs")
        self.panels.append(panel)
        self.buttons.append(button)
        for key, delta in (("Left", -1), ("Right", 1)):
            button.bind("<" + key + ">", lambda _e, step=delta: self.select((index + step) % len(self.buttons), focus=True))
        if index == 0:
            self.select(0)

    def select(self, index, *, focus=False):
        for i, (button, panel) in enumerate(zip(self.buttons, self.panels, strict=True)):
            button.configure(style="IndustryActive.TButton" if i == index else "Industry.TButton")
            if i != index:
                panel.pack_forget()
        self.panels[index].pack(fill="both", expand=True)
        if focus:
            self.buttons[index].focus_set()
        return "break"


def _activate(tree, callback):
    def clicked(event):
        if tree.identify_region(event.x, event.y) == "cell":
            row = tree.identify_row(event.y)
            if row:
                tree.selection_set(row)
                callback(row)

    def enter(_event):
        selected = tree.selection()
        if selected:
            callback(selected[0])
        return "break"

    tree.bind("<ButtonRelease-1>", clicked)
    tree.bind("<Return>", enter)
    tree.bind("<KP_Enter>", enter)


class SupplierPage(ttk.Frame):
    def __init__(self, parent, language, return_to_quote):
        super().__init__(parent)
        self.language = language
        self.return_to_quote = return_to_quote
        self.directory = None
        self.detail_id = None
        self.list_frame = ttk.Frame(self)
        self.profile = ttk.Frame(self)
        self.list_frame.pack(fill="both", expand=True)
        bar = ttk.Frame(self.list_frame)
        bar.pack(fill="x", pady=(0, 10))
        ttk.Label(bar, text=tr("供應商"), style="PageTitle.TLabel").pack(side="left")
        self.count = tk.StringVar(master=self)
        ttk.Label(bar, textvariable=self.count, style="Muted.TLabel").pack(side="right")
        self.map = None
        self.mode = "list"
        self.records = []
        self.query = tk.StringVar(master=self)
        search = ttk.Frame(self.list_frame)
        search.pack(fill="x", pady=(0, 12))
        ttk.Label(search, text=tr("搜尋廠商、產品或廠區")).pack(side="left", padx=(0, 8))
        entry = ttk.Entry(search, textvariable=self.query)
        entry.pack(side="left", fill="x", expand=True)
        filters = ttk.Frame(self.list_frame)
        filters.pack(fill="x", pady=(0, 8))
        ttk.Label(filters, text=tr("工廠所在國家")).pack(side="left", padx=(0, 6))
        self.country_options = {tr("所有國家"): "", tr("廠區未核實"): "?"}
        self.country = tk.StringVar(master=self, value=tr("所有國家"))
        self.country_box = ttk.Combobox(filters, state="readonly", width=22, textvariable=self.country)
        self.country_box.pack(side="left")
        self.list_button = ttk.Button(filters, text=tr("供應商名錄"), command=lambda: self.switch("list"))
        self.list_button.pack(side="right")
        self.map_button = ttk.Button(filters, text=tr("世界工廠地圖"), command=lambda: self.switch("map"))
        self.map_button.pack(side="right", padx=6)
        self.list_button.state(["disabled"])
        self.table_box = ttk.Frame(self.list_frame)
        self.table_box.pack(fill="both", expand=True)
        self.table = _table(self.table_box, [
            ("name", "生產商名稱", 235), ("country", "工廠所在國家", 155), ("sites", "工廠分佈", 215), ("products", "生產產品", 210),
            ("capacity", "已核實產能", 235), ("site", "官方網站", 175),
            ("hq", "總部／聯絡地址", 315), ("phone", "公司電話", 155),
            ("email", "電子郵件", 245), ("rep", "產品業務負責人", 220),
        ])
        _activate(self.table, self.open_profile)
        _copy_cells(self.table, self._contact_values)
        self.country.trace_add("write", lambda *_: self.render())
        self.query.trace_add("write", lambda *_: self.render())
        self.error = ""
        try:
            self.directory = suppliers.directory()
            countries = sorted({v.country for p in self.directory.by_id.values() for v in p.plants if v.country},
                               key=lambda code: country_name(code, language))
            self.country_options = {tr("所有國家"): "",
                                    **{country_name(code, language): code for code in countries},
                                    tr("廠區未核實"): "?"}
            self.country_box.configure(values=tuple(self.country_options))
        except (OSError, KeyError, ValueError, TypeError):
            self.error = tr("供應商名錄無法讀取")
        self.render()

    def _contact_values(self, row, column):
        p = self.directory.by_id[row]
        if column == "site":
            return (p.website,)
        if column == "phone":
            return (p.phone,)
        if column == "email":
            return [c.email for c in (*p.mailboxes, *p.sales_contacts)]
        return ()

    def switch(self, mode):
        if not self.directory:
            return
        self.mode = mode
        if mode == "map":
            self.table_box.pack_forget()
            if self.map is None:
                self.map = PlantAtlas(self.list_frame, self.language, self.open_profile)
                # Stop tile requests even when the outer app navigates to another page.
                self.map.bind("<Map>", lambda _e: self.map.show(), add="+")
                self.map.bind("<Unmap>", lambda _e: self.map.hide(), add="+")
            self.map.set_records(self.records, self.country_options.get(self.country.get(), ""))
            self.map.pack(fill="both", expand=True)
            self.map_button.state(["disabled"])
            self.list_button.state(["!disabled"])
        else:
            if self.map is not None:
                self.map.pack_forget()
                self.map.hide()
            self.table_box.pack(fill="both", expand=True)
            self.map_button.state(["!disabled"])
            self.list_button.state(["disabled"])
            self.render()

    def render(self):
        self.table.delete(*self.table.get_children())
        if not self.directory:
            self.count.set(self.error)
            return
        code = self.country_options.get(self.country.get(), "")
        records = self.records = self.directory.search(self.query.get(), scope="all", country=code)
        total = len(self.directory.by_id)
        self.count.set(f"{len(records)} / {total}  ·  {self.directory.reviewed_on}")
        if self.mode == "map" and self.map is not None:
            self.map.set_records(records, code)
            return
        for p in records:
            cap = max(p.capacities, key=lambda item: item.year, default=None)
            sample = (f"{cap.product} · {cap.display} ({cap.year})" if cap else "—")
            places = tuple(dict.fromkeys(plant.place for plant in p.plants if not code or plant.country == code))
            address = p.address
            if address and p.address_kind == "business":
                address = f"{tr('公司聯絡地址')} · {address}"
            self.table.insert("", "end", iid=p.id, values=(
                p.name, " · ".join(sorted({country_name(g.country, self.language) for g in p.plants
                                         if g.country and (not code or code == g.country)})) or "—", " · ".join(places), " · ".join(p.product_names(self.language)), sample,
                urlsplit(p.website).netloc, address or "—",
                p.phone or "—", " · ".join(dict.fromkeys([m.email for m in p.mailboxes] +
                                                         [c.email for c in p.sales_contacts if c.email])) or "—",
                " · ".join(dict.fromkeys(c.name for c in p.sales_contacts)) or "—"))

    def show_list(self):
        self.profile.pack_forget()
        self.list_frame.pack(fill="both", expand=True)
        if self.detail_id and self.table.exists(self.detail_id):
            self.table.selection_set(self.detail_id)
            self.table.see(self.detail_id)
        self.detail_id = None

    def open_profile(self, producer_id, *, from_quote=False):
        if not self.directory or producer_id not in self.directory.by_id:
            return
        p = self.directory.by_id[producer_id]
        self.detail_id = p.id
        self.list_frame.pack_forget()
        for widget in self.profile.winfo_children():
            widget.destroy()
        self.profile.pack(fill="both", expand=True)
        controls = ttk.Frame(self.profile)
        controls.pack(fill="x", pady=(0, 10))
        ttk.Button(controls, text=tr("供應商名錄"), command=self.show_list).pack(side="left")
        if from_quote:
            ttk.Button(controls, text=tr("返回商品查詢"), command=self.return_to_quote).pack(side="left", padx=8)
        if contact_url := p.sources.get("contact"):
            btn = ttk.Button(controls, text=tr("聯絡公司"), command=lambda: _open(contact_url))
            btn.pack(side="right", padx=(8, 0))
            bind_copy_menu(btn, lambda _e: (contact_url,))
        if p.website:
            btn = ttk.Button(controls, text=tr("官方網站"), command=lambda: _open(p.website))
            btn.pack(side="right")
            bind_copy_menu(btn, lambda _e: (p.website,))
        ttk.Label(self.profile, text=p.name, style="PageTitle.TLabel", wraplength=880).pack(anchor="w")
        if p.aliases:
            ttk.Label(self.profile, text=" · ".join(p.aliases), style="Muted.TLabel", wraplength=880).pack(anchor="w")
        contact = ttk.Frame(self.profile, style="Card.TFrame", padding=12)
        contact.pack(fill="x", pady=10)
        contact.columnconfigure(1, weight=1)
        missing = tr("尚未核實")
        for i, (title, value) in enumerate((
            ("總部地址", p.address if p.address_kind == "hq" else ""),
            *((("公司聯絡地址", p.address),) if p.address_kind == "business" and p.address else ()),
            ("公司電話", p.phone), ("官方網站", p.website),
        )):
            ttk.Label(contact, text=tr(title), style="Card.TLabel").grid(row=i, column=0, sticky="nw", padx=(0, 16))
            label = ttk.Label(contact, text=value or missing, wraplength=780, style="Card.TLabel")
            label.grid(row=i, column=1, sticky="w")
            if value and title in {"公司電話", "官方網站"}:
                bind_copy_menu(label, lambda _e, v=value: (v,))
        tabs = _ProfileTabs(self.profile)
        tabs.pack(fill="both", expand=True)
        self._contact_tab(tabs, p)
        for title, headers, rows, facts in (
            ("工廠分佈", [("plant", "廠區名稱", 390), ("place", "地點", 340), ("date", "資料年份", 110),
                        ("country", "工廠所在國家", 140), ("position", "定位依據", 150)],
             [(v.name, v.place, v.as_of, country_name(v.country, self.language), tr(PRECISION[v.precision])) for v in p.plants], p.plants),
            ("生產產品", [("product", "生產產品", 420), ("original", "來源品名", 370),
                    ("date", "資料年份", 120), ("basis", "資料依據", 230)],
             [(v.caption(self.language), v.label, v.as_of or "—",
               tr(_BASIS_LABELS[v.basis]) if v.basis else "—") for v in p.products], p.products),
            ("已核實產能", [("product", "生產產品", 210), ("value", "產能與單位", 170),
                         ("scope", "產能範圍", 375), ("year", "資料年份", 110)],
             [(v.product, v.display, v.scope, v.year) for v in p.capacities], p.capacities),
        ):
            panel = ttk.Frame(tabs, padding=8)
            tabs.add(panel, text=tr(title))
            if rows:
                tree = _table(panel, headers)
                for i, values in enumerate(rows):
                    tree.insert("", "end", iid=str(i), values=values)
                _activate(tree, lambda row, facts=facts: _open(facts[int(row)].source))
            else:
                note = tr(p.plant_review) if title == "工廠分佈" and p.plant_review else missing
                ttk.Label(panel, text=note, style="Muted.TLabel", wraplength=720).pack(anchor="w")
        evidence = ttk.Frame(tabs, padding=8)
        tabs.add(evidence, text=tr("資料依據"))
        ttk.Label(evidence, text=tr("廠區產能依所列年份及範圍，合資廠可出現在多家公司。"),
                  style="Muted.TLabel", wraplength=790).pack(anchor="w", pady=(0, 6))
        entries = {}
        contact_labels = {
            "address": "總部地址" if p.address_kind == "hq" else "公司聯絡地址",
            "plant_review": "工廠分佈", "phone": "公司電話", "phone_confirmation": "公司電話", "contact": "聯絡公司", "website": "官方網站",
        }
        for field, url in p.sources.items():
            caption = contact_labels.get(field)
            if caption:
                entries.setdefault(url, set()).add(tr(caption))
        for title, items in (("工廠分佈", p.plants), ("生產產品", p.products),
                             ("已核實產能", p.capacities),
                             ("公司聯絡信箱", p.mailboxes), ("產品業務負責人", p.sales_contacts)):
            for item in items:
                entries.setdefault(item.source, set()).add(tr(title))
        for credit in self.directory.credits:
            entries.setdefault(credit["url"], set()).add(credit["label"])
        tree = _table(evidence, [("field", "資料範圍", 270), ("link", "資料來源連結", 690)])
        urls = tuple(entries)
        for i, url in enumerate(urls):
            tree.insert("", "end", iid=str(i), values=(" · ".join(sorted(entries[url])), url))
        _activate(tree, lambda row: _open(urls[int(row)]))
        _copy_cells(tree, lambda row, col: (urls[int(row)],) if col == "link" else ())

    def _contact_tab(self, tabs, producer):
        panel = ttk.Frame(tabs, padding=8)
        tabs.add(panel, text=tr("業務聯絡"))
        rows = [(m.purpose, "", "", "", m.email, m.source) for m in producer.mailboxes]
        rows.extend((c.products, c.region, c.name, c.role, c.email, c.source) for c in producer.sales_contacts)
        pending = []
        if not producer.mailboxes:
            pending.append(tr("公司聯絡信箱尚未核實"))
        if not producer.sales_contacts:
            pending.append(tr("產品業務負責人尚未核實"))
        if pending:
            ttk.Label(panel, text=" · ".join(pending), style="Muted.TLabel").pack(anchor="w", pady=(0, 6))
        if not rows:
            return
        tree = _table(panel, [("scope", "產品／聯絡用途", 220), ("region", "負責地區", 125),
                              ("name", "產品業務負責人", 160), ("role", "職務", 185),
                              ("email", "電子郵件", 265)])
        for i, row in enumerate(rows):
            tree.insert("", "end", iid=str(i), values=tuple(v or "—" for v in row[:-1]))

        _copy_cells(tree, lambda row, col: (rows[int(row)][4],) if col == "email" else ())


class QuoteProducers(ttk.Frame):
    def __init__(self, parent, directory_page, open_profile):
        super().__init__(parent, style="Card.TFrame")
        self.directory_page = directory_page
        self.status = tk.StringVar(master=self)
        ttk.Label(self, textvariable=self.status, style="Card.TLabel", wraplength=300).pack(anchor="w")
        self.tree = _table(self, [("relation", "關係", 125), ("name", "生產商名稱", 250),
                                  ("date", "資料年份", 100)], height=4)
        _activate(self.tree, open_profile)

    def display(self, quote):
        self.tree.delete(*self.tree.get_children())
        if quote is None:
            self.status.set("")
            return
        directory = self.directory_page.directory
        if directory is None:
            self.status.set(self.directory_page.error)
            return
        direct, related = directory.for_quote(quote)
        if direct:
            self.tree.insert("", "end", iid=direct.id, values=(tr("報價生產商"), direct.name, ""))
        physical_grade = False
        for producer in related:
            matches = directory.matching_products(producer, quote.series)
            evidence = {p.basis for p in matches}
            physical_grade = physical_grade or "underlying" in evidence
            label = "同產品廠商"
            if len(evidence) == 1:
                basis, = evidence
                label = _BASIS_LABELS.get(basis, label)
            dates = ", ".join(sorted({p.as_of for p in matches if p.as_of}))
            self.tree.insert("", "end", iid=producer.id, values=(tr(label), producer.name, dates))
        if direct:
            status = "同產品廠商須另核規格"
        elif physical_grade:
            status = "此為市場基準價。下列廠商依實體油種列示。"
        else:
            status = "此報價未核實生產商"
        self.status.set(tr(status))
