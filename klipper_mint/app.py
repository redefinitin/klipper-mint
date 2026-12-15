"""Main Gtk.Application daemon and clipboard monitor."""

import sys
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

from .history import ClipItem, ClipboardHistory, uri_to_display_path
from .popup import KlipperPopup

APP_ID = "org.cinnamon.KlipperMint"

_TARGET_URI_LIST = 1
_TARGET_GNOME_FILES = 2
_TARGET_TEXT = 3

_FILE_CLIPBOARD_TARGETS = [
    Gtk.TargetEntry.new("text/uri-list", 0, _TARGET_URI_LIST),
    Gtk.TargetEntry.new("x-special/gnome-copied-files", 0, _TARGET_GNOME_FILES),
    Gtk.TargetEntry.new("UTF8_STRING", 0, _TARGET_TEXT),
    Gtk.TargetEntry.new("text/plain", 0, _TARGET_TEXT),
]


class KlipperApp(Gtk.Application):
    """Single-instance clipboard manager application."""

    def __init__(self, start_hidden: bool = False):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.start_hidden = start_hidden
        self.history = ClipboardHistory()
        self.clipboard = None
        self.popup = None
        self._ignore_next_change = False
        self._indicator = None
        self._active_file_uris = []

        self.add_main_option(
            "daemon",
            ord("d"),
            GLib.OptionFlags.NONE,
            GLib.OptionArg.NONE,
            "Start in background without showing popup",
            None,
        )
        self.add_main_option(
            "toggle",
            ord("t"),
            GLib.OptionFlags.NONE,
            GLib.OptionArg.NONE,
            "Toggle the clipboard popup window",
            None,
        )

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        self.hold()

        self.clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self.clipboard.connect("owner-change", self._on_clipboard_owner_change)

        # Seed with current clipboard contents if any
        self._capture_current_clipboard()

        self.popup = KlipperPopup(self.history, self._set_clipboard_item)
        self._setup_tray_icon()

    def _capture_current_clipboard(self) -> None:
        if self.clipboard.wait_is_uris_available():
            uris = self.clipboard.wait_for_uris()
            if uris:
                self.history.add_files(uris)
                return
        if self.clipboard.wait_is_image_available():
            pixbuf = self.clipboard.wait_for_image()
            if pixbuf is not None:
                self._save_pixbuf(pixbuf)
                return
        text = self.clipboard.wait_for_text()
        if text:
            self.history.add(text)

    def do_command_line(self, command_line) -> int:
        options = command_line.get_options_dict()
        if options.contains("daemon") or self.start_hidden:
            self.start_hidden = False
            return 0

        if self.popup is not None:
            if self.popup.get_visible():
                self.popup.hide_popup()
            else:
                self.popup.show_popup()
        return 0

    def _on_clipboard_owner_change(self, clipboard, _event) -> None:
        if self._ignore_next_change:
            self._ignore_next_change = False
            return
        if clipboard.wait_is_uris_available():
            clipboard.request_uris(self._on_uris_received)
        elif clipboard.wait_is_image_available():
            clipboard.request_image(self._on_image_received)
        else:
            clipboard.request_text(self._on_text_received)

    def _on_uris_received(self, _clipboard, uris) -> None:
        if uris:
            self.history.add_files(list(uris))

    def _on_image_received(self, _clipboard, pixbuf) -> None:
        if pixbuf is not None:
            self._save_pixbuf(pixbuf)

    def _save_pixbuf(self, pixbuf: GdkPixbuf.Pixbuf) -> None:
        ok, buf = pixbuf.save_to_bufferv("png", [], [])
        if ok and buf:
            self.history.add_image(
                bytes(buf),
                pixbuf.get_width(),
                pixbuf.get_height(),
            )

    def _on_text_received(self, _clipboard, text: str) -> None:
        if text:
            self.history.add(text)

    def _get_file_clipboard_data(self, _clipboard, selection_data, info: int, uris) -> None:
        if info == _TARGET_URI_LIST:
            selection_data.set_uris(uris)
        elif info == _TARGET_GNOME_FILES:
            payload = ("copy\n" + "\n".join(uris)).encode("utf-8")
            atom = Gdk.Atom.intern("x-special/gnome-copied-files", False)
            selection_data.set(atom, 8, payload)
        elif info == _TARGET_TEXT:
            paths = "\n".join(uri_to_display_path(u) for u in uris)
            selection_data.set_text(paths, -1)

    def _clear_file_clipboard_data(self, _clipboard, _user_data) -> None:
        self._active_file_uris = []

    def _set_clipboard_item(self, item: ClipItem) -> None:
        self._ignore_next_change = True
        if item.kind == "files" and item.uris:
            self._active_file_uris = list(item.uris)
            self.clipboard.set_with_data(
                _FILE_CLIPBOARD_TARGETS,
                self._get_file_clipboard_data,
                self._clear_file_clipboard_data,
                self._active_file_uris,
            )
            self.history.promote(item)
            return

        if item.kind == "image" and item.image_path:
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file(item.image_path)
            except GLib.Error:
                self._ignore_next_change = False
                return
            self.clipboard.set_image(pixbuf)
            self.clipboard.store()
            self.history.promote(item)
            return

        self.clipboard.set_text(item.text, -1)
        self.clipboard.store()
        self.history.promote(item)

    def _setup_tray_icon(self) -> None:
        indicator_mod = None
        for mod_name in ("AyatanaAppIndicator3", "AppIndicator3"):
            try:
                gi.require_version(mod_name, "0.1")
                indicator_mod = __import__(
                    f"gi.repository.{mod_name}", fromlist=[mod_name]
                )
                break
            except (ValueError, ImportError):
                continue

        if indicator_mod is None:
            return

        indicator = indicator_mod.Indicator.new(
            "klipper-mint",
            "edit-paste-symbolic",
            indicator_mod.IndicatorCategory.APPLICATION_STATUS,
        )
        indicator.set_status(indicator_mod.IndicatorStatus.ACTIVE)

        menu = Gtk.Menu()

        show_item = Gtk.MenuItem(label="Show Clipboard History (Super+V)")
        show_item.connect("activate", lambda _: self.popup.show_popup())
        menu.append(show_item)

        clear_item = Gtk.MenuItem(label="Clear Unpinned History")
        clear_item.connect("activate", lambda _: self.history.clear_unpinned())
        menu.append(clear_item)

        menu.append(Gtk.SeparatorMenuItem())

        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", lambda _: self.quit())
        menu.append(quit_item)

        menu.show_all()
        indicator.set_menu(menu)
        self._indicator = indicator


def main() -> int:
    start_hidden = "--daemon" in sys.argv or "-d" in sys.argv
    app = KlipperApp(start_hidden=start_hidden)
    return app.run(sys.argv)
