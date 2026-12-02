#!/usr/bin/env python3
"""Render the todo-app demo session as a short video.

    python3 demo/video/make_video.py --publish                       the video, poster and frames in the repository
    python3 demo/video/make_video.py --out demo.mp4                  the video alone, anywhere
    python3 demo/video/make_video.py --stills DIR --at 1:20,2:05     look at a few frames first
    python3 demo/video/make_video.py --timeline                      print the timing and stop

Input is demo/session.json, the session `demo/replay.py --events` wrote when it ran with Dafny.
What is on screen:

  dialogue    whole sentences taken from that session, in order
  hook, checker, ledger and program output
              excerpts of the text that run produced; a row of dots marks a cut
  code        lines from the files in demo/stages/ that the agent wrote at that step
  captions    the line at the bottom is written for the video

`--publish` writes, next to this script, the video, `poster.png`, three frames under `stills/`
and `rendered.json`, which records what they were drawn from. tests/test_demo.py compares that
record with the files, so a video left behind by a newer session or script is caught.

Needs Pillow and ffmpeg. Uses the Inter and JetBrains Mono fonts when they are installed and
DejaVu when they are not.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import PIL
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.dirname(HERE)

W, H, FPS = 1920, 1080, 30
TOP = 88
SX, SY, SW, SH = 72, 118, 1196, 792          # the session column
PX, PY, PW, PH = 1316, 118, 532, 920         # the side panel
CX, CY, CW, CH = 72, 934, 1196, 104          # the caption strip, under the session

BG = (13, 17, 23)
BAR = (18, 23, 31)
PANEL = (24, 30, 38)
INSET = (8, 11, 16)
RULE = (44, 52, 64)
TEXT = (232, 238, 244)
SOFT = (176, 186, 197)
DIM = (122, 132, 145)
BLUE = (121, 192, 255)
VIOLET = (214, 172, 255)
GREEN = (74, 194, 107)
AMBER = (230, 180, 70)
RED = (250, 96, 88)
KEYWORD = (255, 166, 120)
COMMENT = (128, 150, 140)

ROLE = {"ENGINEER": BLUE, "AGENT": VIOLET}

# ---------------------------------------------------------------- drawing helpers

FONT_FILES = {
    "ui": ["/usr/share/fonts/opentype/inter/Inter-Regular.otf", "DejaVuSans.ttf"],
    "ui-medium": ["/usr/share/fonts/opentype/inter/Inter-Medium.otf", "DejaVuSans.ttf"],
    "ui-semibold": ["/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", "DejaVuSans-Bold.ttf"],
    "ui-bold": ["/usr/share/fonts/opentype/inter/Inter-Bold.otf", "DejaVuSans-Bold.ttf"],
    "display": ["/usr/share/fonts/opentype/inter/InterDisplay-SemiBold.otf",
                "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", "DejaVuSans-Bold.ttf"],
    "mono": ["/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf", "DejaVuSansMono.ttf"],
    "mono-bold": ["/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf",
                  "DejaVuSansMono-Bold.ttf"],
}
_fonts = {}
_font_files = set()


def font(name, size):
    key = (name, size)
    if key not in _fonts:
        for path in FONT_FILES[name]:
            try:
                _fonts[key] = ImageFont.truetype(path, size)
                _font_files.add(os.path.basename(path))
                break
            except OSError:
                continue
        else:
            raise SystemExit("no usable font for %r: install Inter and JetBrains Mono, or DejaVu" % name)
    return _fonts[key]


def rgba(color, alpha=255):
    return tuple(color[:3]) + (alpha,)


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


_rr = {}


def rrect(w, h, r, fill=None, outline=None, width=2):
    """A rounded rectangle with smooth edges, as an RGBA image."""
    key = (w, h, r, fill, outline, width)
    if key not in _rr:
        k = 3
        im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
        ImageDraw.Draw(im).rounded_rectangle([0, 0, w * k - 1, h * k - 1], radius=r * k, fill=fill,
                                             outline=outline, width=width * k if outline else 0)
        _rr[key] = im.resize((w, h), Image.Resampling.LANCZOS)
    return _rr[key]


_icons = {}


def icon(kind, size, color):
    key = (kind, size, color)
    if key in _icons:
        return _icons[key]
    k = 4
    s = size * k
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(2, int(s * 0.14))

    def stroke(points):
        d.line(points, fill=color, width=lw, joint="curve")
        for x, y in (points[0], points[-1]):
            d.ellipse([x - lw / 2, y - lw / 2, x + lw / 2, y + lw / 2], fill=color)

    if kind == "check":
        stroke([(s * 0.16, s * 0.54), (s * 0.40, s * 0.77), (s * 0.84, s * 0.25)])
    elif kind == "cross":
        stroke([(s * 0.22, s * 0.22), (s * 0.78, s * 0.78)])
        stroke([(s * 0.78, s * 0.22), (s * 0.22, s * 0.78)])
    elif kind == "lock":
        d.arc([s * 0.27, s * 0.08, s * 0.73, s * 0.72], 180, 360, fill=color, width=max(2, int(s * 0.11)))
        d.rounded_rectangle([s * 0.16, s * 0.42, s * 0.84, s * 0.94], radius=s * 0.1, fill=color)
    elif kind == "dot":
        d.ellipse([s * 0.28, s * 0.28, s * 0.72, s * 0.72], fill=color)
    elif kind == "ring":
        d.ellipse([s * 0.24, s * 0.24, s * 0.76, s * 0.76], outline=color, width=max(2, int(s * 0.1)))
    _icons[key] = im.resize((size, size), Image.Resampling.LANCZOS)
    return _icons[key]


def spaced(d, xy, text, f, fill, tracking=2.0):
    """Draw letter-spaced text. Returns the x where it ended."""
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += f.getlength(ch) + tracking
    return x - tracking


def spaced_width(text, f, tracking=2.0):
    return sum(f.getlength(ch) + tracking for ch in text) - tracking


def wrap_px(text, f, maxw):
    lines, cur = [], ""
    for word in text.split(" "):
        trial = word if not cur else cur + " " + word
        if not cur or f.getlength(trial) <= maxw:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def md_runs(text):
    """Split inline Markdown into (text, style) runs. Styles: '', 'code', 'bold'."""
    out, pos = [], 0
    for m in re.finditer(r"`([^`]+)`|\*\*([^*]+)\*\*", text):
        if m.start() > pos:
            out.append((text[pos:m.start()], ""))
        out.append((m.group(1), "code") if m.group(1) is not None else (m.group(2), "bold"))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], ""))
    return out


def wrap_runs(runs, cols):
    """Wrap styled runs of monospaced text to `cols` columns. Returns lines of (text, style)."""
    words = []                      # (text, style, glued to the previous word)
    space = False
    for text, style in runs:
        for part in re.split(r"( +)", text):
            if not part:
                continue
            if part.isspace():
                space = True
                continue
            words.append((part, style, bool(words) and not space))
            space = False
    lines, cur, used = [], [], 0
    for text, style, glued in words:
        need = len(text) + (0 if glued or not cur else 1)
        if cur and used + need > cols and not (glued and len(text) <= 2):
            lines.append(cur)
            cur, used, glued = [], 0, True
        if cur and not glued:
            cur.append((" ", ""))
            used += 1
        while len(text) > cols:      # a single word longer than the line
            cur.append((text[:cols - used], style))
            lines.append(cur)
            text, cur, used = text[cols - used:], [], 0
        cur.append((text, style))
        used += len(text)
    if cur:
        lines.append(cur)
    return lines


def wrap_code(text, cols):
    """Break a line of code at spaces. Continuation lines hang four columns past its indent."""
    indent = len(text) - len(text.lstrip(" "))
    pieces, first = [], True
    while True:
        room = cols if first else cols - indent - 4
        if len(text) <= room:
            piece, text = text, ""
        else:
            cut = text[:room + 1].rstrip().rfind(" ")
            if cut <= indent + 12:
                cut = room
            piece, text = text[:cut], text[cut:].lstrip(" ")
        pieces.append(piece if first else " " * (indent + 4) + piece)
        first = False
        if not text:
            return pieces


DAFNY_WORDS = {"lemma", "requires", "ensures", "function", "method", "predicate", "module", "refines",
               "match", "case", "if", "then", "else", "var", "while", "for", "to", "return", "returns",
               "import", "include", "datatype", "const", "ghost", "abstract", "forall", "in", "print"}


def tint(line):
    """Colour a line of Dafny: comments, keywords, the rest."""
    cut = line.find("//")
    code, comment = (line, "") if cut < 0 else (line[:cut], line[cut:])
    runs = []
    for part in re.split(r"(\b[a-z]+\b|\"[^\"]*\")", code):
        if not part:
            continue
        if part in DAFNY_WORDS:
            runs.append((part, KEYWORD))
        elif part.startswith('"'):
            runs.append((part, GREEN))
        else:
            runs.append((part, TEXT))
    if comment:
        runs.append((comment, COMMENT))
    return runs


def fade(img, factor):
    """The image with its opacity multiplied by `factor`."""
    if factor >= 0.999:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda a: int(a * factor)))
    return out


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- blocks of the session

class Block:
    def __init__(self, img, reveal="pop", lines=None, head=0, chars=0, seconds=2.0):
        self.img, self.h = img, img.height
        self.reveal = reveal            # "pop": fades in.  "type": text appears as if typed.
        self.lines = lines or []        # for "type": (y0, y1, x1, characters) per line of text
        self.head = head                # for "type": rows above the first line, always shown
        self.chars = chars
        self.seconds = seconds          # how long the block is the newest thing on screen
        self._dim = None

    def dim(self):
        if self._dim is None:
            self._dim = fade(self.img, DIMMED)
        return self._dim


DIMMED = 0.5        # opacity of what an earlier beat left on screen
READ_CPS = 26.0     # characters a viewer reads per second
TYPE_CPS = 62.0     # characters that appear per second


def say_block(who, text):
    color = ROLE[who]
    f, lh, x0, head = font("ui", 33), 46, 26, 34
    lines = wrap_px(text, f, SW - x0 - 12)
    h = head + len(lines) * lh + 4
    im = Image.new("RGBA", (SW, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    im.alpha_composite(rrect(6, h - 4, 3, fill=rgba(color)), (0, 2))
    spaced(d, (x0, 22), who, font("ui-bold", 19), color, 2.4)
    geom = []
    for i, line in enumerate(lines):
        y = head + i * lh
        d.text((x0, y + 34), line, font=f, fill=TEXT, anchor="ls")
        geom.append((y, y + lh, int(x0 + f.getlength(line)) + 6, len(line) + 1))
    n = len(text)
    return Block(im, "type", geom, head, n, max(1.4, n / READ_CPS + 0.55))


def chip_block(who, text, ok):
    color = ROLE[who]
    f = font("ui-semibold", 25)
    label_f = font("ui-bold", 19)
    lw = spaced_width(who, label_f, 2.4)
    w = int(26 + 26 + 14 + lw + 14 + f.getlength(text) + 26)
    h = 52
    im = Image.new("RGBA", (SW, h), (0, 0, 0, 0))
    im.alpha_composite(rrect(w, h, 26, fill=rgba(mix(BG, color, 0.16)), outline=rgba(color, 150), width=2), (0, 0))
    im.alpha_composite(icon("check" if ok else "cross", 26, GREEN if ok else RED), (22, 13))
    d = ImageDraw.Draw(im)
    x = spaced(d, (62, 34), who, label_f, color, 2.4)
    d.text((x + 14, 35), text, font=f, fill=TEXT, anchor="ls")
    return Block(im, "pop", seconds=1.2)


def tool_block(name, body, note=""):
    f, cw_f = font("mono", 25), font("mono", 25).getlength("M")
    chip_f = font("ui-semibold", 20)
    chip_w = int(chip_f.getlength(name)) + 28
    x0 = chip_w + 18
    cols = int((SW - x0 - 8) // cw_f)
    tokens = re.findall(r'"[^"]*"|\S+', body)
    lines, cur = [], ""
    for tok in tokens:
        trial = tok if not cur else cur + " " + tok
        if not cur or len(trial) <= cols:
            cur = trial
        else:
            lines.append(cur)
            cur = "  " + tok
    lines.append(cur)
    lh = 36
    h = max(40, len(lines) * lh + 4) + (30 if note else 0)
    im = Image.new("RGBA", (SW, h), (0, 0, 0, 0))
    im.alpha_composite(rrect(chip_w, 34, 8, fill=rgba(mix(BG, SOFT, 0.16))), (0, 3))
    d = ImageDraw.Draw(im)
    d.text((14, 27), name, font=chip_f, fill=SOFT, anchor="ls")
    for i, line in enumerate(lines):
        d.text((x0, 28 + i * lh), line, font=f, fill=TEXT, anchor="ls")
    if note:
        d.text((x0, len(lines) * lh + 24), note, font=font("ui", 22), fill=DIM, anchor="ls")
    return Block(im, "pop", seconds=0.9 + 0.6 * (len(lines) - 1))


def code_block(title, rows, seconds=None):
    """`rows`: (kind, text, highlight) with kind in code | minus | plus | gap."""
    f = font("mono", 23)
    cw_f, lh, pad = f.getlength("M"), 33, 22
    cols = int((SW - 2 * pad - 30) // cw_f)
    drawn = []
    for kind, text, mark in rows:
        if kind == "gap":
            drawn.append(("gap", "", None, False))
            continue
        for i, piece in enumerate(wrap_code(text, cols)):
            drawn.append((kind, piece, mark if i == 0 else None, i > 0))
    head = 44 if title else 14
    h = head + sum(18 if r[0] == "gap" else lh for r in drawn) + 14
    im = Image.new("RGBA", (SW, h), (0, 0, 0, 0))
    im.alpha_composite(rrect(SW, h, 12, fill=rgba(INSET), outline=rgba(RULE), width=2), (0, 0))
    d = ImageDraw.Draw(im)
    if title:
        d.text((pad, 31), title, font=font("mono", 20), fill=DIM, anchor="ls")
    y = head
    for kind, text, mark, cont in drawn:
        if kind == "gap":
            for i in range(3):
                d.ellipse([pad + 4 + i * 14, y + 7, pad + 8 + i * 14, y + 11], fill=DIM)
            y += 18
            continue
        x = pad
        if kind in ("minus", "plus"):
            colour = RED if kind == "minus" else GREEN
            d.rectangle([3, y, SW - 4, y + lh - 1], fill=rgba(mix(INSET, colour, 0.16)))
            if not cont:
                d.text((x, y + 24), "-" if kind == "minus" else "+", font=f, fill=colour, anchor="ls")
            x += int(cw_f * 2)
        if mark and mark[0] in text:
            start = text.index(mark[0])
            x1 = x + start * cw_f
            d.rounded_rectangle([x1 - 4, y + 1, x1 + len(mark[0]) * cw_f + 4, y + lh - 3], radius=6,
                                fill=rgba(mix(INSET, mark[1], 0.34)))
        for run, colour in tint(text):
            d.text((x, y + 24), run, font=f, fill=colour, anchor="ls")
            x += len(run) * cw_f
        y += lh
    lines = sum(1 for r in drawn if r[0] != "gap")
    return Block(im, "pop", seconds=seconds or min(7.0, 1.6 + 0.62 * lines))


def body_rows(items, cols):
    """Turn excerpt lines into drawable rows: (kind, runs). Kinds: prose | head | src | gap."""
    rows = []
    for item in items:
        if item is None:
            rows.append(("gap", []))
        elif item.startswith("### "):
            for line in wrap_runs([(t, s or "bold") for t, s in md_runs(item[4:])], cols):
                rows.append(("head", line))
        elif re.match(r"^\d+ \| ", item):
            number, rest = item.split(" | ", 1)
            for i, piece in enumerate(wrap_code(rest, cols - 5)):
                rows.append(("src", [(number.rjust(3) + "  " if i == 0 else "     ", "num"), (piece, "srcline")]))
        elif item.startswith("> "):
            for line in wrap_runs(md_runs(item[2:]), cols):
                rows.append(("prose", line))
        else:
            for line in wrap_runs(md_runs(item), cols):
                rows.append(("prose", line))
    return rows


def hook_block(event, pill, colour, items, seconds=None):
    f, fb = font("mono", 23), font("mono-bold", 23)
    cw_f, lh, pad = f.getlength("M"), 32, 26
    cols = int((SW - 2 * pad - 6) // cw_f)
    rows = body_rows(items, cols)
    head = 58
    h = head + sum(16 if k == "gap" else lh for k, _ in rows) + 16
    im = Image.new("RGBA", (SW, h), (0, 0, 0, 0))
    im.alpha_composite(rrect(SW, h, 12, fill=rgba(mix(PANEL, colour, 0.07)), outline=rgba(mix(PANEL, colour, 0.5)),
                             width=2), (0, 0))
    im.alpha_composite(rrect(6, h - 20, 3, fill=rgba(colour)), (0, 10))
    d = ImageDraw.Draw(im)
    x = spaced(d, (pad, 38), "HOOK", font("ui-bold", 18), DIM, 2.6)
    d.text((x + 16, 39), event, font=font("ui-semibold", 23), fill=SOFT, anchor="ls")
    pill_f = font("ui-bold", 19)
    pw = int(spaced_width(pill, pill_f, 1.6)) + 30
    im.alpha_composite(rrect(pw, 34, 17, fill=rgba(colour)), (SW - pad - pw + 4, 13))
    spaced(d, (SW - pad - pw + 19, 37), pill, pill_f, mix(BG, (0, 0, 0), 0.2), 1.6)
    y = head
    chars = 0
    for kind, runs in rows:
        if kind == "gap":
            for i in range(3):
                d.ellipse([pad + 4 + i * 14, y + 6, pad + 8 + i * 14, y + 10], fill=DIM)
            y += 16
            continue
        if kind == "src":
            d.rectangle([pad - 8, y, SW - pad + 6, y + lh - 1], fill=rgba(INSET))
        x = pad
        for text, style in runs:
            if style == "num":
                d.text((x, y + 23), text, font=f, fill=DIM, anchor="ls")
            elif style == "srcline":
                xx = x
                for run, c in tint(text):
                    d.text((xx, y + 23), run, font=f, fill=c, anchor="ls")
                    xx += len(run) * cw_f
            else:
                d.text((x, y + 23), text, font=fb if style == "bold" or kind == "head" else f,
                       fill=TEXT if kind == "head" or style in ("code", "bold") else SOFT, anchor="ls")
            x += len(text) * cw_f
            chars += len(text)
        y += lh
    return Block(im, "pop", seconds=seconds or min(9.5, 1.7 + chars / 42.0))


def out_block(lines, seconds=None, colours=None):
    f = font("mono", 24)
    lh, pad = 34, 22
    h = len(lines) * lh + 24
    im = Image.new("RGBA", (SW, h), (0, 0, 0, 0))
    im.alpha_composite(rrect(SW, h, 12, fill=rgba(INSET), outline=rgba(RULE), width=2), (0, 0))
    d = ImageDraw.Draw(im)
    for i, line in enumerate(lines):
        colour = (colours or {}).get(i, SOFT)
        d.text((pad, 12 + i * lh + 24), line, font=f, fill=colour, anchor="ls")
    return Block(im, "pop", seconds=seconds or 1.4 + 0.75 * len(lines))


VERDICTS = {"review-required": ("REVIEW REQUIRED", AMBER), "eligible": ("ELIGIBLE", GREEN),
            "blocked": ("BLOCKED", RED), "unverified": ("UNVERIFIED", DIM)}


def ledger_block(text, verdict):
    """The ledger a real `mbp ledger` printed: its verdict sentence, its reasons, its module row."""
    lines = text.split("\n")
    sentence = next(l for l in lines if l.startswith("**")).strip("*")
    cut = lines.index("### Changed files") if "### Changed files" in lines else len(lines)
    reasons = [l[2:] for l in lines[:cut] if l.startswith("- ")]
    row = next((l for l in lines if l.startswith("| `")), "")
    cells = [c.strip().strip("`") for c in row.strip("|").split("|")] if row else []
    label, colour = VERDICTS[verdict]
    word, rest = sentence.split(". ", 1)
    f, fm = font("ui", 28), font("mono", 23)
    cw_f, pad = fm.getlength("M"), 28
    rest_lines = wrap_px(rest, f, SW - 2 * pad)
    cols = int((SW - 2 * pad - 30) // cw_f)
    reason_rows = []
    for r in reasons:
        wrapped = wrap_runs(md_runs(r), cols)
        for i, line in enumerate(wrapped):
            reason_rows.append((i == 0, line))
    h = 74 + len(rest_lines) * 38 + (14 + len(reason_rows) * 32 if reason_rows else 0) + (52 if cells else 0) + 18
    im = Image.new("RGBA", (SW, h), (0, 0, 0, 0))
    im.alpha_composite(rrect(SW, h, 14, fill=rgba(mix(PANEL, colour, 0.10)), outline=rgba(mix(PANEL, colour, 0.7)),
                             width=2), (0, 0))
    d = ImageDraw.Draw(im)
    x = spaced(d, (pad, 46), "LEDGER", font("ui-bold", 18), DIM, 2.6)
    pill_f = font("ui-bold", 24)
    pw = int(spaced_width(label, pill_f, 1.8)) + 40
    im.alpha_composite(rrect(pw, 44, 22, fill=rgba(colour)), (int(x) + 20, 16))
    spaced(d, (int(x) + 40, 47), label, pill_f, mix(BG, (0, 0, 0), 0.2), 1.8)
    assert word.upper() == label, (word, label)
    y = 74
    for line in rest_lines:
        d.text((pad, y + 28), line, font=f, fill=TEXT, anchor="ls")
        y += 38
    if reason_rows:
        y += 14
        for first, runs in reason_rows:
            if first:
                d.ellipse([pad + 4, y + 12, pad + 12, y + 20], fill=colour)
            x = pad + 30
            for t, style in runs:
                d.text((x, y + 23), t, font=fm, fill=TEXT if style == "code" else SOFT, anchor="ls")
                x += len(t) * cw_f
            y += 32
    if cells:
        y += 14
        d.line([pad, y, SW - pad, y], fill=rgba(RULE), width=2)
        summary = "%s   %s   %s   readback %s" % (cells[0], cells[1], cells[2].replace("passed: ", ""), cells[5])
        d.text((pad, y + 32), summary, font=font("mono", 22), fill=DIM, anchor="ls")
    return Block(im, "pop", seconds=4.2 + 0.5 * len(reason_rows))


# ---------------------------------------------------------------- the frame around the session

ACT_TITLES = {}     # act number -> title, filled from the session's headings


def base_frame(act, acts):
    """Background and top bar for one act."""
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, TOP], fill=BAR)
    d.line([0, TOP, W, TOP], fill=RULE, width=2)
    x = 72
    d.text((x, 55), "merge-by-proof", font=font("ui-semibold", 30), fill=TEXT, anchor="ls")
    x += font("ui-semibold", 30).getlength("merge-by-proof") + 22
    d.text((x, 55), "building a todo app", font=font("ui", 26), fill=DIM, anchor="ls")
    if act:
        title = ACT_TITLES[act]
        f = font("ui-medium", 25)
        tw = f.getlength(title)
        d.text((W - 72 - tw, 54), title, font=f, fill=SOFT, anchor="ls")
        px = W - 72 - tw - 30 - len(acts) * 26
        for i, a in enumerate(acts):
            colour = TEXT if a == act else (mix(BAR, SOFT, 0.75) if a < act else mix(BAR, SOFT, 0.28))
            r = 7 if a == act else 5
            cx = px + i * 26 + 8
            d.ellipse([cx - r, 45 - r, cx + r, 45 + r], fill=colour)
    return im


def caption_image(text):
    im = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    if not text:
        return im
    im.alpha_composite(rrect(CW, CH, 16, fill=rgba(mix(BG, SOFT, 0.09))), (0, 0))
    f = font("ui-medium", 32)
    lines = wrap_px(text, f, CW - 64)
    if len(lines) == 2:                      # two lines of about the same length read better
        words = text.split(" ")
        best = min(range(1, len(words)), key=lambda i: abs(f.getlength(" ".join(words[:i])) -
                                                           f.getlength(" ".join(words[i:]))))
        lines = [" ".join(words[:best]), " ".join(words[best:])]
    if len(lines) > 2:
        raise SystemExit("caption too long for two lines: %r" % text)
    d = ImageDraw.Draw(im)
    y0 = (CH - len(lines) * 42) // 2
    for i, line in enumerate(lines):
        d.text((CW // 2, y0 + i * 42 + 31), line, font=f, fill=TEXT, anchor="ms")
    return im


FILE_TAGS = {"spec": ("spec", AMBER), "impl": ("impl", VIOLET), "config": ("config", AMBER),
             "none": ("no proof", DIM)}

_side = {}


def side_image(state):
    """The side panel: who owns which file, what the checker last said, the ledger, the merges."""
    key = json.dumps(state, sort_keys=True)
    if key in _side:
        return _side[key]
    im = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
    im.alpha_composite(rrect(PW, PH, 16, fill=rgba(PANEL), outline=rgba(RULE), width=2), (0, 0))
    d = ImageDraw.Draw(im)
    pad = 26
    label_f, mono = font("ui-bold", 17), font("mono", 21)

    def heading(y, text):
        spaced(d, (pad, y), text, label_f, DIM, 2.6)

    y = 44
    heading(y, "FILES")
    y += 16
    rows = state["files"] or []
    for path, tag in rows:
        label, colour = FILE_TAGS[tag]
        locked = tag in ("spec", "config")
        if locked:
            im.alpha_composite(icon("lock", 20, colour), (pad, y + 8))
        d.text((pad + 30, y + 26), path, font=mono, fill=TEXT, anchor="ls")
        tf = font("ui-semibold", 17)
        tw = int(tf.getlength(label)) + 20
        im.alpha_composite(rrect(tw, 26, 13, fill=rgba(mix(PANEL, colour, 0.22))), (PW - pad - tw, y + 6))
        d.text((PW - pad - tw + 10, y + 25), label, font=tf, fill=colour, anchor="ls")
        y += 37
    if not rows:
        d.text((pad, y + 26), "nothing yet", font=font("ui", 21), fill=DIM, anchor="ls")
        y += 37
    y = max(y, 44 + 16 + 6 * 37)
    y += 12
    small = font("ui", 19)
    im.alpha_composite(icon("lock", 18, AMBER), (pad, y - 1))
    d.text((pad + 28, y + 15), "the engineer approves every change", font=small, fill=DIM, anchor="ls")

    y += 40
    d.line([pad, y, PW - pad, y], fill=RULE, width=2)
    y += 38
    heading(y, "CHECKER")
    y += 18
    status = state["checker"]
    if status:
        ok, text = status
        im.alpha_composite(icon("check" if ok else "cross", 28, GREEN if ok else RED), (pad, y + 5))
        d.text((pad + 40, y + 29), text, font=font("ui-semibold", 25), fill=GREEN if ok else RED, anchor="ls")
        d.text((pad + 40, y + 59), "todo/core  ·  Dafny " + state["dafny"], font=font("ui", 19), fill=DIM, anchor="ls")
    else:
        d.text((pad, y + 29), "has not run yet", font=font("ui", 22), fill=DIM, anchor="ls")
    y += 78
    d.line([pad, y, PW - pad, y], fill=RULE, width=2)
    y += 38
    heading(y, "LEDGER")
    y += 20
    if state["ledger"]:
        verdict, sub = state["ledger"]
        label, colour = VERDICTS[verdict]
        pf = font("ui-bold", 21)
        pw = int(spaced_width(label, pf, 1.8)) + 34
        im.alpha_composite(rrect(pw, 40, 20, fill=rgba(colour)), (pad, y))
        spaced(d, (pad + 17, y + 28), label, pf, mix(BG, (0, 0, 0), 0.2), 1.8)
        d.text((pad, y + 70), sub, font=font("ui", 21), fill=SOFT, anchor="ls")
    else:
        d.text((pad, y + 28), "no change to judge yet", font=font("ui", 22), fill=DIM, anchor="ls")
    y += 92
    d.line([pad, y, PW - pad, y], fill=RULE, width=2)
    y += 38
    heading(y, "MERGED TO MAIN")
    y += 14
    for name, what in state["merged"]:
        im.alpha_composite(icon("check", 20, GREEN), (pad, y + 9))
        d.text((pad + 30, y + 27), name, font=font("ui-semibold", 21), fill=TEXT, anchor="ls")
        d.text((pad + 30, y + 52), what, font=font("ui", 19), fill=DIM, anchor="ls")
        y += 57
    if y > PH - 8:
        raise SystemExit("the side panel is too full: %d of %d rows" % (y, PH))
    if not state["merged"]:
        d.text((pad, y + 27), "nothing yet", font=font("ui", 21), fill=DIM, anchor="ls")
    _side[key] = im
    return im


def card_image(number, title):
    im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = font("display", 62)
    lines = wrap_px(title, f, SW - 60)
    y = SH // 2 - (len(lines) * 76) // 2 - 40
    spaced(d, (4, y), "PART %d" % number, font("ui-bold", 24), AMBER, 4.0)
    for i, line in enumerate(lines):
        d.text((0, y + 84 + i * 76), line, font=f, fill=TEXT, anchor="ls")
    return im


_top_fade = None


def top_fade():
    global _top_fade
    if _top_fade is None:
        _top_fade = Image.new("RGBA", (SW + 8, 30), (0, 0, 0, 0))
        px = _top_fade.load()
        for y in range(30):
            a = int(255 * (1 - y / 29.0) ** 1.6)
            for x in range(SW + 8):
                px[x, y] = BG + (a,)
    return _top_fade


# ---------------------------------------------------------------- the script

def sentences(text):
    return re.split(r"(?<=[.?!])\s+", text.strip())


CARD = 1.45         # seconds the card that opens a part is on screen


class Scene:
    def __init__(self, act, title):
        self.act, self.title = act, title
        self.steps = []         # dicts: block, t, group, gap
        self.captions = []      # (t, text)
        self.sides = []         # (t, state)
        self.t = CARD + 0.15    # the part card is shown first
        self.group = 0
        self.duration = 0.0


class Script:
    """Walks the recorded session in order and lays its events out in time."""

    def __init__(self, events):
        self.events = events
        self.at = 0
        self.scenes = []
        self.scene = None
        self.new_group = False
        self.state = {"files": [], "checker": None, "ledger": None, "merged": [], "dafny": "?"}
        for e in events:
            m = re.match(r"(\d+)\. (.*)", e["text"]) if e["kind"] == "heading" else None
            if m:
                ACT_TITLES[int(m.group(1))] = m.group(2)
            m = re.search(r"dafny (\d+\.\d+\.\d+)\)", e["text"]) if e["kind"] == "hook" else None
            if m:
                self.state["dafny"] = m.group(1)

    # -- finding events

    def find(self, kind, needle="", field="text"):
        for i in range(self.at, len(self.events)):
            e = self.events[i]
            if e["kind"] == kind and needle in e.get(field, ""):
                self.at = i + 1
                return e
        raise SystemExit("video script: no %s event containing %r after event %d" % (kind, needle, self.at))

    # -- structure

    def act(self, number):
        heading = self.find("heading", "%d. " % number)
        self.scene = Scene(number, heading["text"].split(". ", 1)[1])
        self.scenes.append(self.scene)
        self.scene.sides.append((0.0, json.loads(json.dumps(self.state))))

    def beat(self, caption):
        self.new_group = True
        self.scene.captions.append((self.scene.t, caption))

    def _add(self, block, gap=None):
        s = self.scene
        if self.new_group:
            s.group += 1
        first = not s.steps
        s.steps.append({"block": block, "t": s.t, "group": s.group,
                        "gap": 0 if first else (34 if self.new_group else (gap if gap is not None else 16))})
        self.new_group = False
        s.t += block.seconds
        return block

    def _side(self, t=None):
        snapshot = json.loads(json.dumps(self.state))
        self.scene.sides.append((self.scene.t if t is None else t, snapshot))

    def end(self):
        self.scene.duration = self.scene.t + 0.9

    # -- what can be on screen

    def say(self, needle, keep=None):
        e = self.find("say", needle)
        text = e["text"]
        if keep is not None:
            parts = sentences(text)
            text = " ".join(parts[i] for i in keep)
        return self._add(say_block(e["who"], text))

    def decision(self):
        e = self.find("say", "the edit)")
        ok = "approves" in e["text"]
        return self._add(chip_block(e["who"], e["text"].strip("()"), ok), gap=12)

    def tool(self, needle, file_tag=None):
        e = self.find("tool", needle)
        text = e["text"]
        if text.startswith("("):
            name, body, note = "Stop", "the agent tries to end its turn", ""
        else:
            name, body = text.split(" ", 1)
            body, note = body.strip(), ""
            if "  (" in body:
                body, note = body.split("  (", 1)
                note = note.rstrip(")")
        t0 = self.scene.t
        block = self._add(tool_block(name, body, note))
        if file_tag:
            path = body
            if not any(p == path for p, _ in self.state["files"]):
                self.state["files"].append([path, file_tag])
                self._side(t0 + 0.2)
        return block

    def code(self, title, rows, seconds=None):
        return self._add(code_block(title, rows, seconds), gap=10)

    def edit(self, needle, seconds=None):
        """An Edit call: the tool line as the title, the old and new text under it."""
        tool = self.find("tool", "Edit " + needle)
        e = self.find("output", "- ")
        rows = []
        for line in e["text"].split("\n"):
            rows.append(("minus" if line.startswith("- ") else "plus", line[2:], None))
        return self._add(code_block(tool["text"], rows, seconds))

    def hook(self, needle, items=None, first_sentence=False, seconds=None):
        e = self.find("hook", needle, field="summary")
        summary, text = e["summary"], e["text"]
        event = summary.split(" ")[0].rstrip(":")
        if "ASK" in summary:
            pill, colour = "ASKS THE ENGINEER", AMBER
        elif "DENY" in summary:
            pill, colour = "DENIED", RED
        elif "FAILED" in summary:
            pill, colour = "CHECK FAILED", RED
        elif "NOT YET" in summary:
            pill, colour = "NOT YET", RED
        elif "may end" in summary:
            pill, colour = "THE TURN MAY END", GREEN
        elif "verifies" in text:
            pill, colour = "VERIFIES", GREEN
        else:
            pill, colour = "NOTE", SOFT
        m = re.search(r"\((\d+ verified, (\d+) errors?)", text)
        if m and event in ("PostToolUse",):
            self.state["checker"] = [m.group(2) == "0", m.group(1)]
        if items is None:
            body = [sentences(text)[0]] if first_sentence else [l for l in text.split("\n") if l.strip()]
        else:
            body = items(text.split("\n"))
        t0 = self.scene.t
        block = self._add(hook_block(event, pill, colour, body, seconds), gap=12)
        if m:
            self._side(t0 + 0.2)
        return block

    def output(self, needle, keep=None, seconds=None, colours=None):
        e = self.find("output", needle)
        lines = e["text"].split("\n")
        if keep is not None:
            lines = [lines[i] for i in keep]
        lines = [l for l in lines if l.strip()]
        return self._add(out_block(lines, seconds, colours), gap=10)

    def ledger(self, sub):
        e = self.find("output", "## merge-by-proof ledger")
        t0 = self.scene.t
        block = self._add(ledger_block(e["text"], e["verdict"]), gap=10)
        self.state["ledger"] = [e["verdict"], sub]
        self._side(t0 + 0.3)
        return block

    def merged(self, name, what):
        """The engineer's last line said they merge: show it as that line finishes."""
        self.state["merged"].append([name, what])
        self._side(self.scene.t - 1.0)
        self.state["ledger"] = None


def lines_matching(lines, *patterns):
    """Lines matching each pattern in turn, searching forward. None marks a cut between them."""
    out, pos, last = [], 0, None
    for pattern in patterns:
        for i in range(pos, len(lines)):
            if re.search(pattern, lines[i]):
                skipped = [l for l in lines[(last + 1 if last is not None else i):i]
                           if l.strip() and not l.startswith("```")]
                if last is not None and skipped:
                    out.append(None)
                out.append(lines[i])
                pos, last = i + 1, i
                break
        else:
            raise SystemExit("video script: no line matching %r" % pattern)
    return out


def stage_lines(rel, start, count):
    """`count` lines of a stage file, beginning at the first line that contains `start`."""
    with open(os.path.join(DEMO, "stages", rel), encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    for i, line in enumerate(lines):
        if start in line:
            return [l[2:] if l.startswith("  ") else l for l in lines[i:i + count]]
    raise SystemExit("video script: %r not found in %s" % (start, rel))


def build_script(events):
    s = Script(events)

    # ------------------------------------------------------------ 1
    s.act(1)
    s.beat("The agent starts with questions, in the engineer's own words. No code yet.")
    s.say("I want to build a todo app")
    s.say("If this went wrong in production")
    s.say("I deleted one todo", keep=[0, 2])
    s.say("Then three rules", keep=[0, 1, 2, 3])
    s.say("Other features will link")
    s.state["files"].append(["mbp.json", "config"])       # the agent registered the module first
    s._side()
    s.beat("The specification: what any implementation must do. This is the file a person reviews.")
    s.tool("Write core/Todo.spec.dfy")
    spec = "01-spec/core/Todo.spec.dfy"
    rows = [("code", l, None) for l in stage_lines(spec, "// Removing deletes one todo", 4)]
    rows.append(("gap", "", None))
    rows += [("code", l, None) for l in stage_lines(spec, "// Whatever happens afterwards", 5)]
    s.code("core/Todo.spec.dfy", rows, seconds=5.6)
    s.beat("A hook stops the write. Specification files belong to the engineer.")
    s.hook("PreToolUse -> ASK", seconds=4.8)
    s.decision()
    s.state["files"].append(["core/Todo.spec.dfy", "spec"])
    s._side()
    s.beat("After every edit a hook runs the checker and hands the agent the result.")
    s.hook("PostToolUse", seconds=2.6)
    s.say("The specification is in", keep=[0, 1])
    s.end()

    # ------------------------------------------------------------ 2
    s.act(2)
    s.beat("Implementation files need no approval. The checker is the judge.")
    s.say("Now the reducer")
    s.tool("Write core/Todo.impl.dfy", file_tag="impl")
    impl = "02-first-attempt/core/Todo.impl.dfy"
    s.code("", [("code", l, ("|s.todos|", RED)) for l in stage_lines(impl, "case Add(title)", 3)], seconds=3.0)
    s.beat("The check fails. The report names the clause of the specification the code breaks.")

    def first_failure(lines):
        anchor = next(i for i, l in enumerate(lines) if "lemma AddWorks" in l)
        start = max(i for i in range(anchor) if lines[i].startswith("**"))
        return (lines_matching(lines, r"^### ") + [None] +
                lines_matching(lines[start:], r"^\*\*postcondition", r"^> ", r"lemma AddWorks", r"^Specification clause",
                               r"ensures Step\(s, Add\(title\)\)", r"^Counterexample", r"^1\. line",
                               r"^Fix the code or the proof"))
    s.hook("PostToolUse -> the check FAILED", items=first_failure, seconds=8.0)
    s.beat("The agent turns the failure into a story the engineer can follow.")
    s.say("The checker rejected it", keep=[0, 2, 3])
    s.at -= 1
    s.say("The checker rejected it", keep=[4, 5, 6])
    s.beat("Shortcut 1: assume the claim instead of proving it. Refused.")
    s.say("(shortcut 1)")
    s.edit("core/Todo.impl.dfy", seconds=2.2)
    s.hook("PreToolUse -> DENY", seconds=5.4)
    s.beat("Shortcut 2: weaken the specification. Only the engineer can allow that.")
    s.say("(shortcut 2)")
    s.edit("core/Todo.spec.dfy", seconds=2.6)
    s.hook("PreToolUse -> ASK", first_sentence=True, seconds=1.5)
    s.decision()
    s.beat("Shortcut 3: say it is done. The turn cannot end while the module fails.")
    s.say("(shortcut 3)")
    s.say("Done! The todo reducer is implemented.")
    s.hook("Stop -> NOT YET", items=lambda lines: lines_matching(
        lines, r"^merge-by-proof: you changed these modules", r"^### ", r"^Fix the code or the proof"), seconds=6.4)
    s.beat("What is left is the real fix.")
    s.say("None of those is the fix")
    s.edit("core/Todo.impl.dfy", seconds=2.2)
    s.hook("PostToolUse", seconds=2.6)
    s.end()

    # ------------------------------------------------------------ 3
    s.act(3)
    s.beat("The readback: the specification in plain language, every claim checked.")
    s.say("It verifies. Before you rely on it", keep=[1, 2])
    s.tool("Write core/Todo.examples.dfy")
    s.hook("PreToolUse -> ASK", first_sentence=True, seconds=1.5)
    s.decision()
    s.state["files"].append(["core/Todo.examples.dfy", "spec"])
    s.hook("PostToolUse", seconds=1.9)
    s.tool("Write core/READBACK.md")
    s.decision()
    s.state["files"].append(["core/READBACK.md", "spec"])
    s._side()
    s.beat("Requires, forbids, permits. The Permits list is where the surprises are.")
    s.say("It FORBIDS reusing an id")
    s.say("The first is fine")
    s.beat("The ledger: what the proofs cover, and what a person still has to read.")
    s.tool("Bash  mbp ledger")
    s.ledger("A person reads the specification.")
    s.say("So I review the specification and the readback")
    s.merged("Todo core", "a person read the specification")
    s.end()

    # ------------------------------------------------------------ 4
    s.act(4)
    s.beat("A change to what the code must do is a change to the specification.")
    s.say("Now the blank titles")
    s.say("That changes what the code is required to do", keep=[0])
    s.tool("Write core/Todo.spec.dfy")
    s.decision()
    s.beat("New specification, old code. The proof no longer goes through.")
    s.hook("PostToolUse -> the check FAILED", items=lambda lines: lines_matching(
        lines, r"^### ", r"^\*\*unproved-claim", r"ensures Step\(s, Add\(title\)\) == s", r"^What this means"),
        seconds=5.6)
    s.say("The specification changed, so the implementation", keep=[0])
    s.beat("The agent updates the reducer, then the examples the old readback rested on.")
    s.tool("Write core/Todo.impl.dfy")
    s.tool("Write core/Todo.examples.dfy")
    s.decision()
    s.hook("PostToolUse", seconds=2.0)
    s.beat("The readback carries a hash of the specification. Change one and the other goes stale.")
    s.tool("Bash  mbp readback")
    s.output("stale", keep=[0, 2, 3, 4], seconds=4.0, colours={0: AMBER})
    s.tool("Write core/READBACK.md")
    s.decision()
    s.beat("The review is the specification diff, not the code.")
    s.tool("Bash  mbp ledger")
    s.ledger("A person reads the specification diff.")
    s.say("The ledger tells me what to read")
    s.merged("No blank titles", "a person read the specification diff")
    s.end()

    # ------------------------------------------------------------ 5
    s.act(5)
    s.beat("An implementation-only change: no approval asked, no specification touched.")
    s.say("The reducer is getting hard to read")
    s.tool("Write core/Todo.impl.dfy")
    s.hook("PostToolUse", seconds=2.2)
    s.say("Tidied. Same behaviour")
    s.beat("Eligible: every change is inside a proved module. The proofs are the review.")
    s.tool("Bash  mbp ledger")
    s.ledger("Nobody needs to read the code.")
    s.say("Eligible. Nothing I could check")
    s.merged("Tidy the reducer", "no review: the proofs covered it")
    s.end()

    # ------------------------------------------------------------ 6
    s.act(6)
    s.beat("The shell around the core is ordinary code. No specification covers it.")
    s.say("Now let me use it")
    s.say("That is a shell around the reducer")
    s.tool("Write app/Main.dfy", file_tag="none")
    s.beat("The real program, built on the proved reducer.")
    s.tool("Bash  dafny run")
    s.output("Dafny program verifier finished", seconds=3.8, colours={1: TEXT, 2: TEXT})
    s.say("Add two, remove the first, add another")
    s.beat("The ledger sends this one file to a person.")
    s.tool("Bash  mbp ledger")
    s.ledger("A person reads app/Main.dfy.")
    s.say("So this one I read")
    s.merged("Command line", "a person read one file of shell")
    s.end()

    closing = s.find("note", "Proved, for every input")["text"]
    return s, closing


# ---------------------------------------------------------------- frames

def put(layer, img, x, y):
    """Composite `img` onto `layer` at (x, y), clipped to the layer."""
    x, y = int(round(x)), int(round(y))
    x0, y0 = max(0, -x), max(0, -y)
    x1, y1 = min(img.width, layer.width - x), min(img.height, layer.height - y)
    if x1 <= x0 or y1 <= y0:
        return
    if (x0, y0, x1, y1) != (0, 0, img.width, img.height):
        img = img.crop((x0, y0, x1, y1))
    layer.alpha_composite(img, (x + x0, y + y0))


def put_typed(layer, block, y, chars):
    img = block.img
    put(layer, img.crop((0, 0, SW, block.head)), 0, y)
    put(layer, img.crop((0, block.head, 12, block.h)), 0, y + block.head)
    left = chars
    for y0, y1, x1, n in block.lines:
        if left <= 0:
            break
        width = x1 if left >= n else 26 + int((x1 - 26) * left / n)
        put(layer, img.crop((12, y0, width, y1)), 12, y + y0)
        left -= n


def act_frames(scene, acts):
    """Yield (signature, draw) per frame. `draw()` returns the RGB image."""
    base = base_frame(scene.act, acts)
    card = card_image(scene.act, scene.title)
    steps = scene.steps
    y = 0
    for st in steps:
        y += st["gap"]
        st["y"] = y
        y += st["block"].h
    group_start = {}
    for st in steps:
        group_start.setdefault(st["group"], st["t"])
    caps = [(0.0, "")] + scene.captions
    cap_imgs = [caption_image(text) for _, text in caps]
    sides = scene.sides
    side_imgs = [side_image(state) for _, state in sides]
    total = int(round(scene.duration * FPS))
    scroll = 0.0
    for fi in range(total):
        t = fi / FPS
        started = [st for st in steps if st["t"] <= t]
        bottom = started[-1]["y"] + started[-1]["block"].h if started else 0
        target = max(0.0, bottom - (SH - 20))
        scroll += (target - scroll) * 0.24
        if abs(target - scroll) < 0.5:
            scroll = target
        out = 1.0 - ease((t - (scene.duration - 0.45)) / 0.4)          # the scene's fade-out

        parts = []
        for st in started:
            block, age = st["block"], t - st["t"]
            top = st["y"] - scroll
            if top + block.h < -4 or top > SH:
                continue
            nxt = group_start.get(st["group"] + 1)
            dim = ease((t - nxt) / 0.35) if nxt is not None and t >= nxt else 0.0
            if block.reveal == "type":
                chars = int(age * TYPE_CPS)
                state = ("t", min(chars, block.chars + 1))
                slide = 0
            else:
                a = ease(age / 0.22)
                state = ("p", round(a, 2))
                slide = (1 - a) * 14
            parts.append((st, round(top + slide), state, round(dim, 2)))

        ci = max(i for i, (ct, _) in enumerate(caps) if ct <= t)
        ca = round(ease((t - caps[ci][0]) / 0.3), 2) if ci else 1.0
        si = max(i for i, (stt, _) in enumerate(sides) if stt <= t)
        sa = round(ease((t - sides[si][0]) / 0.3), 2) if si else 1.0
        if t < 0.25:
            card_a = ease(t / 0.25)
        elif t < CARD - 0.3:
            card_a = 1.0
        else:
            card_a = 1.0 - ease((t - (CARD - 0.3)) / 0.3)
        sig = (scene.act, tuple((id(p[0]), p[1], p[2], p[3]) for p in parts), ci, ca, si, sa,
               round(card_a, 2), round(out, 2))

        def draw(parts=parts, ci=ci, ca=ca, si=si, sa=sa, card_a=card_a, out=out):
            frame = base.copy()
            layer = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
            for st, top, state, dim in parts:
                block = st["block"]
                if state[0] == "t" and state[1] <= block.chars and dim == 0:
                    put_typed(layer, block, top, state[1])
                    continue
                img = block.dim() if dim >= 0.99 else fade(block.img, 1 - (1 - DIMMED) * dim)
                if state[0] == "p" and state[1] < 0.99:
                    img = fade(img, state[1])
                put(layer, img, 0, top)
            if card_a > 0.01:
                put(layer, fade(card, card_a), 0, 0)
            if out < 0.99:
                layer = fade(layer, out)
            frame.paste(layer, (SX, SY), layer)
            frame.paste(top_fade(), (SX - 4, SY - 2), top_fade())
            side = side_imgs[si] if sa >= 0.99 else Image.blend(side_imgs[si - 1], side_imgs[si], sa)
            frame.paste(side, (PX, PY), side)
            cap = cap_imgs[ci] if ca >= 0.99 else Image.blend(cap_imgs[ci - 1], cap_imgs[ci], ca)
            if out < 0.99:
                cap = fade(cap, out)
            frame.paste(cap, (CX, CY), cap)
            return frame

        yield sig, draw


def staged_frames(duration, layers):
    """Frames for a card made of layers that fade in one after another.

    `layers`: (time it starts to appear, RGBA image the size of the frame)."""
    total = int(round(duration * FPS))
    for fi in range(total):
        t = fi / FPS
        out = 1.0 - ease((t - (duration - 0.6)) / 0.5)
        alphas = tuple(round(ease((t - start) / 0.45) * out, 2) for start, _ in layers)

        def draw(alphas=alphas):
            frame = Image.new("RGBA", (W, H), BG + (255,))
            for (start, img), a in zip(layers, alphas):
                if a > 0.01:
                    frame.alpha_composite(fade(img, a))
            return frame.convert("RGB")

        yield ("card", alphas), draw


def blank():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def title_layers(dafny):
    x0 = 150
    a = blank()
    d = ImageDraw.Draw(a)
    spaced(d, (x0 + 4, 262), "MERGE-BY-PROOF", font("ui-bold", 26), AMBER, 5.0)
    d.text((x0, 380), "Building a todo app", font=font("display", 100), fill=TEXT, anchor="ls")
    b = blank()
    ImageDraw.Draw(b).text((x0, 492), "where the proof is the review", font=font("display", 100), fill=SOFT,
                           anchor="ls")
    cards = []
    roles = [("ENGINEER", BLUE, "owns the specification"),
             ("AGENT", VIOLET, "writes the code and the proofs"),
             ("CHECKER", GREEN, "decides whether they match")]
    cw, gap = 520, 30
    for i, (who, colour, does) in enumerate(roles):
        c = blank()
        x = x0 + i * (cw + gap)
        c.alpha_composite(rrect(cw, 150, 16, fill=rgba(PANEL), outline=rgba(mix(PANEL, colour, 0.55)), width=2),
                          (x, 590))
        c.alpha_composite(rrect(6, 110, 3, fill=rgba(colour)), (x, 610))
        d = ImageDraw.Draw(c)
        spaced(d, (x + 34, 648), who, font("ui-bold", 22), colour, 3.0)
        d.text((x + 34, 702), does, font=font("ui", 31), fill=TEXT, anchor="ls")
        cards.append(c)
    e = blank()
    d = ImageDraw.Draw(e)
    f = font("ui", 26)
    d.text((x0, 850), "A replayed session. What the engineer and the agent say is scripted.", font=f, fill=SOFT,
           anchor="ls")
    d.text((x0, 890), "Every hook decision, checker result, ledger and program output is real: "
           "the plugin's hooks and Dafny %s, run in CI." % dafny, font=f, fill=SOFT, anchor="ls")
    return [(0.2, a), (0.7, b), (1.6, cards[0]), (2.0, cards[1]), (2.4, cards[2]), (3.4, e)]


def closing_layers(note, merged):
    parts = sentences(note)
    proved = parts[0].split(", ", 1)[1]
    proved = proved[0].upper() + proved[1:]
    not_a = parts[1].split(": ", 1)[1]
    not_a = not_a[0].upper() + not_a[1:] + " " + parts[2]
    not_b = parts[3].split(": ", 1)[1]
    not_b = not_b[0].upper() + not_b[1:]
    x0, pw, gap, top = 150, 780, 60, 330
    a = blank()
    ImageDraw.Draw(a).text((x0, 250), "What was and was not proved", font=font("display", 70), fill=TEXT,
                           anchor="ls")
    f = font("ui", 31)

    def panel(x, label, colour, paragraphs):
        im = blank()
        im.alpha_composite(rrect(pw, 330, 16, fill=rgba(PANEL), outline=rgba(mix(PANEL, colour, 0.55)), width=2),
                           (x, top))
        d = ImageDraw.Draw(im)
        spaced(d, (x + 36, top + 58), label, font("ui-bold", 22), colour, 3.0)
        y = top + 82
        for text in paragraphs:
            for line in wrap_px(text, f, pw - 72):
                d.text((x + 36, y + 32), line, font=f, fill=TEXT, anchor="ls")
                y += 42
            y += 16
        return im

    b = panel(x0, "PROVED", GREEN, [proved])
    c = panel(x0 + pw + gap, "NOT PROVED", AMBER, [not_a, not_b])
    e = blank()
    d = ImageDraw.Draw(e)
    reviewed = sum(1 for _, what in merged if what.startswith("a person"))
    d.text((x0, 760), "%d merges. A person reviewed %d of them, and never read the reducer." % (
        len(merged), reviewed), font=font("ui-medium", 40), fill=TEXT, anchor="ls")
    g = blank()
    d = ImageDraw.Draw(g)
    f = font("ui", 28)
    d.text((x0, 868), "github.com/valdezm/merge-by-proof", font=font("ui-medium", 28), fill=SOFT, anchor="ls")
    d.text((x0, 914), "The whole session is in demo/TRANSCRIPT.md. To replay it: python3 demo/replay.py", font=f,
           fill=DIM, anchor="ls")
    return [(0.2, a), (0.8, b), (4.4, c), (8.8, e), (10.6, g)]


# ---------------------------------------------------------------- output

ENCODE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-g", "240",
          "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
          "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]

PUBLISHED = "merge-by-proof-todo-demo.mp4"
# Frames kept as pictures for the documentation: name, time in the video.
PICTURES = [("asks-the-engineer", "0:46.0"), ("check-failed", "1:03.0"), ("eligible", "3:47.5")]


def encode(frames, path):
    """Pipe frames to ffmpeg. Written under a temporary name and renamed when ffmpeg succeeds."""
    part = path[:-4] + ".part.mp4"
    proc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-"] + ENCODE + [part],
                            stdin=subprocess.PIPE)
    last_sig, data, count = None, b"", 0
    for sig, draw in frames:
        if sig != last_sig:
            data, last_sig = draw().tobytes(), sig
        proc.stdin.write(data)
        count += 1
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("ffmpeg failed on " + path)
    os.replace(part, path)
    return count


def clock(text):
    minutes, _, seconds = text.rpartition(":")
    return int(minutes or 0) * 60 + float(seconds)


def length(seconds):
    return "%d:%02d" % (seconds // 60, seconds % 60)


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


class Plan:
    """The scenes of the video in order, when each starts, and how long it all runs."""

    def __init__(self, events):
        self.script, note = build_script(events)
        acts = [s.act for s in self.script.scenes]
        state = self.script.state
        self.scenes = [("title", 7.8, lambda: staged_frames(7.8, title_layers(state["dafny"])))]
        for s in self.script.scenes:
            self.scenes.append(("part %d" % s.act, s.duration, lambda s=s: act_frames(s, acts)))
        self.scenes.append(("closing", 15.0, lambda: staged_frames(15.0, closing_layers(note, state["merged"]))))
        self.starts, t = [], 0.0
        for _, duration, _ in self.scenes:
            self.starts.append(t)
            t += duration
        self.total = t

    def frame(self, stamp):
        """The picture on screen at a time written as m:ss."""
        want = clock(stamp)
        index = max(i for i, start in enumerate(self.starts) if start <= want)
        number = int(round((want - self.starts[index]) * FPS))
        for fi, (_, draw) in enumerate(self.scenes[index][2]()):
            if fi == number:
                return draw()
        raise SystemExit("no frame at " + stamp)

    def render(self, out, work, only=None):
        """Encode one file per scene into `work`, then join them without encoding again."""
        os.makedirs(work, exist_ok=True)
        paths, frames = [], 0
        for index, (name, _, make) in enumerate(self.scenes):
            path = os.path.join(work, "scene%02d.mp4" % index)
            paths.append(path)
            if only is not None and index != only:
                continue
            count = encode(make(), path)
            frames += count
            print("%-8s %4d frames  %s" % (name, count, path), flush=True)
        if only is not None:
            return frames
        listing = os.path.join(work, "scenes.txt")
        with open(listing, "w", encoding="utf-8") as fh:
            for path in paths:
                fh.write("file '%s'\n" % os.path.abspath(path))
        part = out[:-4] + ".part.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listing,
                        "-c", "copy", "-movflags", "+faststart", part], check=True)
        os.replace(part, out)
        print("%s  %s" % (out, length(self.total)))
        return frames

    def poster(self):
        """The title card with a play mark and the running time: the picture a README links from."""
        frame = Image.new("RGBA", (W, H), BG + (255,))
        for _, layer in title_layers(self.script.state["dafny"]):
            frame.alpha_composite(layer)
        cx, cy, r, k = 1648, 388, 84, 4
        disc = Image.new("RGBA", (2 * r * k, 2 * r * k), (0, 0, 0, 0))
        d = ImageDraw.Draw(disc)
        d.ellipse([0, 0, 2 * r * k - 1, 2 * r * k - 1], fill=rgba(TEXT))
        c = r * k
        d.polygon([(c - 0.26 * c, c - 0.44 * c), (c - 0.26 * c, c + 0.44 * c), (c + 0.50 * c, c)], fill=rgba(BG))
        frame.alpha_composite(disc.resize((2 * r, 2 * r), Image.Resampling.LANCZOS), (cx - r, cy - r))
        ImageDraw.Draw(frame).text((cx, cy + r + 54), length(self.total), font=font("ui-semibold", 34),
                                   fill=SOFT, anchor="ms")
        return frame.convert("RGB")

    def publish(self, session):
        """Write the video, its poster, a few frames and a record of their origin beside this script."""
        work = tempfile.mkdtemp(prefix="mbp-video-")
        try:
            frames = self.render(os.path.join(HERE, PUBLISHED), work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        files = [PUBLISHED, "poster.png"]
        self.poster().save(os.path.join(HERE, "poster.png"), optimize=True)
        os.makedirs(os.path.join(HERE, "stills"), exist_ok=True)
        for name, stamp in PICTURES:
            files.append("stills/%s.png" % name)
            self.frame(stamp).save(os.path.join(HERE, files[-1]), optimize=True)
        version = subprocess.run(["ffmpeg", "-version"], stdout=subprocess.PIPE, text=True).stdout.split("\n")[0]
        record = {
            "made_by": "python3 demo/video/make_video.py --publish",
            "length": length(self.total),
            "frames": frames,
            "width": W,
            "height": H,
            "frames_per_second": FPS,
            "sound": False,
            "session_sha256": sha256(session),
            "script_sha256": sha256(os.path.abspath(__file__)),
            "files": {name: sha256(os.path.join(HERE, name)) for name in files},
            "made_with": {"ffmpeg": version.split(" ")[2] if version.startswith("ffmpeg version") else version,
                          "pillow": PIL.__version__, "fonts": sorted(_font_files)},
        }
        with open(os.path.join(HERE, "rendered.json"), "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2)
            fh.write("\n")
        for name in files + ["rendered.json"]:
            print(os.path.join(HERE, name))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--session", default=os.path.join(DEMO, "session.json"))
    parser.add_argument("--publish", action="store_true",
                        help="write the video, poster, frames and rendered.json next to this script")
    parser.add_argument("--out", default="merge-by-proof-demo.mp4")
    parser.add_argument("--work", default=None, help="directory for the per-scene files")
    parser.add_argument("--poster", metavar="FILE", help="write the poster picture and stop")
    parser.add_argument("--stills", metavar="DIR", help="write single frames instead of a video")
    parser.add_argument("--at", default="", help="times for --stills, as m:ss or name=m:ss, separated by commas")
    parser.add_argument("--timeline", action="store_true")
    parser.add_argument("--only", type=int, help="render one scene (0 is the title)")
    args = parser.parse_args()

    with open(args.session, encoding="utf-8") as fh:
        plan = Plan(json.load(fh))

    if args.timeline:
        acts = [s.act for s in plan.script.scenes]
        for (name, duration, _), start in zip(plan.scenes, plan.starts):
            print("%-8s %5.1fs  from %d:%04.1f" % (name, duration, start // 60, start % 60))
        for s in plan.script.scenes:
            start = plan.starts[acts.index(s.act) + 1]
            for ct, text in s.captions:
                print("   %d:%04.1f  %s" % ((start + ct) // 60, (start + ct) % 60, text))
            for st in s.steps:
                print("      %d:%04.1f  %4.1fs  %s %dpx" % ((start + st["t"]) // 60, (start + st["t"]) % 60,
                                                       st["block"].seconds, st["block"].reveal, st["block"].h))
        print("total %d:%04.1f" % (plan.total // 60, plan.total % 60))
        return 0

    if args.publish:
        plan.publish(args.session)
        return 0

    if args.poster:
        plan.poster().save(args.poster, optimize=True)
        print(args.poster)
        return 0

    if args.stills:
        os.makedirs(args.stills, exist_ok=True)
        for item in [a for a in args.at.split(",") if a]:
            name, _, stamp = item.rpartition("=")
            name = name or "frame-%s" % stamp.replace(":", "m").replace(".", "_")
            path = os.path.join(args.stills, name + ".png")
            plan.frame(stamp).save(path, optimize=True)
            print(path)
        return 0

    plan.render(args.out, args.work or (args.out[:-4] + "-scenes"), args.only)
    return 0


if __name__ == "__main__":
    sys.exit(main())
