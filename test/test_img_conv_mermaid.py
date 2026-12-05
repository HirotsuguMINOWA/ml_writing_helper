"""Mermaid image conversion and source discovery."""
import time
from pathlib import Path
from subprocess import CompletedProcess

import pytest
from PIL import Image, ImageDraw
from watchdog.events import FileCreatedEvent, FileMovedEvent
from watchdog.observers.polling import PollingObserver

from ml_writing_helper.config import ConfigError, ImgConvTaskConfig, parse_config
from ml_writing_helper.converter.slide_img_converter import SlideAndImgConverter
from ml_writing_helper.main import _parse_cli_args, _watch_config_from_cli, main
from ml_writing_helper.task_runner.img_conv_runner import ImgConvTaskStruct


@pytest.fixture
def fake_tools(monkeypatch: pytest.MonkeyPatch):
    calls = []

    def which(name: str) -> str | None:
        return f"/tools/{name}" if name in ("mmdc", "pdftops") else None

    def run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[0].endswith("mmdc"):
            output = Path(cmd[cmd.index("-o") + 1])
            if output.suffix == ".png":
                image = Image.new("RGB", (20, 20), "white")
                ImageDraw.Draw(image).rectangle((5, 5, 14, 14), fill="black")
                image.save(output)
            else:
                output.write_bytes(b"rendered")
        else:
            Path(cmd[-1]).write_bytes(b"%!PS-Adobe-3.0 EPSF-3.0\n")
        return CompletedProcess(cmd, 0, stdout="Rendering complete", stderr="")

    monkeypatch.setattr("ml_writing_helper.converter.slide_img_converter.shutil.which", which)
    monkeypatch.setattr("ml_writing_helper.converter.slide_img_converter.subprocess.run", run)
    return calls


def test_discovery_and_vector_eps(tmp_path: Path, fake_tools) -> None:
    src = tmp_path / "source folder"
    dst = tmp_path / "output folder"
    (src / "nested").mkdir(parents=True)
    dst.mkdir()
    (src / "a.mermaid").write_text("graph TD\n A-->B", encoding="utf-8")
    (src / "nested" / "b.mmd").write_text("graph TD\n A-->B", encoding="utf-8")
    (src / "c_mermaid.md").write_text("```mermaid\ngraph TD\n A-->B\n```\n", encoding="utf-8")
    (src / "ignored.md").write_text("# Not a diagram", encoding="utf-8")

    runner = ImgConvTaskStruct(src_dir_path=src, dst_dir_path=dst, dst_suffix="eps")
    runner.run_all_target_files_in_target_dir()
    for relative in ("a.eps", "nested/b.eps", "c_mermaid.eps"):
        assert (dst / relative).read_bytes().startswith(b"%!PS-Adobe")
    assert not (dst / "ignored.eps").exists()
    assert len(fake_tools) == 6
    assert all("-eps" in call for call in fake_tools if call[0].endswith("pdftops"))
    assert all(Path(call[call.index("-o") + 1]).suffix == ".pdf"
               for call in fake_tools if call[0].endswith("mmdc"))


def test_cli_single_file_conversion(tmp_path: Path, fake_tools) -> None:
    src = tmp_path / "source folder"
    src.mkdir()
    (src / "target.mermaid").write_text("graph TD\n A-->B", encoding="utf-8")
    (src / "other.mermaid").write_text("graph TD\n C-->D", encoding="utf-8")
    dst = tmp_path / "output folder"

    assert main(["--mode", "img_conv", "--root", str(tmp_path), "--src", "source folder/target.mermaid",
                 "--dst", "output folder", "--ext", ".png"]) == 0
    assert (dst / "target.png").is_file()
    assert not (dst / "other.png").exists()
    assert len(fake_tools) == 1


@pytest.mark.parametrize("source_is_file", [True, False])
def test_cli_multiple_formats(tmp_path: Path, fake_tools, source_is_file: bool) -> None:
    src = tmp_path / "source"
    (src / "nested").mkdir(parents=True)
    target = src / "nested" / "diagram.mmd"
    target.write_text("graph TD\n A-->B", encoding="utf-8")
    dst = tmp_path / "out"
    source_arg = target if source_is_file else src

    assert main(["--mode", "img_conv", "--src", str(source_arg), "--dst", str(dst),
                 "--ext", ".png", "--ext", ".eps", "--ext", "png"]) == 0
    result_dir = dst if source_is_file else dst / "nested"
    with Image.open(result_dir / "diagram.png") as image:
        image.verify()
    assert (result_dir / "diagram.eps").read_bytes().startswith(b"%!PS-Adobe")
    assert len(fake_tools) == 3


def test_cli_multiple_formats_rejects_invalid_format(tmp_path: Path, fake_tools, capsys) -> None:
    src = tmp_path / "diagram.mmd"
    src.write_text("graph TD\n A-->B", encoding="utf-8")
    dst = tmp_path / "out"
    assert main(["--mode", "img_conv", "--src", str(src), "--dst", str(dst),
                 "--ext", "png", "--ext", "invalid"]) == 2
    assert "invalid" in capsys.readouterr().err
    assert not dst.exists()
    assert fake_tools == []


def test_multiple_formats_watch_same_file(tmp_path: Path, fake_tools) -> None:
    src = tmp_path / "diagram.mmd"
    src.write_text("graph TD\n A-->B", encoding="utf-8")
    dst = tmp_path / "out"
    dst.mkdir()
    args = _parse_cli_args(["--mode", "img_conv", "--src", str(src), "--dst", str(dst),
                            "--ext", "png", "--ext", "eps", "--watch"])
    config = _watch_config_from_cli(args)
    observer = PollingObserver(timeout=0.05)
    for task in config.tasks:
        assert isinstance(task, ImgConvTaskConfig)
        runner = ImgConvTaskStruct(task.src, task.dst, task.ext)
        observer.schedule(runner, str(runner.src_dir_path), recursive=True)
    observer.start()
    try:
        src.write_text("graph TD\n A-->C", encoding="utf-8")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not ((dst / "diagram.png").exists() and (dst / "diagram.eps").exists()):
            time.sleep(0.05)
        assert (dst / "diagram.png").is_file()
        assert (dst / "diagram.eps").is_file()
    finally:
        observer.stop()
        observer.join()


def test_single_file_json_and_watch_events(tmp_path: Path, fake_tools) -> None:
    src = tmp_path / "target.mermaid"
    other = tmp_path / "other.mermaid"
    src.write_text("graph TD\n A-->B", encoding="utf-8")
    other.write_text("graph TD\n C-->D", encoding="utf-8")
    dst = tmp_path / "out"
    dst.mkdir()
    config = parse_config({"mode": "img_conv", "src": src.name, "dst": dst.name, "ext": "png"}, base_dir=tmp_path)
    runner = ImgConvTaskStruct(config.tasks[0].src, config.tasks[0].dst, "png")
    assert runner.src_dir_path == tmp_path.resolve()

    runner.on_created(FileCreatedEvent(str(other)))
    runner.on_moved(FileMovedEvent(str(other), str(src)))
    assert (dst / "target.png").is_file()
    assert not (dst / "other.png").exists()
    assert len(fake_tools) == 1
    src.unlink()
    with pytest.raises(FileNotFoundError):
        runner.run_all_target_files_in_target_dir()


def test_single_file_missing_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        parse_config({"mode": "img_conv", "src": "missing.mermaid", "dst": "out"}, base_dir=tmp_path)
    assert main(["--mode", "img_conv", "--root", str(tmp_path), "--src", "missing.mermaid"]) == 2


@pytest.mark.parametrize(("crop", "size"), [(True, (10, 10)), (False, (20, 20))])
def test_raster_gray_and_crop(tmp_path: Path, fake_tools, crop: bool, size: tuple[int, int]) -> None:
    src = tmp_path / "source.mmd"
    src.write_text("graph TD\n A-->B", encoding="utf-8")
    dst = tmp_path / "out.png"
    assert SlideAndImgConverter.conv_mermaid_with_crop(src, dst, gray=True, is_crop=crop) == (True, dst)
    with Image.open(dst) as image:
        assert image.mode == "L"
        assert image.size == size


def test_missing_cli_and_failed_process_preserve_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "source.mmd"
    src.write_text("graph TD\n A-->B", encoding="utf-8")
    dst = tmp_path / "out.eps"
    dst.write_bytes(b"previous")
    monkeypatch.setattr("ml_writing_helper.converter.slide_img_converter.shutil.which", lambda name: None)
    assert SlideAndImgConverter.conv_mermaid_with_crop(src, dst) == (False, None)
    monkeypatch.setattr("ml_writing_helper.converter.slide_img_converter.shutil.which", lambda name: "/tools/mmdc")
    monkeypatch.setattr("ml_writing_helper.converter.slide_img_converter.subprocess.run",
                        lambda cmd, **kwargs: CompletedProcess(cmd, 1, stdout="", stderr="syntax error"))
    assert SlideAndImgConverter.conv_mermaid_with_crop(src, dst) == (False, None)
    assert dst.read_bytes() == b"previous"


@pytest.mark.parametrize("stream", ["stderr", "stdout"])
@pytest.mark.parametrize("fallback_succeeds", [True, False])
def test_missing_puppeteer_warning_and_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stream: str, fallback_succeeds: bool
) -> None:
    src = tmp_path / "source.mmd"
    src.write_text("graph TD\n A-->B", encoding="utf-8")
    dst = tmp_path / "out.svg"
    warnings = []
    error = "node stack trace\n" + "x" * 250 + "\nError: Cannot find module 'puppeteer'\nRequire stack:"
    monkeypatch.setattr("ml_writing_helper.converter.slide_img_converter.shutil.which", lambda name: "/tools/mmdc")
    monkeypatch.setattr(
        "ml_writing_helper.converter.slide_img_converter.subprocess.run",
        lambda cmd, **kwargs: CompletedProcess(
            cmd, 1, stdout=error if stream == "stdout" else "", stderr=error if stream == "stderr" else ""
        ),
    )
    monkeypatch.setattr("ml_writing_helper.converter.slide_img_converter.logger.warning", warnings.append)

    def fallback(src_pl: Path, dst_pl: Path) -> bool:
        if fallback_succeeds:
            dst_pl.write_text("<svg/>", encoding="utf-8")
        return fallback_succeeds

    monkeypatch.setattr(SlideAndImgConverter, "_conv_mermaid_playwright", fallback)
    expected = (True, dst) if fallback_succeeds else (False, None)
    assert SlideAndImgConverter.conv_mermaid(src, dst) == expected
    if fallback_succeeds:
        assert dst.read_text(encoding="utf-8") == "<svg/>"
    assert len(warnings) == 1
    assert "No action is needed if the fallback works" in warnings[0]
    assert "npm install -g puppeteer" in warnings[0]
    assert "npm install puppeteer" in warnings[0]
    assert "stack" not in warnings[0]


def test_other_mmdc_failure_keeps_diagnostic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "source.mmd"
    src.write_text("invalid", encoding="utf-8")
    dst = tmp_path / "out.svg"
    warnings = []
    monkeypatch.setattr("ml_writing_helper.converter.slide_img_converter.shutil.which", lambda name: "/tools/mmdc")
    monkeypatch.setattr(
        "ml_writing_helper.converter.slide_img_converter.subprocess.run",
        lambda cmd, **kwargs: CompletedProcess(cmd, 1, stdout="", stderr="syntax error"),
    )
    monkeypatch.setattr("ml_writing_helper.converter.slide_img_converter.logger.warning", warnings.append)
    monkeypatch.setattr(SlideAndImgConverter, "_conv_mermaid_playwright", lambda src_pl, dst_pl: False)
    assert SlideAndImgConverter.conv_mermaid(src, dst) == (False, None)
    assert len(warnings) == 1
    assert "syntax error" in warnings[0]
    assert "npm install" not in warnings[0]


def test_markdown_rejects_multiple_diagrams(tmp_path: Path, fake_tools) -> None:
    src = tmp_path / "example_mermaid.md"
    src.write_text("```mermaid\ngraph TD\n```\n```mermaid\ngraph LR\n```", encoding="utf-8")
    assert SlideAndImgConverter.conv_mermaid_with_crop(src, tmp_path / "out.eps") == (False, None)
    assert fake_tools == []


def test_missing_pdftops_preserves_output(tmp_path: Path, fake_tools, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "source.mmd"
    src.write_text("graph TD\n A-->B", encoding="utf-8")
    dst = tmp_path / "out.eps"
    dst.write_bytes(b"previous")
    monkeypatch.setattr("ml_writing_helper.converter.slide_img_converter.shutil.which",
                        lambda name: "/tools/mmdc" if name == "mmdc" else None)
    assert SlideAndImgConverter.conv_mermaid_with_crop(src, dst) == (False, None)
    assert dst.read_bytes() == b"previous"
