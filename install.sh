#!/bin/sh
set -e
dir=$(cd "$(dirname "$0")" && pwd)

command -v tesseract >/dev/null || echo "tesseract missing: sudo dnf install tesseract tesseract-langpack-eng"
python3 -c "import PySide6" 2>/dev/null || echo "PySide6 missing: sudo dnf install python3-pyside6"

mkdir -p ~/.local/bin ~/.local/share/applications
ln -sf "$dir/textgrab.py" ~/.local/bin/textgrab
sed "s|^Exec=.*|Exec=$dir/textgrab.py|" "$dir/textgrab.desktop" > ~/.local/share/applications/textgrab.desktop

kwriteconfig6 --file kglobalshortcutsrc --group services --group textgrab.desktop --key _launch "Meta+Shift+T"
kbuildsycoca6 >/dev/null 2>&1 || true

echo "installed: Meta+Shift+T works after the next login"
