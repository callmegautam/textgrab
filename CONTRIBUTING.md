# Contributing to TextGrab

Thanks for wanting to help. TextGrab is a single Python file on purpose, so it stays easy to read and hack on.

## Reporting bugs

Open an issue with:

- What you did, what you expected, and what happened
- Your distro, desktop (Plasma, GNOME, Hyprland or Sway) and its version, Qt and Tesseract versions (`tesseract --version`)
- The output from running it in a terminal:

  ```sh
  textgrab
  ```

For text that comes out wrong, a screenshot of the area you selected helps a lot. Please do not share screenshots with private information in them.

## Development setup

```sh
git clone https://github.com/callmegautam/textgrab.git
cd textgrab
pkill -f textgrab.py
python3 textgrab.py
```

On KDE, TextGrab keeps running in the background after its first launch, and a new launch only wakes that instance. Stop it with `pkill -f textgrab.py` after every code change, otherwise you are testing the old code. When you are done, `./install.sh` points the shortcut at your checkout and restarts it.

## Code style

- Format and lint with [Ruff](https://docs.astral.sh/ruff/) (configured in `pyproject.toml`):

  ```sh
  ruff format .
  ruff check .
  ```

- Check the installer with `shellcheck install.sh`.
- Add comments only where the reason behind the code is not obvious, such as a Wayland, KDE, GNOME or Hyprland workaround.
- Keep it dependency light: Qt (PySide6), Tesseract and the standard library.

CI runs the same checks on every push and pull request.

## Pull requests

1. Fork the repo and create a branch from `main`.
2. Keep each pull request focused on one change.
3. Test it by hand: grab a paragraph, a list, some code and a URL, try all four modes, and check that edits in the card are copied when you close it.
4. Use [Conventional Commits](https://www.conventionalcommits.org/) for commit messages, for example `feat: add a table mode` or `fix: keep indentation in lines mode`.

## Ideas

Some things that would be nice to have:

- X11 and other desktops (needs a shortcut setup in `install.sh` and testing)
- An uninstall option in `install.sh`
- Better handling of tables and multi column layouts
- Packaging (RPM, AUR, Flatpak)
