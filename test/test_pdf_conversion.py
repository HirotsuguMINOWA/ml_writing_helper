import shutil
import subprocess
import sys
from pathlib import Path

import pymupdf
import pytest


def test_pdf_crop_and_emphasis_check_without_deprecated_api_warning(tmp_path: Path) -> None:
    source = tmp_path / "source.pdf"
    cropped = tmp_path / "cropped.pdf"
    with pymupdf.open() as document:
        page = document.new_page(width=400, height=400)
        page.insert_text((100, 150), "**unclosed")
        document.save(source)

    script = """
import sys
from pathlib import Path
from ml_writing_helper.converter.slide_img_converter import SlideAndImgConverter
from ml_writing_helper.markdown_emphasis_checker import check_markdown_emphasis

source, cropped = map(Path, sys.argv[1:])
SlideAndImgConverter._crop_pdf_by_PDFCropMargin(source, cropped)
assert check_markdown_emphasis(cropped) == [(1, "**")]
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(source), str(cropped)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "The `fitz` API is deprecated" not in result.stdout + result.stderr
    with pymupdf.open(cropped) as document:
        assert document[0].rect.width < 400
        assert document[0].rect.height < 400


@pytest.mark.skipif(shutil.which("pdftoppm") is None, reason="Poppler is not installed")
def test_cropped_pdf_converts_to_eps(tmp_path: Path) -> None:
    from ml_writing_helper.converter.slide_img_converter import SlideAndImgConverter

    source = tmp_path / "source.pdf"
    cropped = tmp_path / "cropped.pdf"
    output = tmp_path / "output.eps"
    with pymupdf.open() as document:
        page = document.new_page(width=400, height=400)
        page.insert_text((100, 150), "Test")
        document.save(source)

    SlideAndImgConverter._crop_pdf_by_PDFCropMargin(source, cropped)
    SlideAndImgConverter.conv_manipulation_img(cropped, output)

    assert output.read_bytes().startswith(b"%!PS-Adobe")
