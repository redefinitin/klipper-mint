"""Klipper-style GTK3 popup window."""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

try:
    gi.require_version("GdkX11", "3.0")
    from gi.repository import GdkX11
except (ValueError, ImportError):
    GdkX11 = None

from .history import ClipItem, ClipboardHistory


def _format_preview(text: str, max_len: int = 120) -> str:
    single_line = " ".join(text.splitlines()).strip()
    if len(single_line) > max_len:
        return single_line[: max_len - 1] + "…"
    return single_line


class KlipperPopup(Gtk.Window):
    """Floating clipboard history popup window."""

    def __init__(self, history: ClipboardHistory, on_select_callback):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.history = history
        self.on_select_callback = on_select_callback
        self._shown_at_us = 0

        self.set_title("Klipper")
        self.set_default_size(460, 520)
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_position(Gtk.WindowPosition.MOUSE)

        self.connect("key-press-event", self._on_key_press)
        self.connect("focus-out-event", self._on_focus_out)
        self.connect("delete-event", self._on_delete_event)

        self._build_ui()
        self._apply_css()

    def _apply_css(self) -> None:
        css = b"""
        window {
            border: 1px solid @borders;
            border-radius: 8px;
        }
        .klipper-header {
            padding: 8px 10px 4px 10px;
        }
        .klipper-row {
            padding: 6px 8px;
            border-radius: 4px;
        }
        .klipper-meta {
            font-size: 0.8em;
            opacity: 0.65;
        }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    def _build_ui(self) -> None:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        root.set_margin_top(6)
        root.set_margin_bottom(6)
        root.set_margin_start(6)
        root.set_margin_end(6)
        self.add(root)

        # Header with search entry and clear button
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header.get_style_context().add_class("klipper-header")

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search clipboard history… (Enter to copy)")
        self.search_entry.connect("search-changed", lambda _: self.refresh())
        self.search_entry.connect("activate", self._on_search_activate)
        header.pack_start(self.search_entry, True, True, 0)

        clear_btn = Gtk.Button.new_from_icon_name("edit-clear-all-symbolic", Gtk.IconSize.BUTTON)
        clear_btn.set_tooltip_text("Clear unpinned history")
        clear_btn.connect("clicked", self._on_clear_clicked)
        header.pack_end(clear_btn, False, False, 0)

        root.pack_start(header, False, False, 0)

        # Scrollable list of clipboard items
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.set_activate_on_single_click(False)
        self.listbox.connect("row-activated", self._on_row_activated)
        scrolled.add(self.listbox)

        root.pack_start(scrolled, True, True, 0)

        # Footer hint
        footer = Gtk.Label(
            label="↑/↓ Navigate  •  Enter Copy  •  Ctrl+P Pin  •  Del Remove  •  Esc Close"
        )
        footer.get_style_context().add_class("klipper-meta")
        footer.set_margin_bottom(2)
        root.pack_end(footer, False, False, 0)

    def _present_focused(self) -> None:
        gdk_win = self.get_window()
        if (
            GdkX11 is not None
            and gdk_win is not None
            and isinstance(gdk_win, GdkX11.X11Window)
        ):
            timestamp = GdkX11.x11_get_server_time(gdk_win)
            self.present_with_time(timestamp)
        else:
            self.present()
        self.search_entry.grab_focus()

    def _ensure_focused_on_open(self) -> bool:
        if self.get_visible() and not self.is_active():
            self._present_focused()
        return False

    def show_popup(self) -> None:
        self._shown_at_us = GLib.get_monotonic_time()
        self.search_entry.set_text("")
        self.refresh()
        self.set_position(Gtk.WindowPosition.MOUSE)
        self.show_all()
        self._present_focused()
        # Re-assert focus after Cinnamon's global keybinding grab settles
        GLib.timeout_add(60, self._ensure_focused_on_open)

    def hide_popup(self) -> None:
        self.hide()

    def refresh(self) -> None:
        for child in self.listbox.get_children():
            self.listbox.remove(child)

        query = self.search_entry.get_text()
        items = self.history.search(query)

        if not items:
            empty_label = Gtk.Label(label="No clipboard history" if not query else "No matches")
            empty_label.get_style_context().add_class("klipper-meta")
            empty_label.set_margin_top(24)
            empty_label.set_margin_bottom(24)
            row = Gtk.ListBoxRow()
            row.set_selectable(False)
            row.set_activatable(False)
            row.add(empty_label)
            self.listbox.add(row)
            self.listbox.show_all()
            return

        for item in items:
            row = self._make_row(item)
            self.listbox.add(row)

        self.listbox.show_all()
        first_row = self.listbox.get_row_at_index(0)
        if first_row is not None and first_row.get_selectable():
            self.listbox.select_row(first_row)

    def _make_row(self, item: ClipItem) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow()
        row.clip_item = item  # type: ignore[attr-defined]

        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hbox.get_style_context().add_class("klipper-row")

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        preview = Gtk.Label(label=_format_preview(item.text))
        preview.set_xalign(0)
        preview.set_ellipsize(Pango.EllipsizeMode.END)
        preview.set_max_width_chars(50)
        vbox.pack_start(preview, False, False, 0)

        meta_parts = [f"{len(item.text)} chars"]
        if item.pinned:
            meta_parts.insert(0, "📌 Pinned")
        meta = Gtk.Label(label=" • ".join(meta_parts))
        meta.set_xalign(0)
        meta.get_style_context().add_class("klipper-meta")
        vbox.pack_start(meta, False, False, 0)

        hbox.pack_start(vbox, True, True, 0)

        pin_btn = Gtk.Button.new_from_icon_name(
            "starred-symbolic" if item.pinned else "non-starred-symbolic",
            Gtk.IconSize.MENU,
        )
        pin_btn.set_relief(Gtk.ReliefStyle.NONE)
        pin_btn.set_tooltip_text("Unpin" if item.pinned else "Pin")
        pin_btn.connect("clicked", lambda _, t=item.text: self._toggle_pin(t))
        hbox.pack_end(pin_btn, False, False, 0)

        del_btn = Gtk.Button.new_from_icon_name("edit-delete-symbolic", Gtk.IconSize.MENU)
        del_btn.set_relief(Gtk.ReliefStyle.NONE)
        del_btn.set_tooltip_text("Remove")
        del_btn.connect("clicked", lambda _, t=item.text: self._remove_item(t))
        hbox.pack_end(del_btn, False, False, 0)

        row.add(hbox)
        return row

    def _toggle_pin(self, text: str) -> None:
        self.history.toggle_pin(text)
        self.refresh()

    def _remove_item(self, text: str) -> None:
        self.history.remove(text)
        self.refresh()

    def _on_clear_clicked(self, _btn) -> None:
        self.history.clear_unpinned()
        self.refresh()

    def _on_search_activate(self, _entry) -> None:
        row = self.listbox.get_selected_row()
        if row is not None and hasattr(row, "clip_item"):
            self._select_item(row.clip_item)

    def _on_row_activated(self, _listbox, row) -> None:
        if row is not None and hasattr(row, "clip_item"):
            self._select_item(row.clip_item)

    def _select_item(self, item: ClipItem) -> None:
        self.hide_popup()
        self.on_select_callback(item.text)

    def _move_selection(self, delta: int) -> None:
        row = self.listbox.get_selected_row()
        if row is None:
            first = self.listbox.get_row_at_index(0)
            if first and first.get_selectable():
                self.listbox.select_row(first)
            return
        idx = row.get_index() + delta
        target = self.listbox.get_row_at_index(idx)
        if target is not None and target.get_selectable():
            self.listbox.select_row(target)
            target.grab_focus()
            self.search_entry.grab_focus()

    def _on_key_press(self, _widget, event) -> bool:
        keyval = event.keyval
        state = event.state

        if keyval == Gdk.KEY_Escape:
            self.hide_popup()
            return True
        if keyval == Gdk.KEY_Down:
            self._move_selection(1)
            return True
        if keyval == Gdk.KEY_Up:
            self._move_selection(-1)
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            row = self.listbox.get_selected_row()
            if row is not None and hasattr(row, "clip_item"):
                self._select_item(row.clip_item)
                return True
        if keyval == Gdk.KEY_Delete:
            row = self.listbox.get_selected_row()
            if row is not None and hasattr(row, "clip_item"):
                self._remove_item(row.clip_item.text)
                return True
        if (state & Gdk.ModifierType.CONTROL_MASK) and keyval in (Gdk.KEY_p, Gdk.KEY_P):
            row = self.listbox.get_selected_row()
            if row is not None and hasattr(row, "clip_item"):
                self._toggle_pin(row.clip_item.text)
                return True
        return False

    def _on_focus_out(self, _widget, _event) -> bool:
        # Ignore transient focus-out events right after opening via global shortcut
        if GLib.get_monotonic_time() - self._shown_at_us < 250_000:
            return False
        self.hide_popup()
        return False

    def _on_delete_event(self, _widget, _event) -> bool:
        self.hide_popup()
        return True
