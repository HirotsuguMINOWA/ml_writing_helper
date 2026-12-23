from __future__ import annotations

import base64
import os
import re
import shutil
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from ml_writing_helper.config import ConfigError, DocConvTaskConfig, ScormTaskConfig, parse_config
from ml_writing_helper.converter.doc_converter import DocConverter, normalize_input_patterns, rewrite_local_image_refs
from ml_writing_helper.converter.scorm12 import Scorm12Error, build_scorm12_package, parse_quiz
from ml_writing_helper.main import _parse_cli_args, _watch_config_from_cli
from ml_writing_helper.markdown_emphasis_checker import find_unclosed_markdown_emphasis
from ml_writing_helper.task_runner.doc_conv_runner import DocConvTask

needs_pandoc = pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc is not installed")


def test_normalize_input_patterns_glob() -> None:
    pats = normalize_input_patterns(["*_marp.md"])
    assert pats[0].fullmatch("a_marp.md")
    assert not pats[0].fullmatch("a.md")


def test_parse_config_doc_conv_defaults(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    config = parse_config({"mode": "doc_conv", "src": "docs"}, base_dir=tmp_path)
    task = config.tasks[0]
    assert isinstance(task, DocConvTaskConfig)
    assert task.dst == task.src == (tmp_path / "docs").resolve()
    assert task.formats == ("pdf",)
    assert task.engine == "auto"
    assert task.patterns == ("*.md",)


def test_parse_config_doc_conv_errors(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    with pytest.raises(ConfigError) as e:
        _ = parse_config(
            {"mode": "doc_conv", "src": "docs", "ext": ["pdf", "odt"], "engine": "word", "header": "missing.tex"},
            base_dir=tmp_path,
        )
    text = "\n".join(e.value.errors)
    assert "「ext」" in text and "「engine」" in text and "「header」" in text


def test_cli_doc_conv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "docs").mkdir()
    monkeypatch.chdir(tmp_path)
    args = _parse_cli_args(["watch", "--mode", "doc_conv", "--src", "docs", "--dst", "out",
                            "--ext", "pdf", "--ext", "html", "--engine", "pandoc"])
    task = _watch_config_from_cli(args).tasks[0]
    assert isinstance(task, DocConvTaskConfig)
    assert task.formats == ("pdf", "html")
    assert task.dst == (tmp_path / "out").resolve()


def test_markdown_emphasis_unclosed_check(tmp_path: Path) -> None:
    assert find_unclosed_markdown_emphasis("**closed** and __closed__") == []
    assert find_unclosed_markdown_emphasis("**unclosed\n__unclosed__") == [(1, "**")]


def test_cli_doc_conv_check_miss_bracket(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "docs").mkdir()
    monkeypatch.chdir(tmp_path)
    args = _parse_cli_args([
        "watch", "--mode", "doc_conv", "--src", "docs",
        "--check-miss-bracket",
    ])
    task = _watch_config_from_cli(args).tasks[0]
    assert isinstance(task, DocConvTaskConfig)
    assert task.check_miss_bracket is True


def test_parse_config_doc_conv_check_miss_bracket(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    task = parse_config(
        {"mode": "doc_conv", "src": "docs", "check_miss_brancket": True},
        base_dir=tmp_path,
    ).tasks[0]
    assert isinstance(task, DocConvTaskConfig)
    assert task.check_miss_bracket is True


def test_cli_doc_conv_multiple_dst(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "docs").mkdir()
    monkeypatch.chdir(tmp_path)
    args = _parse_cli_args([
        "watch", "--mode", "doc_conv", "--src", "docs",
        "--dst", "out1", "--dst", "out2", "--ext", "pdf",
    ])
    task = _watch_config_from_cli(args).tasks[0]
    assert isinstance(task, DocConvTaskConfig)
    assert task.destination_dirs() == (
        (tmp_path / "out1").resolve(),
        (tmp_path / "out2").resolve(),
    )


def test_parse_config_doc_conv_multiple_dst(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    task = parse_config(
        {"mode": "doc_conv", "src": "docs", "dst": ["out1", "out2"], "ext": ["pdf", "html"]},
        base_dir=tmp_path,
    ).tasks[0]
    assert isinstance(task, DocConvTaskConfig)
    assert task.destination_dirs() == (
        (tmp_path / "out1").resolve(),
        (tmp_path / "out2").resolve(),
    )


def test_cli_doc_conv_only_options(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "fig_src").mkdir()
    monkeypatch.chdir(tmp_path)
    args = _parse_cli_args(["watch", "--mode", "img_conv", "--engine", "pandoc"])
    with pytest.raises(ConfigError):
        _ = _watch_config_from_cli(args)


def test_scorm12_package_and_cli(tmp_path: Path) -> None:
    source = tmp_path / "quiz.md"
    output = tmp_path / "out" / "quiz.zip"
    source.write_text(
        "# Python 基礎\n\n## 変数とは？\n値を **保存** する仕組みです。\n"
        "- [ ] A. 関数\n- [x] B. 名前付きの領域\n\n"
        "## 型とは？\nデータの種類です。\n- [x] A. データの種類\n- [ ] B. ファイル\n",
        encoding="utf-8",
    )
    from ml_writing_helper.main import main

    assert main(["--mode", "scorm", "--src", str(source), "--dst", str(output)]) == 0
    with zipfile.ZipFile(output) as package:
        assert package.namelist() == ["imsmanifest.xml", "index.html"]
        manifest = ET.fromstring(package.read("imsmanifest.xml"))
        page = package.read("index.html").decode("utf-8")
    assert manifest.find("{http://www.imsproject.org/xsd/imscp_rootv1p1p2}metadata/{http://www.imsproject.org/xsd/imscp_rootv1p1p2}schemaversion").text == "1.2"
    assert manifest.find(".//{http://www.imsproject.org/xsd/imscp_rootv1p1p2}resource").attrib[
        "{http://www.adlnet.org/xsd/adlcp_rootv1p2}scormtype"
    ] == "sco"
    assert "cmi.core.score.raw" in page
    assert "cmi.interactions." in page
    assert "padStart(4, '0')" in page
    assert "\\u003cstrong>保存\\u003c/strong>" in page


def test_parse_quiz_requires_one_correct_answer() -> None:
    with pytest.raises(Scorm12Error, match="正解は1つだけ"):
        parse_quiz("## 問題\n問い\n- [ ] A. いいえ\n- [ ] B. はい\n")


def test_parse_quiz_points_and_settings() -> None:
    quiz = parse_quiz(
        "---\npassing_score: 60\nshow_answers: false\n---\n# T\n\n"
        "## Q1 [3点]\n- [x] A. a\n- [ ] B. b\n\n"
        "## Q2 [2.5 pt]\n- [ ] A. a\n- [x] B. b\n\n"
        "## Q3\n- [x] A. a\n- [ ] B. b\n"
    )
    assert quiz["title"] == "T"
    assert quiz["passing_score"] == 60
    assert quiz["show_answers"] is False
    assert [(q["title"], q["points"]) for q in quiz["questions"]] == [("Q1", 3), ("Q2", 2.5), ("Q3", 1)]


def test_parse_quiz_defaults_and_errors() -> None:
    quiz = parse_quiz("## Q\n- [x] A. a\n- [ ] B. b\n")
    assert quiz["passing_score"] is None and quiz["show_answers"] is True
    with pytest.raises(Scorm12Error, match="合格点"):
        parse_quiz("---\npassing_score: 120\n---\n## Q\n- [x] A. a\n- [ ] B. b\n")
    with pytest.raises(Scorm12Error, match="閉じられていません"):
        parse_quiz("---\npassing_score: 60\n")
    with pytest.raises(Scorm12Error, match="--- で閉じて"):
        parse_quiz("---\npassing_score: 60\n## Q\n- [x] A. a\n- [ ] B. b\n")
    with pytest.raises(Scorm12Error, match="配点"):
        parse_quiz("## Q [0点]\n- [x] A. a\n- [ ] B. b\n")
    with pytest.raises(Scorm12Error, match="6行目"):
        parse_quiz("---\npassing_score: 60\n---\n## Q\n- [x] A. a\n- [x]B\n")


def test_scorm12_manifest_mastery_score(tmp_path: Path) -> None:
    source = tmp_path / "quiz.md"
    source.write_text("---\n合格点: 70\n---\n## Q\n- [x] A. a\n- [ ] B. b\n", encoding="utf-8")
    output = build_scorm12_package(source, tmp_path / "quiz.zip")
    with zipfile.ZipFile(output) as package:
        manifest = ET.fromstring(package.read("imsmanifest.xml"))
        page = package.read("index.html").decode("utf-8")
    mastery = manifest.find(".//{http://www.adlnet.org/xsd/adlcp_rootv1p2}masteryscore")
    assert mastery is not None and mastery.text == "70"
    for key in ("cmi.core.score.min", "cmi.core.score.max", "correct_responses.0.pattern", "cmi.suspend_data", "cmi.core.session_time"):
        assert key in page
    source.write_text("## Q\n- [x] A. a\n- [ ] B. b\n", encoding="utf-8")
    with zipfile.ZipFile(build_scorm12_package(source, tmp_path / "quiz2.zip")) as package:
        assert b"masteryscore" not in package.read("imsmanifest.xml")


def test_browser_html_keeps_mermaid_block(tmp_path: Path) -> None:
    conv = DocConverter(tmp_path, tmp_path, output_formats=["html"])
    html = conv.build_browser_html("# T\n\n```mermaid\ngraph TD; A-->B\n```\n</script>")
    assert "graph TD; A-->B" in html
    assert "<\\/script>" in html  # md 中の </script> で script タグが閉じないこと
    assert "escapeHtml(text)" in html


@pytest.mark.parametrize("engine", [
    "playwright",
    pytest.param("pandoc", marks=needs_pandoc),
    pytest.param("marp", marks=pytest.mark.skipif(shutil.which("marp") is None, reason="marp is not installed")),
])
def test_html_embeds_local_markdown_images(tmp_path: Path, engine: str) -> None:
    src = tmp_path / "src"
    src.mkdir()
    image = src / "image space.png"
    image_bytes = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/a2QAAAAASUVORK5CYII="
    )
    image.write_bytes(image_bytes)
    md = src / "document.md"
    md.write_text(
        '![alt](<image space.png> "title")\n\n![reference][Picture]\n\n'
        '[picture]: <image space.png> "reference title"\n',
        encoding="utf-8",
    )
    output = tmp_path / "out" / "document.html"
    conv = DocConverter(src, output.parent, output_formats=["html"], engine=engine)
    assert conv.convert(md)
    image.unlink()
    html = output.read_text(encoding="utf-8")
    embedded = re.findall(r"data:image/png;base64,([A-Za-z0-9+/=]+)", html)
    assert len(embedded) >= 2
    assert all(base64.b64decode(data) == image_bytes for data in embedded)


def test_html_embeds_raw_html_image_and_preserves_nonlocal_and_code(tmp_path: Path) -> None:
    image = tmp_path / "a&b.png"
    image.write_bytes(b"image bytes")
    md = tmp_path / "document.md"
    md.write_text(
        '<img src="a&amp;b.png">\n\n![remote](https://example.com/a.png)\n'
        '![missing](missing.png)\n`![code](a%26b.png)`\n',
        encoding="utf-8",
    )
    conv = DocConverter(tmp_path, tmp_path / "out", output_formats=["html"])
    assert conv.convert(md)
    html = (tmp_path / "out" / "document.html").read_text(encoding="utf-8")
    assert "data:image/png;base64,aW1hZ2UgYnl0ZXM=" in html
    assert "https://example.com/a.png" in html
    assert "missing.png" in html
    assert "![code](a%26b.png)" in html
    rewritten = rewrite_local_image_refs(md.read_text(encoding="utf-8"), tmp_path)
    assert "`![code](a%26b.png)`" in rewritten


def test_reference_images_keep_shared_links_and_code_unchanged(tmp_path: Path) -> None:
    (tmp_path / "image.png").write_bytes(b"image")
    source = (
        "![Full][pic] ![Pic][] ![pic] [link][pic]\n\n"
        "[pic]: image.png 'title'\n\n"
        "```\n![pic]\n[other]: image.png\n```\n"
        "![other]\n"
    )
    converted = rewrite_local_image_refs(source, tmp_path)
    assert converted.count("data:image/png;base64,aW1hZ2U=") == 3
    assert "[link][pic]" in converted
    assert "[pic]: image.png 'title'" in converted
    assert "```\n![pic]\n[other]: image.png\n```" in converted
    assert converted.endswith("![other]\n")


def test_plantuml_named_diagram_uses_pipe_svg(monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        assert kwargs["input"].startswith("@startuml fig_named")
        assert cmd == ["plantuml", "-pipe", "-tsvg"]
        return subprocess.CompletedProcess(cmd, 0, stdout='<svg data-test="ok"></svg>', stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    converted = DocConverter._replace_plantuml_with_svg(
        "```plantuml\n@startuml fig_named\nAlice -> Bob: hello\n@enduml\n```"
    )
    assert 'data-test="ok"' in converted
    assert calls == [["plantuml", "-pipe", "-tsvg"]]


def test_pandoc_html_engine_routes_diagrams_to_browser_html(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    md = tmp_path / "diagram.md"
    md.write_text("# T\n\n```mermaid\ngraph TD; A-->B\n```\n", encoding="utf-8")
    out = tmp_path / "diagram.html"
    conv = DocConverter(tmp_path, tmp_path, output_formats=["html"], engine="pandoc")

    calls: list[tuple[Path, Path]] = []
    monkeypatch.setattr(conv, "convert_to_html", lambda src, dst: calls.append((src, dst)) or True)
    assert conv._convert_one(md, out, "html")
    assert calls == [(md, out)]


def test_pandoc_pdf_engine_routes_diagrams_to_chrome(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    md = tmp_path / "diagram.md"
    md.write_text("# T\n\n```plantuml\n@startuml\nAlice -> Bob: hello\n@enduml\n```\n", encoding="utf-8")
    out = tmp_path / "diagram.pdf"
    conv = DocConverter(tmp_path, tmp_path, output_formats=["pdf"], engine="pandoc")

    import ml_writing_helper.converter.doc_converter as doc_converter
    monkeypatch.setattr(doc_converter, "playwright_available", lambda: False)
    calls: list[tuple[Path, Path]] = []
    monkeypatch.setattr(
        conv,
        "convert_diagrams_with_chrome",
        lambda src, dst: calls.append((src, dst)) or True,
    )
    assert conv._convert_one(md, out, "pdf")
    assert calls == [(md, out)]


@needs_pandoc
def test_runner_keeps_folder_structure_and_skips_up_to_date(tmp_path: Path) -> None:
    src, dst = tmp_path / "src", tmp_path / "src" / "out"
    (src / "sub").mkdir(parents=True)
    md = src / "sub" / "a.md"
    md.write_text("# Hello\n\ntext\n", encoding="utf-8")
    (src / "sub" / "img.png").write_bytes(b"png")
    (src / "skip.txt").write_text("x", encoding="utf-8")

    task = DocConvTask(src, dst, output_formats=["html"], engine="pandoc", copy_exts=["png"])
    task.run_all_target_files_in_target_dir()

    out = dst / "sub" / "a.html"
    assert out.exists() and "Hello" in out.read_text(encoding="utf-8")
    assert (dst / "sub" / "img.png").exists()
    assert not (dst / "skip.html").exists()

    # 出力が新しければ変換しない / 古ければ変換する
    os.utime(out, (md.stat().st_mtime + 100, md.stat().st_mtime + 100))
    out.write_text("old", encoding="utf-8")
    os.utime(out, (md.stat().st_mtime + 100, md.stat().st_mtime + 100))
    task.run(md)
    assert out.read_text(encoding="utf-8") == "old"
    os.utime(out, (md.stat().st_mtime - 100, md.stat().st_mtime - 100))
    task.run(md)
    assert "Hello" in out.read_text(encoding="utf-8")

    # dst（src の中）にあるファイルは入力として扱わない
    (dst / "sub" / "b.md").write_text("# B\n", encoding="utf-8")
    task.run_all_target_files_in_target_dir()
    assert not (dst / "out").exists()


@needs_pandoc
def test_docx_output(tmp_path: Path) -> None:
    md = tmp_path / "a.md"
    md.write_text("# Hello\n", encoding="utf-8")
    assert DocConverter(tmp_path, tmp_path, output_formats=["docx"]).convert(md)
    assert (tmp_path / "a.docx").stat().st_size > 0


@needs_pandoc
def test_epub_output_from_md_and_html(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("# 見出し\n\n本文です。\n", encoding="utf-8")
    (tmp_path / "b.html").write_text("<h1>HTML</h1><p>本文</p>", encoding="utf-8")
    conv = DocConverter(tmp_path, tmp_path / "out", output_formats=["epub"], input_patterns=["*.md", "*.html"])
    assert conv.convert(tmp_path / "a.md")
    assert conv.convert(tmp_path / "b.html")
    for name in ("a.epub", "b.epub"):
        with zipfile.ZipFile(tmp_path / "out" / name) as z:
            assert z.read("mimetype") == b"application/epub+zip"


@needs_pandoc
def test_epub_renders_math_as_mathml(tmp_path: Path) -> None:
    (tmp_path / "m.md").write_text(
        "式 \\(a+b\\) と\n\n\\[\\sum_{i=1}^n i\\]\n\n$x^2$ と $5 の金額\n\n$\\mathop{\\rm arg\\,min}$\n", encoding="utf-8"
    )
    conv = DocConverter(tmp_path, tmp_path / "out", output_formats=["epub"])
    assert conv.convert(tmp_path / "m.md")
    with zipfile.ZipFile(tmp_path / "out" / "m.epub") as z:
        body = "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".xhtml"))
    assert body.count("<math ") == 4
    assert "\\(" not in body and "\\[" not in body and "\\rm" not in body


_QUIZ_MD = "# Q\n\n## 問1\n問い\n- [x] A. はい\n- [ ] B. いいえ\n"


def test_scorm_mode_dir_defaults_and_rebuild(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from ml_writing_helper.task_runner.scorm_runner import ScormTask

    quiz_dir = tmp_path / "quiz"
    quiz_dir.mkdir()
    md = quiz_dir / "q1.md"
    md.write_text(_QUIZ_MD, encoding="utf-8")
    (quiz_dir / "notes.txt").write_text("x", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    task = _watch_config_from_cli(_parse_cli_args(["--mode", "scorm", "--src", "quiz", "--dst", "out"])).tasks[0]
    assert isinstance(task, ScormTaskConfig)
    assert task.patterns == ("*.md",) and task.dst == (tmp_path / "out").resolve()

    runner = ScormTask(task.src, task.dst, patterns=task.patterns)
    runner.run_all_target_files_in_target_dir()
    out = task.dst / "q1_scorm12.zip"
    assert out.exists() and sorted(p.name for p in task.dst.iterdir()) == ["q1_scorm12.zip"]
    # monitoring: a newer source is rebuilt
    old = out.stat().st_mtime
    os.utime(md, (old + 5, old + 5))
    runner.run(md)
    assert out.stat().st_mtime > old


def test_scorm_mode_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "quiz").mkdir()
    monkeypatch.chdir(tmp_path)
    for argv in (
            ["--mode", "scorm", "--src", "quiz", "--dst", "a.zip"],
            ["--mode", "scorm", "--src", "missing.md"],
            ["--mode", "scorm", "--ext", "pdf"],
            ["--mode", "copy", "--src", "quiz", "--dst", "b", "--pattern", "*.md"],
    ):
        with pytest.raises(ConfigError):
            _ = _watch_config_from_cli(_parse_cli_args(argv))


def test_parse_config_scorm(tmp_path: Path) -> None:
    (tmp_path / "q.md").write_text(_QUIZ_MD, encoding="utf-8")
    task = parse_config({"mode": "scorm", "src": "q.md"}, base_dir=tmp_path).tasks[0]
    assert isinstance(task, ScormTaskConfig)
    assert task.dst == tmp_path.resolve()
