"""Pad Markdown ** / __ emphasis with half-width spaces when a converter leaves it as literal text.

CommonMark (marked.js) and pandoc do not treat ``**...**`` as emphasis when the delimiter touches
punctuation on the inside and a letter on the outside (e.g. ``**「強調」**です``), and ``__...__`` is
never emphasis inside a word (e.g. ``これは__強調__です``). Writing `` **〜** `` / `` __〜__ `` with
spaces on both sides makes both delimiters valid, so the emphasis is rendered.
"""

import re
import unicodedata
from typing import Final

_MARKERS: Final[tuple[str, ...]] = ("**", "__")
# Opening delimiter, inner text, closing delimiter. The delimiter must not be part of a longer run (*** / ___).
_SPAN_RES: Final[dict[str, re.Pattern[str]]] = {
    m: re.compile(rf"(?<![\\{m[0]}]){re.escape(m)}(?!{re.escape(m[0])})(?=\S)(.+?)(?<=\S)(?<![\\{m[0]}]){re.escape(m)}(?!{re.escape(m[0])})")
    for m in _MARKERS
}
# Parts of a line whose ** / __ are not emphasis: inline code, inline math, HTML tags / autolinks, bare URLs.
_PROTECTED_RE: Final[re.Pattern[str]] = re.compile(r"(`+)[^`]*?\1|\$[^$\n]+\$|<[^<>\n]+>|https?://[^\s)>\]]+")
_FENCE_RE: Final[re.Pattern[str]] = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_PLACEHOLDER_RE: Final[re.Pattern[str]] = re.compile("\ue000(\\d+)\ue001")
_LINK_RE: Final[re.Pattern[str]] = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_LEFTOVER_RES: Final[dict[str, re.Pattern[str]]] = {
    "**": re.compile(r"(?<!\*)\*\*(?!\*)(.+?)(?<!\*)\*\*(?!\*)"),
    "__": re.compile(r"(?<!_)__(?!_)(.+?)(?<!_)__(?!_)"),
}


def _normalize(text: str) -> str:
    """Key used to match a source span with text that remained in an output (markup and spaces removed)."""
    text = _LINK_RE.sub(r"\1", text)
    return re.sub(r"[\s`*_$\\]", "", text)


def find_leftover_emphasis(output_text: str) -> set[tuple[str, str]]:
    """Return (marker, normalized inner text) of every ``**...**`` / ``__...__`` that remains in an output's text."""
    # PDF text breaks lines where the page wraps them; Japanese text has no spaces to lose.
    joined = output_text.replace("\r", "").replace("\n", "")
    leftovers: set[tuple[str, str]] = set()
    for marker, pattern in _LEFTOVER_RES.items():
        for m in pattern.finditer(joined):
            key = _normalize(m.group(1))
            if key:
                leftovers.add((marker, key))
    return leftovers


def _is_space(c: str | None) -> bool:
    return c is None or c.isspace()


def _is_punct(c: str | None) -> bool:
    return c is not None and unicodedata.category(c)[0] in "PS"


def _left_flanking(before: str | None, after: str | None) -> bool:
    return not _is_space(after) and (not _is_punct(after) or _is_space(before) or _is_punct(before))


def _right_flanking(before: str | None, after: str | None) -> bool:
    return not _is_space(before) and (not _is_punct(before) or _is_space(after) or _is_punct(after))


def _can_open(marker: str, before: str | None, after: str | None) -> bool:
    if not _left_flanking(before, after):
        return False
    return marker == "**" or not _right_flanking(before, after) or _is_punct(before)


def _can_close(marker: str, before: str | None, after: str | None) -> bool:
    if not _right_flanking(before, after):
        return False
    return marker == "**" or not _left_flanking(before, after) or _is_punct(after)


def _pad_line(line: str, leftovers: set[tuple[str, str]] | None) -> tuple[str, int]:
    protected: list[str] = []

    def protect(m: re.Match[str]) -> str:
        protected.append(m.group(0))
        return f"\ue000{len(protected) - 1}\ue001"

    def restore(text: str) -> str:
        return _PLACEHOLDER_RE.sub(lambda m: protected[int(m.group(1))], text)

    work = _PROTECTED_RE.sub(protect, line)
    count = 0
    for marker, pattern in _SPAN_RES.items():
        out: list[str] = []
        pos = 0
        for m in pattern.finditer(work):
            start, end = m.start(), m.end()
            inner = m.group(1)
            before = work[start - 1] if start > 0 else None
            after = work[end] if end < len(work) else None
            if leftovers is None:
                needs_fix = not (_can_open(marker, before, inner[0]) and _can_close(marker, inner[-1], after))
            else:
                needs_fix = (marker, _normalize(restore(inner))) in leftovers
            if not needs_fix:
                continue
            pad_before = not _is_space(before)
            pad_after = not _is_space(after)
            if not (pad_before or pad_after):
                continue
            out.append(work[pos:start])
            out.append(f"{' ' if pad_before else ''}{m.group(0)}{' ' if pad_after else ''}")
            pos = end
            count += 1
        out.append(work[pos:])
        work = "".join(out)
    return restore(work), count


def pad_markdown_emphasis(markdown_text: str, leftovers: set[tuple[str, str]] | None = None) -> tuple[str, int]:
    """Insert half-width spaces around ``**...**`` / ``__...__`` that a Markdown renderer would leave as text.

    With ``leftovers`` (found in a converted output by :func:`find_leftover_emphasis`), only the spans whose
    marker and inner text appear there are padded. Without it, the spans whose delimiters cannot open/close
    emphasis under CommonMark rules (as marked.js renders them) are padded.
    Code blocks, inline code, math, HTML tags, URLs and YAML front matter are left untouched.
    Returns the new text and the number of padded spans.
    """
    lines = markdown_text.splitlines(keepends=True)
    total = 0
    fence: str | None = None
    in_front_matter = bool(lines) and lines[0].strip() == "---"
    for i, line in enumerate(lines):
        if in_front_matter:
            if i > 0 and line.strip() in ("---", "..."):
                in_front_matter = False
            continue
        m = _FENCE_RE.match(line)
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line.strip()[len(m.group(1)):]:
                fence = None
            continue
        if m:
            fence = m.group(1)
            continue
        if line.startswith(("    ", "\t")) and (i == 0 or not lines[i - 1].strip()):
            continue  # indented code block
        if "**" not in line and "__" not in line:
            continue
        body = line.rstrip("\r\n")
        new_body, n = _pad_line(body, leftovers)
        if n:
            lines[i] = new_body + line[len(body):]
            total += n
    return "".join(lines), total
