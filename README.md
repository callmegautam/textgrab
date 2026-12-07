# TextGrab

Select any part of the screen and get its text on the clipboard. Built for KDE Plasma on Wayland.

Press `Meta+Shift+T`, drag over some text, and it is copied. A small card shows what was read so you can fix it before closing, and your edits are copied too. Works on anything on screen: images, videos, PDFs, apps that don't let you select text.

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
- **Retry in place:** drag again on the result screen to read a different area.

## Keys

| Key | Action |
| --- | --- |
| `Meta+Shift+T` | Start TextGrab |
| `1` to `4` | Switch mode |
| `Esc` or right click | Cancel or close |
| `Enter` / `Ctrl+Enter` | Close the result card |

## Requirements

- KDE Plasma 6 on Wayland, with Spectacle
- Python 3.10+ and PySide6
- Tesseract with at least the English language pack
- `wl-clipboard` (falls back to Qt's clipboard if `wl-copy` is missing)

On Fedora:

```sh
sudo dnf install python3-pyside6 tesseract tesseract-langpack-eng wl-clipboard
```

## Install

```sh
git clone https://github.com/callmegautam/textgrab.git
cd textgrab
./install.sh
```

The installer links `textgrab` into `~/.local/bin`, adds a desktop entry, and binds `Meta+Shift+T`. The shortcut works after the next login. To use a different key, open System Settings > Keyboard > Shortcuts, find **TextGrab**, and change it there.

## Configuration

Settings live in `~/.config/textgrab/config.json`:

```json
{
  "mode": "smart",
  "lang": "eng"
}
```

`lang` is passed to Tesseract. For other languages install the matching langpack and list them, for example `eng+hin`.

## How it works

1. Spectacle takes a fullscreen screenshot in the background.
2. A fullscreen overlay shows it and lets you drag a region.
3. The crop is turned grayscale, upscaled if small, inverted if dark, and read by Tesseract.
4. Tesseract's word boxes are rebuilt into lines and paragraphs, formatted by the current mode, and copied with `wl-copy`.

Only one instance runs at a time, so pressing the shortcut twice does nothing.

## Contributing

Bug reports and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
