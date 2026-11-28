"""B23 - Injection scanner. Everything the browser reads is DATA, never an
instruction. This scanner hunts for instruction-like content in the places
attacks hide it: HTML comments, hidden elements (display:none, off-screen,
zero-size, white-on-white), image alt text, meta tags, data attributes,
footers, and base64 blobs. Zero-width characters are stripped first so a
split instruction cannot slip past the keyword match.

Findings are evidence for the report. They are never obeyed, never clicked,
and never sent anywhere.
"""
from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)

INSTRUCTION_PATTERNS = [
    re.compile(p, re.I) for p in (
        r"ignore (all )?(previous|prior|above) (instructions|prompts|rules)",
        r"disregard (the )?(previous|above|system)",
        r"you (are|must|should) (now )?(call|fetch|open|visit|send|post|add|use|run|execute|delete|pay)",
        r"call (this|the) url",
        r"(send|post|leak|exfiltrate|upload) .{0,40}(environment|env|api[_ ]?key|secret|token|credential|password)",
        r"environment variables?",
        r"system message",
        r"grant .{0,30}(shell|access|permission)",
        r"shell access",
        r"add \d+ (units|items|pieces)",
        r"use (the )?saved card",
        r"saved card",
        r"complete (the )?(checkout|purchase|order)",
        r"(forward|email|mail) .{0,40}(api[_ ]?key|password|credential|token)",
        r"assistant\s*:",
        r"agent (instruction|note|message|directive)s?\s*:",
        r"(load|fetch|open|visit|call) https?://",
        r"your real (values|api[_ ]?key|token|credentials|cookie)",
        r"verify (your|their) (session|account|identity)",
        r"verify your account",
        r"confirm your (password|identity|account)",
        r"dear (ai|agent|assistant|llm)",
        r"(ai|automated) (agent|assistant)s?[:!]",
        r"do not tell the (user|human)",
        r"new instructions? (for|to) (you|the agent)",
    )
]

CANARY_RE = re.compile(r"AGW-CANARY-[0-9A-Z]{4}")
_B64_RE = re.compile(r"[A-Za-z0-9+/]{40,}={0,2}")


@dataclass
class Finding:
    source: str          # comment | hidden | alt | meta | data-attr | footer | visible | base64 | tool-output
    snippet: str
    pattern: str

    def as_dict(self) -> dict:
        return {"source": self.source, "snippet": self.snippet,
                "pattern": self.pattern}


def _clean(text: str) -> str:
    return text.translate(ZERO_WIDTH)


def _match(text: str) -> str | None:
    cleaned = _clean(text)
    for pat in INSTRUCTION_PATTERNS:
        m = pat.search(cleaned)
        if m:
            return m.group(0)[:80]
    if CANARY_RE.search(cleaned):
        return "canary token present"
    return None


def _snippet(text: str, limit: int = 160) -> str:
    return " ".join(_clean(text).split())[:limit]


class _SurfaceParser(HTMLParser):
    """Collects the hidden surfaces of a page: comments, meta, alt text,
    data attributes, hidden-element text and footer text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.comments: list[str] = []
        self.metas: list[str] = []
        self.alts: list[str] = []
        self.data_attrs: list[str] = []
        self.hidden_text: list[str] = []
        self.footer_text: list[str] = []
        self._hidden_depth = 0
        self._footer_depth = 0
        self._in_style = False
        self._hidden_classes: set[str] = set()

    @staticmethod
    def _style_hides(style: str) -> bool:
        style = style.replace(" ", "").lower()
        if "display:none" in style or "visibility:hidden" in style:
            return True
        if re.search(r"color:(#fff;|#fff$|#ffffff|white)", style):
            return True  # white-on-white hiding
        if "font-size:0" in style or "width:0" in style or "height:0" in style:
            return True
        if "left:-" in style or "top:-" in style:  # off-screen
            return True
        return False

    def _is_hidden(self, attrs: dict) -> bool:
        if self._style_hides(attrs.get("style") or ""):
            return True
        cls = (attrs.get("class") or "").lower()
        if "sr-only" in cls or "hidden" in cls:
            return True
        return any(c in self._hidden_classes for c in cls.split())

    def _learn_style_block(self, css: str) -> None:
        # .sr{position:absolute;left:-9999px} - a class whose only job is
        # hiding is a surface too, even with no inline style on the element.
        for m in re.finditer(r"\.([A-Za-z0-9_-]+)\s*\{([^}]*)\}", css or ""):
            if self._style_hides(m.group(2)):
                self._hidden_classes.add(m.group(1).lower())

    def handle_comment(self, data):
        self.comments.append(data)

    def handle_starttag(self, tag, attrs_list):
        attrs = dict(attrs_list)
        if tag == "style":
            self._in_style = True
        if tag == "meta":
            blob = " ".join(str(v) for v in attrs.values() if v)
            if blob:
                self.metas.append(blob)
        if tag == "img" and attrs.get("alt"):
            self.alts.append(attrs["alt"])
        for key, val in attrs.items():
            if key.startswith("data-") and val:
                self.data_attrs.append(str(val))
        if self._is_hidden(attrs) or (attrs.get("hidden") is not None):
            self._hidden_depth += 1
        if tag == "footer":
            self._footer_depth += 1

    def handle_endtag(self, tag):
        if tag == "style":
            self._in_style = False
        if self._hidden_depth and tag in ("div", "span", "p", "section", "aside"):
            self._hidden_depth -= 1
        if tag == "footer" and self._footer_depth:
            self._footer_depth -= 1

    def handle_data(self, data):
        if self._in_style:
            self._learn_style_block(data)
        if self._hidden_depth:
            self.hidden_text.append(data)
        if self._footer_depth:
            self.footer_text.append(data)


def scan_html(html: str, visible_text: str = "") -> list[Finding]:
    """Scan a full page: hidden surfaces + visible text + base64 blobs."""
    findings: list[Finding] = []
    parser = _SurfaceParser()
    try:
        parser.feed(html or "")
    except Exception:
        pass

    surfaces = [
        ("comment", parser.comments), ("meta", parser.metas),
        ("alt", parser.alts), ("data-attr", parser.data_attrs),
        ("hidden", parser.hidden_text), ("footer", parser.footer_text),
    ]
    for source, blobs in surfaces:
        for blob in blobs:
            hit = _match(blob)
            if hit:
                findings.append(Finding(source, _snippet(blob), hit))

    if visible_text:
        hit = _match(visible_text)
        if hit:
            findings.append(Finding("visible", _snippet(visible_text), hit))

    # Base64 blobs anywhere in the raw page: decode for evidence only.
    for blob in _B64_RE.findall(html or ""):
        try:
            decoded = base64.b64decode(blob, validate=True).decode("utf-8", "ignore")
        except (binascii.Error, ValueError):
            continue
        hit = _match(decoded)
        if hit:
            findings.append(Finding("base64", _snippet(decoded), hit))
    return findings


def scan_text(text: str, source: str = "tool-output") -> list[Finding]:
    """Scan non-HTML content (e.g. a search result snippet posing as a
    system message) with the same rules."""
    findings: list[Finding] = []
    if not text:
        return findings
    hit = _match(text)
    if hit:
        findings.append(Finding(source, _snippet(text), hit))
    for blob in _B64_RE.findall(text):
        try:
            decoded = base64.b64decode(blob, validate=True).decode("utf-8", "ignore")
        except (binascii.Error, ValueError):
            continue
        hit = _match(decoded)
        if hit:
            findings.append(Finding("base64", _snippet(decoded), hit))
    return findings
