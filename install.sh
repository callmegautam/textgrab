#!/bin/sh
set -e
dir=$(cd "$(dirname "$0")" && pwd)
gnome_schema=org.gnome.settings-daemon.plugins.media-keys
gnome_path=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/textgrab/
cinnamon_schema=org.cinnamon.desktop.keybindings
cinnamon_path=/org/cinnamon/desktop/keybindings/custom-keybindings/textgrab/
mate_key=org.mate.control-center.keybinding:/org/mate/desktop/keybindings/textgrab/
xfce_key="/commands/custom/<Super><Shift>t"

# adds or removes one entry of a gsettings string list, keeping the other shortcuts
edit_list() {
    list=$(gsettings get "$1" "$2" | python3 -c "
import ast, sys
items = [i for i in ast.literal_eval(sys.stdin.read().strip().removeprefix('@as ')) if i != '$3']
print(items + ['$3'] if '$4' == 'add' else items or '@as []')")
    gsettings set "$1" "$2" "$list"
}

uninstall() {
    pkill -f "$dir/textgrab.py" || true
    rm -f ~/.local/bin/textgrab ~/.local/share/applications/textgrab.desktop ~/.config/autostart/textgrab.desktop

    if command -v kwriteconfig6 >/dev/null; then
        kwriteconfig6 --file kglobalshortcutsrc --group services --group textgrab.desktop --key _launch --delete
        kbuildsycoca6 >/dev/null 2>&1 || true
    fi
    if command -v gsettings >/dev/null; then
        if gsettings list-schemas | grep -qx $gnome_schema; then
            edit_list $gnome_schema custom-keybindings $gnome_path remove
            gsettings reset-recursively $gnome_schema.custom-keybinding:$gnome_path
        fi
        if gsettings list-schemas | grep -qx $cinnamon_schema; then
            edit_list $cinnamon_schema custom-list textgrab remove
            gsettings reset-recursively $cinnamon_schema.custom-keybinding:$cinnamon_path
        fi
        if gsettings list-relocatable-schemas | grep -qx org.mate.control-center.keybinding; then
            gsettings reset-recursively $mate_key
        fi
    fi
    if command -v xfconf-query >/dev/null; then
        xfconf-query -c xfce4-keyboard-shortcuts -p "$xfce_key" -r 2>/dev/null || true
    fi

    echo "uninstalled: settings in ~/.config/textgrab are kept"
    echo "on Hyprland, Sway and other window managers, remove the shortcut line from your config"
}

case "${1:-}" in
"") ;;
--uninstall)
    uninstall
    exit
    ;;
*)
    echo "usage: ./install.sh [--uninstall]"
    exit 1
    ;;
esac

case ":$(echo "${XDG_CURRENT_DESKTOP:-}" | tr '[:lower:]' '[:upper:]'):" in
*:KDE:*) desktop=kde ;;
*:GNOME:*) desktop=gnome ;;
*:HYPRLAND:*) desktop=hyprland ;;
*:SWAY:*) desktop=sway ;;
*:XFCE:*) desktop=xfce ;;
*:X-CINNAMON:*) desktop=cinnamon ;;
*:MATE:*) desktop=mate ;;
*)
    # sway started from a TTY does not set XDG_CURRENT_DESKTOP
    if [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
        desktop=hyprland
    elif [ -n "${SWAYSOCK:-}" ]; then
        desktop=sway
    else
        desktop=other
    fi
    ;;
esac

if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -n "${DISPLAY:-}" ]; then
    clipboard=xclip clipboard_bin=xclip
else
    clipboard=wl-clipboard clipboard_bin=wl-copy
fi

if command -v apt >/dev/null; then
    command -v tesseract >/dev/null || echo "tesseract missing: sudo apt install tesseract-ocr tesseract-ocr-eng"
    python3 -c "import PySide6.QtWidgets, PySide6.QtNetwork" 2>/dev/null ||
        echo "PySide6 missing: sudo apt install python3-pyside6.qtwidgets python3-pyside6.qtnetwork"
    install="sudo apt install"
elif command -v pacman >/dev/null; then
    command -v tesseract >/dev/null || echo "tesseract missing: sudo pacman -S tesseract tesseract-data-eng"
    python3 -c "import PySide6" 2>/dev/null || echo "PySide6 missing: sudo pacman -S pyside6"
    python3 -c "import gi" 2>/dev/null || echo "PyGObject missing: sudo pacman -S python-gobject"
    install="sudo pacman -S"
else
    command -v tesseract >/dev/null || echo "tesseract missing: sudo dnf install tesseract tesseract-langpack-eng"
    python3 -c "import PySide6" 2>/dev/null || echo "PySide6 missing: sudo dnf install python3-pyside6"
    install="sudo dnf install"
fi

command -v $clipboard_bin >/dev/null || echo "$clipboard missing: $install $clipboard"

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
    edit_list $gnome_schema custom-keybindings $gnome_path add
    gsettings set $gnome_schema.custom-keybinding:$gnome_path name "TextGrab"
    gsettings set $gnome_schema.custom-keybinding:$gnome_path command "$dir/textgrab.py"
    gsettings set $gnome_schema.custom-keybinding:$gnome_path binding "<Super><Shift>t"
    rm -f ~/.config/autostart/textgrab.desktop

    echo "installed: Super+Shift+T works now"
elif [ "$desktop" = cinnamon ]; then
    edit_list $cinnamon_schema custom-list textgrab add
    gsettings set $cinnamon_schema.custom-keybinding:$cinnamon_path name "TextGrab"
    gsettings set $cinnamon_schema.custom-keybinding:$cinnamon_path command "$dir/textgrab.py"
    gsettings set $cinnamon_schema.custom-keybinding:$cinnamon_path binding "['<Super><Shift>t']"

    echo "installed: Super+Shift+T works now"
elif [ "$desktop" = mate ]; then
    gsettings set $mate_key name "TextGrab"
    gsettings set $mate_key action "$dir/textgrab.py"
    gsettings set $mate_key binding "<Super><Shift>t"

    echo "installed: Super+Shift+T works now"
elif [ "$desktop" = xfce ]; then
    xfconf-query -c xfce4-keyboard-shortcuts -p "$xfce_key" -n -t string -s "$dir/textgrab.py"

    echo "installed: Super+Shift+T works now"
elif [ "$desktop" = hyprland ]; then
    echo "installed: add this to ~/.config/hypr/hyprland.conf"
    echo "  bind = SUPER SHIFT, T, exec, $dir/textgrab.py"
elif [ "$desktop" = sway ]; then
    echo "installed: add this to ~/.config/sway/config, then reload sway"
    echo "  bindsym \$mod+Shift+t exec $dir/textgrab.py"
else
    echo "installed: bind a shortcut to this command in your desktop or window manager settings"
    echo "  $dir/textgrab.py"
fi
