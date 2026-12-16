# Klipper Mint

A lightweight KDE Klipper-style clipboard manager for **Linux Mint Cinnamon**, built with Python and GTK 3 and triggered anywhere with **Super + V**.

## Features

- **Text, Images & Files**:
  - **Text**: Captures copied text and restores it on selection.
  - **Images**: Captures screenshots and copied images, displays 40×40 thumbnails in the popup, and stores deduplicated PNGs.
  - **Files & Documents**: Captures copied files from file managers (such as Nemo) via `text/uri-list`, restoring both file URIs (`text/uri-list`, `x-special/gnome-copied-files`) for pasting into apps/file managers and file paths (`UTF8_STRING` / `text/plain`) for terminals and editors.
- **Single-Click Copy**: Clicking any item immediately copies it to the clipboard and closes the popup.
- **Search-as-You-Type**: Filter clipboard history by text, filename, path, or image dimensions.
- **Pinning & Deduplication**: Pin important items so they stay at the top and are preserved when clearing unpinned history.
- **Keyboard-First Navigation**: Opens focused on the search bar with `Super + V`.
- **Persistent History**: Saves up to 50 items to `~/.local/share/klipper-mint/history.json` (with cached images in `~/.local/share/klipper-mint/images/`).
- **Optional System Tray Icon**: Shows a panel indicator when `AyatanaAppIndicator3` or `AppIndicator3` is installed.
- **Single-Instance Daemon**: Uses `Gtk.Application` (`--daemon` to run in the background, `--toggle` to show/hide the popup).

## Requirements

- Linux Mint / Cinnamon (X11)
- Python 3
- GTK 3 & PyGObject (`python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-gdkpixbuf-2.0`)
- *(Optional)* System tray support: `gir1.2-ayatanaappindicator3-0.1`

On Linux Mint / Ubuntu:

```bash
sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-gdkpixbuf-2.0 gir1.2-ayatanaappindicator3-0.1
```

## Installation

1. Clone or download this repository, then run `install.sh`:

   ```bash
   chmod +x install.sh
   ./install.sh
   ```

   `install.sh` will:
   - Create the launcher at `~/.local/bin/klipper-mint`
   - Add an autostart entry at `~/.config/autostart/klipper-mint.desktop`
   - Add an application menu entry at `~/.local/share/applications/klipper-mint.desktop`
   - Configure the Cinnamon **Super + V** custom keybinding via `gsettings`

2. Start the background daemon (it will autostart on future logins):

   ```bash
   ~/.local/bin/klipper-mint --daemon &
   ```

## Usage

Press **Super + V** anywhere to open or close the clipboard history popup.

### Keyboard & Mouse Controls

| Action | Control |
| --- | --- |
| Open / toggle popup | `Super + V` (or `~/.local/bin/klipper-mint --toggle`) |
| Copy item & close | **Single-click** item or press `Enter` |
| Navigate items | `↑` / `↓` |
| Filter history | Type in the search box |
| Pin / unpin selected item | `Ctrl + P` or click the star icon |
| Remove selected item | `Del` or click the delete icon |
| Clear unpinned history | Click the clear-all button in the header (or from the tray menu) |
| Close popup | `Esc` or click outside |

## Restarting the Daemon

If you update the source code, restart the running background process:

```bash
pkill -f "python3 -m klipper_mint"
~/.local/bin/klipper-mint --daemon &
```

## Project Structure

```text
klipper-mint/
├── install.sh              # Installs launcher, autostart, desktop entry, and Super+V shortcut
├── klipper_mint/
│   ├── __init__.py
│   ├── __main__.py         # Entry point (`python3 -m klipper_mint`)
│   ├── app.py              # Gtk.Application daemon, clipboard monitor, tray icon
│   ├── history.py          # History persistence, deduplication, pinning, image cache
│   └── popup.py            # GTK 3 popup UI, search, X11 focus handling, keyboard shortcuts
└── README.md
```

## Data Storage

- History index: `~/.local/share/klipper-mint/history.json`
- Cached copied images: `~/.local/share/klipper-mint/images/` (automatically cleaned up when removed or evicted)
