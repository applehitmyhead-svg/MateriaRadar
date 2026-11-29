"""Traditional Chinese Tk interface; all data and scheduler work stays off the UI thread."""

from __future__ import annotations

import contextlib
import json
import re
import sys
import threading
import tkinter as tk
import traceback
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from .. import __version__, catalogs, settings
from . import theme
from .branding import asset, window_images
from .controller import AppController, AppEvent, ExcelCloseRequest
from .i18n import LANGUAGE_NAMES, message, resolve_language, set_language
from .i18n import tr as _t
from .icons import photo, pixels
from .job_progress import JobProgress
from .progress_view import ProgressView

CHECKBOX_STYLE = "Large.TCheckbutton"


def _checkbox_images(master: tk.Misc) -> dict[str, tk.PhotoImage]:
    """Keep native checkbox behavior with crisp, display-scaled ticks."""
    return {name: photo(master, "checkbox", size=22, selected=selected, state=state)
            for name, selected, state in (
                ("off", False, "normal"), ("on", True, "normal"),
                ("active_off", False, "active"), ("active_on", True, "active"),
                ("disabled_off", False, "disabled"), ("disabled_on", True, "disabled"))}


def _application_log() -> Path:
    from ..paths import data_dir

    return data_dir() / "logs" / "desktop.log"


def _center_window(window: tk.Toplevel | tk.Tk, *, width=None, height=None) -> None:
    window.update_idletasks()
    x = max(0, (window.winfo_screenwidth() - (width or window.winfo_reqwidth())) // 2)
    y = max(0, (window.winfo_screenheight() - (height or window.winfo_reqheight())) // 2)
    size = f"{width}x{height}" if width is not None and height is not None else ""
    window.geometry(f"{size}+{x}+{y}")


def _display_time(value: Any) -> str:
    if not value:
        return _t('尚無紀錄')
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.astimezone().strftime("%Y/%m/%d %H:%M")
    except (ValueError, TypeError):
        return str(value)


def _details(preferences: settings.Settings, *, include_schedule: bool = True) -> dict[str, Any]:
    from ..service import snapshot

    result: dict[str, Any] = {"snapshot": snapshot(), "preferences": preferences}
    output = preferences.resolved_output_dir()
    rows = []
    for book in catalogs.BOOKS:
        target = output / f"{book.label}.xlsx"
        try:
            modified = datetime.fromtimestamp(target.stat().st_mtime).astimezone().isoformat()
        except FileNotFoundError:
            modified = None
        rows.append((book.name, target, modified))
    result["files"] = rows
    result["output_dir"] = output
    if include_schedule:
        try:
            from ..scheduler import desktop

            result["schedule"] = desktop.status()
        except Exception as exc:
            result["schedule_error"] = str(exc)
    return result


class DesktopWindow:
    def __init__(self, root: tk.Tk, *, smoke: bool = False) -> None:
        self.root = root
        root.withdraw()
        self.controller = AppController(log_path=None if smoke else _application_log)
        self.preferences = settings.Settings()
        if not smoke:
            with contextlib.suppress(settings.SettingsError):
                self.preferences = settings.load()
        self.language = resolve_language(self.preferences.language)
        set_language(self.language)
        self.app_name = _t('原料海巡雷達')
        theme.initialize_fonts(root, self.preferences.font_size)
        self.ready = smoke
        self.closing = False
        self.schedule: Any = None
        self.output_dir: Path | None = None
        self.pending_exports: set[Path] = set()
        self.smoke = smoke
        self.job_progress = JobProgress()
        self.progress_value = tk.DoubleVar(master=root, value=0)
        self.elapsed_text = tk.StringVar(master=root, value=_t('已運行 {v0}').format(v0="00:00:00"))
        self.status_text = tk.StringVar(master=root, value=_t('準備中'))
        self.stage_text = tk.StringVar(master=root, value=_t('正在準備使用者資料與八份報表…'))
        self.pause_buttons, self.cancel_buttons = [], []
        theme.set_mode("light")
        root.feedstock_theme = "light"
        self._build()
        self._apply_theme(self.preferences.theme)
        self._apply_font_size(self.preferences.font_size)
        root.deiconify()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.after(80, self._poll)
        if smoke:
            self.status_text.set(_t('介面驗收模式'))
            self.stage_text.set(_t('查價介面與全套報表已載入；本次不抓價、不修改資料。'))
            self._set_busy(False)
        else:
            self._startup()

    def _build(self) -> None:
        self.root.title(_t('原料海巡雷達｜市場價格資訊中心'))
        self.brand_icons = window_images(self.root)
        self.brand_logo = self.brand_icons[3]
        self.root.iconphoto(True, *self.brand_icons)
        if sys.platform == "win32":
            self.root.iconbitmap(str(asset("materia-compass.ico")))
        self.root.tk.call("package", "require", "msgcat")
        self.root.tk.call("::msgcat::mclocale", {"en": "en", "zh-TW": "zh_tw", "ja": "ja", "ko": "ko"}[self.language])
        width = min(1440, self.root.winfo_screenwidth() - 80)
        height = min(900, self.root.winfo_screenheight() - 100)
        _center_window(self.root, width=width, height=height)
        self.root.minsize(min(1180, width), min(740, height))
        self.root.configure(background=theme.PAPER)
        font = "Microsoft JhengHei UI" if self.root.tk.call("tk", "windowingsystem") == "win32" else "PingFang TC"
        if self.language == "en":
            font = "Segoe UI" if sys.platform == "win32" else "Helvetica Neue"
        if self.language in {"ja", "ko"}:
            font = ({"ja": "Yu Gothic UI", "ko": "Malgun Gothic"} if sys.platform == "win32"
                    else {"ja": "Hiragino Sans", "ko": "Apple SD Gothic Neo"})[self.language]
        self.root.feedstock_ui_font = font if self.language in {"ja", "ko"} else ""
        self.root.option_add("*Font", theme.font(self.root, font, 10))
        style = ttk.Style(self.root)
        style.theme_use("clam")
        self.checkbox_images = _checkbox_images(self.root)
        self.root.feedstock_checkbox_images = self.checkbox_images
        self.job_images = {(kind, state): photo(
            self.root, kind, theme.MUTED if state == "disabled" else theme.DANGER if kind == "stop" else theme.INK,
            size=20) for kind in ("pause", "play", "stop") for state in ("normal", "disabled")}
        self.root.feedstock_job_images = self.job_images
        self.pause_images = {kind: self.job_images[kind, "normal"] for kind in ("pause", "play")}
        style.element_create(
            "LargeCheck.indicator",
            "image",
            self.checkbox_images["off"],
            ("disabled", "selected", self.checkbox_images["disabled_on"]),
            ("disabled", self.checkbox_images["disabled_off"]),
            ("active", "selected", self.checkbox_images["active_on"]),
            ("selected", self.checkbox_images["on"]),
            ("active", self.checkbox_images["active_off"]),
        )
        style.layout(CHECKBOX_STYLE, [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                ("LargeCheck.indicator", {"side": "left", "sticky": ""}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                    ("Checkbutton.label", {"sticky": "nswe"}),
                ]}),
            ]}),
        ])
        self.radio_images = {name: photo(self.root, "radio", size=18, selected=selected, state=state)
                             for name, selected, state in (
                                 ("off", False, "normal"), ("on", True, "normal"),
                                 ("disabled_off", False, "disabled"), ("disabled_on", True, "disabled"))}
        self.root.feedstock_radio_images = self.radio_images
        style.element_create("MateriaRadio.indicator", "image", self.radio_images["off"],
                             ("disabled", "selected", self.radio_images["disabled_on"]),
                             ("disabled", self.radio_images["disabled_off"]),
                             ("selected", self.radio_images["on"]))
        style.layout("TRadiobutton", [("Radiobutton.padding", {"sticky": "nswe", "children": [
            ("MateriaRadio.indicator", {"side": "left", "sticky": ""}),
            ("Radiobutton.label", {"side": "left", "sticky": "w"})]})])
        style.configure(CHECKBOX_STYLE, padding=(2, 5), background=theme.PAPER, foreground=theme.INK)
        style.map(CHECKBOX_STYLE, background=[("active", theme.PAPER)], foreground=[("disabled", theme.DISABLED_TEXT)])
        style.configure("TFrame", background=theme.PAPER)
        style.configure("TLabel", background=theme.PAPER, foreground=theme.INK)
        style.configure("Muted.TLabel", foreground=theme.MUTED)
        style.configure("Card.TFrame", background=theme.WHITE)
        style.configure("Card.TLabel", background=theme.WHITE, foreground=theme.INK)
        style.configure("CardTitle.TLabel", background=theme.WHITE, foreground=theme.INK,
                        font=theme.font(self.root, font, 14, "bold"))
        style.configure("Caption.TLabel", background=theme.WHITE, foreground=theme.MUTED, font=theme.font(self.root, font, 9))
        style.configure("Value.TLabel", background=theme.WHITE, foreground=theme.INK, font=theme.font(self.root, font, 13, "bold"))
        style.configure("Panel.TFrame", background=theme.SURFACE_TINT)
        style.configure("Panel.TLabel", background=theme.SURFACE_TINT, foreground=theme.INK)
        style.configure("Chart.TFrame", background=theme.SURFACE)
        style.configure("ChartTitle.TLabel", background=theme.SURFACE, foreground=theme.INK,
                        font=theme.font(self.root, font, 11, "bold"))
        style.configure("PageTitle.TLabel", foreground=theme.INK, font=theme.font(self.root, font, 22, "bold"))
        style.configure("SectionTitle.TLabel", foreground=theme.INK, font=theme.font(self.root, font, 17, "bold"))
        style.configure(
            "TButton", padding=(15, 9), background=theme.BUTTON, foreground=theme.INK,
            bordercolor=theme.BORDER, lightcolor=theme.BUTTON, darkcolor=theme.BUTTON,
            borderwidth=1, relief="flat", focusthickness=2, focuscolor=theme.PRIMARY,
        )
        style.map(
            "TButton",
            background=[("disabled", theme.DISABLED), ("pressed", theme.BUTTON_PRESSED), ("active", theme.BUTTON_HOVER)],
            foreground=[("disabled", theme.DISABLED_TEXT), ("pressed", theme.NAVY), ("active", theme.NAVY)],
            bordercolor=[("disabled", theme.DISABLED), ("pressed", theme.PRIMARY), ("active", theme.PRIMARY)],
            lightcolor=[("pressed", theme.BUTTON_PRESSED), ("active", theme.BUTTON_HOVER)],
            darkcolor=[("pressed", theme.BUTTON_PRESSED), ("active", theme.BUTTON_HOVER)],
        )
        style.configure(
            "Primary.TButton", background=theme.PRIMARY, foreground=theme.ON_ACCENT, padding=(17, 10),
            bordercolor=theme.PRIMARY, lightcolor=theme.PRIMARY, darkcolor=theme.PRIMARY,
        )
        style.map(
            "Primary.TButton",
            background=[("disabled", theme.PRIMARY_DISABLED), ("pressed", theme.PRIMARY_PRESSED), ("active", theme.PRIMARY_HOVER)],
            foreground=[("disabled", theme.PRIMARY_DISABLED_TEXT), ("pressed", theme.WHITE), ("active", theme.WHITE)],
            bordercolor=[("disabled", theme.PRIMARY_DISABLED), ("pressed", theme.PRIMARY_PRESSED), ("active", theme.PRIMARY_HOVER)],
            lightcolor=[("pressed", theme.PRIMARY_PRESSED), ("active", theme.PRIMARY_HOVER)],
            darkcolor=[("pressed", theme.PRIMARY_PRESSED), ("active", theme.PRIMARY_HOVER)],
        )
        style.configure("ChartAction.TButton", padding=(14, 7), font=theme.font(self.root, font, 9, "bold"))
        style.configure("Industry.TButton", padding=(7, 9), font=theme.font(self.root, font, 9))
        for name in ("DetailTab.TButton", "DetailTabActive.TButton"):
            style.configure(name, padding=(7, 9), font=theme.font(self.root, font, 9, "bold"))
        style.configure("DetailTabActive.TButton", background=theme.TEAL, foreground=theme.ON_ACCENT,
                        bordercolor=theme.TEAL, lightcolor=theme.TEAL, darkcolor=theme.TEAL)
        style.map("DetailTabActive.TButton", background=[("pressed", theme.TEAL_HOVER), ("active", theme.TEAL_HOVER)],
                  foreground=[("pressed", theme.WHITE), ("active", theme.WHITE)])
        style.configure(
            "IndustryActive.TButton", background=theme.TEAL, foreground=theme.ON_ACCENT,
            bordercolor=theme.TEAL, lightcolor=theme.TEAL, darkcolor=theme.TEAL,
            padding=(7, 9), font=theme.font(self.root, font, 9, "bold"),
        )
        style.map(
            "IndustryActive.TButton",
            background=[("pressed", theme.TEAL_HOVER), ("active", theme.TEAL_HOVER)],
            foreground=[("pressed", theme.WHITE), ("active", theme.WHITE)],
            bordercolor=[("pressed", theme.TEAL_HOVER), ("active", theme.TEAL_HOVER)],
            lightcolor=[("pressed", theme.TEAL_HOVER), ("active", theme.TEAL_HOVER)],
            darkcolor=[("pressed", theme.TEAL_HOVER), ("active", theme.TEAL_HOVER)],
        )
        style.configure(
            "TMenubutton", padding=(14, 9), background=theme.BUTTON, foreground=theme.INK,
            bordercolor=theme.BORDER, lightcolor=theme.BUTTON, darkcolor=theme.BUTTON, relief="flat",
        )
        style.map(
            "TMenubutton",
            background=[("pressed", theme.BUTTON_PRESSED), ("active", theme.BUTTON_HOVER)],
            bordercolor=[("pressed", theme.PRIMARY), ("active", theme.PRIMARY)],
            lightcolor=[("pressed", theme.BUTTON_PRESSED), ("active", theme.BUTTON_HOVER)],
            darkcolor=[("pressed", theme.BUTTON_PRESSED), ("active", theme.BUTTON_HOVER)],
        )
        style.configure(
            "TCombobox", padding=6, fieldbackground=theme.WHITE, background=theme.BUTTON,
            foreground=theme.INK, arrowcolor=theme.NAVY, bordercolor=theme.BORDER,
            lightcolor=theme.WHITE, darkcolor=theme.WHITE,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", theme.WHITE), ("disabled", theme.DISABLED)],
            background=[("readonly", theme.BUTTON), ("active", theme.BUTTON_HOVER)],
            arrowcolor=[("disabled", theme.DISABLED_TEXT), ("active", theme.PRIMARY)],
            bordercolor=[("focus", theme.PRIMARY), ("active", theme.PRIMARY)],
        )
        style.configure("TEntry", padding=7, fieldbackground=theme.WHITE, foreground=theme.INK,
                        bordercolor=theme.BORDER, lightcolor=theme.WHITE, darkcolor=theme.WHITE)
        style.map("TEntry", bordercolor=[("focus", theme.PRIMARY)])
        style.configure("TRadiobutton", padding=(8, 6), background=theme.PAPER, foreground=theme.INK)
        style.map("TRadiobutton", background=[("active", theme.PAPER)], foreground=[("selected", theme.PRIMARY_TEXT)])
        style.configure("Panel.TRadiobutton", padding=(8, 6), background=theme.SURFACE_TINT, foreground=theme.INK)
        style.map("Panel.TRadiobutton", background=[("active", theme.SURFACE_TINT)],
                  foreground=[("selected", theme.PRIMARY_TEXT)])
        style.configure("Comparison.TRadiobutton", padding=(0, 5), background=theme.SURFACE_TINT,
                        foreground=theme.INK, font=theme.font(self.root, font, 9))
        style.map("Comparison.TRadiobutton", background=[("active", theme.SURFACE_TINT)],
                  foreground=[("selected", theme.PRIMARY_TEXT)])
        style.configure("Card.TRadiobutton", padding=(7, 5), background=theme.WHITE, foreground=theme.INK)
        style.map("Card.TRadiobutton", background=[("active", theme.WHITE)],
                  foreground=[("selected", theme.PRIMARY_TEXT)])
        style.configure("TNotebook", background=theme.WHITE, borderwidth=0, tabmargins=(0, 0, 0, 0))
        style.configure("TNotebook.Tab", padding=(13, 8), background=theme.BUTTON, foreground=theme.INK,
                        borderwidth=0, lightcolor=theme.BUTTON, darkcolor=theme.BUTTON)
        style.map(
            "TNotebook.Tab",
            background=[("selected", theme.PRIMARY), ("active", theme.BUTTON_HOVER)],
            foreground=[("selected", theme.WHITE), ("active", theme.NAVY)],
            lightcolor=[("selected", theme.PRIMARY), ("active", theme.BUTTON_HOVER)],
            darkcolor=[("selected", theme.PRIMARY), ("active", theme.BUTTON_HOVER)],
        )
        style.configure("Treeview", rowheight=39, background=theme.WHITE, fieldbackground=theme.WHITE,
                        foreground=theme.INK, borderwidth=0)
        style.configure("Compact.Treeview", rowheight=30)
        style.configure("Picker.Treeview", rowheight=56)
        style.configure("Commodity.Treeview", rowheight=58)
        style.configure("Ranking.Treeview", rowheight=26)
        style.configure("Treeview.Heading", background=theme.SURFACE_TINT, foreground=theme.INK, padding=8,
                        relief="flat", borderwidth=0)
        style.map("Treeview.Heading", background=[("active", theme.BUTTON_HOVER)])
        style.map("Treeview", background=[("selected", theme.SELECTION)],
                  foreground=[("selected", theme.NAVY)])
        style.configure("Horizontal.TProgressbar", background=theme.PRIMARY, troughcolor=theme.BUTTON)

        header = tk.Frame(self.root, background=theme.NAVY, padx=26, pady=12)
        header.pack(fill="x")
        title_row = tk.Frame(header, background=theme.NAVY)
        title_row.pack(fill="x")
        tk.Label(title_row, image=self.brand_logo, background=theme.WHITE, borderwidth=0).pack(
            side="left", padx=(0, 14))
        identity = tk.Frame(title_row, background=theme.NAVY)
        identity.pack(side="left", fill="x", expand=True)
        tk.Label(identity, text=self.app_name, font=theme.font(self.root, font, 21, "bold"),
                 foreground=theme.ON_ACCENT, background=theme.NAVY).pack(anchor="w")
        tk.Label(identity, text=_t('市場價格資訊中心'), foreground=theme.HEADER_SUBTITLE,
                 background=theme.NAVY).pack(anchor="w", pady=(4, 0))
        tk.Frame(self.root, height=4, background=theme.PRIMARY).pack(fill="x")

        from .dashboard import Dashboard
        self.dashboard = Dashboard(self.root, self)
        self.dashboard.pack(fill="both", expand=True)
        viewport = ttk.Frame(self.dashboard.report_page)
        viewport.pack(fill="both", expand=True)
        canvas = tk.Canvas(viewport, background=theme.PAPER, highlightthickness=0)
        scrollbar = ttk.Scrollbar(viewport, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        body = ttk.Frame(canvas, padding=(32, 24, 32, 18))
        body_id = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(body_id, width=event.width))
        self.root.bind("<MouseWheel>", lambda event: canvas.yview_scroll(
            -1 if event.delta > 0 else 1, "units")
            if self.dashboard.current_page == "reports" and not isinstance(event.widget, tk.Text) else None)
        cards = ttk.Frame(body)
        cards.pack(fill="x")
        self.fetch_text = tk.StringVar(value=_t('讀取中…'))
        self.export_text = tk.StringVar(value=_t('讀取中…'))
        self.schedule_text = tk.StringVar(value=_t('檢查中…'))
        for column, (label, variable) in enumerate((
            (_t('資料庫最近抓價'), self.fetch_text), (_t('表格最近重建'), self.export_text),
            (_t('背景排程'), self.schedule_text),
        )):
            cards.columnconfigure(column, weight=1, uniform="card")
            card = ttk.Frame(cards, style="Card.TFrame", padding=(17, 13))
            card.grid(row=0, column=column, sticky="nsew", padx=(0, 12 if column < 2 else 0))
            ttk.Label(card, text=label, style="Caption.TLabel").pack(anchor="w")
            ttk.Label(card, textvariable=variable, style="Value.TLabel").pack(anchor="w", pady=(6, 0))

        selection = ttk.Frame(body)
        selection.pack(fill="x", pady=(19, 8))
        ttk.Label(selection, text=_t('選擇更新範圍'), font=theme.font(self.root, font, 11, "bold")).pack(side="left")
        self.scope = tk.StringVar(value=_t('全套報表'))
        self.scope_combo = ttk.Combobox(selection, state="readonly", textvariable=self.scope,
                                       values=[_t('全套報表'), *(_t(b.label) for b in catalogs.BOOKS)], width=32)
        self.scope_combo.pack(side="right")
        self.scope_combo.bind("<<ComboboxSelected>>", self._scope_changed)

        self.books = ttk.Treeview(body, columns=("catalog", "state", "updated"), show="headings",
                                  height=7, selectmode="browse")
        for name, label, width in (("catalog", _t('產業目錄'), 280), ("state", _t('Excel 活頁簿'), 160),
                                   ("updated", _t('此本最近重建'), 230)):
            self.books.heading(name, text=label)
            self.books.column(name, width=width + (80 if name == "catalog" else 0), minwidth=100, anchor="w")
        for book in catalogs.BOOKS:
            self.books.insert("", "end", iid=book.name, values=(_t(book.label), _t('待檢查'), "—"),
                              tags=("even" if len(self.books.get_children()) % 2 == 0 else "odd",))
        self.books.tag_configure("even", background=theme.WHITE)
        self.books.tag_configure("odd", background=theme.ROW_ALT)
        self.books.pack(fill="x")
        self.books.bind("<<TreeviewSelect>>", self._book_selected)
        self.books.bind("<Double-1>", lambda _event: self._open_selected())

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(12, 0))
        self.job_buttons = []
        for label, kind, daily, primary in ((_t('立即更新'), "refresh", True, True),):
            button = ttk.Button(actions, text=label, style="Primary.TButton" if primary else "TButton",
                                command=lambda k=kind, d=daily: self._start_job(k, d))
            button.pack(side="left", padx=(0, 8))
            self.job_buttons.append(button)
        self.pause_button, self.cancel_button = self.job_controls(actions)

        folder_row = ttk.Frame(body)
        folder_row.pack(fill="x", pady=(9, 12))
        self.folder_text = tk.StringVar(value=_t('Excel 資料夾：讀取中…'))
        ttk.Label(folder_row, textvariable=self.folder_text, style="Muted.TLabel", wraplength=650).pack(side="left")
        self.open_button = ttk.Button(folder_row, text=_t('開啟資料夾'), command=self._open_folder)
        self.open_button.pack(side="right")
        ttk.Button(folder_row, text=_t('開啟價格總表'), command=self.dashboard.open_summary).pack(side="right", padx=8)

        progress_row = ttk.Frame(body)
        progress_row.pack(fill="x")
        ttk.Label(progress_row, textvariable=self.status_text, font=theme.font(self.root, font, 11, "bold")).pack(side="left")
        self.progress = ProgressView(progress_row, self.progress_value, self.elapsed_text)
        self.progress.pack(side="right", fill="x", padx=(20, 0))
        ttk.Label(body, textvariable=self.stage_text, style="Muted.TLabel", wraplength=900).pack(
            anchor="w", pady=(5, 9))

        log_frame = ttk.Frame(body)
        ttk.Label(body, text=_t("活動紀錄"), style="Muted.TLabel").pack(anchor="w", pady=(0, 5))
        log_frame.pack(fill="both", expand=True)
        self.log = tk.Text(log_frame, height=5, wrap="word", state="disabled", background=theme.WHITE,
                           foreground=theme.INK, relief="flat", padx=12, pady=9, font=theme.font(self.root, font, 9))
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        footer = ttk.Frame(body)
        footer.pack(fill="x", pady=(10, 0))
        self.version_label = ttk.Label(
            footer, text=_t('原料海巡雷達 {v0} · 資料與 Excel 保存在此電腦').format(v0=__version__),
            style="Muted.TLabel")
        self.version_label.pack(side="left")
        self.schedule_button = ttk.Button(footer, text=_t('排程設定'), command=self._schedule_dialog)
        self.schedule_button.pack(side="right")
        statusbar = ttk.Frame(self.root, padding=(18, 8))
        statusbar.pack(side="bottom", fill="x", before=self.dashboard)
        ttk.Label(statusbar, textvariable=self.status_text, style="Muted.TLabel").pack(side="left")
        ttk.Label(statusbar, textvariable=self.stage_text, style="Muted.TLabel", wraplength=800).pack(side="left", padx=14)
        ttk.Label(statusbar, textvariable=self.fetch_text, style="Muted.TLabel").pack(side="right")
        self._set_busy(True)

    def _set_busy(self, busy: bool, cancellable: bool = False, *, pausable: bool = False) -> None:
        for button in [*self.job_buttons, self.dashboard.check_sources_button]:
            button.configure(state="disabled" if busy or not self.ready else "normal")
        for button in (self.settings_button, self.schedule_button, self.open_button):
            button.configure(state="disabled" if busy else "normal")
        self.scope_combo.configure(state="disabled" if busy else "readonly")
        for button in self.cancel_buttons:
            button.configure(state="normal" if busy and cancellable else "disabled")
        for button in self.pause_buttons:
            button.configure(state="normal" if busy and cancellable and pausable else "disabled",
                             text=_t('暫停'), image=self._job_image("pause"))
        self.dashboard.set_sources_busy(busy or not self.ready)

    def _job_image(self, kind):
        return (self.job_images[kind, "normal"], "disabled", self.job_images[kind, "disabled"])

    def job_controls(self, parent):
        cancel = ttk.Button(parent, text=_t('取消'), image=self._job_image("stop"), compound="left",
                            command=self._cancel, state="disabled", width=10)
        cancel.pack(side="right")
        pause = ttk.Button(parent, text=_t('暫停'), image=self._job_image("pause"), compound="left",
                           command=self._pause_resume, state="disabled", width=10)
        pause.pack(side="right", padx=(0, 8))
        self.pause_buttons.append(pause)
        self.cancel_buttons.append(cancel)
        return pause, cancel

    def _startup(self) -> None:
        def operation(cancel: threading.Event, emit: Callable[[str], None]) -> dict[str, Any]:
            from ..service import run_job

            preferences = settings.load()
            emit(_t('正在準備歷史資料；既有資料庫會繼續保留。'))
            initialized = run_job("init", cancel=cancel, emit=emit)
            result = None
            if initialized.status == "success" and not cancel.is_set():
                output = preferences.resolved_output_dir()
                if not any((output / f"{book.label}.xlsx").exists() for book in catalogs.BOOKS):
                    emit(_t('首次使用此資料夾，正在產生七本明細與跨產業總表。'))
                    result = run_job("export", out_dir=output, daily=False, cancel=cancel, emit=emit,
                                     on_progress=lambda done, total: self.controller.report_progress("startup", done, total))
            details = _details(preferences)
            details["job"] = result or initialized
            return details

        self.controller.submit("startup", operation)

    def _scope_changed(self, _event: Any = None) -> None:
        selected = [book.name for book in catalogs.BOOKS if _t(book.label) == self.scope.get()]
        self.books.selection_set(selected)

    def _book_selected(self, _event: Any = None) -> None:
        selected = self.books.selection()
        if selected:
            self.scope.set(_t(catalogs.book(selected[0]).label))

    def _catalog(self) -> str | None:
        return next((book.name for book in catalogs.BOOKS if _t(book.label) == self.scope.get()), None)

    def _start_job(self, kind: str, daily: bool, *, preferences=None, save_preferences=False) -> bool:
        if not self.ready or self.controller.busy:
            return False
        preferences = preferences or self.preferences
        catalog = self._catalog()
        output = preferences.resolved_output_dir()
        targets = {output / f"{book.label}.xlsx" for book in catalogs.BOOKS if not catalog or book.name == catalog}
        if not catalog:
            targets.add(output / "原物料價格總表.xlsx")
        rebuild_first = kind == "refresh" and daily and bool(targets & getattr(self, "pending_exports", set()))

        def operation(cancel: threading.Event, emit: Callable[[str], None]) -> dict[str, Any]:
            from ..service import run_job

            if save_preferences:
                settings.save(preferences)
            result = run_job(kind, catalog=catalog, out_dir=preferences.resolved_output_dir(),
                             daily=daily, cancel=cancel, emit=emit,
                             on_progress=lambda done, total: self.controller.report_progress(kind, done, total),
                             on_excel_locked=lambda path: self.controller.request_excel_close(kind, path, cancel),
                             **({"rebuild_first": True} if rebuild_first else {}))
            details = _details(preferences, include_schedule=False)
            details["job"] = result
            return details

        return self.controller.submit(kind, operation, pausable=kind == "refresh")

    def _append_log(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", f"{message(text.rstrip())}\n")
        if int(self.log.index("end-1c").split(".")[0]) > 1500:
            self.log.delete("1.0", "251.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _poll(self) -> None:
        for event in self.controller.poll():
            self._handle(event)
        panel = getattr(self, "update_panel", None)
        if panel is not None and panel.winfo_exists():
            panel.tick()
        elapsed = _t('已運行 {v0}').format(v0=self.job_progress.elapsed_text)
        if self.elapsed_text.get() != elapsed:
            self.elapsed_text.set(elapsed)
        pending = getattr(self, "_settings_close_pending", None)
        if pending is not None and not self.controller.busy:
            self._settings_close_pending = None
            pending()
        if self.closing and not self.controller.busy:
            self.root.destroy()
            return
        self.root.after(80, self._poll)

    def _handle(self, event: AppEvent) -> None:
        if event.name.startswith("app-update-"):
            if event.kind == "started":
                self._set_busy(True, bool(event.value))
            elif event.kind in {"finished", "error"}:
                self._set_busy(False)
            button = getattr(self, "settings_save_button", None)
            if button is not None and button.winfo_exists():
                button.configure(state="disabled" if self.controller.busy else "normal")
            panel = getattr(self, "update_panel", None)
            if panel is not None:
                panel.handle(event)
            for attribute in ("settings_save_button", "settings_rebuild_button"):
                control = getattr(self, attribute, None)
                if control is not None and control.winfo_exists():
                    enabled = not self.controller.busy and (attribute != "settings_rebuild_button" or self.ready)
                    control.configure(state="normal" if enabled else "disabled")
            return
        if event.kind == "started":
            if event.name in {"startup", "refresh", "export"}:
                self.job_progress.start()
                self.progress_value.set(0)
                self.elapsed_text.set(_t('已運行 {v0}').format(v0="00:00:00"))
            self._set_busy(True, bool(event.value), pausable=event.name == "refresh")
            self.status_text.set(_t('處理中'))
            labels = {"startup": _t('正在準備歷史資料與活頁簿…'), "refresh": _t('正在更新價格與 Excel…'),
                      "export": _t('正在用既有價格重建 Excel…'), "schedule-preview": _t('正在讀取排程設定…')}
            self.stage_text.set(labels.get(event.name, _t('正在處理設定…')))
        elif event.kind in {"pausing", "paused", "resumed"}:
            waiting = event.kind != "resumed"
            for button in self.pause_buttons:
                button.configure(text=_t('繼續') if waiting else _t('暫停'),
                                 image=self._job_image("play" if waiting else "pause"))
            labels = {"pausing": _t('暫停中'), "paused": _t('已暫停'), "resumed": _t('處理中')}
            self.status_text.set(labels[event.kind])
            descriptions = {
                "pausing": _t('目前請求完成後暫停；按繼續可接著剩餘工作執行。'),
                "paused": _t('工作已暫停。按繼續接著執行，或取消停止工作。'),
                "resumed": _t('接續剩餘來源與報表；已完成的來源不重跑。'),
            }
            self.stage_text.set(descriptions[event.kind])
            self._append_log(descriptions[event.kind])
            if event.kind == "paused":
                self.job_progress.pause()
            elif event.kind == "resumed":
                self.job_progress.resume()
        elif event.kind == "progress":
            self.job_progress.update(*event.value)
            self.progress_value.set(self.job_progress.percent)
        elif event.kind == "excel-locked":
            request = event.value
            if request.answered.is_set():
                return
            was_running = self.job_progress.since is not None
            self.job_progress.pause()
            self.status_text.set(_t('等待關閉 Excel'))
            self.stage_text.set(_t('請儲存並手動關閉活頁簿，再按「重試」接續。'))
            retry = False
            try:
                if not self.closing:
                    retry = messagebox.askretrycancel(
                        _t('請先關閉 Excel 活頁簿'),
                        _t('無法寫入此活頁簿，可能仍在 Excel 中開啟：\n\n{v0}\n\n請先儲存並手動關閉此檔案，再按「重試」接續。\n按「取消」會停止後續工作；原檔與已完成資料會保留。').format(v0=request.path),
                        parent=self.root,
                    )
            finally:
                request.respond(retry)
                if retry and was_running and not self.controller.pause_requested:
                    self.job_progress.resume()
            self.status_text.set(_t('處理中') if retry else _t('取消中'))
            self.stage_text.set(_t('正在重試 Excel 寫入…') if retry else
                                _t('已停止後續工作；完成的資料會保留，表格可能需要重建。'))
        elif event.kind == "log":
            self._append_log(event.value)
            detail = message(event.value.splitlines()[-1]) if event.value else _t('處理中…')
            if self.language == "en" and re.search(r"[\u4e00-\u9fff]", detail):
                detail = "Processing source data. Details are available in the activity log."
            self.stage_text.set(detail[:160])
        elif event.kind == "error":
            if event.name in {"startup", "refresh", "export"}:
                self.job_progress.finish(completed=False)
            self._set_busy(False)
            self.status_text.set(_t('需要處理'))
            self.stage_text.set(message(event.value["message"])[:200])
            self._append_log(event.value["traceback"])
            if not self.closing:
                messagebox.showerror(self.app_name, message(event.value["message"]), parent=self.root)
        elif event.kind == "finished":
            result = event.value or {}
            if event.name in {"startup", "refresh", "export"}:
                job = result.get("job") if isinstance(result, dict) else result
                self.job_progress.finish(completed=bool(job and job.status in {"success", "partial"}))
                self.progress_value.set(self.job_progress.percent)
            if isinstance(result, dict) and "preferences" in result:
                self._apply_details(result)
            self._set_busy(False)
            self.status_text.set(_t('就緒'))
            self.stage_text.set(_t('選擇全套或單本，更新價格後會一併重建 Excel。'))
            if isinstance(result, dict) and result.get("job"):
                job = result["job"]
                labels = {"success": _t('已完成'), "partial": _t('部分完成'), "cancelled": _t('已取消'), "skipped": _t('已略過')}
                self.status_text.set(labels.get(job.status, str(job.status)))
                messages = {
                    "success": _t('作業完成。本次產生 {v0} 本 Excel。').format(v0=len(job.outputs)),
                    "partial": _t('有 {v0} 項未完成；請查看日誌，部分表格可能仍為舊版。').format(v0=job.failed),
                    "cancelled": _t('已停止後續工作；完成的資料會保留，表格可能需要重建。'),
                    "skipped": _t('已有其他原料海巡雷達工作進行中；本次未執行。'),
                }
                self.stage_text.set(messages.get(job.status, _t('請查看日誌。')))
            if event.name == "settings-save":
                self.stage_text.set(_t('設定已儲存，排程時間與開關已套用。'))
            if event.name == "schedule-preview" and not self.closing:
                self._confirm_schedule(result)
            if event.name == "settings-save" and not self.ready:
                self._startup()
        if event.name == "settings-save" and event.kind in {"finished", "error"}:
            completed = getattr(self, "_settings_save_completed", None)
            self._settings_save_completed = None
            if completed is not None:
                completed(event.kind == "finished")

    def _apply_details(self, result: dict[str, Any]) -> None:
        self.preferences = result["preferences"]
        self._apply_theme(self.preferences.theme)
        self._apply_font_size(self.preferences.font_size)
        self.output_dir = result["output_dir"]
        self.folder_text.set(_t('Excel 資料夾：{v0}').format(v0=self.output_dir))
        state = result["snapshot"]
        self.pending_exports = {Path(path).expanduser().resolve() for path in state.get("pending", [])}
        self.ready = bool(state.get("database_exists"))
        self.fetch_text.set(_display_time(state.get("latest_fetch")))
        self.dashboard.last_success.set(self.dashboard.tx("最近成功更新：", "Last successful update: ") +
                                        _display_time(state.get("latest_successful_update")))
        self.export_text.set(_display_time(state.get("latest_export")))
        if self.ready:
            self.dashboard.reload()
        for name, _target, modified in result["files"]:
            self.books.item(name, values=(_t(catalogs.book(name).label),
                                         self.dashboard.tx("待重建", "Rebuild pending") if str(_target) in state.get("pending", [])
                                         else _t('可開啟') if modified else _t('尚未建立'), _display_time(modified)))
        summary = self.output_dir / "原物料價格總表.xlsx"
        self.dashboard.summary_file_state.set(self.dashboard.tx("跨產業總表：", "Cross-industry summary: ") +
            (self.dashboard.tx("待重建", "Rebuild pending") if str(summary) in state.get("pending", []) else
             _t('可開啟') if summary.exists() else _t('尚未建立')))
        if "schedule" in result:
            self.schedule = result["schedule"]
            if self.schedule.enabled:
                self.schedule_text.set(_t('已啟用') if self.schedule.owned else _t('已有其他排程'))
            else:
                self.schedule_text.set(_t('尚未啟用'))
        if "schedule_error" in result:
            self.schedule_text.set(_t('無法讀取'))
            self._append_log(_t('排程狀態：{v0}').format(v0=result['schedule_error']))

    def _cancel(self) -> None:
        if self.controller.cancel():
            self.status_text.set(_t('取消中'))
            self.stage_text.set(_t('等待目前來源請求結束後停止；已完成的資料會保留。'))
            for button in [*self.cancel_buttons, *self.pause_buttons]:
                button.configure(state="disabled")

    def _pause_resume(self) -> None:
        if self.controller.pause_requested:
            self.controller.resume()
        else:
            self.controller.pause()

    def _close(self) -> None:
        dialog = getattr(self, "settings_dialog", None)
        if dialog is not None and dialog.winfo_exists() and not self.closing:
            self.settings_close(after_saved=lambda: self.root.after_idle(self.root.destroy))
            return
        if self.controller.busy:
            if messagebox.askyesno(_t('工作進行中'), _t('要取消目前工作並在安全停止後關閉程式嗎？'),
                                   parent=self.root):
                self.closing = True
                self._cancel()
        else:
            self.root.destroy()

    def _open_folder(self) -> None:
        preferences = self.preferences

        def operation(_cancel: threading.Event, _emit: Callable[[str], None]) -> None:
            from ..paths import open_path

            output = preferences.resolved_output_dir()
            output.mkdir(parents=True, exist_ok=True)
            open_path(output)

        self.controller.submit("open", operation, cancellable=False)

    def _open_selected(self) -> None:
        catalog = self._catalog()
        if catalog is None or self.controller.busy or not self.ready:
            return
        preferences = self.preferences

        def operation(_cancel: threading.Event, _emit: Callable[[str], None]) -> None:
            from ..paths import open_path

            target = preferences.resolved_output_dir() / f"{catalogs.book(catalog).label}.xlsx"
            if not target.is_file():
                raise FileNotFoundError(_t('此本活頁簿尚未建立，請先按「重建 Excel」。'))
            open_path(target)

        self.controller.submit("open", operation, cancellable=False)

    def _apply_theme(self, mode) -> None:
        if getattr(self, "_theme_ready", False) and self.root.feedstock_theme == mode:
            return
        theme.apply(self.root, mode)
        self._theme_ready = True

    def _apply_font_size(self, level) -> None:
        if getattr(self, "_font_ready", False) and self.root.feedstock_font_size == level:
            return
        theme.apply_font_size(self.root, level)
        self._font_ready = True
        # Named-font notifications run at idle; measure navigation after those updates.
        self.root.after_idle(self.dashboard.refresh_font_size)

    def _install_update(self, download) -> None:
        from .. import updates
        if self.smoke or self.closing:
            raise updates.UpdateError("cancelled")

        def operation(_cancel, _emit):
            updates.launch_installer(download, language=self.language)
            return True

        if not self.controller.submit("app-update-install", operation, cancellable=False):
            raise updates.UpdateError("install_start")

    def _settings(self) -> None:
        from .controls import Switch
        from .schedule_editor import ScheduleEditor
        from .update_panel import AppearanceToggle, UpdatePanel

        if self.controller.busy:
            return
        existing = getattr(self, "settings_dialog", None)
        if existing is not None and existing.winfo_exists():
            existing.lift()
            return
        dialog = tk.Toplevel(self.root)
        self.settings_dialog = dialog
        dialog.withdraw()
        dialog.title(_t('原料海巡雷達設定'))
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.configure(background=theme.PAPER)
        viewport = ttk.Frame(dialog)
        viewport.pack(fill="both", expand=True)
        canvas = tk.Canvas(viewport, background=theme.PAPER, borderwidth=0, highlightthickness=0)
        bar = ttk.Scrollbar(viewport, command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        frame = ttk.Frame(canvas, padding=(24, 18, 24, 14))
        window = canvas.create_window(0, 0, anchor="nw", window=frame)
        frame.columnconfigure(0, weight=1)
        frame.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
        self.settings_canvas = canvas
        footer = ttk.Frame(dialog, padding=(24, 10, 24, 14))
        footer.pack(fill="x")

        def wheel(event):
            if isinstance(event.widget, ttk.Combobox):
                return
            canvas.yview_scroll(-1 if event.delta > 0 or event.num == 4 else 1, "units")
            return "break"

        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            dialog.bind(sequence, wheel)
        initial_preferences = self.preferences
        mode = tk.StringVar(value=initial_preferences.theme)
        initial_mode = initial_preferences.theme
        font_size = tk.StringVar(value=self.preferences.font_size)
        initial_font_size = self.preferences.font_size
        dialog.appearance_accepted = False

        def restore_preview():
            with contextlib.suppress(tk.TclError):
                if self.root.winfo_exists() and not self.closing:
                    self._apply_theme(initial_mode)
                    self._apply_font_size(initial_font_size)

        def dismissed(event):
            if event.widget is dialog and not dialog.appearance_accepted and not self.closing:
                # Restore after Toplevel destruction, avoiding a nested Tk redraw.
                self.root.after_idle(restore_preview)

        dialog.bind("<Destroy>", dismissed, add=True)
        folder = tk.StringVar(value=str(self.output_dir or initial_preferences.output_dir))
        daily = tk.BooleanVar(value=initial_preferences.daily)
        language = tk.StringVar(value=LANGUAGE_NAMES[self.language])
        initial_folder, initial_language = folder.get(), language.get()
        self.settings_folder = folder
        self.settings_daily = daily
        self.settings_language = language
        dialog.saving = False
        ttk.Label(frame, text=_t('Excel 輸出資料夾')).grid(row=0, column=0, columnspan=2, sticky="w")
        entry = ttk.Entry(frame, textvariable=folder, width=57)
        entry.grid(row=1, column=0, sticky="ew", pady=(6, 8))

        def choose() -> None:
            chosen = filedialog.askdirectory(parent=dialog, title=_t('選擇 Excel 輸出資料夾'))
            if chosen:
                folder.set(chosen)

        ttk.Button(frame, text=_t('瀏覽…'), command=choose).grid(row=1, column=1, padx=(8, 0), pady=(6, 8))

        def rebuild() -> None:
            def start_export():
                if self._start_job("export", False):
                    self.dashboard.show("reports")

            commit(after_saved=start_export)

        rebuild_row = ttk.Frame(frame)
        rebuild_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 18))
        self.settings_rebuild_button = ttk.Button(rebuild_row, text=_t('重建 Excel'), command=rebuild,
                                                  state="normal" if self.ready else "disabled")
        self.settings_rebuild_button.pack(side="left")
        ttk.Label(rebuild_row, text=_t('使用既有價格重建選定範圍；不抓取新價格。'),
                  style="Muted.TLabel", wraplength=355).pack(side="left", padx=(10, 0))
        ttk.Label(frame, text=_t('每日排程時間（24 小時制）')).grid(
            row=3, column=0, columnspan=2, sticky="w")
        self.settings_schedule_editor = ScheduleEditor(
            frame, self.preferences,
            hint=_t('保留一至五行。'))
        self.settings_schedule_editor.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(6, 10))
        daily_row = ttk.Frame(frame)
        daily_row.grid(row=6, column=0, columnspan=2, sticky="ew")
        ttk.Label(daily_row, text=_t('背景排程略過剛已成功檢查的來源')).pack(side="left")
        self.settings_daily_check = Switch(daily_row, variable=daily)
        self.settings_daily_check.pack(side="right")
        ttk.Label(frame, text=_t('排程會抓價並重建八份報表；電腦需開機且使用者已登入。'),
                  style="Muted.TLabel", wraplength=520).grid(row=7, column=0, columnspan=2, sticky="w", pady=(10, 18))

        def selected_preferences() -> settings.Settings:
            values, enabled = self.settings_schedule_editor.values()
            output = folder.get().strip()
            selected_language = next(code for code, name in LANGUAGE_NAMES.items() if name == language.get())
            return settings.Settings(
                output_dir=initial_preferences.output_dir if output == initial_folder else output,
                daily=daily.get(), schedule_times=values, schedule_enabled=enabled,
                language=initial_preferences.language if language.get() == initial_language else selected_language,
                theme=mode.get(), font_size=font_size.get(),
            )

        def populate(preferences):
            nonlocal initial_preferences, initial_folder, initial_language, initial_mode, initial_font_size
            initial_preferences = preferences
            folder.set(str(preferences.resolved_output_dir()))
            daily.set(preferences.daily)
            language.set(LANGUAGE_NAMES[resolve_language(preferences.language)])
            mode.set(preferences.theme)
            font_size.set(preferences.font_size)
            self.settings_schedule_editor.set_values(preferences)
            initial_folder, initial_language = folder.get(), language.get()
            initial_mode, initial_font_size = preferences.theme, preferences.font_size
            self._apply_theme(preferences.theme)
            self._apply_font_size(preferences.font_size)

        def commit(preferences=None, *, close=True, after_saved=None) -> None:
            if not dialog.winfo_exists():
                return
            if dialog.saving:
                if after_saved is not None:
                    dialog.after_save = after_saved
                return
            if self.controller.busy:
                self._settings_close_pending = lambda: commit(
                    preferences, close=close, after_saved=after_saved)
                return
            try:
                preferences = preferences or selected_preferences()
            except settings.SettingsError as exc:
                messagebox.showerror(_t('設定需要修正'), message(str(exc)), parent=dialog)
                return

            def accepted():
                action = getattr(dialog, "after_save", after_saved)
                if close or action is not None:
                    dialog.appearance_accepted = True
                    dialog.destroy()
                    if action is not None:
                        action()
                else:
                    populate(preferences)

            if preferences == self.preferences:
                accepted()
                return
            disabled = []

            def freeze(parent):
                for widget in parent.winfo_children():
                    if isinstance(widget, (ttk.Button, ttk.Combobox, ttk.Entry, ttk.Checkbutton,
                                           ttk.Radiobutton, tk.Button)):
                        disabled.append((widget, widget.cget("state")))
                        widget.configure(state="disabled")
                    freeze(widget)

            def completed(success):
                dialog.saving = False
                if not dialog.winfo_exists():
                    return
                for widget, previous in disabled:
                    if widget.winfo_exists():
                        widget.configure(state=previous)
                if success:
                    accepted()
                else:
                    dialog.lift()
                    dialog.grab_set()

            def operation(_cancel, _emit):
                from ..scheduler import desktop

                desktop.save_preferences(preferences)
                return _details(preferences)

            dialog.saving = True
            freeze(frame)
            freeze(footer)
            self._settings_save_completed = completed
            if not self.controller.submit("settings-save", operation, cancellable=False):
                self._settings_save_completed = None
                completed(False)

        def reset() -> None:
            if self.controller.busy or dialog.saving:
                return
            if messagebox.askokcancel(
                _t("重置設定"),
                _t("要恢復原始出廠設定嗎？\n價格資料、Excel、收藏與來源金鑰會保留。"),
                parent=dialog,
            ):
                commit(settings.Settings(), close=False)

        self.settings_close = commit
        dialog.protocol("WM_DELETE_WINDOW", commit)
        dialog.bind("<Escape>", lambda _: commit())

        ttk.Label(frame, text=_t("介面語言（重新開啟後套用）")).grid(row=8, column=0, sticky="w")
        ttk.Combobox(frame, textvariable=language, values=list(LANGUAGE_NAMES.values()), state="readonly",
                     width=18).grid(row=8, column=1, sticky="e", pady=(0, 16))
        text_size_row = ttk.Frame(frame)
        text_size_row.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(0, 14))
        self.settings_font_row = text_size_row
        ttk.Label(text_size_row, text=_t("字體大小")).pack(side="left")
        choices = ttk.Frame(text_size_row)
        choices.pack(side="right")
        self.settings_font_choices = {}
        for value, caption in (("small", "小"), ("medium", "中"), ("large", "大")):
            button = ttk.Radiobutton(choices, text=_t(caption), value=value, variable=font_size,
                                    command=lambda: self._apply_font_size(font_size.get()))
            button.pack(side="left", padx=(8, 0))
            self.settings_font_choices[value] = button
        self.settings_font_size = font_size
        self.settings_language_combo = next(child for child in frame.winfo_children()
                                             if isinstance(child, ttk.Combobox))
        appearance = ttk.Frame(frame)
        appearance.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        ttk.Label(appearance, text=_t("介面外觀")).pack(side="left")
        self.settings_theme_toggle = AppearanceToggle(
            appearance, mode, self._apply_theme, self.dashboard.tx)
        self.settings_theme_toggle.pack(side="right")
        self.settings_theme_mode = mode
        self.update_panel = UpdatePanel(frame, self)
        self.update_panel.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        self.settings_reset_button = ttk.Button(
            footer, text=_t('重置設定'), command=reset, style="Primary.TButton")
        # The update panel shares this reference when disabling settings actions.
        self.settings_save_button = self.settings_reset_button
        self.settings_reset_button.pack(side="right")
        width = min(pixels(dialog, 670), self.root.winfo_screenwidth() - 70)
        height = min(pixels(dialog, 740), self.root.winfo_screenheight() - 90)
        _center_window(dialog, width=width, height=height)
        dialog.deiconify()
        dialog.grab_set()
        entry.focus_set()

    def _schedule_dialog(self) -> None:
        preferences = self.preferences

        def operation(_cancel: threading.Event, _emit: Callable[[str], None]) -> dict[str, Any]:
            from ..scheduler import desktop

            return {"status": desktop.status(), "preview": desktop.preview(preferences.active_schedule_times),
                    "times": preferences.active_schedule_times}

        self.controller.submit("schedule-preview", operation, cancellable=False)

    def _confirm_schedule(self, result: dict[str, Any]) -> None:
        status = result["status"]
        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.title(_t('背景排程'))
        dialog.transient(self.root)
        frame = ttk.Frame(dialog, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=message(status.description), wraplength=610).pack(anchor="w")
        ttk.Label(frame, text=_t('套用時間：{v0}（此電腦當地時間）').format(v0='、'.join(result['times']) or _t('全部停用')),
                  style="Muted.TLabel").pack(anchor="w", pady=(12, 5))
        ttk.Label(frame, text=_t('每次排程會更新價格與八份報表。既有版本的排程需確認後才會切換。'),
                  wraplength=610, style="Muted.TLabel").pack(anchor="w")
        scope = _t('日常更新') if self.preferences.daily else _t('完整更新')
        review = (_t('更新範圍：{v0}\nExcel 資料夾：{v1}\n活頁簿：七本明細與跨產業總表；遇到 Excel 佔用的表格會保留原檔並記錄待重建。\n執行條件：電腦開機且使用者已登入；關機期間無法抓價。').format(v0=scope, v1=self.output_dir or _t('使用預設資料夾')))
        ttk.Label(frame, text=review, wraplength=610, justify="left").pack(fill="x", pady=14)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x")

        def change(enable: bool) -> None:
            preferences = self.preferences
            replace = enable and not status.owned and (status.enabled or getattr(status, "exists", False))
            if replace and not messagebox.askyesno(
                _t('切換背景排程'), _t('現有 uv／其他版本排程將備份，並切換到此桌面版。\n要套用上方時間與更新範圍嗎？'),
                parent=dialog,
            ):
                return

            def operation(_cancel: threading.Event, emit: Callable[[str], None]) -> dict[str, Any]:
                from ..scheduler import desktop

                result = (desktop.install(times=list(preferences.active_schedule_times), replace_existing=replace)
                          if enable else desktop.remove())
                if result is not None:
                    emit(str(result))
                return _details(preferences)

            if self.controller.submit("schedule-change", operation, cancellable=False):
                dialog.destroy()

        ttk.Button(buttons, text=_t('啟用／套用排程'), style="Primary.TButton", command=lambda: change(True),
                   state="normal" if self.preferences.active_schedule_times else "disabled").pack(side="left")
        if status.enabled and status.owned:
            ttk.Button(buttons, text=_t('停用排程'), command=lambda: change(False)).pack(side="left", padx=8)
        ttk.Button(buttons, text=_t('關閉'), command=dialog.destroy).pack(side="right")
        _center_window(dialog)
        dialog.deiconify()
        dialog.grab_set()


def run(*, smoke: bool = False, smoke_output: Path | None = None) -> int:
    root = tk.Tk()
    exit_code = 0

    def callback_error(error_type: type[BaseException], error: BaseException, tb: Any) -> None:
        nonlocal exit_code
        exit_code = 1
        if sys.stderr is not None:
            traceback.print_exception(error_type, error, tb)
        if smoke:
            root.destroy()
        else:
            messagebox.showerror(_t('原料海巡雷達'), _t('介面操作失敗：{v0}').format(v0=error), parent=root)

    root.report_callback_exception = callback_error
    app = DesktopWindow(root, smoke=smoke)
    if smoke:
        def finish() -> None:
            from types import SimpleNamespace

            def verify_centered(window):
                window.update_idletasks()
                positions = [tuple(map(int, window.geometry().split("+")[-2:]))]
                tolerance = 2
                if window.tk.call("tk", "windowingsystem") == "aqua":
                    # Aqua can report the frame or client origin after native placement.
                    positions.append((window.winfo_rootx(), window.winfo_rooty()))
                    # Native Aqua placement can round/clamp the client origin by up to 8 pixels.
                    tolerance = 8
                expected = (max(0, (window.winfo_screenwidth() - window.winfo_width()) // 2),
                            max(0, (window.winfo_screenheight() - window.winfo_height()) // 2))
                if not any(all(abs(actual - target) <= tolerance
                               for actual, target in zip(position, expected, strict=True))
                           for position in positions):
                    raise ValueError(f"Window must open at the screen center: {positions}/{expected}")

            verify_centered(root)
            dashboard_checks = app.dashboard.verify_widgets()
            app._settings()
            editor = app.settings_schedule_editor
            verify_centered(editor.winfo_toplevel())
            dashboard_checks.extend(("centered-main-window", "centered-settings-dialog"))
            if (len(editor.rows) != 3 or editor.values() != (("07:00", "11:00", "15:00"), (True,) * 3)
                    or any(str(row.combo.cget("state")) != "normal" or int(row.combo.cget("height")) > 8
                           for row in editor.rows)):
                raise ValueError("Schedule settings must start with three editable dropdown rows")
            editor.rows[1].toggle.invoke()
            if editor.values()[1] != (True, False, True):
                raise ValueError("Each schedule row needs an independent switch")
            editor.rows[1].toggle.invoke()
            editor.add_button.invoke()
            editor.add_button.invoke()
            editor.add_button.invoke()
            if len(editor.rows) != 5 or str(editor.add_button.cget("state")) != "disabled":
                raise ValueError("Schedule rows must be capped at five")
            while len(editor.rows) > 1:
                editor.rows[-1].remove_button.invoke()
            editor.rows[0].remove_button.invoke()
            if len(editor.rows) != 1 or str(editor.rows[0].remove_button.cget("state")) != "disabled":
                raise ValueError("Schedule settings must retain at least one time row")
            editor.rows[0].time.set("08:13")
            if editor.values()[0] != ("08:13",):
                raise ValueError("Custom minute input must be retained")
            dashboard_checks.extend(("schedule-time-rows", "schedule-row-switches", "schedule-row-limits"))
            if ([str(b.cget("text")) for b in app.job_buttons] != [_t('立即更新')]
                    or app.dashboard.check_sources_button.cget("text") != _t('檢查來源')
                    or app.settings_rebuild_button.cget("text") != _t('重建 Excel')
                    or int(app.settings_rebuild_button.master.grid_info()["row"]) != 2):
                raise ValueError("Update actions and settings-only Excel rebuild are misplaced")
            app._handle(AppEvent("started", "refresh", True))
            app._handle(AppEvent("log", "refresh", "[100/100] Waiting for deferred retry"))
            if app.progress_value.get() != 0:
                raise ValueError("Activity indices must not be used as completed percentages")
            app._handle(AppEvent("progress", "refresh", (3, 8)))
            if (app.progress.canvas.itemcget(app.progress.text_id, "text") != "37%"
                    or app.dashboard.source_progress.canvas.itemcget(app.dashboard.source_progress.text_id, "text") != "37%"):
                raise ValueError("Report and source bars must show the same percentage inside")
            root.update_idletasks()
            if (app.pause_button.instate(("disabled",))
                    or app.pause_button.winfo_rootx() >= app.cancel_button.winfo_rootx()):
                raise ValueError("Pause must be available to the left of Cancel during refresh")
            for state, symbol, label in (("paused", "play", _t('繼續')), ("resumed", "pause", _t('暫停'))):
                app._handle(AppEvent(state, "refresh"))
                if (app.pause_button.cget("text") != label
                        or str(app.pause_images[symbol]) not in str(app.pause_button.cget("image"))):
                    raise ValueError("Pause / resume control has the wrong symbol or language")
            app._handle(AppEvent("started", "export", True))
            if not app.pause_button.instate(("disabled",)):
                raise ValueError("Standalone exports must not expose a crawler pause control")
            request = ExcelCloseRequest(app.preferences.resolved_output_dir() / "石油化學.xlsx")
            dialog = messagebox.askretrycancel

            def verify_excel_prompt(title, text, *, parent):
                if (title != _t('請先關閉 Excel 活頁簿') or str(request.path) not in text
                        or parent is not root or app.job_progress.since is not None
                        or request.answered.is_set()):
                    raise ValueError("Excel close prompt must identify the file and suspend the timer")
                return True

            try:
                messagebox.askretrycancel = verify_excel_prompt
                app._handle(AppEvent("excel-locked", "export", request))
            finally:
                messagebox.askretrycancel = dialog
            if not request.answered.is_set() or not request.retry or app.job_progress.since is None:
                raise ValueError("Excel Retry must answer the worker and resume the timer")
            dashboard_checks.append("manual-excel-close-retry")
            app._set_busy(False)
            from ..service import JobResult
            app._handle(AppEvent("progress", "export", (8, 8)))
            app._handle(AppEvent("finished", "export", {"job": JobResult("partial", failed=1)}))
            if app.progress_value.get() != 100 or app.job_progress.active:
                raise ValueError("Completed checks must retain 100 percent and stop the timer")
            app._handle(AppEvent("started", "settings-save", False))
            app._handle(AppEvent("finished", "settings-save", {}))
            if app.progress_value.get() != 100:
                raise ValueError("Saving settings must not erase completed job progress")
            dashboard_checks.extend(("report-actions", "settings-excel-rebuild", "pause-resume-control",
                                     "structured-job-percentage", "shared-progress-bars", "retained-job-progress"))
            settings_checkbox = app.settings_daily_check
            checked_image = root.feedstock_switch_images[True, "normal"]
            style_layout = ttk.Style(root).layout("Switch.TCheckbutton")
            initially_selected = settings_checkbox.instate(("selected",))
            settings_checkbox.invoke()
            toggled = settings_checkbox.instate(("selected",)) != initially_selected
            settings_checkbox.invoke()
            if (not settings_checkbox.cget("style").endswith(".Switch.TCheckbutton")
                    or "MateriaSwitch.indicator" not in str(style_layout)
                    or checked_image.width() != pixels(root, 38) or checked_image.height() != pixels(root, 22)
                    or settings_checkbox.cget("text")
                    or any(row.toggle.cget("text") or int(row.combo.cget("width")) != 5 for row in editor.rows)
                    or editor.rows[0].remove_button.cget("text") != "×"
                    or not toggled
                    or settings_checkbox.instate(("selected",)) != initially_selected):
                raise ValueError("Settings switches must use sliding knobs and remain operable")
            dashboard_checks.append("settings-sliding-switches")
            app._confirm_schedule({"status": SimpleNamespace(enabled=False, owned=False,
                                                             description="自動更新尚未啟用。"),
                                   "times": app.preferences.schedule_times})
            texts = []

            def collect(widget):
                options = widget.keys()
                if "text" in options:
                    texts.append(str(widget.cget("text")))
                for child in widget.winfo_children():
                    collect(child)

            collect(root)
            expected_name = _t("原料海巡雷達")
            expected_subtitle = _t("市場價格資訊中心")
            if app.app_name != expected_name or root.title() != _t("原料海巡雷達｜市場價格資訊中心"):
                raise ValueError("Incorrect localized product name")
            if expected_subtitle not in texts:
                raise ValueError("Localized market-center subtitle is missing")
            removed_text = {
                "七本產業明細 · 跨市場查價 · 跨產業總表",
                "Seven industry reports. Cross-market prices. One combined summary.",
                "立即更新會略過剛已成功檢查的來源；需要重查全部時，請到「來源與排程」。",
                "Update skips recently checked sources. Check every source in Sources & schedule.",
            }
            if removed_text.intersection(texts) or any(
                text.startswith(("七大產業 · ", "Seven industries · "))
                or ("項收藏 · 原幣與原始報價單位" in text)
                or ("favorites · Original currencies and units" in text)
                for text in texts
            ):
                raise ValueError("Removed page subtitles are visible")
            if [image.width() for image in app.brand_icons] != [16, 32, 48, 64, 128, 256]:
                raise ValueError("Application icons are missing display sizes")
            if app.language == "en":
                # Official names and street addresses keep the spelling published by the producer.
                supplier_values = {value for p in app.dashboard.supplier_page.directory.by_id.values()
                                   for value in (p.address, " · ".join(p.aliases))}
                untranslated = sorted({text for text in texts if text not in supplier_values
                                       and re.search(r"[\u4e00-\u9fff]", text)})
                if untranslated:
                    raise ValueError(f"Untranslated English interface text: {untranslated[:5]}")
            result = {"ok": True, "version": __version__, "version_label": str(app.version_label.cget("text")),
                      "catalogs": [book.label for book in catalogs.BOOKS],
                      "dashboard_checked": dashboard_checks,
                      "tk": root.tk.call("info", "patchlevel"), "title": root.title(),
                      "language": app.language, "dialogs_checked": ["settings", "schedule"],
                      "app_name": app.app_name,
                      "icon_sizes": [image.width() for image in app.brand_icons],
                      "visible_catalogs": [app.books.item(book.name, "values")[0] for book in catalogs.BOOKS],
                      "state": app.status_text.get(), "width": root.winfo_width(),
                      "height": root.winfo_height()}
            if smoke_output is not None:
                smoke_output.parent.mkdir(parents=True, exist_ok=True)
                smoke_output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            root.destroy()

        root.after(900, finish)
    root.mainloop()
    return exit_code
