# Klipper Mint

A lightweight KDE Klipper-style clipboard manager for Linux Mint Cinnamon, opening with **Super + V**.

## Features
- Instant clipboard monitoring via GTK3 (`owner-change`)
- Persistent history (`~/.local/share/klipper-mint/history.json`)
- Search-as-you-type popup
- Keyboard navigation: `↑`/`↓` to select, `Enter` to copy, `Ctrl+P` to pin/unpin, `Del` to remove, `Esc` to close
- Optional system tray indicator (when `AyatanaAppIndicator3` or `AppIndicator3` is installed)
- Single-instance `Gtk.Application` (`--daemon` to start hidden, `--toggle` to show/hide)

## Install & Enable `Super+V`

```bash
chmod +x install.sh
./install.sh
```

Then start the background daemon (it will also autostart on future logins):

```bash
~/.local/bin/klipper-mint --daemon &
```

Press **Super + V** anywhere to open the clipboard history popup.
