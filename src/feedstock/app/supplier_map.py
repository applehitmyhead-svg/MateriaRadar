"""Interactive plant atlas. Drawing stays local; only visible detail tiles go online."""
from __future__ import annotations

import math
import threading
import time
import tkinter as tk
import webbrowser
from collections import OrderedDict, defaultdict
from queue import Empty, Queue
from tkinter import ttk

from .. import suppliers
from ..paths import data_dir
from ..supplier_geo import PRECISION, country_name, fit, nearby_x, project, world
from .clipboard_menu import bind_copy_menu
from .i18n import tr
from .map_tiles import TileStore

COLORS = {"site": "#086052", "reported": "#086052", "locality": "#ae530c", "region": "#ae530c",
          "country": "#535b72", "unmapped": "#535b72", "mixed": "#204d75"}


class VisibleTiles:
    """Latest viewport replaces the previous queue. No background jobs after the map is hidden."""

    def __init__(self):
        self.condition = threading.Condition()
        self.wanted = []
        self.done = Queue()
        self.active = None
        self.closed = False
        threading.Thread(target=self._work, daemon=True, name="supplier-map-tiles").start()

    def update(self, keys):
        with self.condition:
            self.wanted = [k for k in keys if k != self.active]
            self.condition.notify()

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify()

    def _work(self):
        store = None
        try:
            while True:
                with self.condition:
                    self.condition.wait_for(lambda: self.closed or self.wanted)
                    if self.closed:
                        return
                    self.active = key = self.wanted.pop(0)
                try:
                    if store is None:
                        store = TileStore(data_dir() / "cache" / "maps")
                    body = store.fetch(key)
                except Exception:
                    body = None
                with self.condition:
                    self.done.put((key, body))
                    self.active = None
        finally:
            if store is not None:
                store.close()


class PlantAtlas(ttk.Frame):
    def __init__(self, parent, language, on_profile):
        super().__init__(parent)
        self.language = language
        self.on_profile = on_profile
        self.data = world()
        self.land = [[project(lat, lon) for lon, lat in poly] for poly in self.data["land"]]
        self.records = {}
        self.selected = None
        self.subset = None
        self.center_x, self.center_y, self.zoom = *project(18, 0), 1
        self.photos = OrderedDict()
        self.retry = {}
        self.worker = None
        self._draw_job = self._poll_job = None
        self.markers = {}
        self.press = None
        self.country = ""
        self.map_visible = False
        self.view_hint = tk.StringVar(master=self)
        self.count = tk.StringVar(master=self)
        self.detail = tk.StringVar(master=self)
        self.sea = tk.BooleanVar(master=self, value=True)

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 5))
        for label, cmd in (("－", lambda: self.change_zoom(-1)), ("＋", lambda: self.change_zoom(1)),
                           (tr("全覽"), self.overview)):
            ttk.Button(bar, text=label, command=cmd, width=4 if len(label) == 1 else 11).pack(side="left", padx=2)
        ttk.Checkbutton(bar, text=tr("港口與海圖"), variable=self.sea, style="Large.TCheckbutton", command=self.schedule).pack(side="left", padx=6)
        ttk.Label(bar, textvariable=self.count, style="Muted.TLabel").pack(side="right")
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True)
        map_box = ttk.Frame(body)
        side = ttk.Frame(body, padding=(6, 0))
        body.add(map_box, weight=3)
        body.add(side, weight=1)
        self.canvas = tk.Canvas(map_box, background="#dae9ef", width=520, height=350,
                                highlightthickness=0, takefocus=True)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _e: self.schedule())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._click)
        self.canvas.bind("<MouseWheel>", self._wheel)
        for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, -1), ("Down", 0, 1)):
            self.canvas.bind("<" + key + ">", lambda _e, dx=dx, dy=dy: self.pan(dx * 80, dy * 80))
        for sequence, step in (("<plus>", 1), ("<minus>", -1), ("<Button-4>", 1), ("<Button-5>", -1)):
            self.canvas.bind(sequence, lambda e, step=step: self.change_zoom(step, e.x, e.y))
        ttk.Label(map_box, textvariable=self.view_hint, style="Muted.TLabel", anchor="w").pack(fill="x")
        # Attribution is always visible, including while panning or when offline.
        footer = ttk.Frame(map_box)
        footer.pack(fill="x")
        for title, url in (("© OpenStreetMap contributors", "https://www.openstreetmap.org/copyright"),
                           ("OpenSeaMap", "https://www.openseamap.org/"), ("Natural Earth", "https://www.naturalearthdata.com/"),
                           ("GeoNames", "https://www.geonames.org/")):
            credit = ttk.Label(footer, text=title, cursor="hand2", style="Muted.TLabel")
            credit.pack(side="left", padx=(0, 6))
            bind_copy_menu(credit, lambda _e, u=url: (u,))
            credit.bind("<ButtonRelease-1>", lambda _e, u=url: webbrowser.open(u))
        side.columnconfigure(0, weight=1)
        side.rowconfigure(2, weight=1)
        ttk.Label(side, text=tr("廠區索引"), style="Card.TLabel").grid(row=0, column=0, sticky="w")
        self.all_button = ttk.Button(side, text=tr("顯示全部廠區"), command=self.clear_subset)
        self.all_button.grid(row=1, column=0, sticky="ew", pady=4)
        tablebox = ttk.Frame(side)
        tablebox.grid(row=2, column=0, sticky="nsew")
        self.tree = ttk.Treeview(tablebox, show="headings", columns=("plant",), selectmode="browse", height=6)
        self.tree.heading("plant", text=tr("廠區名稱"), anchor="w")
        self.tree.column("plant", width=195, minwidth=90)
        scroll = ttk.Scrollbar(tablebox, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._choose)
        ttk.Label(side, textvariable=self.detail, wraplength=235, justify="left").grid(row=3, column=0, sticky="ew", pady=5)
        self.open = ttk.Button(side, text=tr("查看供應商"), command=self.profile, state="disabled")
        self.open.grid(row=4, column=0, sticky="ew")
        self.source = ttk.Button(side, text=tr("定位依據"), command=self.reference, state="disabled")
        bind_copy_menu(self.source, lambda _e: (self._reference_url(),))
        self.source.grid(row=5, column=0, sticky="ew", pady=3)
        self.bind("<Destroy>", self._destroy, add="+")

    def set_records(self, producers, country):
        self.records = {f"{p.id}:{i}": (p, g) for p in producers for i, g in enumerate(p.plants)
                        if not country or g.country == country}
        self.country = country
        self.subset = self.selected = None
        self.detail.set("")
        self.open.state(["disabled"])
        self.source.state(["disabled"])
        self.count.set(tr("廠區紀錄：{v0}").format(v0=len(self.records)))
        self._index()
        self.overview()

    def _index(self):
        self.tree.delete(*self.tree.get_children())
        for k in self.records if self.subset is None else self.subset:
            p, g = self.records[k]
            self.tree.insert("", "end", iid=k, values=(g.name + " · " + p.name,))
        self.all_button.state(["disabled"] if self.subset is None else ["!disabled"])

    def clear_subset(self):
        self.subset = None
        self._index()

    def profile(self):
        if self.selected in self.records:
            self.on_profile(self.records[self.selected][0].id)

    def _reference_url(self):
        if self.selected in self.records:
            plant = self.records[self.selected][1]
            return plant.geo_source or plant.source
        return ""

    def reference(self):
        url = self._reference_url()
        if suppliers.public_link(url):
            webbrowser.open(url)

    def _choose(self, _event):
        if self.tree.selection():
            self.focus_record(self.tree.selection()[0])

    def focus_record(self, key):
        if key not in self.records:
            return
        self.selected = key
        if self.tree.exists(key):
            self.tree.see(key)
        p, g = self.records[key]
        self.detail.set(f"{p.name}\n{g.name}\n{g.place}\n{tr(PRECISION[g.precision])} · {g.as_of}")
        self.open.state(["!disabled"])
        self.source.state(["!disabled"])
        if g.lat is None:
            if g.country not in self.data["countries"]:
                return
            self.center_x, self.center_y = project(*self.data["countries"][g.country]["center"])
            self.zoom = 4
        else:
            self.center_x, self.center_y = project(g.lat, g.lon)
            self.zoom = {"site": 15, "reported": 14, "locality": 10, "region": 6}[g.precision]
        self.schedule()

    def overview(self):
        pts = [((g.lat, g.lon) if g.lat is not None else self.data["countries"][g.country]["center"])
               for _, g in self.records.values() if g.country in self.data["countries"]]
        if not self.country and len({g.country for _, g in self.records.values()}) > 20:
            self.center_x, self.center_y, self.zoom = *project(16, 0), 1
        elif pts:
            w, h = self.size()
            self.center_x, self.center_y, self.zoom = fit(pts, w, h, maximum=8 if self.country else 6)
        else:
            self.center_x, self.center_y, self.zoom = *project(17, 0), 1
        self.schedule()

    def size(self):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        return (w if w > 5 else 700, h if h > 5 else 400)

    def scale(self, zoom):
        # At world scale, fill the canvas once instead of drawing two partial copies.
        return max(self.size()[0], 256 * 2**zoom)

    def show(self):
        self.map_visible = True
        self.schedule()
        if self._poll_job is None:
            self._poll_job = self.after(100, self.poll)

    def hide(self):
        self.map_visible = False
        if self.worker:
            self.worker.close()
            self.worker = None
        for attr in ("_draw_job", "_poll_job"):
            if job := getattr(self, attr):
                self.after_cancel(job)
                setattr(self, attr, None)

    def _destroy(self, event):
        if event.widget is self:
            self.hide()

    def schedule(self):
        if self.map_visible and self._draw_job is None:
            self._draw_job = self.after_idle(self.redraw)

    def poll(self):
        self._poll_job = None
        if not self.map_visible:
            return
        changed = False
        if self.worker:
            while True:
                try:
                    key, body = self.worker.done.get_nowait()
                except Empty:
                    break
                try:
                    if body is None:
                        raise ValueError
                    self.photos[key] = tk.PhotoImage(master=self.canvas, data=body) if body else None
                    self.photos.move_to_end(key)
                    self.retry.pop(key, None)
                except (ValueError, tk.TclError):
                    self.retry[key] = time.monotonic() + 45
                changed = True
            while len(self.photos) > 192:
                self.photos.popitem(last=False)
            for key, end in list(self.retry.items()):
                if end <= time.monotonic():
                    del self.retry[key]
                    changed = True
        if changed:
            self.schedule()
        self._poll_job = self.after(120, self.poll)

    def change_zoom(self, delta, x=None, y=None):
        w, h = self.size()
        new = max(0, min(18, self.zoom + delta))
        x = (w / 2 if x is None else x) - w / 2
        y = (h / 2 if y is None else y) - h / 2
        a, b = self.scale(self.zoom), self.scale(new)
        self.center_x = (self.center_x + x / a - x / b) % 1
        self.center_y = max(0, min(1, self.center_y + y / a - y / b))
        self.zoom = new
        self.schedule()
        return "break"

    def _wheel(self, event):
        return self.change_zoom(1 if event.delta > 0 else -1, event.x, event.y)

    def pan(self, dx, dy):
        size = self.scale(self.zoom)
        self.center_x = (self.center_x + dx / size) % 1
        self.center_y = max(0, min(1, self.center_y + dy / size))
        self.schedule()

    def _press(self, event):
        self.canvas.focus_set()
        self.press = (event.x, event.y, event.x, event.y)

    def _drag(self, event):
        if self.press:
            sx, sy, x, y = self.press
            self.pan(x - event.x, y - event.y)
            self.press = sx, sy, event.x, event.y

    def _click(self, event):
        press, self.press = self.press, None
        if not press or abs(event.x - press[0]) + abs(event.y - press[1]) > 4:
            return
        ids = self.canvas.find_overlapping(event.x - 3, event.y - 3, event.x + 3, event.y + 3)
        keys = next((self.markers[item] for item in reversed(ids) if item in self.markers), None)
        if not keys:
            return
        self.subset = keys
        self._index()
        if len(keys) == 1:
            self.tree.selection_set(keys[0])
        else:
            self.detail.set(tr("請從右側選擇廠區"))
            self.selected = None
            self.open.state(["disabled"])
            self.source.state(["disabled"])
            points = [((g.lat, g.lon) if g.lat is not None else self.data["countries"][g.country]["center"])
                      for _, g in (self.records[k] for k in keys)]
            limits = {"site": 15, "reported": 14, "locality": 10, "region": 6, "country": 5, "unmapped": 5}
            precision_limit = max(limits[self.records[k][1].precision] for k in keys)
            self.center_x, self.center_y, self.zoom = fit(points, *self.size(), maximum=min(self.zoom + 3, precision_limit))
            self.schedule()

    def redraw(self):
        self._draw_job = None
        if not self.map_visible:
            return
        c = self.canvas
        c.delete("all")
        self.markers.clear()
        w, h = self.size()
        scale = self.scale(self.zoom)
        left, top = self.center_x * scale - w / 2, self.center_y * scale - h / 2

        def screen(lat, lon):
            x, y = project(lat, lon)
            return nearby_x(x, self.center_x) * scale - left, y * scale - top

        # A generalized local basemap remains visible while tiles load and when offline.
        for poly in self.land:
            lo, hi = min(x for x, _ in poly), max(x for x, _ in poly)
            for wrap in range(math.floor(left / scale) - 1, math.ceil((left + w) / scale) + 1):
                if (hi + wrap) * scale < left or (lo + wrap) * scale > left + w:
                    continue
                coords = [(int((x + wrap) * scale - left), int(y * scale - top)) for x, y in poly]
                if max(y for _, y in coords) >= 0 and min(y for _, y in coords) <= h:
                    c.create_polygon(coords, fill="#eff1df", outline="#b0c1bb", width=1)
        if self.zoom >= 1:
            for code, row in self.data["countries"].items():
                if row["rank"] > self.zoom + 1 and code != self.country:
                    continue
                x, y = screen(*row["center"])
                if 5 < x < w - 5 and 0 < y < h:
                    c.create_text(x, y, text=country_name(code, self.language), fill="#53666b")
        wanted = []
        offline = False
        if self.zoom >= 5:
            if self.worker is None:
                self.worker = VisibleTiles()
            across = 2**self.zoom
            for layer in ("street", "sea"):
                if layer == "sea" and (not self.sea.get() or not 9 <= self.zoom <= 17):
                    continue
                for ty in range(max(0, math.floor(top / 256)), min(across, math.ceil((top + h) / 256))):
                    for tx in range(math.floor(left / 256), math.ceil((left + w) / 256)):
                        key = layer, self.zoom, tx % across, ty
                        if key in self.photos:
                            self.photos.move_to_end(key)
                            if img := self.photos[key]:
                                c.create_image(tx * 256 - left, ty * 256 - top, image=img, anchor="nw")
                        elif key in self.retry:
                            offline = True
                        elif key not in wanted:
                            wanted.append(key)
        if self.worker:
            self.worker.update(wanted)
        if self.sea.get() and self.zoom >= 6:
            for name, lat, lon in self.data["ports"]:
                x, y = screen(lat, lon)
                if 0 <= x <= w and 0 <= y <= h:
                    c.create_rectangle(x - 3, y - 3, x + 3, y + 3, fill="#136daf", outline="white")
                    if self.zoom >= 8:
                        c.create_text(x + 5, y, anchor="w", text=name, fill="#074d8a")
        buckets = defaultdict(list)
        for key, (_, g) in self.records.items():
            coarse = g.lat is None
            if coarse and (self.zoom > 6 or g.country not in self.data["countries"]):
                continue
            lat, lon = self.data["countries"][g.country]["center"] if coarse else (g.lat, g.lon)
            x, y = screen(lat, lon)
            if -12 <= x <= w + 12 and -12 <= y <= h + 12:
                cell = 38 if self.zoom < 13 else 18
                buckets[(round(x / cell), round(y / cell), g.country if coarse else "")].append((key, x, y))
        for (_col, _row, coarse), entries in buckets.items():
            keys = [k for k, x, y in entries]
            x, y = sum(x for _, x, _ in entries) / len(keys), sum(y for _, _, y in entries) / len(keys)
            precisions = {self.records[k][1].precision for k in keys}
            color = COLORS[next(iter(precisions))] if len(precisions) == 1 else COLORS["mixed"]
            r = 11 if len(keys) > 1 else 7
            kwargs = {"fill": color, "outline": "#fff", "width": 2}
            if coarse:
                shape = c.create_rectangle(x-r, y-r, x+r, y+r, **kwargs)
            else:
                shape = c.create_oval(x-r, y-r, x+r, y+r, **kwargs)
            self.markers[shape] = keys
            if len(keys) > 1:
                self.markers[c.create_text(x, y, text=str(len(keys)), fill="white")] = keys
            if self.selected in keys:
                c.create_oval(x-r-4, y-r-4, x+r+4, y+r+4, outline="#ea762c", width=2)
        if not self.records:
            hint = "沒有符合條件的廠區"
        elif offline:
            hint = "部分街道圖層無法連線，顯示已存地圖"
        elif wanted:
            hint = "載入道路與水域圖層中"
        else:
            hint = "綠：廠區　橘：地區　方塊：國家層級　數字：紀錄數"
        self.view_hint.set(f"Z{self.zoom} · {tr(hint)}")
