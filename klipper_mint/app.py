"""Main Gtk.Application daemon and clipboard monitor."""

import sys
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from .history import ClipboardHistory
from .popup import KlipperPopup

APP_ID = "org.cinnamon.KlipperMint"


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
        text = self.clipboard.wait_for_text()
        if text:
            self.history.add(text)

        self.popup = KlipperPopup(self.history, self._set_clipboard_text)
        self._setup_tray_icon()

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
        clipboard.request_text(self._on_text_received)

    def _on_text_received(self, _clipboard, text: str) -> None:
        if text:
            self.history.add(text)

    def _set_clipboard_text(self, text: str) -> None:
        self._ignore_next_change = True
        self.clipboard.set_text(text, -1)
        self.clipboard.store()
        self.history.add(text)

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
