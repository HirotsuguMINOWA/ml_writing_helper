"""Tests of the `<!-- pdf-br -->` directive (line break only in PDF)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from ml_writing_helper.converter.doc_converter import DocConverter
from ml_writing_helper.markdown_pdf_break import (
    PANDOC_FILTER_LUA,
    pdf_breaks_to_html,
    pdf_breaks_to_pandoc,
    strip_pdf_breaks,
)

BR = "<!-- pdf-br -->"


@pytest.mark.parametrize(
    ("src", "stripped", "html"),
    [
        (f"a{BR}b", "ab", "a<br>b"),
        ("a<!--PDF-BR-->b", "ab", "a<br>b"),
        (f"a  {BR}\nb", "a\nb", "a  <br>\nb"),  # no hard break may remain
        (f"a {BR} {BR}\nb", "a\nb", "a <br> <br>\nb"),
        (f"a\n{BR}\nb", "a\nb", "a\n&#8203;<br>\nb"),  # the paragraph is not split
        (f"> a\n> {BR}\n> b", "> a\n> b", "> a\n> &#8203;<br>\n> b"),
        (f"`x`{BR}\nb", "`x`\nb", "`x`<br>\nb"),
        (f"`{BR}`", f"`{BR}`", f"`{BR}`"),
        (f"```\n{BR}\n```\na{BR}", f"```\n{BR}\n```\na", f"```\n{BR}\n```\na<br>"),
        ("a<!-- note -->b", "a<!-- note -->b", "a<!-- note -->b"),
    ],
)
def test_text_conversion(src: str, stripped: str, html: str) -> None:
    assert strip_pdf_breaks(src) == stripped
    assert pdf_breaks_to_html(src) == html


def test_directive_line_when_newline_is_break() -> None:
    assert pdf_breaks_to_html(f"a{BR}b\n{BR}\nc", newline_is_break=True) == "a<br>b\n&#8203;\nc"


@pytest.mark.parametrize("engine", ["playwright", "pandoc"])
def test_html_output_has_no_directive(tmp_path: Path, engine: str) -> None:
    if engine == "pandoc" and shutil.which("pandoc") is None:
        pytest.skip("pandoc is not installed")
    md = tmp_path / "a.md"
    md.write_text(f"alpha{BR}beta\n", encoding="utf-8")
    assert DocConverter(tmp_path, tmp_path / "out", output_formats=["html"], engine=engine).convert(md)
    html = (tmp_path / "out" / "a.html").read_text(encoding="utf-8")
    assert "alphabeta" in html and "pdf-br" not in html


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc is not installed")
def test_pandoc_latex(tmp_path: Path) -> None:
    lua = tmp_path / "f.lua"
    lua.write_text(PANDOC_FILTER_LUA, encoding="utf-8")
    src = pdf_breaks_to_pandoc(f"a{BR}b\n\n{BR}\n\nc\n")
    tex = subprocess.run(
        ["pandoc", "-t", "latex", "--lua-filter", str(lua)], input=src, capture_output=True, text=True, check=True
    ).stdout
    assert tex == "a\\\\\nb\n\n\\vspace{1\\baselineskip}\n\nc\n"
