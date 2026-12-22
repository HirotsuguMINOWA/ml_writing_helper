from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from ml_writing_helper.config import DocConvTaskConfig, parse_config
from ml_writing_helper.converter.doc_converter import DocConverter
from ml_writing_helper.main import _parse_cli_args, _watch_config_from_cli
from ml_writing_helper.markdown_decoration_fixer import find_leftover_emphasis, pad_markdown_emphasis

needs_pandoc = pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc is not installed")


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("**「強調」**です", "**「強調」** です"),
        ("これは__強調__です", "これは __強調__ です"),
        ("前の文**「強調」**後", "前の文 **「強調」** 後"),
    ],
)
def test_pad_spans_that_are_not_emphasis(src: str, expected: str) -> None:
    assert pad_markdown_emphasis(src) == (expected, 1)


@pytest.mark.parametrize(
    "src",
    ["これは**強調**です", "a **ok** b", "`**「x」**です`", "```\n**「a」**b\n```\n", "---\nt: a__b__c\n---\n"],
)
def test_pad_keeps_valid_emphasis_and_code(src: str) -> None:
    assert pad_markdown_emphasis(src) == (src, 0)


def test_pad_uses_leftovers_from_output() -> None:
    leftovers = find_leftover_emphasis("前**「強調」**\nです __a\nb__")
    assert leftovers == {("**", "「強調」"), ("__", "ab")}
    # only spans left in the output are padded, even if CommonMark would reject others
    src = "前**「強調」**です。__a b__と**「別」**です"
    assert pad_markdown_emphasis(src, leftovers) == ("前 **「強調」** です。 __a b__ と**「別」**です", 2)
    assert pad_markdown_emphasis("x**強調**y __強調__ z", {("__", "強調")}) == ("x**強調**y __強調__ z", 0)


def test_cli_no_autol_fix_decoration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "docs").mkdir()
    monkeypatch.chdir(tmp_path)
    default = _watch_config_from_cli(_parse_cli_args(["--mode", "doc_conv", "--src", "docs"])).tasks[0]
    assert isinstance(default, DocConvTaskConfig) and default.auto_fix_decoration is True
    for flag in ("--no-autol-fix-decoration", "--no-auto-fix-decoration"):
        args = _parse_cli_args(["--mode", "doc_conv", "--src", "docs", flag])
        task = _watch_config_from_cli(args).tasks[0]
        assert isinstance(task, DocConvTaskConfig) and task.auto_fix_decoration is False


def test_parse_config_auto_fix_decoration(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    task = parse_config({"mode": "doc_conv", "src": "docs", "auto_fix_decoration": False}, base_dir=tmp_path).tasks[0]
    assert isinstance(task, DocConvTaskConfig) and task.auto_fix_decoration is False


def test_browser_html_is_fixed(tmp_path: Path) -> None:
    md = tmp_path / "a.md"
    md.write_text("**「強調」**です\n", encoding="utf-8")
    assert DocConverter(tmp_path, tmp_path / "out", output_formats=["html"], engine="playwright").convert(md)
    html = (tmp_path / "out" / "a.html").read_text(encoding="utf-8")
    assert json.dumps("**「強調」** です\n")[1:-1] in html
    assert md.read_text(encoding="utf-8") == "**「強調」**です\n"  # source is never changed


@needs_pandoc
@pytest.mark.parametrize("auto_fix", [True, False])
def test_docx_leftover_is_fixed(tmp_path: Path, auto_fix: bool) -> None:
    md = tmp_path / "a.md"
    md.write_text("これは__強調__です\n", encoding="utf-8")
    conv = DocConverter(tmp_path, tmp_path, output_formats=["docx"], auto_fix_decoration=auto_fix)
    assert conv.convert(md)
    with zipfile.ZipFile(tmp_path / "a.docx") as z:
        xml = z.read("word/document.xml").decode("utf-8")
    assert ("__" in xml) is (not auto_fix)
