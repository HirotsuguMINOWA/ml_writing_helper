# ML Writing Helper

[English] | [[日本語](ReadMe.ja.md)]

## Summary

This package is a helper tool for writing documents and papers using Markup Language (ML) such as LaTeX, HTML, or Markdown.



## Function

1. Image insertion support 
   1. This can convert .pptx/.ppt files created by PowerPoint or LibreOffice into image files such as .eps, .pdf, .png and so on.
   1. This can convert PlantUML files (.pu/.puml) into image files as well.
1. Cropping
   1. This can remove outline white space in the above conversion.
1. Monitoring specific folders and copy if inside files are changed
   1. This can copy files such as .bib file exported from document manager to target folder by detecting their change or export and so on.
1. Grayscale
   1. This can convert to gray scale image.
1. Document conversion
   1. This can convert Markdown (.md) / HTML files into PDF, HTML or DOCX when they change, rendering mermaid / PlantUML diagrams, math (KaTeX) and Marp / Slidev slides.
1. SCORM 1.2 quiz
   1. This can convert single-choice quizzes written in Markdown into SCORM 1.2 packages (.zip) for an LMS.
   1. Answers are graded automatically (points per question, passing score) and the score is sent to the LMS.


## Build package

- The below build command will be executed with `pyproject.toml` and Nuitka.

```bash
python -m build --wheel
```

GitHub Actions builds Python 3.12 and 3.13 wheels for Linux x86_64, Windows
AMD64, and macOS x86_64 and arm64. The macOS wheels are built on separate
native Intel and Apple Silicon runners.

### Version

The version is the date (`YYYY.MM.DD`) on which the code was last changed, stored in `VERSION.txt`.
Building or installing (`pip install .`, `python -m build`) only reads this file.

The git hook `.githooks/pre-commit` updates `VERSION.txt` and adds it to the commit when the commit
changes `src/`, `pyproject.toml` or `build_backend.py`. Enable it once per clone:

```bash
git config core.hooksPath .githooks
```

Commits made on the same day share the same version.

## CI / CD (GitHub Actions)

The `.github/workflows/build.yml` workflow runs three jobs:

- **build-wheel** — builds wheels with `cibuildwheel` for each OS/arch in the matrix
  (Linux x86_64, macOS Intel x86_64, macOS Apple Silicon arm64, Windows AMD64)
  and uploads them as artifacts.
- **test** — installs the `dev` extra and runs the unit tests
  (`test/test_doc_conv.py` and `test/test_monitor_option.py`).
- **release** — only on a `v*` tag: it waits for **both** `build-wheel` and `test`
  to succeed, downloads the wheel artifacts, and publishes them as a GitHub
  Release (with auto-generated release notes).

Triggered on push to `main` / `master` / `dev`, on pull requests to those
branches, on `v*` tags (which create the release), and via "Run workflow"
(`workflow_dispatch`). The `release` job never runs without a passing build and
test, so a failed test blocks publishing.

## Setup

### Requirements

Please install the following software before using this package.

1. LibreOffice
1. PlantUML (only for converting .pu/.puml, e.g. `brew install plantuml`)

## CLI


### Caution for CLI

- CLI run can do one task only per one process.
- If your want to do multi tasks in CLI, you run this app to do each task.
  - If you want to do multi tasks, you had better to use `--json` mode.


### main command (`ml_writing_helper`)

All functions are provided by the single command `ml_writing_helper`
(the former `watch4ml` and `convert4ml` were merged into it; `--watch` decides run-once or keep-watching).

Choose how to run with one of the following options. They cannot be combined.

| Command                                                        | Behavior                                                                                          |
| -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `ml_writing_helper` (no argument) / `ml_writing_helper --help` | Show the help message                                                                             |
| `ml_writing_helper --json [PATH]`                              | Tasks from the json file. Without PATH, `./ml_writing_helper.json` is used                        |
| `ml_writing_helper --json '{...}'`                             | Tasks from a JSON string (see below)                                                              |
| `ml_writing_helper --mode img_conv [params...]`                | Mode `img_conv`: one figure conversion task from CLI parameters                                   |
| `ml_writing_helper --mode copy [params...]`                    | Mode `copy`: copy tasks from CLI parameters                                                       |
| `ml_writing_helper --mode doc_conv [params...]`                | Mode `doc_conv`: one document conversion task from CLI parameters                                 |
| `ml_writing_helper --mode scorm [params...]`                   | Mode `scorm`: build SCORM 1.2 packages from Markdown quizzes (see [Mode: scorm](#mode-scorm))     |
| `ml_writing_helper --conf-maker-web [PATH]`                    | Create/edit the json file in a web UI (browser). Without PATH, `./ml_writing_helper.json`         |
| `ml_writing_helper --conf-maker-cli [PATH]`                    | Create/edit the json file interactively in the terminal. Without PATH, `./ml_writing_helper.json` |

- The parameters of `--mode` (`--src`, `--ext`, `--root`, `--log-level`, ...) can be used only with `--mode`. With `--json` or `--conf-maker-*`, write them in the json file instead.
- To run multiple tasks at once (e.g. img_conv and copy), use the json file.

#### Run once or keep watching (`--watch`)

- Without `--watch`, all tasks run once (files that need it are converted / copied) and the command exits.
- With `--watch`, the command keeps running and processes files whenever they change. Stop it with Ctrl+C.
- `--watch` can be added to any of `--json`, `--mode`, `--conf-maker-web`, `--conf-maker-cli`.
- In the json file, write `"monitor": true` instead. Watching continues if either `--watch` or `"monitor": true` is given.

```bash
ml_writing_helper --mode doc_conv --src docs --dst docs_out            # convert once and exit
ml_writing_helper --mode doc_conv --src docs --dst docs_out --watch    # keep watching
ml_writing_helper --json --watch                                       # tasks from ./ml_writing_helper.json, keep watching
```

#### Creating the json file (`--conf-maker-web` / `--conf-maker-cli`)

- `--conf-maker-web`: opens a form in the browser. Add tasks, check the preview, then press "保存して実行" (save and run) or "保存のみ" (save only). The "monitor" checkbox sets `"monitor"` in the json file.
- `--conf-maker-cli`: asks each setting in the terminal. Press Enter to accept the default shown in `[ ]`. Invalid answers (e.g. a folder that does not exist) are asked again. After saving, you can run the tasks right away.
- If the file already exists, its content is loaded as the initial values and is overwritten when you save.
- If PATH is a folder, `ml_writing_helper.json` is created in it.

#### json instruction

`--json` takes either a json file path or a JSON string:

- If the value starts with `{`, it is parsed as a JSON string and run as the task instruction.
- Otherwise it is treated as a json file path.
- Without a value (`ml_writing_helper --json`), `./ml_writing_helper.json` is used.

Multiple tasks can be defined in one file. Relative paths are resolved from `root`, which is resolved from the json file's directory (for a JSON string, from the current directory).

```json
{
  "root": ".",
  "observer": "polling",
  "sleep_sec": 1.0,
  "log_level": "INFO",
  "monitor": true,
  "tasks": [
    {"type": "img_conv", "src": "fig_src", "dst": "fig_gen", "ext": "pdf", "gray": true, "crop": true},
    {"type": "img_conv", "src": "slides", "dst": "fig_gen", "ext": "eps"},
    {"type": "copy", "src": "~/Documents/BibTexExported", "dst": "bib", "exts": ["bib"], "diff_sec": 10},
    {"type": "doc_conv", "src": "docs", "dst": "docs_out", "ext": ["pdf", "html"]}
  ]
}
```

| Task key       | Type                                       | Default         | Description                                                                   |
| -------------- | ------------------------------------------ | --------------- | ----------------------------------------------------------------------------- |
| `type`         | `img_conv` / `copy` / `doc_conv` / `scorm` | required        | Task kind                                                                     |
| `src`, `dst`   | path                                       | required        | Watched dir / output dir (copy also accepts a source file; copy destination must exist) |
| `ext`          | string                                     | `pdf`           | `img_conv` only. eps, pdf, png, jpg, jpeg, gif, bmp, tiff                     |
| `gray`, `crop` | bool                                       | `false`, `true` | `img_conv` only                                                               |
| `exts`         | list                                       | `["bib"]`       | `copy` only. Extensions to copy                                               |
| `diff_sec`     | int                                        | `10`            | `copy` only. Skip when src/dst timestamps differ by this many seconds or less |
| `sync_dst`     | bool                                       | `false`         | `copy` / `doc_conv` only. Same as `--sync-dst` (see [Sync and link check](#sync-and-link-check-copy--doc_conv)) |
| `check_link`   | bool                                       | `false`         | `copy` / `doc_conv` only. Same as `--check-link` (see [Sync and link check](#sync-and-link-check-copy--doc_conv)) |

- For `doc_conv` keys, see [Mode: doc_conv](#mode-doc_conv). For `scorm` keys, see [Mode: scorm](#mode-scorm).
- `mode` can be used instead of `type` (same meaning as the CLI mode).
- In `copy` tasks, `ext` can be used instead of `exts` (string or list).

##### JSON string (`--json '{...}'`)

The same format as the json file. A single task can also be written at the top level with `mode` (shorthand):

```bash
# single task (shorthand)
ml_writing_helper --json '{"mode": "copy", "src": "~/Documents/BibTexExported", "dst": "bib", "ext": "bib"}'

# multiple tasks (same format as the json file)
ml_writing_helper --json '{"tasks": [{"mode": "img_conv", "src": "fig_src", "dst": "fig_gen", "ext": "pdf"}, {"mode": "copy", "src": "~/Documents/BibTexExported", "dst": "bib"}]}'
```

Top-level `monitor` (bool, default `false`): `true` keeps watching for changes, `false` runs all tasks once and exits.

Wrap the JSON string in single quotes `'...'` so that the shell passes the double quotes as they are.

#### CLI instruction (`--mode`)

```bash
ml_writing_helper --mode [img_conv|copy|doc_conv|scorm] [sub parameters...] [--root [root PATH]]

# fig_src/ -> fig_gen/ as grayscale .pdf
ml_writing_helper --mode img_conv --ext pdf --gray

# copy exported .bib into bib/
ml_writing_helper --mode copy --src ~/Documents/BibTexExported --dst bib

# copy selected bibliography files into bib/
ml_writing_helper --mode copy --src references/a.bib --src references/b.bib --dst bib

# docs/**/*.md -> docs_out/**/*.pdf and .html
ml_writing_helper --mode doc_conv --src docs --dst docs_out --ext pdf --ext html

# write to multiple output directories
ml_writing_helper --mode doc_conv --src docs --dst docs_out --dst backup/docs --ext pdf

# quiz.md -> quiz_scorm12.zip (SCORM 1.2)
ml_writing_helper --mode scorm --src quiz.md --dst quiz_scorm12.zip
```

##### Common parameters

Available in every mode (e.g. `ml_writing_helper --mode copy --src a --dst b --log-level DEBUG`).

| Option             | Default             | Description                                                                                                  |
| ------------------ | ------------------- | ------------------------------------------------------------------------------------------------------------ |
| `--observer`       | `polling`           | watchdog backend (`polling` is cloud-storage friendly, `native` is lighter)                                  |
| `--sleep-sec`      | `1.0`               | Main loop sleep time                                                                                         |
| `--diff-sec`       | `10`                | Skip when src/dst timestamps differ by this many seconds or less                                             |
| `--log-level`      | `INFO`              | Console log level                                                                                            |
| `--root root_PATH` | current folder(".") | The base PATH for this app to understand relative PATH                                                       |
| `--watch`          | off                 | Keep watching for changes. Without it, run once and exit (can also be used with `--json` / `--conf-maker-*`) |

##### Mode: img_conv

This mode converts src path's images (e.g.: .pptx, .png, .puml) into dest path with format (e.g.: .eps, .pdf)

- PDF cropping uses pdfCropMargins. PyMuPDF is restricted to versions before 1.28.2 until pdfCropMargins replaces its deprecated `fitz` import.
- PlantUML (.pu/.puml): needs the `plantuml` command. png/pdf/eps are output directly by PlantUML (pdf/eps keep vector), while jpg/jpeg/gif/bmp/tiff and `--gray` go through a PNG rendering. Cropping is not applied (PlantUML output has no outer margin). If one file has multiple diagrams, only the first one is output.
- Mermaid (.mmd, .mermaid, or `*_mermaid.md` containing exactly one fenced Mermaid block): no Node.js is required: the bundled mermaid.js is rendered with Playwright's headless Chromium (installed automatically on first use). If `mmdc` (Mermaid CLI) is installed and works, it is used first. EPS is vector when Poppler's `pdftops` is installed; otherwise it falls back to a 300 dpi raster EPS with a warning. PDF retains vector output; other image formats and `--gray` use a PNG intermediate. `--no-crop` disables extra trimming of raster output; PDF and EPS use Mermaid's fitted page.
  If `mmdc` cannot find Puppeteer, rendering falls back to bundled mermaid.js; no action is needed if that succeeds. To use `mmdc` instead, install Puppeteer in the same npm environment: for a global installation with the same npm prefix, run `npm install -g puppeteer`; for a local installation, run `npm install puppeteer` in the `mmdc` package directory.

| Option      | Default   | Description                                             |
| ----------- | --------- | ------------------------------------------------------- |
| `--src SRC` | `fig_src` | Figure source file or directory. Once only             |
| `--dst DIR` | `fig_gen` | Figure output dir (created if missing). Once only       |
| `--ext FMT` | `pdf`     | Output format: eps, pdf, png, jpg, jpeg, gif, bmp, tiff. Repeatable |
| `--gray`    | off       | Convert to grayscale                                    |
| `--no-crop` | off       | Disable cropping                                        |

When a file is specified, only that file is converted and watched; the output is placed directly in `--dst`.
Repeat `--ext` to generate multiple formats, e.g. `--ext .png --ext .eps`.

##### Mode: copy

This mode copies the files of src path into the dest path. The subfolder structure of src is kept under dst (e.g. `docs/a/x.bib` → `out/a/x.bib`).

| Option        | Default    | Description                                                                                                   |
| ------------- | ---------- | ------------------------------------------------------------------------------------------------------------- |
| `--src SRC`   | (required) | Source file or directory. Repeatable                                                                          |
| `--dst DST`   | (required) | Copy changed files to DST. Repeatable: paired with `--src` in order, or a single `--dst` receives all `--src` |
| `--ext EXT`   | `bib`      | Extension to copy. Repeatable                                                                                 |
| `--sync-dst`  | off        | Make DST match the SRC folder layout and delete DST files that have no SRC counterpart (see below)            |
| `--check-link`| off        | Warn about http(s) links in `.md` / `.html` files under SRC that do not return status 200 (see below)         |

- Behavior change: earlier versions copied every file flat into DST (`docs/a/x.bib` → `out/x.bib`). Files are now placed at the same relative path as in SRC, even without `--sync-dst`.
- A source file is copied by name into a destination directory; only that file is watched. `--ext` still applies (default: `bib`). Source files and directories can be mixed. `--sync-dst` cannot be used with a source file. The destination must already exist.

When `--src` and `--dst` are given multiple times, they are matched as follows:

- If both counts are the same, they are paired in the given order (e.g. `--src a --dst x --src b --dst y` copies a→x and b→y).
- If only one `--dst` is given, every `--src` is copied into it.
- Any other combination of counts is an error.

##### Mode: doc_conv

This mode converts documents (`.md`, `.html`) under src (subfolders included) into PDF / HTML / DOCX when they change.
The folder structure under src is reproduced in dst.

| Option         | Default         | Description                                                                                    |
| -------------- | --------------- | ---------------------------------------------------------------------------------------------- |
| `--src DIR`    | `.`             | Document source dir (subfolders included). Once only                                           |
| `--dst DIR`    | same as `--src` | Output dir (created if missing). Repeatable; all destinations receive the same conversion      |
| `--ext FMT`    | `pdf`           | Output format: pdf, html, docx, epub. Repeatable (e.g. `--ext pdf --ext html`)                 |
| `--engine`     | `auto`          | `auto` / `pandoc` / `playwright` / `marp` / `slidev` (see below)                               |
| `--pattern`    | `*.md`          | File names to convert. `*` matches any characters. Repeatable (e.g. `"*_marp.md"`, `"*.html"`) |
| `--header TEX` | Japanese header | TeX header file passed to pandoc for PDF. Repeatable                                           |
| `--sync-dst`   | off             | Make DST match the SRC folder layout and delete DST files that have no SRC counterpart (see below) |
| `--check-link` | off             | Warn about http(s) links in `.md` / `.html` files under SRC that do not return status 200 (see below) |
| `--check-miss-bracket` | off | Warn when generated PDF / HTML / DOCX / EPUB output retains an odd number of Markdown `**` or `__` emphasis markers on a line (closed-emphasis notation `**text**` / `__text__`) |
| `--no-autol-fix-decoration` | off (fix on) | Disable the automatic decoration fix. By default, when `**text**` / `__text__` remains as literal text in a generated PDF / HTML / DOCX / EPUB (e.g. `**「強調」**です`, `これは__強調__です`), half-width spaces are inserted on both sides (` **text** `) in a temporary copy of the Markdown and the file is converted again. The source `.md` is never modified. For browser-rendered HTML (playwright engine), spans that CommonMark would not render as emphasis are fixed. `--no-auto-fix-decoration` is also accepted |

json task keys (`"type": "doc_conv"`):

| Task key      | Type          | Default         | Description                                                                                  |
| ------------- | ------------- | --------------- | -------------------------------------------------------------------------------------------- |
| `src`         | path          | required        | Watched dir (subfolders included)                                                            |
| `dst`         | path / list   | same as `src`   | One or more output dirs; a list writes the same converted files to every destination          |
| `ext`         | string / list | `"pdf"`         | pdf, html, docx, epub                                                                        |
| `engine`      | string        | `"auto"`        | auto, pandoc, playwright, marp, slidev                                                       |
| `pattern`     | string / list | `"*.md"`        | File names to convert                                                                        |
| `header`      | path / list   | Japanese header | TeX header file(s) for pandoc PDF                                                            |
| `marp_header` | path / list   | none            | YAML fragment file(s) added to the Marp frontmatter                                          |
| `copy_exts`   | list          | none            | Extensions copied to dst as they are (e.g. `["png", "jpg"]` for images referenced from HTML) |
| `diff_sec`    | int           | `10`            | At startup, convert only when src is newer than the output by more than this many seconds    |
| `sync_dst`    | bool          | `false`         | Same as `--sync-dst` (see [Sync and link check](#sync-and-link-check-copy--doc_conv)) |
| `check_link`  | bool          | `false`         | Same as `--check-link` (see [Sync and link check](#sync-and-link-check-copy--doc_conv)) |
| `check_miss_bracket` | bool | `false` | Same as `--check-miss-bracket`; the misspelled JSON key `check_miss_brancket` is also accepted |
| `auto_fix_decoration` | bool | `true` | `false` is the same as `--no-autol-fix-decoration` |

`engine: auto` chooses the converter for each file:

| File                                               | pdf                   | html         | docx   | epub   |
| -------------------------------------------------- | --------------------- | ------------ | ------ | ------ |
| Marp (`marp: true` in frontmatter)                 | marp                  | marp         | pandoc | pandoc |
| Slidev (frontmatter with `theme:` / `layout:` ...) | slidev                | browser HTML | pandoc | pandoc |
| contains ` ```mermaid ` / ` ```plantuml ` blocks   | playwright            | browser HTML | pandoc | pandoc |
| others                                             | pandoc (lualatex)     | browser HTML | pandoc | pandoc |
| `.html` (when `--pattern "*.html"`)                | Chrome headless print | copied as is | pandoc | pandoc |

- "browser HTML" embeds marked.js / mermaid.js / highlight.js / KaTeX from CDN, so viewing it needs an internet connection.
- Mermaid and PlantUML blocks in Markdown are rendered through the browser output path even when `engine: pandoc` is selected. Mermaid.js needs an internet connection; PlantUML is rendered locally with the `plantuml` command when available, including named diagrams such as `@startuml diagram_name`.
- PDF output with diagram blocks uses Playwright when available, and Chrome/Chromium HTML printing when Playwright is unavailable.
- EPUB is always converted by pandoc (`epub3`). Mermaid / PlantUML blocks are not rendered in EPUB and remain as code blocks. The language defaults to `ja`; a `lang` set in the document's frontmatter is overridden by this default, because it is passed as `--metadata lang=ja`.
- Math is rendered by default with every engine; no option is needed. `$...$` / `\(...\)` are inline math and `$$...$$` / `\[...\]` are display math (amounts such as `$5` and `$` inside code are left as text).
  - browser HTML / playwright PDF: KaTeX
  - pandoc HTML: MathJax (`--mathjax` is passed to pandoc automatically; viewing needs an internet connection)
  - pandoc PDF: LaTeX / pandoc DOCX: Word equations
- Existing local images referenced from Markdown (inline or reference-style image syntax, or `<img src="img.png">`, relative to the .md file) are embedded as data URIs in HTML output and playwright PDF. Remote URLs, missing files and images in code are not embedded; missing local images produce a warning. Updating an image alone does not trigger a document rebuild; update the Markdown file to regenerate the output.
- Line break only in PDF: write `<!-- pdf-br -->` in the Markdown where the line should break (e.g. `first half<!-- pdf-br -->second half`).
  - It becomes a line break in PDF with every engine, also in table cells. Repeat it for more breaks; written as a paragraph of its own, it adds vertical space.
  - In HTML / DOCX / EPUB it is removed: neither the directive nor the line break appears. Other Markdown viewers do not show it either, because it is an HTML comment.
  - It is left as is inside code blocks and inline code. It has no effect in `.html` input.
- Files in dst are not converted again when dst is inside src. Hidden files/folders and `node_modules` are skipped.
- While watching, a file is converted when it is newer than its output.
- If a tool is missing, a warning is shown and pandoc is used instead where possible.

##### Sync and link check (copy / doc_conv)

`--sync-dst` and `--check-link` work with `--mode copy` and `--mode doc_conv`, in the json file (`sync_dst` / `check_link`), and in `--json '{...}'`. Using them with other modes is an error.

- `--sync-dst`: makes DST match the SRC folder layout.
  - DST files whose relative path does not exist under SRC are deleted, and folders left empty are removed.
  - Runs once at startup, not on every watch event.
  - On a terminal, the list is shown and you are asked `[y/N]` (default: No). When not on a terminal (cron, CI, piped input), nothing is deleted and a warning is shown.
  - Every file under SRC is kept, whatever `--ext` / `--pattern` says. Hidden files/folders, `node_modules` and `__pycache__` are ignored on both sides, so they are never deleted.
  - Refused with an error when DST is the same folder as SRC, SRC is inside DST, or DST is a file.
- `--check-link`: checks the http(s) links in `.md` and `.html` files under SRC (links inside code blocks are included).
  - Redirects are followed, and the final status is judged. Any status other than 200 (including errors and timeouts) is shown as `[check-link] <file>: <url> → <status>` with a warning.
  - Warnings only: the command still exits with 0.
  - Checked for each file at startup and again whenever the file changes in `--watch`.
- When both are given, `--sync-dst` runs first and then `--check-link`.

Requirements for doc_conv (only what you use):

- pandoc + LuaLaTeX (PDF): `brew install pandoc` and `brew install --cask mactex-no-gui` / `sudo apt-get install pandoc texlive-luatex texlive-lang-japanese`
- playwright (mermaid / PlantUML in PDF): `pipx inject ml_writing_helper playwright` (or `pip install "ml_writing_helper[doc]"`), then `playwright install chromium`. If Chromium is missing, it is installed automatically on first use.
- PlantUML: `brew install plantuml`
- Marp: `npm install -g @marp-team/marp-cli` (or `npx` is used)
- Slidev: `npm install -g @slidev/cli` (or `npx` is used)
- Chrome / Chromium (`.html` → PDF)

##### Mode: scorm

This mode converts Markdown quizzes (single-choice questions) into SCORM 1.2 packages (`.zip`) that can be uploaded to an LMS (e.g. Moodle) as course material.
When a learner submits the quiz, it is graded automatically and the result is sent to the LMS through the SCORM 1.2 API (see [Grading](#grading)).

| Option       | Default           | Description                                                                                                                                |
| ------------ | ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `--src PATH` | `.`               | A Markdown quiz file, or a folder (files matching `--pattern` directly under it). Once only                                                |
| `--dst PATH` | folder of `--src` | Output folder (created if missing), written as `<name>_scorm12.zip`. When `--src` is a file, a `.zip` path can be given instead. Once only |
| `--pattern`  | `*.md`            | File names to convert when `--src` is a folder. Repeatable (e.g. `"*_quiz.md"`)                                                            |
| `--watch`    | off               | Keep running and rebuild the package whenever a quiz file is updated (stop with Ctrl+C)                                                    |

```bash
# one file -> quiz_scorm12.zip (run once and exit)
ml_writing_helper --mode scorm --src quiz.md --dst quiz_scorm12.zip

# every quiz/*_quiz.md -> scorm_out/<name>_scorm12.zip, and keep rebuilding when they are updated
ml_writing_helper --mode scorm --src quiz --dst scorm_out --pattern "*_quiz.md" --watch
```

json task keys (`"type": "scorm"`): `src` (required), `dst` (default: folder of `src`), `pattern` (string / list, default `"*.md"`), `diff_sec` (int, default `10`).

```json
{"monitor": true, "tasks": [{"type": "scorm", "src": "quiz", "dst": "scorm_out", "pattern": "*_quiz.md"}]}
```

Quiz format:

- `# Title` (optional, before the first question): the quiz title. Without it, the file name is used.
- `## Question title`: starts a question. The lines below it (until the choices) are the question text (`**bold**`, `*italic*`, `` `code` `` are supported).
- `- [ ] A. choice`: a choice labeled with an uppercase letter. Mark the correct one with `[x]`.
- Each question needs 2 or more choices and exactly 1 correct answer. Labels must not be duplicated in a question.
- `## Question title [5点]` (or `[5pt]`, `[5 points]`, full-width `［5点］` too): the points of the question (positive number, decimals allowed). Without it, the question is worth 1 point. The suffix is not shown in the title.
- Front matter (optional, at the very top, between `---` lines, written as `key: value`):

| Key                                          | Default | Description                                                                                                    |
| -------------------------------------------- | ------- | -------------------------------------------------------------------------------------------------------------- |
| `passing_score` (aliases `pass_score`, `mastery_score`, `合格点`) | none    | Passing score (0-100, on the 100-point scale). When set, the result is `passed` / `failed` and it is written to the manifest as `adlcp:masteryscore` |
| `show_answers` (alias `正解表示`)                    | `true`  | Show the correct answer of wrong questions after submission (`true` / `false`). Correct/incorrect is always shown |

```markdown
---
passing_score: 60
show_answers: true
---
# Python basics

## What is a variable? [2点]
A mechanism to **store** a value.
- [ ] A. A function
- [x] B. A named storage area

## What is a type?
- [x] A. The kind of data
- [ ] B. A file
```

- If a file does not follow the format, an error is logged and that file is skipped (other files are still converted).
- At startup, a package is rebuilt only when the quiz is newer than it by more than `--diff-sec` seconds. While watching (`--watch`), it is rebuilt whenever the quiz is newer.

###### Grading

- The quiz can be submitted only after all questions are answered. Score = earned points / total points x 100 (rounded to 2 decimals). In the example above (2 + 1 = 3 points), answering only the first question correctly gives 66.67.
- After submission, each question is marked correct / incorrect (with the correct answer when `show_answers` is `true`), and the score, points and pass/fail are shown. The answers can no longer be changed.
- Data sent to the LMS (SCORM 1.2):

| Element                                                        | Value                                                                                   |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `cmi.core.score.raw` / `score.min` / `score.max`               | Score (0-100) / `0` / `100`                                                             |
| `cmi.core.lesson_status`                                       | `incomplete` when opened; after submission `passed` / `failed` with `passing_score`, otherwise `completed` |
| `cmi.interactions.N.*`                                         | Per question: `id`, `time`, `type` (`choice`), `correct_responses.0.pattern`, `weighting` (points), `student_response`, `result` (`correct` / `wrong`), `latency` |
| `cmi.suspend_data`                                             | The submitted answers. When the learner opens the same attempt again, the result is shown instead of a new quiz |
| `cmi.core.session_time`, `cmi.core.exit`                       | Sent when the page is closed, followed by `LMSFinish`                                   |

- In Moodle, keep the SCORM activity's maximum grade at 100 and set "Grading method" to "Highest grade" (the score is reported on a 100-point scale). To allow retries, set the number of attempts in the activity settings: each new attempt starts with an empty quiz.
- Without an LMS (opening `index.html` directly in a browser), the quiz is still graded and the result is shown, but nothing is saved.


### single file conversion (legacy subcommand)

These legacy subcommands still work but are not shown in `--help`. Use `--mode` instead.

- `ml_writing_helper convert src_path dst_dir to_fmt [--gray] [--no-crop]`
- The subcommand name can be omitted: `ml_writing_helper src_path dst_dir to_fmt` (as the former `convert4ml`)
- `ml_writing_helper monitor src_dir dst_dir to_fmt` watches one folder and keeps watching without `--watch`

## Install

Install requirements
1. LibreOffice
   1. Windows10 or above: `winget install LibreOffice`
   2. MacOS: `brew install --cask libreoffice`
   3. Linux: `sudo apt-get install libreoffice`
   4. Manual install...
2. poppler (used by pdf2image): `brew install poppler` / `sudo apt-get install poppler-utils`
3. this package (pipx recommended):
   1. From a local checkout: `pipx install .` (update: `pipx install --force .`)
   2. From a built wheel: `pipx install dist/ml_writing_helper-<ver>-<tag>.whl`
   3. From GitHub: `pipx install git+https://github.com/HirotsuguMINOWA/ml_writing_helper.git`


## Usage

![usage instruction gif](attachment/usage70.gif)

### Preparation

- Make a rule file for support. 
  - Save this code to ,for example, `start_watcher.py`
1. `python [below code]`
    ```python
    from ml_writing_helper import Monitor
    from pathlib import Path
    manu_path = Path(__file__).resolve().parent # manuscript_path as hiro_watcher
    o=Monitor()

    # Conversion .pptx in fig_src dir TO fig_gen dir.
    o.set_monitor(
     src_dir=manu_path.joinpath("fig_src")
     ,dst_dir=manu_path.joinpath("fig_gen")
     ,to_fmt=".eps" # .png, .pdf and so on.
    )

    # Copy document manager(mendeley/zotero...) exported .bib is copied to manu_path
    o.set_monitor(
      src_dir="/usr/<username>/Documents/BibTexExported"
      ,dst_dir=manu_path
      ,to_fmt=".bib"
    )

    o.start_monitors()
    ```
   
### Usage example from terminal
1. Install this package.
2. `python start_watcher.py`
  
### Usage example from Visual Studio SCode(VSC)
1. Setup
    1. Install PlugIn "CodeRunner(`formulahendry.code-runner`)" to VSC.
2. Settings
   1. Setup path of python interpreter @ `.vscode/settings.json`
      - `.vscode/settings.json`
        ```json
        {
          "code-runner.executorMap": {
            "python": "/Users/YOUR_USER_ID/pyenv/ml_writing_helper/bin/python",
          }
        }
        ```
3. Run a rule file `start_watcher.py`
   1. 'Cmd(Ctrl)+Opt(Alt)+N' to run `start_watcher.py`
   2. Or autorun if combines with `philfontaine.autolaunch`?

# Troubleshooting / Tips

## eps over pdf for LaTeX

- Reason: displays at proper size
- In pdf, `\linewidth` does not fit in the width (multiple columns) correctly, probably because the size of pdf is not correctly obtained.
  - Compared to png, it is easier to use eps or .xbb, because the bounding box is not necessary to specify the size.
  - In IEICE templates, the above size acquisition failure may be the reason why the image is normally output as an image and buried in the text.

## **Cropping(White space remove) failed**

### Cause

1. Invisible frame in the target image

## Slide-to-Img conversion failed

### Cause

1. If you use format `pdf`, change to **`.png`**.
    1. Current version fails to crop pdf files.

### EPS conversion

During image-to-EPS conversion, RGBA, grayscale-alpha, palette, and other Pillow modes that EPS does not accept directly are normalized to RGB or L. Transparent areas are composited onto white.

## PowerPoint file to image(PDF included) has low quality

1. MacOS: LibreOfficeVanilla is not verified?
    1. This edition was removed the conversion function.
2. is the image quality down when you open that .pttx in LibreOffice?
    1. even if the image quality is not reduced on PowerPoint, the image quality may be reduced when opened in LibreOffice, which could be solved by reworking the document.
    2. a PowerPoint file can be converted to PNG in PowerPoint and then converted to eps in this script.
3. MacOS: LibreOffice application verification not finished?
    1. after installing from Homebrew, if you use LibreOffice without completing the application validation, the image quality will be low.
