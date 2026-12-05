import re
import shlex
import shutil
import subprocess
import tempfile
from enum import StrEnum
from pathlib import Path
from subprocess import check_output, STDOUT

from PIL import Image, ImageChops
from PIL.Image import Image as ImageClsType
from loguru import logger
from pdf2image import convert_from_path

from pdfCropMargins import crop
from ml_writing_helper.util import Util


class SlideAndImgConverter:
    """1対1formatでの直接画像変換用クラス
    - フォーマット変換のclassmethodが主のクラス
    """
    imagic_fmt_conv_out: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".png", ".eps", ".svg")

    _ext_pluntuml: tuple[str, ...] = (".pu", ".puml")
    _cmd_plantuml: str = "plantuml"

    plantuml_fmt_out: tuple[str, ...] = (".png", ".svg", ".pdf", ".eps", ".html", ".txt", ".tex")
    mermaid_fmt_in: tuple[str, ...] = (".svg", ".png", ".pdf")
    _paths_soffice: list[str] = [
        "soffice",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        r"C:\Program Files\LibreOffice\program\soffice.exe"
    ]
    imagic_fmt_conv_in: tuple[str, ...] = (
        ".png",
        ".jpg",
        ".jpeg",
        ".png",
        ".eps",
        ".svg",
        ".pdf",
    )

    @classmethod
    def _ppaths_soffice(cls) -> tuple[Path, ...]:
        return tuple([Path(x) for x in cls._paths_soffice])

    @staticmethod
    def _run_cmd(cmd: str, short_msg: str = "", is_print: bool = True) -> str:
        """
        コマンド(CLI)の実行
        :param cmd:
        :param is_print:
        :return: output of rum
        """
        if is_print:
            logger.info("CMD(%s):%s" % (short_msg, cmd))
        tokens = shlex.split(cmd)
        try:
            output = check_output(tokens, stderr=STDOUT).decode("utf8")
        except Exception as e:
            logger.error(e)
            return "Error occurred"
        if is_print:
            logger.info("Output(%s):%s" % (short_msg, cmd))
        return output

    @classmethod
    def pdf2img(cls, src_pl: Path, dst_pl: Path) -> None:
        pages = convert_from_path(src_pl.as_posix())
        if not pages:
            raise ValueError(f"No pages found in PDF: {src_pl}")

        # PILのformatは "EPS" のようにドットなしが必要
        fmt = dst_pl.suffix.lstrip(".").upper()
        if fmt == "JPG":
            fmt = "JPEG"
        pages[0].save(dst_pl.as_posix(), format=fmt)

    @classmethod
    def plantuml2img(cls, src_pl: Path, dst_pl: Path, need_pre_proc: bool = False, gray: bool = False) -> Path | None:
        """PlantUML(.pu/.puml)を画像へ変換

        - png/svg/pdf/eps はplantumlで直接出力する(vectorを維持)
        - 上記以外(jpg, gif, bmp, tiff等)又はgray指定時は、一旦pngで出力してからPillowで変換する
        - 出力は一時フォルダで生成してからdst_plへ配置する(-oのPATHに空白等が含まれても問題ないようにlistでコマンドを渡す)
        - 1ファイルに複数図(@startuml...@enduml)がある場合、最初の図のみ出力する
        :param src_pl:
        :param dst_pl:
        :param need_pre_proc:
        :param gray: conv to gray
        :return: Output file's path. None if failed
        """
        logger.debug("Start converting plantuml")
        if need_pre_proc:
            src_pl, dst_pl = Util.preprocess(src_pl, dst_pl)
        src_pl = src_pl.resolve()
        dst_pl = dst_pl.resolve()
        cmd_path = shutil.which(cls._cmd_plantuml)
        if cmd_path is None:
            logger.error(f"{cls._cmd_plantuml} not found. Can't convert from PlantUML (e.g. `brew install plantuml`)")
            return None
        dst_fmt = dst_pl.suffix.lower()
        is_direct = dst_fmt in cls.plantuml_fmt_out and not gray
        render_fmt = dst_fmt if is_direct else ".png"
        with tempfile.TemporaryDirectory(prefix="ml_writing_helper-puml-") as tmp:
            tmp_pl = Path(tmp)
            cmd = [cmd_path, "-charset", "UTF-8", "-o", tmp_pl.as_posix(), f"-t{render_fmt[1:]}", src_pl.as_posix()]
            logger.info(f"CMD(Converting with {cls._cmd_plantuml}):{' '.join(cmd)}")
            # !include の相対PATHがsrcファイル基準で解決されるようcwdを指定
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, cwd=src_pl.parent)
            except Exception as e:
                logger.error(f"PlantUML conversion failed({src_pl.name}): {e}")
                return None
            if res.returncode != 0:
                logger.error(f"PlantUML conversion failed({src_pl.name}): {(res.stderr or res.stdout).strip()}")
                return None
            rendered = tmp_pl.joinpath(src_pl.stem + render_fmt)
            if not rendered.exists():
                outputs = sorted(tmp_pl.glob(f"*{render_fmt}"))
                if not outputs:
                    logger.error(f"PlantUML output not found: {src_pl.name}")
                    return None
                rendered = outputs[0]
            if len(list(tmp_pl.glob(f"*{render_fmt}"))) > 1:
                logger.warning(f"{src_pl.name} contains multiple diagrams. Only the first one is output.")
            if is_direct:
                _ = shutil.move(rendered, dst_pl)
            else:
                with Image.open(rendered) as im:
                    out_im = cls.remove_transparency(im.convert("RGBA")).convert("L" if gray else "RGB")
                    out_im.save(dst_pl.as_posix())
        logger.info(f"Converted {src_pl} to {dst_pl}")
        return dst_pl

    # @classmethod
    #     :param src_pl:
    #     :param dst_pl:
    #     :param to_fmt:
    #     :return:
    #     """
    #     need_conv = Tru
    # def _conv_and_crop(cls, src_pl: Path, dst_pl: Path) -> Path:
    #     """
    #     イメージを変換して、cropする。
    #     - Step by Stepな変換。もし、変換, cropの両方を_conv_with_crop_bothメソッドで行え
    #     - (注意) img変換とcropを同時にimagemagickで実現する別methodを設けた
    #     :param cls:e
    #     # path_dst = cls.mgr_conv_img(src_pl=src_pl, dst_pl=dst_pl)  # conv both crop and imgconv stimulatelly
    #     # if path_dst:
    #     #     need_conv = False
    #     """ 上記、変換が失敗した場合 """
    #     if need_conv:
    #         tmp_dst_pl = cls.util_manage_tmp_path(dst_pl)
    #         # dst_pl2, tmp_dst_pl = cls.util_update_dst_path(base_dst_pl=src_pl, fname_str_or_pl=dst_pl, fmt=to_fmt,
    #         #                                                is_tmp=True)
    #         # 変換後にcrop
    #         path_dst = cls._conv2img(src_pl=src_pl, dst_pl=tmp_dst_pl)  # , fmt_if_dst_without_ext=fmt)
    #         path_dst = cls._crop_all_fmt(src_img_pl=path_dst, dst_pl=dst_pl)
    #
    #         # Crop後に変換
    #         # path_dst = cls._crop_all_fmt(src_img_pl=src_pl, dst_pl=tmp_dst_pl)
    #         # path_dst = cls._conv2img(src_pl=path_dst, dst_pl=dst_pl)  # , fmt_if_dst_without_ext=fmt)
    #
    #         #
    #         # 下記で解像度向上させようとしたが、jpeg,pngがcropされない
    #         #
    #         # if src_pl.suffix == ".pdf":
    #         #     """
    #         #     - pdfはcropできないので、先に画像変換する。変換後があわよくばcrop_imgに対応したフォーマットなら画質落としにくい。
    #         #     - 一方、上記でなければ、先にcropする場合、元のソース画像の画像変換を行わないため、画質が落ちないと思われる
    #         #     """
    #         #     path_dst = cls._conv2img(src_pl=src_pl, dst_pl=tmp_dst_pl)  # , fmt_if_dst_without_ext=fmt)
    #         #     path_dst = cls._crop_all_fmt(src_pl=path_dst, dst_pl=dst_pl)
    #         # else:
    #         #     tmp_dst_pl = tmp_dst_pl.with_suffix(src_pl.suffix)
    #         #     path_dst = cls._crop_all_fmt(src_pl=src_pl, dst_pl=tmp_dst_pl)
    #         #     path_dst = cls._conv2img(src_pl=path_dst, dst_pl=cls.util_manage_tmp_path(dst_pl,
    #         #                                                                               is_remove_tmp_str=True))  # , fmt_if_dst_without_ext=fmt)
    #         if tmp_dst_pl.exists():
    #             tmp_dst_pl.unlink()
    #     if path_dst:
    #         return path_dst
    #     else:
    #         return None
    #     #     need_conv = False
    #     # if need_conv:
    #     #     return None  # Faild
    #     # else:
    #     #
    #     # return path_dst

    @classmethod
    def _conv_mermaid_playwright(cls, src_pl: Path, dst_pl: Path) -> bool:
        """Render Mermaid with the bundled mermaid.js in headless Chromium (no Node.js needed)."""
        from ml_writing_helper.converter.doc_converter import playwright_available

        if not playwright_available():
            return False
        from playwright.sync_api import sync_playwright

        js_pl = Path(__file__).parent / "assets" / "mermaid.min.js"
        code = src_pl.read_text(encoding="utf-8")
        fmt = dst_pl.suffix.lower()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(device_scale_factor=3)
                page.set_content('<html><body style="margin:0;background:white"><div id="out"></div></body></html>')
                page.add_script_tag(path=str(js_pl))
                svg = page.evaluate(
                    """async (code) => {
                        mermaid.initialize({startOnLoad: false});
                        return (await mermaid.render('mmd', code)).svg;
                    }""",
                    code,
                )
                if fmt == ".svg":
                    dst_pl.write_text(svg, encoding="utf-8")
                else:
                    page.evaluate("(svg) => { document.getElementById('out').innerHTML = svg; }", svg)
                    box = page.evaluate(
                        """() => { const r = document.querySelector('#out svg').getBoundingClientRect();
                                   return [Math.ceil(r.width), Math.ceil(r.height)]; }"""
                    )
                    if fmt == ".png":
                        page.locator("#out svg").screenshot(path=str(dst_pl))
                    else:
                        page.pdf(path=str(dst_pl), width=f"{box[0]}px", height=f"{box[1]}px",
                                 print_background=True, page_ranges="1")
                browser.close()
        except Exception as e:
            logger.error(f"Mermaid conversion with bundled mermaid.js failed ({src_pl}): {e}")
            return False
        return True

    @classmethod
    def conv_mermaid(cls, src_pl: Path, dst_pl: Path) -> tuple[bool, Path | None]:
        """Render a Mermaid source to SVG, PNG or PDF with Mermaid CLI."""
        if dst_pl.suffix.lower() not in cls.mermaid_fmt_in:
            logger.error("Cannot convert file type:%s. Skipped" % dst_pl.suffix)
            return False, None

        cmd_name_mermaid = shutil.which("mmdc")
        if cmd_name_mermaid is not None:
            cmd = [cmd_name_mermaid, "-i", str(src_pl.resolve()), "-o", str(dst_pl.resolve())]
            logger.info(f"CMD(Converting Mermaid): {shlex.join(cmd)}")
            try:
                result = subprocess.run(cmd, capture_output=True, text=True, cwd=src_pl.resolve().parent)
            except OSError as e:
                result = None
                logger.warning(f"mmdc failed to start ({e}). Falling back to bundled mermaid.js")
            if result is not None and result.returncode != 0:
                output = result.stderr or result.stdout
                if re.search(r"Cannot find module ['\"]puppeteer['\"]", result.stderr + "\n" + result.stdout):
                    logger.warning(
                        "mmdc could not find Puppeteer; falling back to bundled mermaid.js. "
                        "No action is needed if the fallback works. To use mmdc, install Puppeteer "
                        "in the same npm environment (for a global installation with the same npm prefix: "
                        "`npm install -g puppeteer`; for a local installation: run `npm install puppeteer` "
                        "in the mmdc package directory)."
                    )
                else:
                    logger.warning(
                        f"mmdc failed ({output.strip()[:200]}). "
                        "Falling back to bundled mermaid.js"
                    )
                dst_pl.unlink(missing_ok=True)
        if cmd_name_mermaid is None or not dst_pl.is_file() or dst_pl.stat().st_size == 0:
            if not cls._conv_mermaid_playwright(src_pl, dst_pl):
                return False, None
        if not dst_pl.is_file() or dst_pl.stat().st_size == 0:
            logger.error(f"Mermaid output not found or empty: {dst_pl}")
            return False, None
        logger.info(f"Succeeded conversion on Mermaid: {src_pl}")
        return True, dst_pl

    @classmethod
    def conv_pandoc(cls, src: Path, dst: Path) -> None:
        """
        Pandocを用いた変換
        :param src:
        :param dst:
        :return: None
        """
        cmd_pandoc = "pandoc"
        if not shutil.which(cmd_pandoc):
            logger.error("command %s was not found" % cmd_pandoc)
            return None
        # pandoc is exists after here
        cmd = cmd_pandoc + "-N -TOC-F pandoc-citeproc -F pandoc-crossref {src}".format(
            src=src
        )

    @staticmethod
    def remove_transparency(
            im: Image.Image,
            bg_color: tuple[int, int, int] = (255, 255, 255),
    ) -> Image.Image:
        """
        Taken from https://stackoverflow.com/a/35859141/7444782
        """
        # Only process if image has transparency (http://stackoverflow.com/a/1963146)
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):

            # Need to convert to RGBA if LA format due to a bug in PIL (http://stackoverflow.com/a/1963146)
            alpha = im.convert("RGBA").split()[-1]

            # Create a new background image of our matt color.
            # Must be RGBA because paste requires both images have the same format
            # (http://stackoverflow.com/a/8720632  and  http://stackoverflow.com/a/9459208)
            bg = Image.new("RGBA", im.size, bg_color + (255,))
            bg.paste(im, mask=alpha)
            return bg
        else:
            return im

    @classmethod
    def convert_for_eps(cls, im: Image.Image) -> Image.Image:
        """EPS 保存に対応するモードへ画像を正規化する."""
        if im.mode in ("L", "RGB", "CMYK"):
            return im
        if im.mode in ("RGBA", "LA", "P"):
            return cls.remove_transparency(im.convert("RGBA")).convert("RGB")
        return im.convert("RGB")

    @classmethod
    def conv_manipulation_img(
            cls,
            src_pl: Path,
            dst_pl: Path,
            do_trim: bool = True,
            gray: bool = False,
            eps_ver: int = 2,
    ) -> Path | None:
        """
        Manipulation (Convert/Crop/Gray) Image
        :param src_pl:
        :param dst_pl:
        :param do_trim:
        :param gray: conv to gray
        :param eps_ver: eps_ver2に変換する？defaultはTrue
        :return:
        """
        # if not src_pl.exists():
        #     raise Exception(f"指定ファイルが存在しない:{src_pl.as_posix()}")
        if do_trim and src_pl.suffix.lower() == dst_pl.suffix:
            logger.warning("ImageMagick変換において、Trim(Crop)付きで別Formatへ変換すると、Crop失敗する可能性あり")
        # # TODO: in,outのfmtの要チェック?いらんかも
        # conv_name = "convert"
        # conv_path = shutil.which(conv_name)
        # if not conv_path:
        #     logger.error("convert command not found")
        #     return None
        # head = ""
        # if dst_pl.suffix == ".eps" and is_eps2:
        #     head = "eps3:"  # FIXME: eps3にしている。eps3はGIFのLZW圧縮？
        # param = ""
        # if do_trim:
        #     param = "-trim"
        # cmd = "{cmd_path} {src} {param} -quality 100 -density 200 -resize 4000x4000 {head}{dst}".format(
        #     cmd_path=conv_path
        #     , param=param
        #     , head=head
        #     , src=src_pl
        #     , dst=dst_pl
        # )
        # cls._run_cmd(cmd, "Convert by ImageMagic")
        # FIXME: 中間生成ファイルを変換しようとして失敗している模様
        logger.debug(f"src: {src_pl.as_posix()}")
        logger.debug(f"dst: {dst_pl.as_posix()}")

        """
        下記は「Imageクラス」で画像データを処理を実施する
        """
        if src_pl.suffix.lower() == ".pdf":
            SlideAndImgConverter.pdf2img(src_pl=src_pl, dst_pl=dst_pl)
        else:
            """ Conversion other than pdf """
            dst_im = Image.open(src_pl.as_posix())
            if do_trim:
                dst_im = img_crop(image=dst_im)

            if src_pl.suffix.lower() == dst_pl.suffix.lower():
                logger.info("同一拡張子なので画像変換はしません。trimは実施するかも")
                return

            if dst_pl.suffix == ".eps":
                original_mode = dst_im.mode
                dst_im = cls.convert_for_eps(dst_im)
                if original_mode != dst_im.mode:
                    logger.info(
                        f'Converted EPS source figure mode "{original_mode}" to "{dst_im.mode}"')

            if gray:
                """ Convert to gray img """
                dst_im = dst_im.convert("L")

            """保存"""
            if dst_pl.suffix in (".eps", ".png", ".gif"):
                dst_im.save(dst_pl.as_posix(), lossless=True)
            else:
                dst_im.save(dst_pl.as_posix())
        return dst_pl

    @staticmethod
    def _pdf_to_raster_eps(pdf_pl: Path, eps_pl: Path, dpi: int = 300) -> None:
        """Poppler-free fallback: rasterize the first PDF page with PyMuPDF and save it as EPS."""
        import pymupdf

        with pymupdf.open(pdf_pl) as doc:
            pix = doc[0].get_pixmap(dpi=dpi, alpha=False)
        Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(eps_pl, lossless=True)

    @classmethod
    def conv_mermaid_with_crop(
            cls,
            src_pl: Path,
            dst_pl: Path,
            gray: bool = False,
            is_crop: bool = True,
    ) -> tuple[bool, Path | None]:
        """Convert a Mermaid diagram, keeping PDF/EPS vector output where possible."""
        dst_fmt = dst_pl.suffix.lower()
        if dst_fmt == ".svg" and gray:
            logger.error("Grayscale Mermaid SVG output is not supported")
            return False, None

        with tempfile.TemporaryDirectory(prefix="ml_writing_helper-mermaid-") as tmp:
            tmp_dir = Path(tmp)
            render_src = src_pl
            if src_pl.suffix.lower() == ".md":
                blocks = re.findall(r"```[ \t]*mermaid[ \t]*\r?\n(.*?)```",
                                    src_pl.read_text(encoding="utf-8"), re.DOTALL | re.IGNORECASE)
                if len(blocks) != 1:
                    logger.error(f"Expected exactly one Mermaid block in {src_pl}; found {len(blocks)}")
                    return False, None
                render_src = tmp_dir / "diagram.mmd"
                render_src.write_text(blocks[0], encoding="utf-8")

            render_fmt = ".png" if gray or dst_fmt not in (".svg", ".pdf", ".eps") else (
                ".pdf" if dst_fmt == ".eps" else dst_fmt
            )
            rendered = tmp_dir / f"diagram{render_fmt}"
            success, _ = cls.conv_mermaid(render_src, rendered)
            if not success:
                return False, None

            output = tmp_dir / f"output{dst_fmt}"
            if dst_fmt == ".eps" and not gray:
                pdftops = shutil.which("pdftops")
                if pdftops is None:
                    logger.warning("pdftops (Poppler) not found. Falling back to raster EPS (300 dpi).")
                    try:
                        cls._pdf_to_raster_eps(rendered, output)
                    except Exception as e:
                        logger.error(f"PDF to EPS conversion failed ({src_pl}): {e}")
                        return False, None
                else:
                    cmd = [pdftops, "-eps", "-f", "1", "-l", "1", str(rendered), str(output)]
                    try:
                        result = subprocess.run(cmd, capture_output=True, text=True)
                    except OSError as e:
                        logger.error(f"PDF to EPS conversion failed ({src_pl}): {e}")
                        return False, None
                    if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
                        logger.error(
                            f"PDF to EPS conversion failed ({src_pl}): {(result.stderr or result.stdout).strip()}")
                        return False, None
            elif render_fmt == ".png":
                with Image.open(rendered) as image:
                    image = cls.remove_transparency(image.convert("RGBA")).convert("L" if gray else "RGB")
                    if is_crop:
                        image = img_crop(image)
                    image.save(output)
            else:
                output = rendered
            shutil.move(output, dst_pl)
        return True, dst_pl

    @classmethod
    def crop_all_fmt(cls, src_img_pl: Path, dst_pl: Path) -> Path:
        """
        PDFとimage(png,jpeg,eps?)をcroppingする
        - 必要。なぜならImage系はPillowのImageクラスで扱えるが、PDFはファイル単位で操作しなくてはならない
        :param src_img_pl:
        :param dst_pl:
        :return: 変換後のpath名
        :rtype: Path
        """
        """ Calc path of base_dst_pl """
        # path_dst = pathlib.Path(dir_dst) / fname_str_or_pl.name
        # path_dst = pathlib.Path(dir_dst) / plib_src.with_suffix("." + cls._to_fmt).name
        if not src_img_pl.exists():
            print("[Error] %s not found" % src_img_pl)
            return Path()
        # if dst_pl.is_dir():
        #     dst_pl = dst_pl.joinpath(src_pl.name)  # if the path is dir, set src_filename_stem converted

        """ crop white space """
        # if src_pl.suffix not in [".png", ".jpeg", ".jpeg"]:
        #     logger.error("source file is not 対応してないImage magickに。")
        #     return Path()

        if src_img_pl.suffix == ".pdf":
            """
            時々pdfの自動cropは不可。原因不明。
            #TODO: ただ、sample_srcのpdfはcropできるのに、fig_genに入ったpdfはpdfcropできない。要原因を調べる事。ImageMagicで変換したPDFはcropできず？？
             - pdfcrop: AutoCrop可能. 引数にdstは指定しない、指定したsrc名+"-crop"が生成される
             - http://would-be-astronomer.hatenablog.com/entry/2015/03/26/214633
            """
            cls._crop_pdf_by_PDFCropMargin(src_pl=src_img_pl, dst_pl=dst_pl)
            # if dst_pl.exists():
            #     dst_pl.unlink()
            # shutil.move(src=src_img_pl.with_name(src_img_pl.stem + "-crop.pdf"), dst=dst_pl)

            # imagemagick mogrifyを使う->失敗
        #     shutil.copy(src_pl, dst_pl)
        #     cmd = "magick mogrify -format pdf -define pdf:use-trimbox=true {dst_path}".format(dst_path=dst_pl)
        elif src_img_pl.suffix in (".png", ".jpg", ".jpeg", ".eps"):  # pdfのcropはできない
            cls.conv_manipulation_img(src_pl=src_img_pl, dst_pl=dst_pl, do_trim=True)
            # dst_im = Image.open(src_img_pl.as_posix())
            # dst_im = img_crop(image=dst_im)
            # dst_im.save(dst_pl)
            # dst_im = Image.open(src_img_pl.as_posix())
            # dst_im = img_crop(image=dst_im)
            # dst_im.save(dst_pl)
            # cmd_name = "convert"
            # # p_conv = Path("/usr/local/bin/convert")
            # # if not p_conv.exists():
            # #     raise Exception("%s not found" % p_conv)
            # # if src_pl.suffix == ".pdf":
            # #     # url: https://www.imagemagick.org/discourse-server/viewtopic.php?t=15667
            # #     # src: mogrify -format pdf -define pdf:use-trimbox=true /TEMP/foo.pdf
            # #     trim_cmd = "-mogrify -format pdf -define pdf:use-trimbox=true"
            # # else:
            # trim_cmd = "-trim"
            # cmd = "{cmd_name} {path_in} {trim_cmd} {path_out}".format(cmd_name=cmd_name,
            #                                                           trim_cmd=trim_cmd,
            #                                                           path_in=src_img_pl,
            #                                                           path_out=dst_pl)
            # res_msg = cls._run_cmd(cmd, short_msg="Cropping CMD: %s" % cmd)
            # if res_msg:
            #     logger.info(res_msg)
        else:
            # new_path = shutil.move(fname_str_or_pl.as_posix(), dir_dst)
            logger.error("対応していないFormatをcroppingしようとして停止: %s" % src_img_pl)
            return Path()

        # if shutil.which(cmd_name) is None:
        #     logger.error("Conversion cmd(%s) is not in path " % cmd)
        # logger.debug("Cropping CMD: " + cmd)
        # tokens = shlex.split(cmd)
        # subprocess.run(tokens)
        # output = check_output(tokens, stderr=STDOUT).decode("utf8")
        # return Path(dst_pl.with_name(src_pl.name).with_suffix("%s" % to_img_fmt))
        return dst_pl

    @classmethod
    def _crop_pdf_by_PDFCropMargin(
            cls,
            src_pl: Path,
            dst_pl: Path,
            margin: int | float = 0,
    ) -> Path:
        """
        PDFをcropする。autocropも対応
        -p: margin %
        -s: input path
        -o: output path
        :param src_pl:
        :param dst_pl:
        :param margin:
        :return:
        """

        crop(["-p", f"{margin}", "-s", f"{src_pl}", "-o", f"{dst_pl}"])
        return dst_pl

    @classmethod
    def _crop_pdf_by_pdfcrop(
            cls,
            src_pl: Path,
            dst_pl: Path,
            margin: int | float = 0,
    ) -> Path:
        """
        PDFをcropする。autocropも対応
        - 別CLIのpdfcropを使用する
        :param src_pl:
        :param dst_pl:
        :param margin:
        :return:
        """
        cmd_name = shutil.which("pdfcrop")
        if cmd_name is None:
            logger.error("pdfcrop not found")
        cmd = "{cmd_name} {path_in} {path_out}".format(
            cmd_name=cmd_name, path_in=src_pl, path_out=dst_pl
        )
        # rename cropped pdf(*_crop.pdf) to dst_pl
        res_msg = cls._run_cmd(cmd, short_msg="Cropping CMD:")
        if res_msg:
            logger.info(res_msg)
        return dst_pl

    @classmethod
    def mgr_conv_slide(
            cls,
            src_pl: Path,
            dst_pl: Path,
            gray: bool,
            is_crop: bool = True,
            via_ext: str = ".png",
            div_proc: tuple[str, ...] = (".pdf", ".eps"),
    ) -> None:
        """
        スライドの変換を制御するマネージャ
        TODO: mgr_conv_slideメソッドに統一すべき。
        :param src_pl:
        :param dst_pl:
        :param is_crop:
        :param via_ext:
        :param div_proc:
        :return:
        """
        is_mediate = False
        if dst_pl.suffix in div_proc:
            """
            - 注意) PowerPoint/LibreOffice(.odp)は.pdfへ変換してPDFCropで失敗する。そのため、一度、.png経由する。
            """
            # warn = """
            #   [Warning] スライドにはPowerPoint形式(.pptx)に変換して使ってください。
            #   """
            # # print(warn)
            logger.warning(f".ppt(x)/.odpから{div_proc}への変換は{via_ext}経由で変換します。")
            # 他のフォーマット経由で変換する
            is_mediate = True
            dst_tmp_pl = dst_pl.parent.joinpath(dst_pl.stem + "_tmp" + via_ext)
            logger.info(f"tmp: {dst_tmp_pl.as_posix()}")
        else:
            dst_tmp_pl = dst_pl

        # スライド変換 ※ ただし、変換のみ
        cls._conv_slide(src_pl=src_pl, dst_pl=dst_tmp_pl)

        if is_crop:
            if is_mediate:
                # croppingを含むPDFへ変換。
                cls.mgr_conv_img(dst_tmp_pl, dst_pl, gray=gray)
            else:
                # croppingのみ
                SlideAndImgConverter.crop_all_fmt(src_img_pl=dst_tmp_pl, dst_pl=dst_pl)

        # Del mediate file
        if is_mediate:
            dst_tmp_pl.unlink()

    @classmethod
    def _conv_slide(cls, src_pl: Path, dst_pl: Path) -> None:
        """
        :param src_pl:
        :param dst_pl: ファイル/folderまでのPATH.場合分けが必要
        :return:
        """
        cmd: None | str = None
        for p_soffice in [Path(x) for x in cls._paths_soffice]:
            if p_soffice.exists():
                cmd = "'{path_soffice}' --headless --norestore --convert-to {dst_ext} --outdir '{out_dir}' '{path_src}'".format(
                    # cmd = "'{path_soffice}' --headless --convert-to {dst_ext} {path_src}".format(
                    path_soffice=p_soffice,
                    dst_ext=dst_pl.suffix[1:],  # eliminate first "."
                    # , out_dir=dir_dst
                    out_dir=dst_pl.parent.as_posix(),
                    path_src=src_pl,
                )
                break
        else:
            logger.warning(f"LibreOfficeが見つかりません。探索したPATH:{cls._paths_soffice}")
            return None
        # *****
        if src_pl.suffix.lower() in (".pptx", ".ppt"):
            logger.warning(
                "(Math) symbols may be VANISH!!!!. Please confirm generated product not to disappear symbols")
        # output = cls._run_cmd(cmd)
        output = cls._run_cmd(cmd, "CMD(slide2img): ")
        # logger.debug("CMD(slide2img):" + cmd)
        # tokens = shlex.split(cmd)
        # subprocess.run(tokens)
        # output = check_output(tokens, stderr=STDOUT).decode("utf8")
        logger.debug("Output: %s" % output)
        if output == "Error: source file could not be loaded\n":
            """なぜかLO Vanillaで出現？"""
            # raise Exception("")
            logger.error("なぜかLO Vanillaで出現？")

        # Change gen file name
        pl_out = dst_pl.parent.joinpath(src_pl.stem + dst_pl.suffix)
        shutil.move(pl_out, dst_pl)

    @classmethod
    def mgr_conv_img(cls, src_pl: Path, dst_pl: Path, gray: bool = False) -> None:
        """
        Image Conversion with other(e.g. cropping)
        FIXME: _conv_imgやらと重複しており、機能もそちらに移動している。もう、こちらは不要
        - 対象: 全ての画像, pdf, eps。それ以外の.md, .mmdなどから呼び出して使う様にすべきだろう。
        - ImageMagickのcropと画像変換を合わせ使う
        - ほぼ、ImageMagickだけでよく、PDF-Outのみ別分岐処理となった
        :param src_pl:
        :param dst_pl:
        :param gray:
        :return: 変換後のpath名
        :rtype: pathlib.Path
        """
        """ Calc path of base_dst_pl """
        # path_dst = pathlib.Path(dir_dst) / fname_str_or_pl.name
        # path_dst = pathlib.Path(dir_dst) / plib_src.with_suffix("." + cls._to_fmt).name
        if not src_pl.exists():
            logger.error(f"{src_pl} not found")
            return
        # if dst_pl.is_dir():
        #     dst_pl = dst_pl.joinpath(src_pl.name)  # if the path is dir, set src_filename_stem converted
        if (
                src_pl.suffix.lower() in cls.imagic_fmt_conv_in
                and dst_pl.suffix in cls.imagic_fmt_conv_out
                and dst_pl.suffix not in (".pdf", ".eps")
        ):
            """
            - (in,out)共にpdfのcropはできない. epsのin?,outは可
            - 処理対象
                - 一般画像(jpeg, epsなど)
                - pdf: inのみ。
            """
            SlideAndImgConverter.conv_manipulation_img(
                src_pl=src_pl, dst_pl=dst_pl, do_trim=False, gray=gray
            )
            SlideAndImgConverter.crop_all_fmt(dst_pl, dst_pl)
        else:
            """
            ★ こちらはImageMagicで直接Crop(Trim)できるfmtだけを処理する
            出力がPDFの場合のみ2段階変換(conv,crop)を実施
            pdf->image: OK!!!
                $ convert try2-crop.pdf eps2:try2-crop.eps
                >> try2-crop.eps という、トリミングされたepsができる。
                http://would-be-astronomer.hatenablog.com/entry/2015/03/26/214633
            pdfcrop機能しない事が多い？img_magickと併用でcropする事
            """
            _ = SlideAndImgConverter.conv_manipulation_img(
                src_pl, dst_pl, do_trim=True, gray=gray
            )  # TODO: 現状ImgMagickの-trimでPDFもcropされている！！
            # cls._crop_all_fmt(dst_pl, dst_pl)
        # else:
        #     logger.error("_conv_with_crop_bothがCalled.しかし何も変換せず。src:%s,dst:%s" % (src_pl, dst_pl))


class ImgConvInputType(StrEnum):
    png = "png"
    jpg = "jpg"
    jpeg = "jpeg"
    pdf = "pdf"
    pptx = "pptx"
    ppt = "ppt"
    gif = "gif"  # TODO: GIFは可？
    pu = "pu"  # PlantUML
    puml = "puml"  # PlantUML
    mmd = "mmd"
    mermaid = "mermaid"
    md = "md"


class ImgConvOutputType(StrEnum):
    eps = "eps"
    pdf = "pdf"
    png = "png"
    jpg = "jpg"
    jpeg = "jpeg"
    gif = "gif"
    bmp = "bmp"
    tiff = "tiff"


def img_crop(image: ImageClsType, debug: bool = False) -> ImageClsType:
    """
    画像を切り抜く
    - jpeg, pngは確認済み。おそらくbmpやgifも大丈夫
    - JPEGはOK
    - PNGはAチャンネルが邪魔でうまくいってない。RGBA->RGBに変えて処理するしかない。
    - Ref: https://triplepulu.blogspot.com/2015/03/pythonpil-pilautocrop.html
    :param image:
    :param debug:
    :return:
    """
    # TODO: imgConvertクラスに統合するのが良さそう
    # image = Image.open()

    # image = image.copy()
    # image.show()
    if debug:
        print("image.getpixel", image.getpixel((0, 0)))
        # getpixel(0, 0) で左上の色を取得し、背景色のみの画像を作成する
        print(f"image size:{image.size}")
    bg = Image.new(image.mode, image.size, image.getpixel((0, 0)))
    # RGBA->RGBに変換したら.difference()で画像一致しないと現れた
    # bg = Image.new('RGB', image.size, image.getpixel((0, 0)))
    # bg.show()

    # 背景色画像と元画像の差分を取得
    # ->背景と重複する箇所が黒くなる？？背景色と違うところは残るはず。
    diff = ImageChops.difference(image, bg)

    # diff.show()

    # 画像の合成する
    # https://pillow.readthedocs.io/en/3.0.x/reference/ImageChops.html
    # PIL.ImageChops.add(image1, image2, scale=1.0, offset=0)
    # Adds two images, dividing the result by scale and adding the offset. If omitted, scale defaults to 1.0, and offset to 0.0.
    # out = ((image1 + image2) / scale + offset)

    # 消してみた。もしかしたら、要るかも
    # diff = ImageChops.add(diff, diff, 2.0, -100)
    # diff = ImageChops.add(diff, diff, 1.0, 0)
    # diff.show()
    # if image.mode == "RGBA":
    #     diff.putalpha(0)
    if debug:
        print("diff.getpixel", diff.getpixel((0, 0)))
    if image.mode == "RGBA":
        """
        Aチャンネルをもつ画像はAchを取り除かないと.getbboxが期待通り動作しない
        """
        diff = diff.convert("RGB")

    # 黒背景の境界Boxを取り出すF
    bbox = diff.getbbox()
    if debug:
        print("bbox", bbox)
    # 少し余白を付ける
    # offset = 30
    # bbox2 = (bbox[0] - offset, bbox[1] - offset, bbox[2] + offset, bbox[3] + offset)
    # 元画像を切り出す
    cropped = image.crop(bbox)
    # cropped.save('cropped_edge.jpg')
    # cropped.show()
    # cropped.save(f'cropped_edge{src_img.suffix}')
    # cropped = image.crop(bbox2)
    # cropped.save('cropped_edge_offset.jpg')
    return cropped


def test_img_crop():
    src_img = Path('sandbox/fig_sample/test_large.png')
    src_im = Image.open(src_img)
    convd_im = img_crop(src_im)
    convd_im.show()


if __name__ == "__main__":
    test_img_crop()
