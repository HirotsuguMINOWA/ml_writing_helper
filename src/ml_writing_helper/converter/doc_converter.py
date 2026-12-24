"""
Markdown/HTML を PDF/HTML/DOCX/EPUB へ変換する処理（md2pdf.py から移植）

- .md は中身を見て marp / slidev / pandoc / playwright を使い分ける
  - mermaid / plantuml ブロックを含む .md を PDF にする場合は playwright（headless Chromium）で描画する
- .html 入力は Chrome/Chromium の headless print で PDF、pandoc で DOCX / EPUB にする
- EPUB は常に pandoc（epub3）で変換する
- 出力先は src ルートからの相対フォルダ構成を dst ルートに再現する

外部ツール（無いものはその変換だけ使えない）:
    pandoc(+lualatex), plantuml, marp (または npx), slidev (または npx), Chrome/Chromium,
    playwright (pip install playwright && playwright install chromium)
    pipx inject ml_writing_helper playwright
"""
import base64
import json
import mimetypes
import os
import platform
import re
import shutil
import subprocess
import tempfile
import urllib.parse
from collections.abc import Sequence
from functools import cache
from html import unescape as html_unescape
from pathlib import Path
from typing import Final

from loguru import logger

from ml_writing_helper.markdown_decoration_fixer import find_leftover_emphasis, pad_markdown_emphasis
from ml_writing_helper.markdown_emphasis_checker import extract_output_text
from ml_writing_helper.markdown_pdf_break import (
    PANDOC_FILTER_LUA,
    pdf_breaks_to_html,
    pdf_breaks_to_pandoc,
    strip_pdf_breaks,
)

DOC_OUTPUT_FORMATS: Final[tuple[str, ...]] = ("pdf", "html", "docx", "epub")
DOC_ENGINES: Final[tuple[str, ...]] = ("auto", "pandoc", "playwright", "marp", "slidev")
DEFAULT_DOC_OUTPUT_FORMATS: Final[tuple[str, ...]] = ("pdf",)
DEFAULT_DOC_ENGINE: Final[str] = "auto"
DEFAULT_INPUT_PATTERNS: Final[tuple[str, ...]] = ("*.md",)
SUPPORTED_INPUT_SUFFIXES: Final[tuple[str, ...]] = (".md", ".html")

# lualatex で日本語を通すための既定ヘッダー（--header 未指定時に使う）
DEFAULT_HEADER_TEX_TEXT: Final[str] = "\\usepackage{luatexja}\n\\usepackage{luatexja-fontspec}\n"

PANDOC_TEXT_REPLACEMENTS: Final[dict[int, str]] = {
    ord("\uFE0F"): "",  # Variation Selector-16: emoji presentation
    ord("✅"): "[OK]",
    ord("❌"): "[NG]",
    ord("⭕"): "[OK]",
    ord("⚠"): "[WARN]",
    ord("☕"): "[BREAK]",
    ord("🎉"): "[CELEBRATE]",
    ord("📝"): "[NOTE]",
    ord("💡"): "[IDEA]",
    ord("🚀"): "[START]",
    ord("📌"): "[PIN]",
    ord("🔧"): "[FIX]",
    ord("🎯"): "[GOAL]",
    ord("📁"): "[FILE]",
    ord("🌟"): "[STAR]",
    ord("▶"): "[PLAY]",
    ord("🔴"): "[RED]",
    ord("🟢"): "[GREEN]",
}

MERMAID_BLOCK_RE: Final[re.Pattern[str]] = re.compile(r"```[ \t]*mermaid[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)
PLANTUML_BLOCK_RE: Final[re.Pattern[str]] = re.compile(r"```[ \t]*plantuml[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)

DEFAULT_CHROME_CANDIDATES: Final[tuple[Path, ...]] = (
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
)


# Markdown 画像 ![alt](path "title") と HTML の <img src="path">
MD_IMAGE_RE: Final[re.Pattern[str]] = re.compile(r'(!\[[^\]]*\]\(\s*)(<[^>\n]+>|[^)\s]+)')
MD_IMAGE_REF_RE: Final[re.Pattern[str]] = re.compile(r'!\[([^\]\n]*)\](?:\[([^\]\n]*)\]|(?![\[(]))')
MD_REF_DEF_RE: Final[re.Pattern[str]] = re.compile(
    r'''^ {0,3}\[([^\]\n]+)\]:[ \t]*(<[^>\n]+>|[^\s]+)(?:[ \t]+("[^"\n]*"|'[^'\n]*'|\([^)\n]*\)))?[ \t]*$''',
    re.MULTILINE,
)
HTML_IMG_SRC_RE: Final[re.Pattern[str]] = re.compile(r'(<img\b[^>]*?\bsrc\s*=\s*)(["\'])(.*?)\2', re.IGNORECASE)
# 画像パス書き換えの対象外にするコード部分（フェンスコードブロック・インラインコード）
CODE_SPAN_RE: Final[re.Pattern[str]] = re.compile(r"(^ {0,3}(`{3,}|~{3,}).*?^ {0,3}\2[ \t]*$|`[^`\n]+`)", re.DOTALL | re.MULTILINE)
URL_SCHEME_RE: Final[re.Pattern[str]] = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:|^//|^#")


def _local_image_file(ref: str, src_dir: Path) -> Path | None:
    """画像参照がローカルに存在するファイルを指していればその絶対パスを返す。"""
    if not ref or URL_SCHEME_RE.match(ref):
        return None
    path_part = urllib.parse.unquote(ref.split("#", 1)[0].split("?", 1)[0])
    candidate = Path(path_part)
    if not candidate.is_absolute():
        candidate = src_dir / candidate
    return candidate.resolve() if candidate.is_file() else None


def rewrite_local_image_refs(md_text: str, src_dir: Path, output_dir: Path | None = None) -> str:
    """Markdown 中のローカル画像参照を、出力先から辿れる形に書き換える。

    - output_dir を与えた場合: output_dir からの相対パス（URL エンコード済み）にする
    - output_dir が None の場合: data URI として埋め込む
    コードブロック・インラインコード内、および URL / 存在しないファイルは書き換えない。
    """

    def new_ref(ref: str) -> str | None:
        image = _local_image_file(ref, src_dir)
        if image is None:
            if ref and not URL_SCHEME_RE.match(ref):
                logger.warning(f"Local image not found: {ref} (relative to {src_dir})")
            return None
        if output_dir is None:
            mime = mimetypes.guess_type(image.name)[0] or "application/octet-stream"
            return f"data:{mime};base64,{base64.b64encode(image.read_bytes()).decode('ascii')}"
        rel = os.path.relpath(image, output_dir.resolve())
        return urllib.parse.quote(Path(rel).as_posix(), safe="/")

    def replace_md(m: re.Match[str]) -> str:
        ref = m.group(2)
        bracketed = ref.startswith("<") and ref.endswith(">")
        replaced = new_ref(ref[1:-1] if bracketed else ref)
        return m.group(0) if replaced is None else m.group(1) + replaced

    def replace_html(m: re.Match[str]) -> str:
        replaced = new_ref(html_unescape(m.group(3)))
        return m.group(0) if replaced is None else f"{m.group(1)}{m.group(2)}{replaced}{m.group(2)}"

    parts = CODE_SPAN_RE.split(md_text)
    definitions: dict[str, tuple[str, str | None]] = {}
    for text in parts[::3]:
        for match in MD_REF_DEF_RE.finditer(text):
            label = " ".join(match.group(1).split()).casefold()
            ref = match.group(2)
            definitions.setdefault(label, (ref[1:-1] if ref.startswith("<") else ref, match.group(3)))

    def replace_reference(m: re.Match[str]) -> str:
        label = " ".join((m.group(2) or m.group(1)).split()).casefold()
        definition = definitions.get(label)
        if definition is None:
            return m.group(0)
        ref, title = definition
        replaced = new_ref(ref)
        if replaced is None:
            return m.group(0)
        return f'![{m.group(1)}]({replaced}{f" {title}" if title else ""})'

    # split はキャプチャグループも返すので、(本文, コード全体, フェンス記号) の3つ組で並ぶ
    out: list[str] = []
    for idx in range(0, len(parts), 3):
        text = MD_IMAGE_REF_RE.sub(replace_reference, parts[idx])
        out.append(HTML_IMG_SRC_RE.sub(replace_html, MD_IMAGE_RE.sub(replace_md, text)))
        if idx + 1 < len(parts):
            out.append(parts[idx + 1])
    return "".join(out)


def has_diagram_blocks(text: str) -> bool:
    return bool(MERMAID_BLOCK_RE.search(text) or PLANTUML_BLOCK_RE.search(text))


def sanitize_markdown_for_pandoc(markdown_text: str) -> tuple[str, bool]:
    """Replace Unicode sequences that are known to crash LuaLaTeX emoji shaping."""
    sanitized = markdown_text.translate(PANDOC_TEXT_REPLACEMENTS)
    return sanitized, sanitized != markdown_text


MATH_SPAN_RE: Final[re.Pattern[str]] = re.compile(r"\$\$.+?\$\$|\\\[.+?\\\]|\\\(.+?\\\)|\$[^$\n]+?\$", re.DOTALL)
TEX_LEGACY_FONT_RE: Final[re.Pattern[str]] = re.compile(r"\{\\(rm|bf|it|sf|tt|cal)\s+([^{}]*)\}")
TEX_LEGACY_FONT_TO_CMD: Final[dict[str, str]] = {
    "rm": "mathrm",
    "bf": "mathbf",
    "it": "mathit",
    "sf": "mathsf",
    "tt": "mathtt",
    "cal": "mathcal",
}


def normalize_tex_legacy_fonts(markdown_text: str) -> str:
    """数式内の旧式フォント命令（例: `{\\rm arg}`）を `\\mathrm{arg}` に直す。pandoc は旧式命令を解釈できず数式が生の TeX のまま残るため。"""

    def convert_span(match: re.Match[str]) -> str:
        return TEX_LEGACY_FONT_RE.sub(
            lambda m: f"\\{TEX_LEGACY_FONT_TO_CMD[m.group(1)]}{{{m.group(2)}}}", match.group(0)
        )

    return MATH_SPAN_RE.sub(convert_span, markdown_text)


def normalize_input_patterns(input_patterns: Sequence[str | re.Pattern[str]] | None) -> list[re.Pattern[str]]:
    """変換対象ファイル名のパターンをコンパイルする。ファイル名（base name）全体に fullmatch する。

    glob 的な `*` は `.*`（任意文字 0 文字以上）に、ドットはリテラルの点に展開する。
        "*.md"      -> ".*\\.md"       (すべての .md ファイル)
        "*_marp.md" -> ".*_marp\\.md"  (_marp.md で終わるファイル)
    Raises ValueError.
    """
    resolved: list[re.Pattern[str]] = []
    seen: set[str] = set()
    for pattern in input_patterns or DEFAULT_INPUT_PATTERNS:
        if isinstance(pattern, re.Pattern):
            compiled = pattern
        else:
            expr = (pattern or "").strip()
            if not expr:
                continue
            expr = "".join(".*" if ch == "*" else "\\." if ch == "." else ch for ch in expr)
            try:
                compiled = re.compile(expr)
            except re.error as e:
                raise ValueError(f"Invalid input pattern: {pattern!r} ({e})") from e
        if compiled.pattern not in seen:
            seen.add(compiled.pattern)
            resolved.append(compiled)
    if not resolved:
        raise ValueError("At least one input pattern must be specified")
    return resolved


def _log_error(message: str, exc: Exception) -> None:
    logger.error(f"{message}: {exc}")
    logger.opt(exception=exc).debug(message)


# -------------------------------------------------------
# ツール存在確認（必要になったときに1回だけ確認する）
# -------------------------------------------------------
@cache
def _pandoc_bin() -> str | None:
    found = shutil.which("pandoc")
    if found is None:
        logger.warning("pandoc not found. Install: brew install pandoc / sudo apt-get install pandoc")
    return found


@cache
def _marp_cmd() -> tuple[str, ...] | None:
    found = shutil.which("marp")
    if found:
        return (found,)
    if shutil.which("npx"):
        return ("npx", "--yes", "@marp-team/marp-cli")
    logger.warning("marp-cli not found. Install: npm install -g @marp-team/marp-cli")
    return None


@cache
def _slidev_cmd() -> tuple[str, ...] | None:
    found = shutil.which("slidev")
    if found:
        return (found,)
    if shutil.which("npx"):
        return ("npx", "@slidev/cli")
    logger.warning("slidev not found. Install: npm install -g @slidev/cli")
    return None


@cache
def _plantuml_available() -> bool:
    if shutil.which("plantuml"):
        return True
    logger.warning("plantuml CLI not found. PlantUML blocks will not be converted to diagrams.")
    return False


@cache
def _chrome_binary() -> str | None:
    for candidate in DEFAULT_CHROME_CANDIDATES:
        if candidate.exists():
            return str(candidate)
    for name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    logger.warning("Chrome/Chromium not found. HTML to PDF conversion is unavailable.")
    return None


@cache
def playwright_available() -> bool:
    """playwright と headless Chromium を確認する。Chromium が無ければ自動インストールを試みる。"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.warning(
            "playwright not installed. mermaid/plantuml diagrams in PDF are unavailable.\n"
            "  Fix: pip install playwright && playwright install chromium\n"
            " If you use pipx/uvx, please run 'pipx inject ml_writing_helper playwright'"
        )
        return False
    try:
        with sync_playwright() as p:
            p.chromium.launch(timeout=10000).close()
        return True
    except Exception:
        logger.info("Playwright chromium not found. Running `playwright install chromium`...")
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "playwright", "install", "chromium"], capture_output=True, text=True
    )
    if result.returncode != 0:
        logger.error(f"Failed to install Playwright chromium:\n{result.stderr}\n  Fix: playwright install chromium")
        return False
    logger.info("Playwright chromium installed successfully.")
    return True


@cache
def _default_header_tex() -> str:
    path = Path(tempfile.gettempdir()) / "ml_writing_helper_doc_conv_header.tex"
    path.write_text(DEFAULT_HEADER_TEX_TEXT, encoding="utf-8")
    return str(path)


@cache
def _pdf_break_filter() -> str:
    path = Path(tempfile.gettempdir()) / "ml_writing_helper_pdf_break.lua"
    path.write_text(PANDOC_FILTER_LUA, encoding="utf-8")
    return str(path)


def _pandoc_pdf_args() -> list[str]:
    args = ["-t", "pdf", "--pdf-engine=lualatex"]
    if platform.system() == "Darwin":
        for key in ("mainfont", "sansfont", "monofont"):
            args.extend(["-V", f"{key}=Hiragino Kaku Gothic ProN"])
    return args


def _pandoc_epub_args() -> list[str]:
    # 本文に言語指定が無いと EPUB の dc:language が既定値（英語）になるため、日本語を既定にする
    return ["-t", "epub3", "--metadata", "lang=ja"]


def _run(
    cmd: Sequence[str],
    cwd: Path,
    label: str,
    stdin: str | None = None,
    timeout: float | None = None,
    warn_stderr: bool = False,
) -> bool:
    logger.debug(f"Running {label}: {list(cmd)} (cwd={cwd})")
    result = subprocess.run(
        list(cmd), input=stdin, capture_output=True, text=True, encoding="utf-8", cwd=str(cwd), timeout=timeout
    )
    if result.stdout:
        logger.debug(result.stdout)
    if result.returncode != 0:
        logger.error(f"{label} failed (exit {result.returncode}):\n{result.stderr}")
        return False
    if result.stderr:
        (logger.warning if warn_stderr else logger.debug)(result.stderr)
    return True


def _is_browser_html(path: Path) -> bool:
    """_BROWSER_HTML_TEMPLATE（Markdown をブラウザで描画する HTML）から作った出力か"""
    try:
        return "setAttribute('data-ready'" in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


class DocConverter:
    """Markdown/HTML ファイルを指定形式（複数可）へ変換する。"""

    def __init__(
            self,
            src_root: str | Path,
            dst_root: str | Path,
            output_formats: Sequence[str] = DEFAULT_DOC_OUTPUT_FORMATS,
            engine: str = DEFAULT_DOC_ENGINE,
            input_patterns: Sequence[str | re.Pattern[str]] | None = None,
            header_files: Sequence[str | Path] = (),
            marp_header_files: Sequence[str | Path] = (),
            auto_fix_decoration: bool = True,
    ) -> None:
        self.src_root: Final[Path] = Path(src_root)
        self.dst_root: Final[Path] = Path(dst_root)
        self.output_formats: Final[tuple[str, ...]] = tuple(dict.fromkeys(f.lower() for f in output_formats))
        for fmt in self.output_formats:
            if fmt not in DOC_OUTPUT_FORMATS:
                raise ValueError(f"Unsupported output format: {fmt}. Supported: {', '.join(DOC_OUTPUT_FORMATS)}")
        if engine not in DOC_ENGINES:
            raise ValueError(f"Unsupported engine: {engine}. Supported: {', '.join(DOC_ENGINES)}")
        self.engine: Final[str] = engine
        self.input_patterns: Final[list[re.Pattern[str]]] = normalize_input_patterns(input_patterns)
        self.header_files: Final[tuple[str, ...]] = tuple(str(h) for h in header_files)
        self.marp_header_files: Final[tuple[Path, ...]] = tuple(Path(h) for h in marp_header_files)
        self.auto_fix_decoration: Final[bool] = auto_fix_decoration
        # 変換中だけ、元の .md の代わりに読む本文（装飾記号の前後に空白を入れたもの）
        self._md_text_override: dict[Path, str] = {}

    def _read_md(self, md_file: Path) -> str:
        override = self._md_text_override.get(md_file.resolve())
        return override if override is not None else md_file.read_text(encoding="utf-8")

    # -------------------------------------------------------
    # 対象判定・出力パス
    # -------------------------------------------------------
    def is_input_file(self, path: Path) -> bool:
        return path.suffix.lower() in SUPPORTED_INPUT_SUFFIXES and any(
            pat.fullmatch(path.name) for pat in self.input_patterns
        )

    def dst_path(self, src_file: Path, fmt: str | None = None) -> Path:
        """src_root からの相対位置を dst_root に再現したパス。fmt を与えると拡張子を置き換える。"""
        try:
            relative = src_file.resolve().relative_to(self.src_root.resolve())
        except ValueError:
            relative = Path(src_file.name)
        if fmt is not None:
            relative = relative.with_suffix(f".{fmt}")
        return self.dst_root / relative

    def dst_paths(self, src_file: Path) -> list[Path]:
        return [self.dst_path(src_file, fmt) for fmt in self.output_formats]

    # -------------------------------------------------------
    # ファイル種別判定
    # -------------------------------------------------------
    @staticmethod
    def _read_head(md_file: Path, max_lines: int = 50) -> str:
        try:
            with open(md_file, encoding="utf-8") as f:
                return "".join(line for _, line in zip(range(max_lines), f))
        except Exception as e:
            _log_error(f"Error reading file {md_file}", e)
            return ""

    @classmethod
    def is_marp_file(cls, md_file: Path) -> bool:
        head = cls._read_head(md_file)
        return any(kw in head for kw in ("marp: true", "marp:true"))

    @classmethod
    def is_slidev_file(cls, md_file: Path) -> bool:
        head = cls._read_head(md_file)
        has_keyword = any(kw in head for kw in ("slidev:", "theme:", "layout:"))
        return head.startswith("---") and has_keyword and not cls.is_marp_file(md_file)

    # -------------------------------------------------------
    # 変換の入口
    # -------------------------------------------------------
    def convert(self, src_file: Path) -> bool:
        """src_file を全ての出力形式へ変換する。1つでも失敗すれば False。"""
        all_ok = True
        for fmt in self.output_formats:
            output_file = self.dst_path(src_file, fmt)
            if output_file.resolve() == src_file.resolve():
                logger.debug(f"Skip: output is the source itself: {src_file}")
                continue
            output_file.parent.mkdir(parents=True, exist_ok=True)
            try:
                ok = self._convert_one(src_file, output_file, fmt)
                if ok and self.auto_fix_decoration and src_file.suffix.lower() == ".md":
                    ok = self._fix_decoration(src_file, output_file, fmt)
            except Exception as e:
                _log_error(f"Conversion failed: {src_file} -> {output_file}", e)
                ok = False
            all_ok = all_ok and ok
        return all_ok

    def _fix_decoration(self, src_file: Path, output_file: Path, fmt: str) -> bool:
        """出力に ** / __ が文字のまま残っていれば、その前後に半角空白を入れた本文で変換し直す。"""
        if not output_file.is_file():
            return True
        if fmt == "html" and _is_browser_html(output_file):
            # ブラウザで Markdown を描画する HTML は、ファイルを見ても描画結果が分からない。
            # marked.js（CommonMark）で強調にならない ** / __ だけを直す。
            leftovers: set[tuple[str, str]] | None = None
        else:
            leftovers = find_leftover_emphasis(extract_output_text(output_file))
            if not leftovers:
                return True
        original = src_file.read_text(encoding="utf-8")
        fixed, count = pad_markdown_emphasis(original, leftovers)
        if fixed == original:
            if leftovers:
                logger.debug(f"[auto-fix-decoration] no fixable ** / __ in source: {src_file}")
            return True
        logger.info(f"[auto-fix-decoration] {count} ** / __ span(s) padded with spaces; reconverting: {output_file}")
        key = src_file.resolve()
        self._md_text_override[key] = fixed
        try:
            return self._convert_one(src_file, output_file, fmt)
        finally:
            _ = self._md_text_override.pop(key, None)

    def _convert_one(self, src_file: Path, output_file: Path, fmt: str) -> bool:
        suffix = src_file.suffix.lower()
        if suffix == ".html":
            if fmt == "html":
                shutil.copy2(src_file, output_file)
                logger.info(f"[html-copy] {src_file} -> {output_file}")
                return True
            if fmt in ("docx", "epub"):
                return self.convert_html_with_pandoc(src_file, output_file, fmt)
            return self.convert_html_to_pdf(src_file, output_file)

        if suffix != ".md":
            logger.error(f"Unsupported source file: {src_file}")
            return False

        engine = self.engine
        if engine == "auto":
            engine = self._auto_engine(src_file, fmt)
        elif (engine == "marp" and fmt in ("docx", "epub")) or (engine == "slidev" and fmt != "pdf"):
            logger.warning(f"{engine} engine does not support {fmt}; falling back to pandoc")
            engine = "pandoc"
        elif engine == "playwright" and fmt in ("docx", "epub"):
            engine = "pandoc"

        if engine == "marp":
            return self.convert_with_marp(src_file, output_file, fmt)
        if engine == "slidev":
            return self.convert_with_slidev(src_file, output_file)
        if fmt in ("pdf", "html") and has_diagram_blocks(self._read_md(src_file)):
            if fmt == "html":
                # Mermaid / PlantUML は pandoc のコードブロック出力ではなくブラウザで描画する。
                return self.convert_to_html(src_file, output_file)
            if engine == "pandoc" and playwright_available():
                return self.convert_with_playwright(src_file, output_file)
            if engine == "pandoc":
                return self.convert_diagrams_with_chrome(src_file, output_file)
        if engine == "playwright":
            if fmt == "html":
                return self.convert_to_html(src_file, output_file)
            return self.convert_with_playwright(src_file, output_file)
        return self.convert_with_pandoc(src_file, output_file, fmt)

    def _auto_engine(self, md_file: Path, fmt: str) -> str:
        if fmt in ("pdf", "html") and self.is_marp_file(md_file) and _marp_cmd():
            return "marp"
        if fmt == "pdf" and self.is_slidev_file(md_file) and _slidev_cmd():
            return "slidev"
        if fmt == "html":
            # mermaid.js / highlight.js / KaTeX 入りのブラウザ向け HTML
            return "playwright"
        if fmt == "pdf" and has_diagram_blocks(self._read_md(md_file)) and playwright_available():
            return "playwright"
        return "pandoc"

    # -------------------------------------------------------
    # pandoc
    # -------------------------------------------------------
    def convert_with_pandoc(self, md_file: Path, output_file: Path, fmt: str) -> bool:
        """pandoc で指定形式に変換する。PDF は emoji を含んでも落ちにくくする。"""
        pandoc = _pandoc_bin()
        if pandoc is None:
            logger.error(f"pandoc is required to convert: {md_file}")
            return False
        markdown_text = self._read_md(md_file)
        markdown_text = pdf_breaks_to_pandoc(markdown_text) if fmt == "pdf" else strip_pdf_breaks(markdown_text)
        cmd = [pandoc, "-", "--resource-path", str(md_file.parent)]

        if fmt == "pdf":
            markdown_text, was_sanitized = sanitize_markdown_for_pandoc(markdown_text)
            if was_sanitized:
                logger.warning(f"Replaced problematic Unicode emoji sequences before pandoc conversion: {md_file}")
            cmd.extend(_pandoc_pdf_args())
            cmd.extend(["--no-highlight", "--lua-filter", _pdf_break_filter()])
            for header_file in self.header_files or (_default_header_tex(),):
                cmd.extend(["-H", header_file])
        elif fmt == "html":
            if _plantuml_available():
                markdown_text = self._replace_plantuml_with_svg(markdown_text)
            markdown_text = rewrite_local_image_refs(markdown_text, md_file.parent)
            cmd.extend(["-t", "html5", "--standalone", "--mathjax", "--metadata", f"pagetitle={md_file.stem}"])
        elif fmt == "epub":
            # \(...\) と \[...\] を数式として読ませる（既定の markdown では数式にならず、そのまま残る）
            cmd[1:1] = ["-f", "markdown+tex_math_single_backslash"]
            markdown_text = normalize_tex_legacy_fonts(markdown_text)
            cmd.extend(_pandoc_epub_args())

        cmd.extend(["-o", str(output_file)])
        if not _run(cmd, cwd=md_file.parent, label="pandoc", stdin=markdown_text, warn_stderr=fmt == "epub"):
            return False
        logger.info(f"[pandoc] {md_file} -> {output_file}")
        return True

    # -------------------------------------------------------
    # playwright（mermaid / plantuml / KaTeX をブラウザで描画）
    # -------------------------------------------------------
    @staticmethod
    def _replace_plantuml_with_svg(md_text: str) -> str:
        """plantuml コードブロックを inline SVG に置換する"""

        def replace(m: re.Match[str]) -> str:
            plantuml_text = m.group(1).strip()
            if not re.search(r"(?im)^@enduml\s*$", plantuml_text):
                plantuml_text += "\n@enduml"
            try:
                result = subprocess.run(
                    ["plantuml", "-pipe", "-tsvg"],
                    input=plantuml_text,
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=60,
                )
                svg = result.stdout
                if "<svg" not in svg:
                    detail = result.stderr.strip() or "PlantUML produced no SVG"
                    raise RuntimeError(detail)
            except Exception as e:
                logger.warning(f"PlantUML conversion failed: {e}")
                return m.group(0)
            svg = re.sub(r"<\?xml[^>]+\?>", "", svg).strip()
            return f'\n\n<div class="plantuml-diagram">{svg}</div>\n\n'

        return PLANTUML_BLOCK_RE.sub(replace, md_text)

    def build_browser_html(self, md_text: str) -> str:
        """marked.js + mermaid.js + highlight.js + KaTeX を埋め込んだ HTML 文字列を生成する"""
        if PLANTUML_BLOCK_RE.search(md_text) and _plantuml_available():
            md_text = self._replace_plantuml_with_svg(md_text)
        md_json = json.dumps(md_text).replace("</", "<\\/")
        return _BROWSER_HTML_TEMPLATE.replace("__MD_JSON__", md_json)

    def convert_to_html(self, md_file: Path, output_file: Path) -> bool:
        """MD → ブラウザ向け HTML（mermaid.js 等は CDN から読み込む）"""
        md_text = rewrite_local_image_refs(strip_pdf_breaks(self._read_md(md_file)), md_file.parent)
        html = self.build_browser_html(md_text)
        output_file.write_text(html, encoding="utf-8")
        logger.info(f"[html-template] {md_file} -> {output_file}")
        return True

    def convert_with_playwright(self, md_file: Path, output_file: Path) -> bool:
        """Playwright で MD（mermaid/plantuml 含む）→ PDF 変換"""
        if not playwright_available():
            logger.warning(f"playwright unavailable; falling back to Chrome HTML rendering: {md_file}")
            return self.convert_diagrams_with_chrome(md_file, output_file)
        from playwright.sync_api import sync_playwright

        # set_content() のページには base URL が無く相対パスの画像を読めないため、data URI で埋め込む
        md_text = rewrite_local_image_refs(pdf_breaks_to_html(self._read_md(md_file)), md_file.parent)
        html = self.build_browser_html(md_text)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page()
                # set_content() を使うことで file:// 制約なしに CDN スクリプトを読み込める
                page.set_content(html, wait_until="domcontentloaded")
                page.wait_for_selector('[data-ready="true"]', timeout=60000)
                page.pdf(path=str(output_file), print_background=True, format="A4")
            finally:
                browser.close()
        logger.info(f"[playwright] {md_file} -> {output_file}")
        return True

    def convert_diagrams_with_chrome(self, md_file: Path, output_file: Path) -> bool:
        """Playwright が無い環境でも、ブラウザHTMLとChromeで図を含むPDFへ変換する。"""
        md_text = rewrite_local_image_refs(pdf_breaks_to_html(self._read_md(md_file)), md_file.parent)
        html = self.build_browser_html(md_text)
        temp_html: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", suffix=".html",
                    prefix=f".{md_file.stem}.diagram.",
                    dir=str(md_file.parent), delete=False,
            ) as f:
                f.write(html)
                temp_html = Path(f.name)
            return self.convert_html_to_pdf(temp_html, output_file)
        finally:
            if temp_html is not None:
                temp_html.unlink(missing_ok=True)

    # -------------------------------------------------------
    # marp / slidev
    # -------------------------------------------------------
    @staticmethod
    def _normalize_marp_header_fragment(text: str) -> str:
        """Marp に挿入する frontmatter 断片から --- を取り除く。"""
        stripped = text.lstrip("\ufeff").strip()
        lines = stripped.splitlines()
        if len(lines) >= 2 and lines[0].strip() == "---":
            for idx in range(1, len(lines)):
                if lines[idx].strip() in ("---", "..."):
                    return "\n".join(lines[1:idx]).strip()
        return stripped

    def _load_marp_header_text(self) -> str:
        fragments: list[str] = []
        for header_path in self.marp_header_files:
            try:
                fragment = self._normalize_marp_header_fragment(header_path.read_text(encoding="utf-8"))
            except Exception as e:
                _log_error(f"Error reading marp header file {header_path}", e)
                continue
            if fragment:
                fragments.append(fragment)
        return "\n".join(fragments).strip()

    @staticmethod
    def _inject_marp_header(markdown_text: str, header_text: str) -> str:
        lines = markdown_text.splitlines(keepends=True)
        if lines and lines[0].strip() == "---":
            return "".join([lines[0], f"{header_text.rstrip()}\n", *lines[1:]])
        return f"---\n{header_text.rstrip()}\n---\n\n{markdown_text.lstrip(chr(0xFEFF))}"

    def convert_with_marp(self, md_file: Path, output_file: Path, fmt: str) -> bool:
        marp = _marp_cmd()
        if marp is None:
            logger.warning(f"marp unavailable; falling back to pandoc: {md_file}")
            return self.convert_with_pandoc(md_file, output_file, fmt)
        header_text = self._load_marp_header_text()
        original_text = md_file.read_text(encoding="utf-8")
        source_text = self._read_md(md_file)
        if fmt == "pdf":
            source_text = pdf_breaks_to_html(source_text, newline_is_break=True)
        else:
            source_text = strip_pdf_breaks(source_text)
        marp_text = self._inject_marp_header(source_text, header_text) if header_text else source_text
        if fmt == "html":
            marp_text = rewrite_local_image_refs(marp_text, md_file.parent)
        temp_md: Path | None = None
        marp_input = md_file
        try:
            if marp_text != original_text:
                # 相対パスの画像を解決できるよう、元ファイルと同じフォルダに一時ファイルを作る
                with tempfile.NamedTemporaryFile(
                        mode="w", encoding="utf-8", suffix=".md", prefix=f".{md_file.stem}.marp.",
                        dir=str(md_file.parent), delete=False,
                ) as f:
                    f.write(marp_text)
                    temp_md = marp_input = Path(f.name)
            cmd = [*marp, *(["--pdf"] if fmt == "pdf" else []), "--allow-local-files",
                   marp_input.name, "-o", str(output_file.resolve())]
            if not _run(cmd, cwd=md_file.parent, label="marp"):
                return False
        finally:
            if temp_md is not None:
                temp_md.unlink(missing_ok=True)
        logger.info(f"[marp] {md_file} -> {output_file}")
        return True

    def convert_with_slidev(self, md_file: Path, output_file: Path) -> bool:
        slidev = _slidev_cmd()
        if slidev is None:
            logger.warning(f"slidev unavailable; falling back to pandoc: {md_file}")
            return self.convert_with_pandoc(md_file, output_file, "pdf")
        source_text = pdf_breaks_to_html(self._read_md(md_file))
        temp_md: Path | None = None
        slidev_input = md_file
        try:
            if source_text != md_file.read_text(encoding="utf-8"):
                # 相対パスの画像を解決できるよう、元ファイルと同じフォルダに一時ファイルを作る
                with tempfile.NamedTemporaryFile(
                        mode="w", encoding="utf-8", suffix=".md", prefix=f".{md_file.stem}.slidev.",
                        dir=str(md_file.parent), delete=False,
                ) as f:
                    f.write(source_text)
                    temp_md = slidev_input = Path(f.name)
            cmd = [*slidev, "export", slidev_input.name, "--format", "pdf", "--output", str(output_file.resolve())]
            if not _run(cmd, cwd=md_file.parent, label="slidev"):
                return False
        finally:
            if temp_md is not None:
                temp_md.unlink(missing_ok=True)
        logger.info(f"[slidev] {md_file} -> {output_file}")
        return True

    # -------------------------------------------------------
    # HTML 入力
    # -------------------------------------------------------
    @staticmethod
    def convert_html_with_pandoc(html_file: Path, output_file: Path, fmt: str) -> bool:
        pandoc = _pandoc_bin()
        if pandoc is None:
            return False
        cmd = [pandoc, str(html_file), "--resource-path", str(html_file.parent)]
        if fmt == "epub":
            cmd.extend(_pandoc_epub_args())
        cmd.extend(["-o", str(output_file)])
        if not _run(cmd, cwd=html_file.parent, label=f"pandoc (html -> {fmt})"):
            return False
        logger.info(f"[html-{fmt}] {html_file} -> {output_file}")
        return True

    @staticmethod
    def convert_html_to_pdf(html_file: Path, output_file: Path) -> bool:
        chrome = _chrome_binary()
        if chrome is None:
            logger.error(f"HTML to PDF requires Chrome or Chromium: {html_file}")
            return False
        with tempfile.TemporaryDirectory(prefix="ml_writing_helper-chrome-") as user_data_dir:
            cmd = [
                chrome, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                f"--user-data-dir={user_data_dir}", "--allow-file-access-from-files",
                "--virtual-time-budget=30000",
                "--print-to-pdf-no-header", f"--print-to-pdf={output_file.resolve()}",
                html_file.resolve().as_uri(),
            ]
            if not _run(cmd, cwd=html_file.parent, label="chrome (html -> pdf)", timeout=50):
                return False
        logger.info(f"[html-pdf] {html_file} -> {output_file}")
        return True


_BROWSER_HTML_TEMPLATE: Final[str] = r"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/highlight.js@11/styles/github.min.css">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.9/dist/katex.min.css">
<script src="https://cdn.jsdelivr.net/npm/katex@0.16.9/dist/katex.min.js"></script>
<style>
  body { font-family: "Hiragino Kaku Gothic ProN", sans-serif;
         max-width: 900px; margin: 0 auto; padding: 2em; }
  pre { background: #f6f8fa; border-radius: 6px; padding: 1em; overflow-x: auto; }
  pre code.hljs { background: transparent; padding: 0; }
  .mermaid { text-align: center; }
  table { border-collapse: collapse; border: 1px solid #000; }
  th, td { border: 1px solid #000; padding: 0.5em; }
  table caption { font-weight: bold; margin: 1em 0; }
</style>
</head>
<body>
<div id="content"></div>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/mermaid/dist/mermaid.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/highlight.js@11/lib/highlight.min.js"></script>
<script>
  // 数式は marked の Markdown 解釈（_ → <em>、\\ → \ など）より先に切り出し、KaTeX で直接描画する。
  // marked はコードブロック / インラインコードを先に処理するため、コード内の $ は数式扱いされない。
  function escapeHtml(s) {
    return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }
  function renderMath(tex, displayMode) {
    try {
      if (typeof katex !== 'undefined') {
        return katex.renderToString(tex, { displayMode: displayMode, throwOnError: false });
      }
    } catch(e) {
      console.error('KaTeX rendering error:', e);
    }
    return displayMode ? '$$' + escapeHtml(tex) + '$$' : '$' + escapeHtml(tex) + '$';
  }
  function firstIndex(src, re) {
    var i = src.search(re);
    return i < 0 ? undefined : i;
  }
  var mathBlock = {
    name: 'mathBlock',
    level: 'block',
    start: function(src) { return firstIndex(src, /\$\$|\\\[/); },
    tokenizer: function(src) {
      var m = /^ {0,3}(?:\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\])[ \t]*(?:\n+|$)/.exec(src);
      if (m) return { type: 'mathBlock', raw: m[0], text: (m[1] !== undefined ? m[1] : m[2]).trim() };
    },
    renderer: function(token) { return '<div class="math-display">' + renderMath(token.text, true) + '</div>\n'; }
  };
  var mathInline = {
    name: 'mathInline',
    level: 'inline',
    start: function(src) { return firstIndex(src, /\$|\\\(/); },
    tokenizer: function(src) {
      var m = /^\$\$([\s\S]+?)\$\$/.exec(src);
      if (m) return { type: 'mathInline', raw: m[0], text: m[1].trim(), display: true };
      m = /^\\\(([\s\S]+?)\\\)/.exec(src);
      if (m) return { type: 'mathInline', raw: m[0], text: m[1].trim(), display: false };
      // $5 と $10 のような金額を誤検出しないよう、$ の内側に空白がなく、閉じ $ の直後が数字でないものに限る
      m = /^\$(?!\s)((?:\\.|[^\\$\n])+?)(?<!\s)\$(?!\d)/.exec(src);
      if (m) return { type: 'mathInline', raw: m[0], text: m[1], display: false };
    },
    renderer: function(token) { return renderMath(token.text, token.display); }
  };

  // mermaid コードブロックを <div class="mermaid"> に変換するカスタムレンダラー
  marked.use({
    gfm: true,
    extensions: [mathBlock, mathInline],
    renderer: {
      code({ text, lang }) {
        if (lang === 'mermaid') {
          return '<div class="mermaid">' + escapeHtml(text) + '</div>';
        }
        return false;
      }
    }
  });

  const md = __MD_JSON__;
  const content = document.getElementById('content');
  content.innerHTML = marked.parse(md);

  try {
    document.querySelectorAll('pre code').forEach(function(el) { hljs.highlightElement(el); });
  } catch(e) {
    console.error('hljs highlighting error:', e);
  }

  // スクリプト読み込みエラーや mermaid 描画エラー時でも必ず data-ready をセット
  function markReady() {
    requestAnimationFrame(function() { document.body.setAttribute('data-ready', 'true'); });
  }
  var _fallbackTimer = setTimeout(markReady, 25000);
  try {
    mermaid.initialize({ startOnLoad: false });
    mermaid.run({ querySelector: '.mermaid' }).then(function() {
      clearTimeout(_fallbackTimer);
      markReady();
    }).catch(function(e) {
      console.error('mermaid rendering error:', e);
      clearTimeout(_fallbackTimer);
      markReady();
    });
  } catch(e) {
    console.error('mermaid init error:', e);
    clearTimeout(_fallbackTimer);
    markReady();
  }
</script>
</body>
</html>"""
