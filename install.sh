#!/bin/sh
set -e
dir=$(cd "$(dirname "$0")" && pwd)

case ":$(echo "${XDG_CURRENT_DESKTOP:-}" | tr '[:lower:]' '[:upper:]'):" in
*:KDE:*) desktop=kde ;;
*:GNOME:*) desktop=gnome ;;
*:HYPRLAND:*) desktop=hyprland ;;
*:SWAY:*) desktop=sway ;;
*)
    # sway started from a TTY does not set XDG_CURRENT_DESKTOP
    if [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
        desktop=hyprland
    elif [ -n "${SWAYSOCK:-}" ]; then
        desktop=sway
    else
        echo "unsupported desktop '${XDG_CURRENT_DESKTOP:-}': KDE Plasma, GNOME, Hyprland and Sway are supported"
        exit 1
    fi
    ;;
esac

if command -v apt >/dev/null; then
    command -v tesseract >/dev/null || echo "tesseract missing: sudo apt install tesseract-ocr tesseract-ocr-eng"
    python3 -c "import PySide6.QtWidgets, PySide6.QtNetwork" 2>/dev/null ||
        echo "PySide6 missing: sudo apt install python3-pyside6.qtwidgets python3-pyside6.qtnetwork"
    command -v wl-copy >/dev/null || echo "wl-clipboard missing: sudo apt install wl-clipboard"
    install="sudo apt install"
elif command -v pacman >/dev/null; then
    command -v tesseract >/dev/null || echo "tesseract missing: sudo pacman -S tesseract tesseract-data-eng"
    python3 -c "import PySide6" 2>/dev/null || echo "PySide6 missing: sudo pacman -S pyside6"
    python3 -c "import gi" 2>/dev/null || echo "PyGObject missing: sudo pacman -S python-gobject"
    command -v wl-copy >/dev/null || echo "wl-clipboard missing: sudo pacman -S wl-clipboard"
    install="sudo pacman -S"
else
    command -v tesseract >/dev/null || echo "tesseract missing: sudo dnf install tesseract tesseract-langpack-eng"
    python3 -c "import PySide6" 2>/dev/null || echo "PySide6 missing: sudo dnf install python3-pyside6"
    command -v wl-copy >/dev/null || echo "wl-clipboard missing: sudo dnf install wl-clipboard"
    install="sudo dnf install"
fi

case $desktop in
hyprland | sway)
    command -v grim >/dev/null || echo "grim missing: $install grim"
    ;;
esac

mkdir -p ~/.local/bin ~/.local/share/applications
ln -sf "$dir/textgrab.py" ~/.local/bin/textgrab
sed "s|^Exec=.*|Exec=$dir/textgrab.py|" "$dir/textgrab.desktop" > ~/.local/share/applications/textgrab.desktop

pkill -f "$dir/textgrab.py" || true

if [ "$desktop" = kde ]; then
    kwriteconfig6 --file kglobalshortcutsrc --group services --group textgrab.desktop --key _launch "Meta+Shift+T"
    kbuildsycoca6 >/dev/null 2>&1 || true

    mkdir -p ~/.config/autostart
    sed -e "s|^Exec=.*|Exec=$dir/textgrab.py --background|" -e "/^X-KDE-Shortcuts=/d" "$dir/textgrab.desktop" \
        > ~/.config/autostart/textgrab.desktop
    nohup "$dir/textgrab.py" --background >/dev/null 2>&1 &

    echo "installed: TextGrab is running in the background, Meta+Shift+T works after the next login"
elif [ "$desktop" = gnome ]; then
    schema=org.gnome.settings-daemon.plugins.media-keys
    kb=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/textgrab/
    list=$(gsettings get $schema custom-keybindings | python3 -c "
import ast, sys
paths = ast.literal_eval(sys.stdin.read().strip().removeprefix('@as '))
if '$kb' not in paths:
    paths.append('$kb')
print(paths)")
    gsettings set $schema custom-keybindings "$list"
    gsettings set $schema.custom-keybinding:$kb name "TextGrab"
    gsettings set $schema.custom-keybinding:$kb command "$dir/textgrab.py"
    gsettings set $schema.custom-keybinding:$kb binding "<Super><Shift>t"
    rm -f ~/.config/autostart/textgrab.desktop

    echo "installed: Super+Shift+T works now"
elif [ "$desktop" = hyprland ]; then
    echo "installed: add this to ~/.config/hypr/hyprland.conf"
    echo "  bind = SUPER SHIFT, T, exec, $dir/textgrab.py"
else
    echo "installed: add this to ~/.config/sway/config, then reload sway"
    echo "  bindsym \$mod+Shift+t exec $dir/textgrab.py"
fi
