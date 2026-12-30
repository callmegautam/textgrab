# TextGrab

Select any part of the screen and get its text on the clipboard. Built for KDE Plasma, GNOME, Hyprland and Sway on Wayland, and works on X11 and other desktops too.

Press `Meta+Shift+T` (`Super+Shift+T` everywhere else), drag over some text, and it is copied. A small card shows what was read so you can fix it before closing, and your edits are copied too. Works on anything on screen: images, videos, PDFs, apps that don't let you select text.

## Features

- **Four modes:** pick how the text should come out, with the bar at the top or keys `1` to `4`. The last used mode is remembered.

  | Mode | Output |
  | --- | --- |
  | Smart | Joins wrapped lines into paragraphs, keeps lists, code and short lines as they are, pulls out just the URLs or emails when that's all you selected |
  | Lines | Every line as it appears on screen, with indentation and column spacing |
  | Paragraph | Every paragraph on one line |
  | Single line | Everything on one line |

- **Switch after the fact:** changing the mode on the result screen reformats and recopies without reading the screen again.
- **Clean text:** words hyphenated across lines are joined back, and dark themes are inverted before reading so light text on dark backgrounds works.
- **Tables and columns:** table columns stay aligned, and side by side columns of text are read one after the other.
- **Retry in place:** drag again on the result screen to read a different area.

## Keys

| Key | Action |
| --- | --- |
| `Meta+Shift+T` / `Super+Shift+T` | Start TextGrab |
| `1` to `4` | Switch mode |
| `Esc` or right click | Cancel or close |
| `Enter` / `Ctrl+Enter` | Close the result card |

## Requirements

- Wayland or X11. The installer sets up the shortcut on KDE Plasma 6, GNOME, Cinnamon, MATE and Xfce
- PyGObject for fast screen capture through the screenshot portal (Spectacle or `gnome-screenshot` is used if it is missing)
- On Hyprland and Sway: `grim`, used for the screenshot since it is faster than the portal
- Python 3.10+ and PySide6
- Tesseract with at least the English language pack
- `wl-clipboard` on Wayland, `xclip` on X11 (falls back to Qt's clipboard, which on X11 is lost when TextGrab exits)

On Fedora:

```sh
sudo dnf install python3-pyside6 tesseract tesseract-langpack-eng wl-clipboard
```

On Ubuntu:

```sh
sudo apt install python3-pyside6.qtwidgets python3-pyside6.qtnetwork tesseract-ocr tesseract-ocr-eng wl-clipboard
```

On Arch:

```sh
sudo pacman -S pyside6 python-gobject tesseract tesseract-data-eng wl-clipboard grim
```

If your Ubuntu release has no `python3-pyside6` packages (22.04 and older), install PySide6 with pip in a virtual environment instead.

## Install

On Fedora, from COPR:

```sh
sudo dnf copr enable callmegautam/textgrab
sudo dnf install textgrab
```

On KDE, the `Meta+Shift+T` shortcut works after the next login. On other desktops, bind a shortcut to the `textgrab` command yourself. If you installed from source before, run `./install.sh --uninstall` first, because `~/.local/bin` takes precedence.

From source:

```sh
git clone https://github.com/callmegautam/textgrab.git
cd textgrab
./install.sh
```

To remove it again, run `./install.sh --uninstall`. Your settings in `~/.config/textgrab` are kept.

The installer links `textgrab` into `~/.local/bin`, adds a desktop entry and binds the shortcut.

- **KDE:** binds `Meta+Shift+T` and starts TextGrab in the background, also at every login, so the shortcut opens it instantly. The shortcut works after the next login. To change it, open System Settings > Keyboard > Shortcuts and find **TextGrab**.
- **GNOME:** binds `Super+Shift+T` as a custom shortcut, which works right away. To change it, open Settings > Keyboard > Keyboard Shortcuts > Custom Shortcuts. GNOME may ask once for permission to take screenshots.
- **Cinnamon, MATE and Xfce:** binds `Super+Shift+T`, which works right away.
- **Other desktops and window managers:** the installer prints the command to bind to a shortcut.
- **Hyprland and Sway:** shortcuts live in your own config, so the installer prints the line to add instead of changing it. For Hyprland, in `~/.config/hypr/hyprland.conf`:

  ```
  bind = SUPER SHIFT, T, exec, /path/to/textgrab/textgrab.py
  ```

  For Sway, in `~/.config/sway/config`, then reload Sway:

  ```
  bindsym $mod+Shift+t exec /path/to/textgrab/textgrab.py
  ```

## Configuration

Settings live in `~/.config/textgrab/config.json`:

```json
{
  "mode": "smart",
  "lang": "eng",
  "background": true
}
```

`lang` is passed to Tesseract. For other languages install the matching langpack and list them, for example `eng+hin`.

`background` keeps TextGrab loaded between uses so it opens faster. It is on by default on KDE and off everywhere else. GNOME does not give keyboard focus to a window that a background process opens by itself, and on Hyprland and Sway it starts fast enough without it. Off means a fresh start on each press, which takes about a second.

## How it works

1. On KDE, TextGrab stays loaded in the background and the shortcut only wakes it, so nothing has to start up on each press.
2. It takes a fullscreen screenshot through the desktop's screenshot portal, falling back to Spectacle or `gnome-screenshot`. On Hyprland and Sway it uses `grim` first, and on X11 it grabs the monitor under the pointer itself.
3. A fullscreen overlay shows it and lets you drag a region.
4. The crop is turned grayscale, upscaled if small, inverted if dark, and read by Tesseract.
5. Tesseract's word boxes are rebuilt into lines and paragraphs, formatted by the current mode, and copied with `wl-copy` or `xclip`.

Only one instance runs at a time, so pressing the shortcut while the overlay is open does nothing. The background instance uses about 100 MB of memory.

## Contributing

Bug reports and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
