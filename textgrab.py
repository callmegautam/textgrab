#!/usr/bin/env python3
import os
import socket
import sys

APP = "textgrab"
RUNTIME = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
SOCKET = os.path.join(RUNTIME, f"{APP}.sock")


def wake_running():
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(1)
            s.connect(SOCKET)
            s.sendall(f"grab\n{os.environ.get('XDG_ACTIVATION_TOKEN', '')}".encode())
        return True
    except OSError:
        return False


# done before the Qt imports, which take most of a cold start, so the shortcut reaches a running instance instantly
if __name__ == "__main__" and "--background" not in sys.argv and wake_running():
    sys.exit()

import contextlib
import fcntl
import itertools
import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from urllib.parse import unquote, urlparse

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFontDatabase,
    QImage,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QRegion,
    QShortcut,
)
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP / "config.json"
MODES = [("smart", "Smart"), ("lines", "Lines"), ("paragraph", "Paragraph"), ("single", "Single line")]
ACCENT = QColor("#7aa2f7")
PILL_BG = QColor(22, 24, 30, 235)
PILL_FG = QColor("#e4e6ec")

URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"'()]*[^\s<>\"'().,;:!?]")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
BULLET_RE = re.compile(r"^(?:[-*•·▪‣>]|\d{1,3}[.)]|[a-zA-Z][.)])\s")
# Tesseract reads a lone "I" as "|". Only fixed before words that follow "I", so shell pipes and table borders survive
AFTER_I = frozenset(
    """agree also always am believe can can't cannot could couldn't did didn't do don't feel felt found got guess
    had have haven't hope just know knew love made mean might must need never really remember saw should started
    still suppose think thought tried understand use used want wanted was wasn't will wish won't would
    wouldn't""".split()  # noqa: SIM905, a list of quoted words is much harder to read
)
PIPE_CONTRACTION_RE = re.compile(r"^\|(?=['’](?:m|ve|ll|d)$)")

STYLE = """
#bar, #card {
    background: rgba(22, 24, 30, 240);
    border: 1px solid rgba(255, 255, 255, 28);
    border-radius: 12px;
}
#bar QPushButton {
    color: #b4b9c6; background: transparent; border: none;
    padding: 7px 14px; border-radius: 8px; font-weight: 600;
}
#bar QPushButton:hover { background: rgba(255, 255, 255, 20); color: #ffffff; }
#bar QPushButton:checked { background: #7aa2f7; color: #10131a; }
#card QLabel#title { color: #9ece6a; font-weight: 700; font-size: 11pt; }
#card QLabel#title[state="empty"] { color: #e0af68; }
#card QLabel#title[state="error"] { color: #f7768e; }
#card QLabel#meta { color: #7d8394; }
#card QPlainTextEdit {
    background: rgba(255, 255, 255, 10); color: #e4e6ec;
    border: 1px solid rgba(255, 255, 255, 22); border-radius: 8px; padding: 6px;
    selection-background-color: #7aa2f7; selection-color: #10131a;
}
#card QPushButton {
    background: #7aa2f7; color: #10131a; border: none;
    padding: 7px 16px; border-radius: 8px; font-weight: 700;
}
#card QPushButton:hover { background: #8fb3ff; }
"""


def load_config():
    try:
        return json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, indent=2))


def on_x11():
    return not os.environ.get("WAYLAND_DISPLAY") and bool(os.environ.get("DISPLAY"))


def copy_to_clipboard(text):
    # the Qt clipboard is lost on X11 when TextGrab exits, xclip stays behind to serve it
    cmd = ["xclip", "-selection", "clipboard"] if on_x11() else ["wl-copy"]
    try:
        # xclip forks and keeps its output open, so capturing it would hang
        subprocess.run(cmd, input=text.encode(), check=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        QApplication.clipboard().setText(text)


@dataclass
class Word:
    text: str
    left: int
    top: int
    width: int
    height: int


class Line:
    def __init__(self, words):
        self.words = words
        self.left = min(w.left for w in words)
        self.right = max(w.left + w.width for w in words)
        self.top = min(w.top for w in words)
        self.bottom = max(w.top + w.height for w in words)
        self.text = " ".join(w.text for w in words)

    def spaced_text(self, char_w):
        out = self.words[0].text
        for prev, cur in pairwise(self.words):
            gap = cur.left - (prev.left + prev.width)
            out += " " * max(1, round(gap / char_w)) if gap > 2.5 * char_w else " "
            out += cur.text
        return out


class TableRow(Line):
    def __init__(self, words, text):
        super().__init__(words)
        self.text = text

    def spaced_text(self, char_w):
        return self.text

    def plain_text(self):
        return " ".join(w.text for w in self.words)


def fix_pipes(words):
    for word, after in itertools.zip_longest(words, words[1:]):
        if word.text == "|" and after and after.text.lower().replace("’", "'") in AFTER_I:
            word.text = "I"
        else:
            word.text = PIPE_CONTRACTION_RE.sub("I", word.text)


def median(values, default):
    values = sorted(values)
    return values[len(values) // 2] if values else default


def parse_tsv(tsv):
    paras = {}
    for row in tsv.splitlines()[1:]:
        c = row.split("\t")
        if len(c) < 12 or c[0] != "5":
            continue
        text = c[11].strip()
        conf = float(c[10])
        if not text or conf < 0:
            continue
        if conf < 20 and not any(ch.isalnum() for ch in text):
            continue
        word = Word(text, int(c[6]), int(c[7]), int(c[8]), int(c[9]))
        paras.setdefault((c[2], c[3]), {}).setdefault(c[4], []).append(word)
    for lines in paras.values():
        for words in lines.values():
            fix_pipes(words)
    return arrange([[Line(ws) for ws in lines.values()] for lines in paras.values()])


def split_cells(words, gap):
    cells = [[words[0]]]
    for prev, cur in pairwise(words):
        if cur.left - (prev.left + prev.width) > gap:
            cells.append([])
        cells[-1].append(cur)
    return [Line(ws) for ws in cells]


def group_rows(cells):
    rows = []
    for cell in sorted(cells, key=lambda c: (c.top + c.bottom, c.left)):
        if rows and (cell.top + cell.bottom) / 2 < rows[-1][0].bottom:
            rows[-1].append(cell)
        else:
            rows.append([cell])
    return [sorted(row, key=lambda c: c.left) for row in rows]


def column_spans(cells, gap):
    spans = []
    for cell in sorted(cells, key=lambda c: c.left):
        if spans and cell.left - spans[-1][1] <= gap:
            spans[-1][1] = max(spans[-1][1], cell.right)
        else:
            spans.append([cell.left, cell.right])
    return spans


def find_grids(rows, lh):
    gap = 1.2 * lh
    grids, grid = [], []

    def close():
        if sum(len(row) > 1 for row in grid) >= 3:
            grids.append(list(grid))
        grid.clear()

    for row in rows:
        if grid and min(c.top for c in row) - max(c.bottom for c in grid[-1]) > 2 * lh:
            close()
        cells = [c for r in grid for c in r]
        columns = len(column_spans(cells + row, gap))
        # a row with one cell stays only if it sits inside an existing column
        fits_column = len(row) == 1 and grid and columns == len(column_spans(cells, gap))
        if len(row) > 1 and columns > 1 or fits_column:
            grid.append(row)
        else:
            close()
            if len(row) > 1:
                grid.append(row)
    close()
    return grids


def layout_grid(rows, lh):
    cells = [c for row in rows for c in row]
    spans = column_spans(cells, 1.2 * lh)
    columns = [[c for c in cells if left <= c.left <= right] for left, right in spans]
    # long cells mean side by side prose, which is read one column at a time
    if median([len(c.words) for c in cells], 0) >= 4:
        paras = []
        for (left, _), column in zip(spans, columns, strict=True):
            # otherwise the second column would be written out indented by its distance across the screen
            column = [Line([replace(w, left=w.left - left + spans[0][0]) for w in c.words]) for c in column]
            paras.append([column[0]])
            for prev, cur in pairwise(column):
                if cur.top - prev.bottom > 0.9 * lh:
                    paras.append([])
                paras[-1].append(cur)
        return paras

    def column_of(cell):
        return next(i for i, (left, right) in enumerate(spans) if left <= cell.left <= right)

    widths = [max(len(c.text) for c in column) for column in columns]
    table = []
    for row in rows:
        texts = [""] * len(spans)
        for cell in row:
            texts[column_of(cell)] = cell.text
        text = "  ".join(t.ljust(w) for t, w in zip(texts, widths, strict=True)).rstrip()
        table.append(TableRow([w for cell in row for w in cell.words], text))
    return [table]


def arrange(paras):
    lines = all_lines(paras)
    if not lines:
        return paras
    lh = line_height(lines)
    split = [[(line, split_cells(line.words, 1.2 * lh)) for line in para] for para in paras]
    grids = find_grids(group_rows([c for para in split for _, cells in para for c in cells]), lh)
    if not grids:
        return paras

    taken = {id(w) for grid in grids for row in grid for cell in row for w in cell.words}
    blocks = []
    for para in split:
        rest = []
        for line, cells in para:
            free = [c for c in cells if not any(id(w) in taken for w in c.words)]
            rest += [line] if len(free) == len(cells) else free
        if rest:
            blocks.append(rest)
    for grid in grids:
        top = min(c.top for c in grid[0])
        at = next((i for i, block in enumerate(blocks) if block[0].top > top), len(blocks))
        blocks[at:at] = layout_grid(grid, lh)
    return blocks


def prepare(img):
    gray = img.convertToFormat(QImage.Format.Format_Grayscale8)
    if max(gray.width(), gray.height()) < 2000:
        gray = gray.scaled(
            gray.width() * 2,
            gray.height() * 2,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    probe = gray.scaled(32, 32).convertToFormat(QImage.Format.Format_Grayscale8)
    data = bytes(probe.constBits())
    if sum(data) / len(data) < 110:
        gray.invertPixels()
    pad = 24
    out = QImage(gray.width() + 2 * pad, gray.height() + 2 * pad, QImage.Format.Format_RGB32)
    out.fill(QColor("white"))
    p = QPainter(out)
    p.drawImage(pad, pad, gray)
    p.end()
    return out


def run_ocr(img, lang):
    prepared = prepare(img)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "crop.png")
        prepared.save(path)
        for psm in ("3", "6"):
            try:
                res = subprocess.run(
                    ["tesseract", path, "stdout", "-l", lang, "--psm", psm, "--dpi", "300", "tsv"],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
            except FileNotFoundError:
                raise RuntimeError(
                    "Tesseract is not installed.\n\nsudo dnf install tesseract tesseract-langpack-eng"
                ) from None
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or "tesseract failed")
            paras = parse_tsv(res.stdout)
            if paras:
                return paras
    return []


def all_lines(paras):
    return [line for p in paras for line in p]


def char_width(lines):
    return median([w.width / len(w.text) for ln in lines for w in ln.words if len(w.text) > 1], 10)


def line_height(lines):
    return median([ln.bottom - ln.top for ln in lines], 20)


def join_lines(a, b):
    if len(a) > 1 and a.endswith("-") and a[-2].isalpha() and b[:1].islower():
        return a[:-1] + b
    return a + " " + b


def join_paragraphs(paras, texts):
    lh = line_height(all_lines(paras))
    out = texts[0]
    for prev, cur, text in zip(paras, paras[1:], texts[1:], strict=False):
        gap = cur[0].top - prev[-1].bottom
        # a large negative gap is the jump from the foot of one column to the top of the next
        out += ("\n\n" if gap > 0.9 * lh or gap < -lh else "\n") + text
    return out


def fmt_single(paras):
    texts = [ln.plain_text() if isinstance(ln, TableRow) else ln.text for ln in all_lines(paras)]
    text = texts[0]
    for line in texts[1:]:
        text = join_lines(text, line)
    return text


def fmt_lines(paras):
    lines = all_lines(paras)
    cw, lh = char_width(lines), line_height(lines)
    left0 = min(ln.left for ln in lines)
    out, prev = [], None
    for ln in lines:
        # table rows are spaced wider than text lines
        limit = (2 if isinstance(ln, TableRow) and isinstance(prev, TableRow) else 0.9) * lh
        if prev and not -lh <= ln.top - prev.bottom <= limit:
            out.append("")
        indent = min(40, round((ln.left - left0) / cw))
        out.append(" " * indent + ln.spaced_text(cw))
        prev = ln
    return "\n".join(out)


def fmt_paragraph(paras):
    texts = []
    for p in paras:
        if isinstance(p[0], TableRow):
            texts.append("\n".join(row.plain_text() for row in p))
            continue
        text = p[0].text
        for ln in p[1:]:
            text = join_lines(text, ln.text)
        texts.append(text)
    return "\n\n".join(texts)


def fmt_smart(paras):
    lines = all_lines(paras)
    flat = fmt_single(paras)
    compact = len(re.sub(r"\s", "", flat))
    for rx in (URL_RE, EMAIL_RE):
        hits = list(dict.fromkeys(rx.findall(flat)))
        if hits and sum(len(h) for h in hits) >= 0.6 * compact:
            return "\n".join(hits)
    if len(lines) == 1:
        return lines[0].text

    cw = char_width(lines)
    left0 = min(ln.left for ln in lines)
    texts = []
    for p in paras:
        if isinstance(p[0], TableRow):
            texts.append("\n".join(row.text for row in p))
            continue
        left = min(ln.left for ln in p)
        width = max(ln.right for ln in p) - left
        short = sum(len(ln.text) for ln in p) / len(p) < 30
        text = " " * min(40, round((p[0].left - left0) / cw)) + p[0].text
        for prev, cur in pairwise(p):
            wraps = (prev.right - left) >= 0.75 * width
            if wraps and not short and not BULLET_RE.match(cur.text) and not prev.text.endswith(":"):
                text = join_lines(text, cur.text)
            else:
                text += "\n" + " " * min(40, round((cur.left - left0) / cw)) + cur.text
        texts.append(text)
    return join_paragraphs(paras, texts)


FORMATTERS = {"smart": fmt_smart, "lines": fmt_lines, "paragraph": fmt_paragraph, "single": fmt_single}


def format_text(paras, mode):
    return FORMATTERS[mode](paras).strip() if paras else ""


# keeps OCR threads alive when the overlay is closed mid read, Qt aborts if a running QThread is garbage collected
JOBS = set()


class OcrJob(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, img, lang):
        super().__init__()
        self.img, self.lang = img, lang

    def run(self):
        try:
            self.done.emit(run_ocr(self.img, self.lang))
        except Exception as e:
            self.failed.emit(str(e))


class ModeBar(QFrame):
    changed = Signal(str)

    def __init__(self, parent, mode):
        super().__init__(parent)
        self.setObjectName("bar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)
        group = QButtonGroup(self)
        self.buttons = {}
        for i, (key, label) in enumerate(MODES, 1):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setToolTip(f"Press {i}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            group.addButton(b)
            lay.addWidget(b)
            self.buttons[key] = b
        self.set_mode(mode)
        self.adjustSize()

    def set_mode(self, mode):
        self.buttons[mode].setChecked(True)


class Card(QFrame):
    finished = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("card")
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(10)

        head = QHBoxLayout()
        self.title = QLabel(objectName="title")
        self.meta = QLabel(objectName="meta")
        head.addWidget(self.title)
        head.addStretch()
        head.addWidget(self.meta)
        v.addLayout(head)

        self.edit = QPlainTextEdit()
        self.edit.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        v.addWidget(self.edit)

        foot = QHBoxLayout()
        hint = QLabel("Edits are copied when you close  ·  Esc", objectName="meta")
        done = QPushButton("Done")
        done.setCursor(Qt.CursorShape.PointingHandCursor)
        done.clicked.connect(self.finished)
        foot.addWidget(hint)
        foot.addStretch()
        foot.addWidget(done)
        v.addLayout(foot)

        QShortcut(QKeySequence("Ctrl+Return"), self, self.finished)

    def show_result(self, text, error=None):
        if error:
            state, title = "error", "Could not read text"
            text = error
        elif text:
            state, title = "ok", "Copied to clipboard"
        else:
            state, title = "empty", "No text found"
        self.title.setText(title)
        self.title.setProperty("state", state)
        self.title.style().unpolish(self.title)
        self.title.style().polish(self.title)
        self.edit.setReadOnly(state != "ok")
        self.edit.setPlainText(text)
        n = len(text.splitlines()) if text else 0
        self.meta.setText(f"{len(text)} chars  ·  {n} lines" if state == "ok" else "Drag again to retry")
        lh = self.edit.fontMetrics().lineSpacing()
        self.edit.setFixedHeight(min(320, max(64, (n + 1) * lh + 20)))


class Overlay(QWidget):
    def __init__(self, shot, cfg):
        super().__init__()
        self.cfg = cfg
        self.mode = cfg.get("mode", "smart")
        self.lang = cfg.get("lang", "eng")
        self.shot = shot
        self.pix = QPixmap.fromImage(shot)
        self.state = "select"
        self.origin = None
        self.sel = QRect()
        self.mouse = None
        self.paras = None
        self.copied = None
        self.job = None
        self.retry_from_result = False
        self.phase = 0.0

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)

        self.bar = ModeBar(self, self.mode)
        self.bar.changed.connect(self.set_mode)
        self.card = Card(self)
        self.card.hide()
        self.card.finished.connect(self.finish)

        self.timer = QTimer(self, interval=16)
        self.timer.timeout.connect(self.tick)

        QShortcut(QKeySequence("Escape"), self, self.escape)

    def resizeEvent(self, _):
        self.bar.move((self.width() - self.bar.width()) // 2, 22)

    def set_mode(self, mode):
        self.mode = mode
        self.bar.set_mode(mode)
        self.cfg["mode"] = mode
        save_config(self.cfg)
        if self.state == "result" and self.paras:
            self.deliver()

    def escape(self):
        if self.state == "select" and self.origin is not None:
            self.origin, self.sel = None, QRect()
            self.update()
        else:
            self.finish()

    def finish(self):
        if self.state == "result" and self.paras:
            final = self.card.edit.toPlainText()
            if final and final != self.copied:
                copy_to_clipboard(final)
        if self.job:
            self.job.done.disconnect(self.on_done)
            self.job.failed.disconnect(self.on_failed)
        self.close()

    def keyPressEvent(self, e):
        keys = {Qt.Key.Key_1 + i: k for i, (k, _) in enumerate(MODES)}
        if e.key() in keys:
            self.set_mode(keys[e.key()])
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.state == "result":
            self.finish()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            self.finish()
            return
        if e.button() != Qt.MouseButton.LeftButton or self.state == "busy":
            return
        self.retry_from_result = self.state == "result"
        self.state = "select"
        self.card.hide()
        self.origin = e.position().toPoint()
        self.sel = QRect(self.origin, self.origin)
        self.update()

    def mouseMoveEvent(self, e):
        self.mouse = e.position().toPoint()
        if self.state == "select" and self.origin is not None:
            self.sel = QRect(self.origin, self.mouse).normalized()
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self.origin is None or self.state != "select":
            return
        self.origin = None
        if self.sel.width() < 6 or self.sel.height() < 6:
            if self.retry_from_result:
                self.finish()
            self.sel = QRect()
            self.update()
            return
        self.start_ocr()

    def start_ocr(self):
        f = self.shot.width() / self.width()
        r = QRect(
            round(self.sel.x() * f), round(self.sel.y() * f), round(self.sel.width() * f), round(self.sel.height() * f)
        ).intersected(self.shot.rect())
        self.state = "busy"
        self.setCursor(Qt.CursorShape.BusyCursor)
        self.phase = 0.0
        self.timer.start()
        self.job = OcrJob(self.shot.copy(r), self.lang)
        JOBS.add(self.job)
        self.job.finished.connect(lambda job=self.job: JOBS.discard(job))
        self.job.done.connect(self.on_done)
        self.job.failed.connect(self.on_failed)
        self.job.start()

    def on_done(self, paras):
        self.paras = paras
        self.deliver()

    def on_failed(self, msg):
        self.paras = None
        self.show_card("", msg)

    def deliver(self):
        text = format_text(self.paras, self.mode)
        if text:
            copy_to_clipboard(text)
            self.copied = text
        self.show_card(text)

    def show_card(self, text, error=None):
        self.timer.stop()
        self.state = "result"
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.card.show_result(text, error)
        w = min(640, max(420, self.sel.width()))
        self.card.setFixedWidth(w)
        self.card.adjustSize()
        h = self.card.height()
        x = max(16, min(self.sel.left(), self.width() - w - 16))
        if self.sel.bottom() + 14 + h < self.height() - 16:
            y = self.sel.bottom() + 14
        elif self.sel.top() - 14 - h > 80:
            y = self.sel.top() - 14 - h
        else:
            y = self.height() - h - 16
        self.card.move(x, y)
        self.card.show()
        self.card.raise_()
        self.card.edit.setFocus()
        self.update()

    def tick(self):
        self.phase = (self.phase + 0.018) % 1.0
        self.update()

    def pill(self, p, text, center, color=PILL_BG, fg=PILL_FG):
        fm = p.fontMetrics()
        w, h = fm.horizontalAdvance(text) + 24, fm.height() + 12
        r = QRect(center.x() - w // 2, center.y() - h // 2, w, h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(r, h / 2, h / 2)
        p.setPen(fg)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
        return r

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(self.rect(), self.pix)

        has_sel = self.sel.width() > 1 and self.sel.height() > 1
        p.setClipRegion(QRegion(self.rect()).subtracted(QRegion(self.sel)) if has_sel else QRegion(self.rect()))
        p.fillRect(self.rect(), QColor(8, 10, 16, 150))
        p.setClipping(False)

        if self.state == "select" and self.origin is None and self.mouse and not has_sel:
            p.setPen(QPen(QColor(255, 255, 255, 50), 1, Qt.PenStyle.DashLine))
            p.drawLine(0, self.mouse.y(), self.width(), self.mouse.y())
            p.drawLine(self.mouse.x(), 0, self.mouse.x(), self.height())

        if has_sel:
            self.paint_selection(p)

        if self.state == "select" and self.origin is None and not has_sel:
            self.pill(
                p,
                "Drag over text   ·   1-4 switch mode   ·   Esc or right click to cancel",
                QPoint(self.width() // 2, self.height() - 48),
            )

    def paint_selection(self, p):
        s = self.sel
        p.setPen(QPen(QColor(122, 162, 247, 170), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(s.adjusted(0, 0, -1, -1))

        p.setPen(QPen(ACCENT, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        L = min(16, s.width() // 2, s.height() // 2)
        for cx, cy, dx, dy in (
            (s.left(), s.top(), 1, 1),
            (s.right(), s.top(), -1, 1),
            (s.left(), s.bottom(), 1, -1),
            (s.right(), s.bottom(), -1, -1),
        ):
            p.drawLine(cx, cy, cx + dx * L, cy)
            p.drawLine(cx, cy, cx, cy + dy * L)

        if self.state == "busy":
            y = s.top() + round(self.phase * s.height())
            band = QRect(s.left(), max(s.top(), y - 40), s.width(), min(40, y - s.top()))
            g = QLinearGradient(0, band.top(), 0, band.bottom())
            g.setColorAt(0, QColor(122, 162, 247, 0))
            g.setColorAt(1, QColor(122, 162, 247, 90))
            p.fillRect(band, g)
            p.setPen(QPen(ACCENT, 2))
            p.drawLine(s.left(), y, s.right(), y)
            self.pill(p, "Reading text…", QPoint(s.center().x(), max(30, s.top() - 22)))
        elif self.state == "select":
            f = self.shot.width() / self.width()
            label = f"{round(s.width() * f)} × {round(s.height() * f)}"
            y = s.top() - 20 if s.top() > 40 else s.bottom() + 20
            self.pill(p, label, QPoint(s.center().x(), y))


PORTAL_REQUESTS = itertools.count()


def grab_portal():
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    token = f"{APP}{os.getpid()}_{next(PORTAL_REQUESTS)}"
    sender = bus.get_unique_name()[1:].replace(".", "_")
    handle = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"
    loop, out = GLib.MainLoop(), {}

    def on_response(*args):
        out["code"], out["res"] = args[5].unpack()
        loop.quit()

    def on_timeout():
        out["timeout"] = True
        loop.quit()
        return False

    sub = bus.signal_subscribe(
        "org.freedesktop.portal.Desktop", "org.freedesktop.portal.Request", "Response", handle, None, 0, on_response
    )
    timer = None
    try:
        bus.call_sync(
            "org.freedesktop.portal.Desktop",
            "/org/freedesktop/portal/desktop",
            "org.freedesktop.portal.Screenshot",
            "Screenshot",
            GLib.Variant(
                "(sa{sv})", ("", {"handle_token": GLib.Variant("s", token), "interactive": GLib.Variant("b", False)})
            ),
            None,
            0,
            5000,
            None,
        )
        timer = GLib.timeout_add(5000, on_timeout)
        loop.run()
    finally:
        bus.signal_unsubscribe(sub)
        if timer and "timeout" not in out:
            GLib.source_remove(timer)
    if out.get("code") != 0:
        raise RuntimeError("portal screenshot failed")
    path = Path(unquote(urlparse(out["res"]["uri"]).path))
    try:
        return QImage(str(path))
    finally:
        path.unlink(missing_ok=True)


def grab_tool():
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        for cmd in (["spectacle", "-b", "-n", "-f", "-o", path], ["gnome-screenshot", "-f", path]):
            if shutil.which(cmd[0]):
                subprocess.run(cmd, check=True, timeout=15, capture_output=True)
                return QImage(path)
        return QImage()
    finally:
        os.unlink(path)


def grab_grim():
    res = subprocess.run(["grim", "-t", "ppm", "-"], check=True, timeout=15, capture_output=True)
    return QImage.fromData(res.stdout, "PPM")


def grab_x11():
    screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
    return screen.grabWindow(0).toImage()


def grab_screen():
    # the portal is about twice as fast as starting spectacle or gnome-screenshot, which are kept as a fallback.
    # on Hyprland and Sway grim is faster still, and works without a screenshot portal installed
    grabbers = [grab_portal, grab_tool]
    if on_wlroots() and shutil.which("grim"):
        grabbers.insert(0, grab_grim)
    if on_x11():
        grabbers.insert(0, grab_x11)
    for grab in grabbers:
        try:
            img = grab()
        except Exception:
            continue
        if not img.isNull():
            return img
    raise RuntimeError("screenshot failed")


def desktops():
    return os.environ.get("XDG_CURRENT_DESKTOP", "").upper().split(":")


def on_kde():
    return "KDE" in desktops()


def on_wlroots():
    if {"HYPRLAND", "SWAY"} & set(desktops()):
        return True
    # sway started from a TTY does not set XDG_CURRENT_DESKTOP
    return bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or os.environ.get("SWAYSOCK"))


class Resident(QObject):
    def __init__(self, persistent):
        super().__init__()
        self.persistent = persistent
        self.overlay = None
        if not persistent:
            return
        QLocalServer.removeServer(SOCKET)
        self.server = QLocalServer(self)
        self.server.listen(SOCKET)
        self.server.newConnection.connect(self.on_connection)
        # loaded now so the first capture does not pay for it
        with contextlib.suppress(ImportError):
            from gi.repository import Gio  # noqa: F401

    def on_connection(self):
        conn = self.server.nextPendingConnection()
        if not conn.bytesAvailable():
            conn.waitForReadyRead(500)
        msg = bytes(conn.readAll()).decode(errors="replace").split("\n")
        conn.deleteLater()
        if msg[0] == "grab":
            self.grab(msg[1] if len(msg) > 1 else "")

    def grab(self, token=""):
        if self.overlay:
            self.overlay.activateWindow()
            return
        if token:
            os.environ["XDG_ACTIVATION_TOKEN"] = token
        try:
            shot = grab_screen()
        except Exception as e:
            print(f"{APP}: {e}", file=sys.stderr)
            if not self.persistent:
                QTimer.singleShot(0, QApplication.quit)
            return
        self.overlay = Overlay(shot, load_config())
        self.overlay.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.overlay.destroyed.connect(self.on_closed)
        if on_x11():
            # the X11 shot covers one monitor, so the overlay has to open on that same one
            screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
            self.overlay.setGeometry(screen.geometry())
        self.overlay.showFullScreen()
        self.overlay.activateWindow()

    def on_closed(self):
        self.overlay = None
        if not self.persistent:
            QApplication.quit()


def main():
    # GNOME will not focus a window that a background process opens by itself, so there it starts fresh on each press
    persistent = load_config().get("background", on_kde())
    if "--background" in sys.argv and not persistent:
        return
    with open(os.path.join(RUNTIME, f"{APP}.lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return

        app = QApplication(sys.argv)
        app.setApplicationName(APP)
        app.setDesktopFileName(APP)
        app.setStyleSheet(STYLE)
        app.setQuitOnLastWindowClosed(False)

        resident = Resident(persistent)
        if "--background" not in sys.argv:
            resident.grab()
        code = app.exec()
    # skips interpreter teardown, which aborts if an OCR thread from a closed overlay is still running
    os._exit(code)


if __name__ == "__main__":
    main()
