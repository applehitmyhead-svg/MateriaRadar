"""Settings update controls; network, hashing and credentials run off the Tk thread."""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk

from .. import __version__, paths, updates
from . import theme
from .controls import IconButton
from .progress_view import ProgressView

ERRORS = {
    "channel_unavailable": ("公開更新通道暫時無法使用，請稍後再試。",
                            "The public update channel is temporarily unavailable. Try again later."),
    "rate_limit": ("更新通道暫時限制請求，請稍後再檢查。",
                   "GitHub's request limit was reached. Try again later."),
    "connection": ("無法連上更新通道，請檢查網路後重試。",
                   "Cannot connect to the update channel. Check your connection and try again."),
    "checksum": ("檔案校驗不符，下載已停止。請重新檢查版本。",
                 "File verification failed. The download was stopped. Check the release again."),
    "missing_checksum": ("此安裝檔尚無可核對的校驗碼，暫時不能自動安裝。",
                         "This installer has no verifiable checksum. Automatic installation is unavailable."),
    "invalid_release": ("GitHub 發行資料不完整，請稍後再試。",
                        "The GitHub release metadata is incomplete. Try again later."),
    "invalid_installer": ("下載的檔案不是有效的 Windows 安裝檔。",
                          "The downloaded file is not a valid Windows installer."),
    "unsafe_download": ("下載位置無法通過驗證，已停止更新。",
                        "The download location could not be verified. The update was stopped."),
    "download": ("下載未完成，請檢查網路與可用空間後重試。",
                 "The download did not finish. Check your connection and free space, then retry."),
    "disk_space": ("可用磁碟空間不足，請清出空間後重試。",
                   "There is not enough free disk space. Free some space and retry."),
    "cancelled": ("更新已取消。", "Update cancelled."),
    "installation_path": ("無法確認目前安裝位置，請手動開啟已下載的安裝檔。",
                          "The installation folder could not be verified. Open the downloaded installer manually."),
    "install_start": ("無法啟動安裝檔，請稍後重試。",
                      "The installer could not be started. Try again later."),
    "job_running": ("背景更新仍在執行，請完成後再更新軟體。",
                    "A background update is still running. Update the software after it finishes."),
    "platform": ("此系統尚未提供可自動安裝的更新。",
                 "An automatically installable update is not available for this system."),
}


class AppearanceToggle(ttk.Frame):
    def __init__(self, parent, mode, command, tx):
        super().__init__(parent)
        self.mode = mode
        self.command = command
        self.sun = IconButton(self, kind="sun", size=22, color=theme.INK,
                              text=tx("白天模式", "Day mode"), command=lambda: self.choose("light"))
        self.moon = IconButton(self, kind="moon", size=22, color=theme.INK,
                               text=tx("夜間模式", "Night mode"), command=lambda: self.choose("dark"))
        self.sun.pack(side="left", padx=(0, 4))
        self.moon.pack(side="left")
        self.refresh_theme()

    def choose(self, value):
        self.mode.set(value)
        self.command(value)
        self.refresh_theme()

    def refresh_theme(self, old=None):
        for value, button in (("light", self.sun), ("dark", self.moon)):
            button.set_background(theme.SELECTION if self.mode.get() == value else theme.PAPER)
            button.configure(highlightthickness=0, padx=7, pady=5)


class UpdatePanel(ttk.Frame):
    """A single settings action; the popup owns check/download/install feedback."""

    def __init__(self, parent, owner):
        super().__init__(parent)
        self.owner = owner
        self.tx = owner.dashboard.tx
        self.release = None
        self.active = False
        self.task = ""
        self.since = None
        self.dialog = None
        self.status = tk.StringVar(master=self, value="")
        self.percent = tk.DoubleVar(master=self, value=0)
        self.elapsed = tk.StringVar(master=self, value="")
        ttk.Label(self, text=self.tx("軟體更新", "Software updates")).pack(side="left")
        self.check_button = ttk.Button(self, text=self.tx("檢查最新版本", "Check for updates"),
                                       command=self.check)
        self.check_button.pack(side="right")
        self.bind("<Destroy>", self._destroy, add=True)

    def _destroy(self, event):
        if event.widget is self and self.active:
            self.owner.controller.cancel()

    def _popup_exists(self):
        return self.dialog is not None and self.dialog.winfo_exists()

    def _open_dialog(self):
        if self._popup_exists():
            self.dialog.lift()
            return
        from .icons import pixels
        from .window import _center_window

        self.dialog = tk.Toplevel(self)
        self.dialog.withdraw()
        self.dialog_parent = self.winfo_toplevel()
        self.dialog.transient(self.dialog_parent)
        self.dialog.title(self.tx("軟體更新", "Software update"))
        self.dialog.resizable(False, False)
        self.dialog.configure(background=theme.PAPER)
        self.dialog.protocol("WM_DELETE_WINDOW", self.close)
        self.dialog.bind("<Escape>", lambda _: self.close())
        self.dialog.bind("<Destroy>", self._dialog_destroyed, add=True)
        body = ttk.Frame(self.dialog, padding=24)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=self.tx("軟體更新", "Software update"),
                  font=theme.font(self, "", 14, "bold")).pack(anchor="w")
        ttk.Label(body, text=self.tx(f"目前版本 {__version__}", f"Current version {__version__}"),
                  style="Muted.TLabel").pack(anchor="w", pady=(4, 14))
        self.status_label = ttk.Label(body, textvariable=self.status, wraplength=pixels(self, 440),
                                      justify="left")
        self.status_label.pack(fill="x", pady=(0, 12))
        self.progress = ProgressView(body, self.percent, self.elapsed)
        buttons = self.popup_buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(10, 0))
        self.retry_button = ttk.Button(buttons, text=self.tx("重試", "Retry"), command=self.check)
        self.close_button = ttk.Button(buttons, text=self.tx("關閉", "Close"), command=self.close)
        self.close_button.pack(side="right")
        width = min(pixels(self.dialog, 510), self.owner.root.winfo_screenwidth()-60)
        _center_window(self.dialog, width=width, height=self.dialog.winfo_reqheight())
        self.dialog.deiconify()
        self.dialog.grab_set()
        self.close_button.focus_set()

    def _resize_dialog(self):
        if not self._popup_exists():
            return
        from .window import _center_window
        width = self.dialog.winfo_width()
        self.dialog.update_idletasks()
        _center_window(self.dialog, width=width, height=self.dialog.winfo_reqheight())

    def close(self):
        if self.task == "install":
            return
        if self._popup_exists():
            self.dialog.destroy()

    def _dialog_destroyed(self, event):
        if event.widget is self.dialog:
            if self.active:
                self.owner.controller.cancel()
            self.dialog = None
            self.release = None
            parent = self.dialog_parent
            if parent.winfo_exists() and not self.owner.closing:
                parent.grab_set()

    def _submit(self, name, operation):
        if self.owner.controller.busy or not self._popup_exists():
            return False
        if not self.owner.controller.submit("app-update-" + name, operation):
            return False
        self.active = True
        self.task = name
        self.check_button.configure(state="disabled")
        self.retry_button.pack_forget()
        self.close_button.configure(text=self.tx("取消", "Cancel"), state="normal")
        if name == "install":
            self.close_button.configure(state="disabled")
        self.owner._set_busy(True, name != "install")
        for attribute in ("settings_save_button", "settings_rebuild_button"):
            button = getattr(self.owner, attribute, None)
            if button is not None and button.winfo_exists():
                button.configure(state="disabled")
        return True

    def check(self):
        if self.owner.controller.busy:
            if self._popup_exists():
                self.dialog.lift()
            return
        self._open_dialog()
        self.release = None
        self.progress.pack_forget()
        self.percent.set(0)
        self.status.set(self.tx("正在檢查最新版本…", "Checking for updates…"))
        self._resize_dialog()

        def operation(cancel, _emit):
            return updates.GitHubUpdates().check(cancel=cancel)

        self._submit("check", operation)

    def download(self):
        if not self.release or not self._popup_exists():
            return
        release = self.release
        self.status.set(self.tx(f"發現更新 {release.version}，正在下載並核對…",
                               f"Update {release.version} found. Downloading and verifying…"))
        self.progress.pack(fill="x", pady=(0, 6), before=self.popup_buttons)
        self._resize_dialog()

        def operation(cancel, _emit):
            return updates.GitHubUpdates().download(
                release, cancel=cancel, progress=lambda done, total:
                self.owner.controller.report_progress("app-update-download", done, total))

        self._submit("download", operation)

    def tick(self):
        if self.active and self.since is not None and self._popup_exists():
            seconds = int(time.monotonic()-self.since)
            self.elapsed.set(self.tx(f"已運行 {seconds // 60:02d}:{seconds % 60:02d}",
                                     f"Elapsed {seconds // 60:02d}:{seconds % 60:02d}"))

    def _error(self, code):
        self.status.set(self.tx(*ERRORS.get(code, ERRORS["connection"])))
        self.retry_button.pack(side="left")
        self._resize_dialog()

    def handle(self, event):
        if event.kind == "started":
            self.active = True
            self.task = event.name.removeprefix("app-update-")
            self.since = time.monotonic()
            self.elapsed.set("")
            if self.task == "install" and self._popup_exists():
                self.status.set(self.tx("下載已核對，正在啟動安裝…", "Download verified. Starting installation…"))
                self.close_button.configure(state="disabled")
            return
        if event.kind == "progress" and self._popup_exists():
            done, total = event.value
            self.percent.set(100*done/total if total else 0)
            return
        if event.kind not in {"finished", "error"}:
            return
        self.active = False
        self.task = ""
        self.since = None
        if self.winfo_exists():
            self.check_button.configure(state="normal")
        for attribute in ("settings_save_button", "settings_rebuild_button"):
            button = getattr(self.owner, attribute, None)
            if button is not None and button.winfo_exists():
                button.configure(state="normal" if attribute != "settings_rebuild_button" or self.owner.ready
                                 else "disabled")
        if not self._popup_exists() or self.owner.closing:
            return
        self.close_button.configure(text=self.tx("關閉", "Close"), state="normal")
        if event.kind == "error":
            self._error(event.value["message"])
            return
        result = event.value
        if event.name == "app-update-check":
            texts = {
                "current": ("已是最新版本。", "You have the latest version."),
                "local_newer": ("已是最新版本。", "You have the latest version."),
                "unverified_build": ("無法確認 更新通道的同版封裝是否較新，請稍後再檢查。",
                                     "A newer build of this version could not be verified. Check again later."),
                "platform_unavailable": ("尚未提供此系統的自動安裝檔。", "An automatic installer is not available for this system."),
            }
            if result.state in {"new_version", "new_build"} and result.release:
                self.release = result.release
                self.download()
            else:
                self.status.set(self.tx(*texts.get(result.state, ERRORS["invalid_release"])))
        elif event.name == "app-update-download":
            self.percent.set(100)
            try:
                self.task = "install"
                self.active = True
                self.owner._install_update(result)
                self.check_button.configure(state="disabled")
                self.close_button.configure(state="disabled")
                self.owner._set_busy(True, False)
            except updates.UpdateError as exc:
                self.active = False
                self.task = ""
                self._error(exc.code)
        elif event.name == "app-update-install":
            self.status.set(self.tx("已開啟安裝程式，正在更新軟體。", "The installer is open and updating the software."))
            if paths.is_frozen():
                # Let the owner poll finish cleanly; dismissed settings must not preview again.
                self.owner.closing = True
