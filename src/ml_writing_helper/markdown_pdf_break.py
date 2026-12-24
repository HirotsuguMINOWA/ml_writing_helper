"""`<!-- pdf-br -->` directive: a line break that takes effect only in PDF output.

The directive is an HTML comment, so ordinary Markdown viewers do not show it either.
Directives inside fenced code blocks and inline code are left as they are.
"""

import re
from typing import Final

_DIRECTIVE: Final[str] = r"<!--[ \t]*pdf-br[ \t]*-->"
_DIRECTIVE_RE: Final[re.Pattern[str]] = re.compile(_DIRECTIVE, re.IGNORECASE)
_RUN: Final[str] = rf"{_DIRECTIVE}(?:[ \t]*{_DIRECTIVE})*"
_SCAN_RE: Final[re.Pattern[str]] = re.compile(
    r"(?P<code>^ {0,3}(?P<fence>`{3,}|~{3,}).*?(?:^ {0,3}(?P=fence)[`~]*[ \t]*$|\Z)"
    r"|(?P<tick>(?<!`)`+(?!`))[^\n]*?(?<!`)(?P=tick)(?!`))"
    rf"|(?P<line>^[ \t]*(?:>[ \t]*)*{_RUN}[ \t]*(?:\r?\n|\Z))"  # a line with nothing but directives
    rf"|(?P<tail>[ \t]+{_RUN}(?=[ \t]*\r?$))"
    rf"|{_RUN}",
    re.IGNORECASE | re.MULTILINE | re.DOTALL,
)

# pandoc drops <br> in LaTeX output, so a raw inline of a private format is turned into LineBreak by a Lua filter.
_PANDOC_MARK: Final[str] = "`br`{=mlwh-pdf-br}"
PANDOC_FILTER_LUA: Final[str] = r"""
local function is_break(el)
  return el.t == 'RawInline' and el.format == 'mlwh-pdf-br'
end
local function blank_lines(el)
  local count = 0
  for _, inline in ipairs(el.content) do
    if is_break(inline) then
      count = count + 1
    elseif inline.t ~= 'Space' and inline.t ~= 'SoftBreak' then
      return nil
    end
  end
  if count > 0 then
    return pandoc.RawBlock('latex', '\\vspace{' .. count .. '\\baselineskip}')
  end
end
return {
  { Para = blank_lines },
  { RawInline = function(el) if is_break(el) then return pandoc.LineBreak() end end },
}
"""


def strip_pdf_breaks(markdown_text: str) -> str:
    """Remove the directives (for HTML / DOCX / EPUB) without splitting paragraphs or adding hard breaks."""
    return _SCAN_RE.sub(lambda m: m.group(0) if m.group("code") else "", markdown_text)


def pdf_breaks_to_html(markdown_text: str, newline_is_break: bool = False) -> str:
    """Replace the directives with <br> (for PDF printed by a browser: playwright / Chrome / marp / slidev).

    Set newline_is_break for a renderer that already shows every newline as a line break (Marp).
    """

    def replace(m: re.Match[str]) -> str:
        if m.group("code"):
            return m.group(0)
        text = _DIRECTIVE_RE.sub("<br>", m.group(0))
        # A line with only <br> would start an HTML block and stop Markdown on the following lines.
        first = "&#8203;" if newline_is_break else "&#8203;<br>"
        return text.replace("<br>", first, 1) if m.group("line") else text

    return _SCAN_RE.sub(replace, markdown_text)


def pdf_breaks_to_pandoc(markdown_text: str) -> str:
    """Replace the directives with the mark that PANDOC_FILTER_LUA converts to a line break."""
    return _SCAN_RE.sub(
        lambda m: m.group(0) if m.group("code") else _DIRECTIVE_RE.sub(_PANDOC_MARK, m.group(0)), markdown_text
    )
