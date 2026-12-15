#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="$HOME/.local/bin"
AUTOSTART_DIR="$HOME/.config/autostart"
APP_DIR="$HOME/.local/share/applications"

mkdir -p "$BIN_DIR" "$AUTOSTART_DIR" "$APP_DIR"

cat > "$BIN_DIR/klipper-mint" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$PROJECT_DIR\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m klipper_mint "\$@"
EOF
chmod +x "$BIN_DIR/klipper-mint"

cat > "$AUTOSTART_DIR/klipper-mint.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Klipper Mint
Comment=KDE Klipper-style clipboard manager for Cinnamon
Exec=$BIN_DIR/klipper-mint --daemon
Icon=edit-paste-symbolic
Terminal=false
X-GNOME-Autostart-enabled=true
EOF

cat > "$APP_DIR/klipper-mint.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Klipper Mint
Comment=KDE Klipper-style clipboard manager for Cinnamon
Exec=$BIN_DIR/klipper-mint --toggle
Icon=edit-paste-symbolic
Terminal=false
Categories=Utility;
EOF

# Configure Cinnamon Super+V custom keybinding if gsettings is available
if command -v gsettings >/dev/null 2>&1; then
    SCHEMA="org.cinnamon.desktop.keybindings"
    CUSTOM_SCHEMA="org.cinnamon.desktop.keybindings.custom-keybinding"
    CUSTOM_PATH="/org/cinnamon/desktop/keybindings/custom-keybindings/klipper-mint/"

    CURRENT_LIST="$(gsettings get "$SCHEMA" custom-list 2>/dev/null || echo "@as []")"
    if [[ "$CURRENT_LIST" != *"'klipper-mint'"* ]]; then
        if [[ "$CURRENT_LIST" == "@as []" || "$CURRENT_LIST" == "[]" ]]; then
            NEW_LIST="['klipper-mint']"
        else
            NEW_LIST="${CURRENT_LIST%]}, 'klipper-mint']"
        fi
        gsettings set "$SCHEMA" custom-list "$NEW_LIST"
    fi

    gsettings set "$CUSTOM_SCHEMA:$CUSTOM_PATH" name "Klipper Mint"
    gsettings set "$CUSTOM_SCHEMA:$CUSTOM_PATH" command "$BIN_DIR/klipper-mint --toggle"
    gsettings set "$CUSTOM_SCHEMA:$CUSTOM_PATH" binding "['<Super>v']"
    echo "Configured Cinnamon Super+V keybinding."
fi

echo "Installed klipper-mint to $BIN_DIR/klipper-mint"
echo "Start daemon now with: $BIN_DIR/klipper-mint --daemon &"
