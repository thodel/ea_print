"""Post-correction of the page transcriptions before the TEI build (both readers, qwen and Gemini).

- block labels the models invent: FOOTER -> HEADER, FOOTNOTE -> NOTES, anything unknown -> OTHER
- the etc. sign ꝛc. read as "2c.", "zc.", "xc.", "ic." -> "ꝛc."
- Unicode superscripts (Gemini writes ², ³, ⁾) -> ^{…}, the form the prompt asks for
- Fraktur hyphen ⸗ and = at the line end -> "-"
- ſ -> s and the ſ-read-as-f word list (ocr.fs_fix) — already applied at OCR time, applied again for older rows
"""
from __future__ import annotations

import re

from .ocr import fs_fix

LABELS = {"HEADER", "HEADING", "ARCHIVE", "ENVOYS", "TEXT", "QUOTE", "SOURCE", "NOTES", "INDEX", "OTHER"}
LABEL_MAP = {"FOOTER": "HEADER", "FOOTNOTE": "NOTES", "FOOTNOTES": "NOTES", "PAGE": "HEADER", "TITLE": "HEADING",
             "REGEST": "TEXT", "APPARATUS": "NOTES", "DESCRIPTION": "ARCHIVE", "MARGIN": "OTHER"}
ETC = re.compile(r"(?<![\w\d])(?:2|z|x|i|r)c\.")
SUPS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁾⁽", "0123456789)(")
SUPRUN = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁽⁾]+")
LINE_END_HYPHEN = re.compile(r"[⸗=]\s*$")


def label(name: str) -> str:
    name = name.strip().upper()
    if name in LABELS:
        return name
    return LABEL_MAP.get(name, "OTHER")


def line(s: str) -> str:
    s = s.replace("ſ", "s").replace("**", "\x00")  # keep bold marks out of the etc. rule
    s = ETC.sub("ꝛc.", s)
    s = SUPRUN.sub(lambda m: "^{" + m.group(0).translate(SUPS) + "}", s)
    s = LINE_END_HYPHEN.sub("-", s)
    return fs_fix(s.replace("\x00", "**"))


LABEL_LINE = re.compile(r"^\s*\[([A-Za-z]+)\]\s*(.*)$")


def blocks(text: str) -> list[tuple[str, list[str]]]:
    """The labelled transcription as [(LABEL, [lines])], labels normalised, lines corrected."""
    out, lab, lines = [], "OTHER", []
    for raw in (text or "").splitlines():
        m = LABEL_LINE.match(raw)
        if m and (m.group(1).upper() in LABELS or m.group(1).upper() in LABEL_MAP):
            if lines:
                out.append((lab, lines))
            lab, lines = label(m.group(1)), []
            if m.group(2).strip():
                lines.append(line(m.group(2).strip()))
        elif raw.strip():
            lines.append(line(raw.strip()))
    if lines:
        out.append((lab, lines))
    return out
