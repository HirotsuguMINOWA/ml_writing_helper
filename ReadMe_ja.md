# ML Writing Helper

[English](ReadMe.md) | [日本語]

## 概要

このパッケージは、LaTeX、HTML、Markdown などのマークアップ言語 (ML) を用いたドキュメントや論文の執筆を支援するツールです。



## 機能

1. 画像挿入のサポート
    1. PowerPoint または LibreOffice で作成した .pptx/.ppt ファイルを、.eps、.pdf、.png などの画像ファイルに変換できます。
    1. PlantUML ファイル (.pu/.puml) も画像ファイルに変換できます。
1. 切り抜き (トリミング)
    1. 上記の変換時に、外枠の余白 (白い余白) を除去できます。
1. 特定フォルダーの監視と、内部ファイルが変更されたときのコピー
    1. ドキュメントマネージャーからエクスポートされた .bib ファイルなどについて、変更やエクスポートを検出することで、対象フォルダーへコピーできます。
1. グレースケール化
    1. グレースケールの画像に変換できます。
1. ドキュメント変換
    1. Markdown (.md) / HTML ファイルが変更されたときに、PDF、HTML、DOCX へ変換でき、mermaid / PlantUML ダイアグラム、数式 (KaTeX)、Marp / Slidev スライドをレンダリングできます。
1. 小テストのSCORM出力
  1. Markdownで作成した単一選択式の問題をSCORM 1.2形式のZIPパッケージに変換できます。
  1. 回答は自動で採点され（問題ごとの配点・合格点に対応）、得点を LMS に送信します。


## パッケージのビルド

- 以下のビルドコマンドは、`pyproject.toml` と Nuitka を用いて実行されます。

```bash
python -m build --wheel
```

GitHub Actions では、Python 3.12 および 3.13 向けに Linux x86_64、Windows
AMD64、macOS x86_64 および arm64 の wheel をビルドします。macOS の wheel は、
Intel と Apple Silicon のネイティブランナーで個別にビルドします。

### バージョン

バージョンはコードを最後に変更した日付 (`YYYY.MM.DD`) で、`VERSION.txt` に保存されます。
ビルドやインストール (`pip install .`、`python -m build`) は、このファイルを読み込むだけです。

`src/`、`pyproject.toml`、`build_backend.py` のいずれかを変更するコミットでは、git フック
`.githooks/pre-commit` が `VERSION.txt` を更新し、そのコミットに含めます。クローンごとに 1 回、有効化してください。

```bash
git config core.hooksPath .githooks
```

同じ日のコミットは同じバージョンになります。

## CI / CD (GitHub Actions)

`.github/workflows/build.yml` ワークフローは、次の 3 つのジョブを実行します。

- **build-wheel** — `cibuildwheel` を用いて、マトリクス (Linux x86_64、macOS
  Intel x86_64、macOS Apple Silicon arm64、Windows AMD64) の各 OS/アーキテクチャで
  wheel をビルドし、成果物 (artifact) としてアップロードします。
- **test** — `dev` 追加オプションをインストールし、ユニットテスト
  (`test/test_doc_conv.py` と `test/test_monitor_option.py`) を実行します。
- **release** — `v*` タグでのみ実行: `build-wheel` と **`test`** の両方が成功するまで
  待機し、wheel 成果物を読み込んだうえで、GitHub Release として公開します
  (リリースノートは自動生成)。

`main` / `master` / `dev` ブランチへの push、それらのブランチ宛のプルリクエスト、
`v*` タグ (リリースを作成)、「Run workflow」(`workflow_dispatch`) でトリガーされます。
`release` ジョブはビルドとテストが成功しないと実行されないため、テスト失敗は
公開をブロックします。

## セットアップ

### 必要条件

このパッケージを使用する前に、以下のソフトウェアをインストールしてください。

1. LibreOffice
1. PlantUML (.pu/.puml を変換する場合のみ。例: `brew install plantuml`)

## CLI


### CLI に関する注意

- CLI の実行は、1 プロセスにつき 1 つのタスクしか実行できません。
- CLI で複数のタスクを実行したい場合は、各タスクごとにこのアプリを実行してください。
  - 複数のタスクを実行したい場合は、`--json` モードを使うことをおすすめします。


### メインコマンド (`ml_writing_helper`)

すべての機能は、単一のコマンド `ml_writing_helper` によって提供されます
(かつての `watch4ml` と `convert4ml` はこれに統合されました。1 回だけ実行するか監視を続けるかは `--watch` で指定します)。

以下のいずれかのオプションで実行方法を選択します。これらは組み合わせて使用できません。

| コマンド                                                    | 動作                                                                                              |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `ml_writing_helper` (引数なし) / `ml_writing_helper --help` | ヘルプメッセージを表示                                                                            |
| `ml_writing_helper --json [PATH]`                           | json ファイルからのタスク。PATH なしの場合、`./ml_writing_helper.json` が使用されます             |
| `ml_writing_helper --json '{...}'`                          | JSON 文字列からのタスク (下記参照)                                                                |
| `ml_writing_helper --mode img_conv [params...]`             | モード `img_conv`: CLI パラメータからの 1 つの図表変換タスク                                      |
| `ml_writing_helper --mode copy [params...]`                 | モード `copy`: CLI パラメータからのコピータスク                                                   |
| `ml_writing_helper --mode doc_conv [params...]`             | モード `doc_conv`: CLI パラメータからの 1 つのドキュメント変換タスク                              |
| `ml_writing_helper --mode scorm [params...]`                | モード `scorm`: Markdown の小テストを SCORM 1.2 パッケージに変換 ([モード: scorm](#モード-scorm)) |
| `ml_writing_helper --conf-maker-web [PATH]`                 | Web UI (ブラウザ) で json ファイルを作成/編集。PATH なしの場合、`./ml_writing_helper.json`        |
| `ml_writing_helper --conf-maker-cli [PATH]`                 | ターミナルで対話的に json ファイルを作成/編集。PATH なしの場合、`./ml_writing_helper.json`        |

- `--mode` のパラメータ (`--src`、`--ext`、`--root`、`--log-level` など) は、`--mode` と同時に使用するのみ可能です。`--json` や `--conf-maker-*` の場合は、代わりに json ファイルに記述してください。
- 複数のタスクを一度に実行する (例: img_conv と copy) には、json ファイルを使用してください。

#### 1 回だけ実行するか監視を続けるか (`--watch`)

- `--watch` なしの場合、すべてのタスクが 1 回だけ実行され (必要なファイルが変換 / コピーされる)、コマンドは終了します。
- `--watch` 付きの場合、コマンドは継続して動作し、ファイルが変更されるたびに処理を行います。停止するには Ctrl+C を押してください。
- `--watch` は、`--json`、`--mode`、`--conf-maker-web`、`--conf-maker-cli` のいずれにも追加できます。
- json ファイル内では、代わりに `"monitor": true` と記述します。`--watch` と `"monitor": true` のいずれかが指定されれば、監視が継続します。

```bash
ml_writing_helper --mode doc_conv --src docs --dst docs_out            # 1 回変換して終了
ml_writing_helper --mode doc_conv --src docs --dst docs_out --watch    # 監視を継続
ml_writing_helper --json --watch                                       # ./ml_writing_helper.json からのタスク、監視を継続
```

#### json ファイルの作成 (`--conf-maker-web` / `--conf-maker-cli`)

- `--conf-maker-web`: ブラウザにフォームを開きます。タスクを追加し、プレビューを確認したのち、「保存して実行」または「保存のみ」を押します。「monitor」のチェックボックスで、json ファイル内の `"monitor"` が設定されます。
- `--conf-maker-cli`: 各設定をターミナルで質問します。既定値 ([ ] 内に表示) を受け入れるには Enter を押してください。無効な入力 (例: 存在しないフォルダー) は再度質問されます。保存後、すぐにタスクを実行できます。
- ファイルがすでに存在する場合、その内容は初期値として読み込まれ、保存すると上書きされます。
- PATH がフォルダーの場合、その中に `ml_writing_helper.json` が作成されます。

#### json 指示

`--json` は、json ファイルのパスまたは JSON 文字列のいずれかを受け取ります:

- 値が `{` で始まる場合、JSON 文字列として解析され、タスク指示として実行されます。
- それ以外の場合、json ファイルのパスとして扱われます。
- 値なしの場合 (`ml_writing_helper --json`)、`./ml_writing_helper.json` が使用されます。

1 つのファイル内に複数のタスクを定義できます。相対パスは `root` から解決され、`root` は json ファイルのディレクトリから解決されます (JSON 文字列の場合は、カレントディレクトリから解決されます)。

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

| タスクキー     | 型                                         | 既定値          | 説明                                                                         |
| -------------- | ------------------------------------------ | --------------- | ---------------------------------------------------------------------------- |
| `type`         | `img_conv` / `copy` / `doc_conv` / `scorm` | 必須            | タスクの種類                                                                 |
| `src`, `dst`   | パス                                       | 必須            | 監視対象ディレクトリ / 出力ディレクトリ (copy の入力にはファイルも指定可。copy の出力先は事前に必要) |
| `ext`          | 文字列                                     | `pdf`           | `img_conv` のみ。eps, pdf, png, jpg, jpeg, gif, bmp, tiff                    |
| `gray`, `crop` | 真偽値                                     | `false`, `true` | `img_conv` のみ                                                              |
| `exts`         | リスト                                     | `["bib"]`       | `copy` のみ。コピー対象の拡張子                                              |
| `diff_sec`     | 整数                                       | `10`            | `copy` のみ。src/dst のタイムスタンプの差がこの秒数以下ならスキップ          |
| `sync_dst`     | 真偽値                                     | `false`         | `copy` / `doc_conv` のみ。`--sync-dst` と同じ (「[同期とリンクチェック](#同期とリンクチェック-copy--doc_conv)」参照) |
| `check_link`   | 真偽値                                     | `false`         | `copy` / `doc_conv` のみ。`--check-link` と同じ (「[同期とリンクチェック](#同期とリンクチェック-copy--doc_conv)」参照) |

- `doc_conv` のキーについては [モード: doc_conv](#モード-doc_conv)、`scorm` のキーについては [モード: scorm](#モード-scorm) を参照してください。
- `mode` を `type` の代わりに使用できます (CLI のモードと同じ意味)。
- `copy` タスクでは、`ext` を `exts` の代わりに使用できます (文字列またはリスト)。

##### JSON 文字列 (`--json '{...}'`)

json ファイルと同じ形式です。1 つのタスクは、`mode` (短縮形) を用いてトップレベルに記述することもできます:

```bash
# 1 つのタスク (短縮形)
ml_writing_helper --json '{"mode": "copy", "src": "~/Documents/BibTexExported", "dst": "bib", "ext": "bib"}'

# 複数のタスク (json ファイルと同じ形式)
ml_writing_helper --json '{"tasks": [{"mode": "img_conv", "src": "fig_src", "dst": "fig_gen", "ext": "pdf"}, {"mode": "copy", "src": "~/Documents/BibTexExported", "dst": "bib"}]}'
```

トップレベルの `monitor` (真偽値、既定 `false`): `true` にすると変更の監視を継続し、`false` にするとすべてのタスクを 1 回だけ実行して終了します。

JSON 文字列は、シェルがダブルクォートを変換せずに渡せるように、シングルクォート `'...'` で囲んでください。

#### CLI 指示 (`--mode`)

```bash
ml_writing_helper --mode [img_conv|copy|doc_conv|scorm] [サブパラメータ...] [--root [ルートパス]]

# fig_src/ -> fig_gen/ をグレースケールの .pdf として
ml_writing_helper --mode img_conv --ext pdf --gray

# エクスポートした .bib を bib/ にコピー
ml_writing_helper --mode copy --src ~/Documents/BibTexExported --dst bib

# 指定した文献ファイルを bib/ にコピー
ml_writing_helper --mode copy --src references/a.bib --src references/b.bib --dst bib

# docs/**/*.md -> docs_out/**/*.pdf と .html
ml_writing_helper --mode doc_conv --src docs --dst docs_out --ext pdf --ext html

# 複数の出力ディレクトリへ書き出す
ml_writing_helper --mode doc_conv --src docs --dst docs_out --dst backup/docs --ext pdf
```

##### 共通パラメータ

すべてのモードで利用可能 (例: `ml_writing_helper --mode copy --src a --dst b --log-level DEBUG`)。

| オプション         | 既定値                  | 説明                                                                                            |
| ------------------ | ----------------------- | ----------------------------------------------------------------------------------------------- |
| `--observer`       | `polling`               | watchdog のバックエンド (`polling` はクラウドストレージ向け、`native` は軽量)                   |
| `--sleep-sec`      | `1.0`                   | メインループのスリープ時間                                                                      |
| `--diff-sec`       | `10`                    | src/dst のタイムスタンプの差がこの秒数以下ならスキップ                                          |
| `--log-level`      | `INFO`                  | コンソールのログレベル                                                                          |
| `--root root_PATH` | カレントフォルダー(".") | このアプリが相対パスを理解するための基準 PATH                                                   |
| `--watch`          | オフ                    | 変更の監視を継続。なしの場合、1 回だけ実行して終了 (`--json` / `--conf-maker-*` との併用も可能) |


##### モード: img_conv

このモードは、src パスの画像 (例: .pptx, .png, .puml) を、指定の形式 (例: .eps, .pdf) で dst パスへ変換します。

- PDF の余白除去には pdfCropMargins を使用します。pdfCropMargins が非推奨の `fitz` インポートを変更するまで、PyMuPDF は 1.28.2 未満に制限しています。
- PlantUML (.pu/.puml): `plantuml` コマンドが必要です。png/pdf/eps は PlantUML が直接出力し (pdf/eps はベクター形式を維持)、jpg/jpeg/gif/bmp/tiff および `--gray` 指定時は PNG を経由して変換します。切り抜きは行いません (PlantUML の出力には外側の余白がないため)。1 ファイルに複数の図がある場合は最初の図のみ出力します。
- Mermaid (.mmd、.mermaid、または Mermaid コードブロックを1つだけ含む `*_mermaid.md`): Node.js は不要です。同梱の mermaid.js を Playwright の headless Chromium で描画します (Chromium は初回使用時に自動インストール)。`mmdc` (Mermaid CLI) が利用可能な場合は先にそれを使います。EPS は Poppler の `pdftops` があればベクター形式、無い場合は警告を出して 300 dpi のラスタ EPS にフォールバックします。PDF はベクター形式を維持し、その他の画像形式と `--gray` では PNG を経由します。`--no-crop` はラスタ画像の追加切り抜きを無効にします。PDF と EPS は Mermaid の図に合わせたページを使用します。
  `mmdc` が Puppeteer を検出できない場合、同梱の mermaid.js にフォールバックします。フォールバックが成功すれば対応は不要です。代わりに `mmdc` を使用するには、同じ npm 環境に Puppeteer をインストールしてください。グローバルインストールの場合は同じ npm プレフィックスで `npm install -g puppeteer` を実行し、ローカルインストールの場合は `mmdc` のパッケージディレクトリで `npm install puppeteer` を実行してください。

| オプション  | 既定値    | 説明                                                  |
| ----------- | --------- | ----------------------------------------------------- |
| `--src SRC` | `fig_src` | 図表のソースファイルまたはディレクトリ。1 回のみ      |
| `--dst DIR` | `fig_gen` | 図表の出力ディレクトリ (存在しなければ作成)。1 回のみ |
| `--ext FMT` | `pdf`     | 出力形式: eps, pdf, png, jpg, jpeg, gif, bmp, tiff。繰り返し指定可 |
| `--gray`    | オフ      | グレースケールに変換                                  |
| `--no-crop` | オフ      | 切り抜き (トリミング) を無効にする                    |

ファイルを指定すると、そのファイルだけを変換・監視し、出力は `--dst` の直下に配置します。
`--ext .png --ext .eps` のように繰り返し指定すると、複数の形式で出力します。

##### モード: copy

このモードは、src パスのファイルを dst パスへコピーします。src 配下のフォルダー構成は dst の下にも再現されます (例: `docs/a/x.bib` → `out/a/x.bib`)。

| オプション   | 既定値 | 説明                                                                                                                            |
| ----------- | ------ | ------------------------------------------------------------------------------------------------------------------------------- |
| `--src SRC` | (必須) | コピー元のファイルまたはディレクトリ。繰り返し指定可                                                                            |
| `--dst DST` | (必須) | 変更されたファイルを DST にコピー。繰り返し指定可: `--src` と順序でペアになるか、1 つの `--dst` にすべての `--src` が集約される |
| `--ext EXT` | `bib`  | コピー対象の拡張子。繰り返し指定可                                                                                              |
| `--sync-dst` | オフ | DST を SRC のフォルダー構成と一致させ、SRC に対応するファイルがない DST のファイルを削除 (下記参照)                              |
| `--check-link` | オフ | SRC 配下の `.md` / `.html` 内の http(s) リンクを確認し、ステータス 200 以外を警告 (下記参照)                                  |

- 動作変更: 以前のバージョンでは、すべてのファイルが DST 直下にフラットにコピーされていました (`docs/a/x.bib` → `out/x.bib`)。現在は `--sync-dst` を指定しなくても、SRC と同じ相対パスに配置されます。
- ファイルを指定すると出力先ディレクトリに同名でコピーし、そのファイルだけを監視します。`--ext` は引き続き適用されます (既定値: `bib`)。ファイルとディレクトリは混在できます。ファイル指定時は `--sync-dst` を併用できません。出力先は事前に存在する必要があります。

`--src` と `--dst` を複数回指定した場合は、次のように対応付けられます:

- 両方の個数が同じ場合、指定された順序でペアになります (例: `--src a --dst x --src b --dst y` で a→x と b→y をコピー)。
- `--dst` が 1 つのみ指定された場合、すべての `--src` がそこへコピーされます。
- その他の個数の組み合わせはエラーになります。


##### モード: doc_conv

このモードは、src 配下のドキュメント (`.md`、`.html`、サブフォルダー込み) が変更されたときに PDF / HTML / DOCX へ変換します。
src 配下のフォルダ構造は dst にも再現されます。

| オプション     | 既定値         | 説明                                                                                           |
| -------------- | -------------- | ---------------------------------------------------------------------------------------------- |
| `--src DIR`    | `.`            | ドキュメントのソースディレクトリ (サブフォルダー込み)。1 回のみ                                |
| `--dst DIR`    | `--src` と同じ | 出力ディレクトリ (存在しなければ作成)。繰り返し指定すると、すべての出力先へ同じ変換結果を書きます |
| `--ext FMT`    | `pdf`          | 出力形式: pdf, html, docx, epub。繰り返し指定可 (例: `--ext pdf --ext html`)                   |
| `--engine`     | `auto`         | `auto` / `pandoc` / `playwright` / `marp` / `slidev` (下記参照)                                |
| `--pattern`    | `*.md`         | 変換対象のファイル名。`*` は任意の文字にマッチ。繰り返し指定可 (例: `"*_marp.md"`, `"*.html"`) |
| `--header TEX` | 日本語ヘッダー | PDF 変換のため pandoc に渡す TeX ヘッダーファイル。繰り返し指定可                              |
| `--sync-dst`   | オフ           | DST を SRC のフォルダー構成と一致させ、SRC に対応するファイルがない DST のファイルを削除 (下記参照) |
| `--check-link` | オフ           | SRC 配下の `.md` / `.html` 内の http(s) リンクを確認し、ステータス 200 以外を警告 (下記参照)       |
| `--check-miss-bracket` | オフ | 生成した PDF / HTML / DOCX / EPUB に、Markdown の `**` または `__` 強調表記の閉じ忘れが残っていないか警告 |
| `--no-autol-fix-decoration` | オフ（修正は有効） | 装飾の自動修正を無効化。既定では、生成した PDF / HTML / DOCX / EPUB に `**〜**` / `__〜__` が文字のまま残った場合（例: `**「強調」**です`、`これは__強調__です`）、Markdown の一時コピーでその両側に半角スペースを挿入し（` **〜** `）、変換し直す。元の `.md` は変更しない。ブラウザで描画する HTML（playwright エンジン）では、CommonMark で強調にならない箇所を修正する。`--no-auto-fix-decoration` も使用可 |

json タスクのキー (`"type": "doc_conv"`):

| タスクキー    | 型              | 既定値         | 説明                                                                              |
| ------------- | --------------- | -------------- | --------------------------------------------------------------------------------- |
| `src`         | パス            | 必須           | 監視対象ディレクトリ (サブフォルダー込み)                                         |
| `dst`         | パス / リスト   | `src` と同じ   | 1 つまたは複数の出力ディレクトリ。リスト指定なら変換結果をすべての出力先へ書きます      |
| `ext`         | 文字列 / リスト | `"pdf"`        | pdf, html, docx, epub                                                             |
| `engine`      | 文字列          | `"auto"`       | auto, pandoc, playwright, marp, slidev                                            |
| `pattern`     | 文字列 / リスト | `"*.md"`       | 変換対象のファイル名                                                              |
| `header`      | パス / リスト   | 日本語ヘッダー | pandoc PDF 用の TeX ヘッダーファイル                                              |
| `marp_header` | パス / リスト   | なし           | Marp の frontmatter に追加される YAML フラグメントファイル                        |
| `copy_exts`   | リスト          | なし           | dst へそのままコピーする拡張子 (例: HTML から参照される画像用 `[ "png", "jpg" ]`) |
| `diff_sec`    | 整数            | `10`           | 起動時、src が出力よりこの秒数分以上新しい場合のみ変換                            |
| `sync_dst`    | 真偽値          | `false`        | `--sync-dst` と同じ (「[同期とリンクチェック](#同期とリンクチェック-copy--doc_conv)」参照)     |
| `check_link`  | 真偽値          | `false`        | `--check-link` と同じ (「[同期とリンクチェック](#同期とリンクチェック-copy--doc_conv)」参照)   |
| `check_miss_bracket` | 真偽値 | `false` | `--check-miss-bracket` と同じ。誤記の JSON キー `check_miss_brancket` も使用可 |
| `auto_fix_decoration` | 真偽値 | `true` | `false` で `--no-autol-fix-decoration` と同じ |

`engine: auto` は、ファイルごとにコンバーターを選択します:

| ファイル                                          | pdf                  | html           | docx   | epub   |
| ------------------------------------------------- | -------------------- | -------------- | ------ | ------ |
| Marp (frontmatter に `marp: true`)                | marp                 | marp           | pandoc | pandoc |
| Slidev (frontmatter に `theme:` / `layout:` など) | slidev               | ブラウザ HTML  | pandoc | pandoc |
| ` ```mermaid ` / ` ```plantuml ` ブロックを含む   | playwright           | ブラウザ HTML  | pandoc | pandoc |
| その他                                            | pandoc (lualatex)    | ブラウザ HTML  | pandoc | pandoc |
| `.html` (`--pattern "*.html"` の場合)             | Chrome headless 印刷 | そのままコピー | pandoc | pandoc |

- 「ブラウザ HTML」は marked.js / mermaid.js / highlight.js / KaTeX を CDN から埋め込むため、表示にはインターネット接続が必要です。
- Markdown 内の Mermaid / PlantUML ブロックは、`engine: pandoc` を指定した場合もブラウザ描画経路へ送られます。Mermaid.js の表示にはインターネット接続が必要です。PlantUML は `plantuml` コマンドが利用できればローカルで描画し、`@startuml diagram_name` のような図名付きブロックにも対応します。
- 図ブロックを含む PDF は、利用可能なら Playwright で描画し、Playwright が利用できない場合は Chrome/Chromium の HTML 印刷をフォールバックとして使用します。
- EPUB は常に pandoc (`epub3`) で変換されます。Mermaid / PlantUML ブロックは EPUB ではレンダリングされず、コードブロックのまま残ります。言語はデフォルトで `ja` になります。この値は `--metadata lang=ja` として渡されるため、文書の frontmatter に書かれた `lang` は上書きされます。
- 数式はどのエンジンでもデフォルトでレンダリングされ、オプション指定は不要です。`$...$` / `\(...\)` はインライン数式、`$$...$$` / `\[...\]` はディスプレイ数式です (`$5` のような金額やコード内の `$` は文字のまま残ります)。
  - ブラウザ HTML / playwright PDF: KaTeX
  - pandoc HTML: MathJax (`--mathjax` は自動で pandoc に渡されます。表示にはインターネット接続が必要です)
  - pandoc PDF: LaTeX / pandoc DOCX: Word の数式
- Markdown から参照する既存のローカル画像 (インライン形式または参照形式の画像記法、あるいは `<img src="img.png">`、.md ファイルからの相対パス) は、HTML 出力と playwright PDF に data URI として埋め込まれます。リモート URL、存在しないファイル、コード内の画像は埋め込まれず、ローカル画像が見つからない場合は警告します。画像だけを更新しても再変換されないため、出力を更新するには Markdown ファイルを更新してください。
- PDF だけで改行する: Markdown の改行したい位置に `<!-- pdf-br -->` と書きます (例: `前半<!-- pdf-br -->後半`)。
  - どのエンジンの PDF でも改行になり、表のセル内でも使えます。複数並べるとその数だけ改行し、単独の段落として書くと縦の空きになります。
  - HTML / DOCX / EPUB では取り除かれ、指示も改行も現れません。HTML コメントなので、他の Markdown ビューアでも表示されません。
  - コードブロックとインラインコードの中ではそのまま残ります。`.html` 入力では効果がありません。
- dst が src の内部にある場合、dst 内のファイルは再変換されません。隠しファイル/フォルダーと `node_modules` はスキップされます。
- 監視中、ファイルがその出力より新しいときにのみ変換されます。
- ツールが不足している場合は、警告が表示され、可能な限り pandoc が代わりに使用されます。

doc_conv の必要条件 (使用する分のみ):

- pandoc + LuaLaTeX (PDF): `brew install pandoc` と `brew install --cask mactex-no-gui` / `sudo apt-get install pandoc texlive-luatex texlive-lang-japanese`
- playwright (PDF 内の mermaid / PlantUML): `pipx inject ml_writing_helper playwright` (または `pip install "ml_writing_helper[doc]"`) のち `playwright install chromium`。Chromium が不足している場合、初回使用時に自動でインストールされます。
- PlantUML: `brew install plantuml`
- Marp: `npm install -g @marp-team/marp-cli` (または `npx` が使用されます)
- Slidev: `npm install -g @slidev/cli` (または `npx` が使用されます)
- Chrome / Chromium (`.html` → PDF)

##### 同期とリンクチェック (copy / doc_conv)

`--sync-dst` と `--check-link` は、`--mode copy` と `--mode doc_conv` で使用でき、json ファイル (`sync_dst` / `check_link`) や `--json '{...}'` でも指定できます。他のモードで指定するとエラーになります。

- `--sync-dst`: DST を SRC のフォルダー構成と一致させます。
  - SRC の相対パスに存在しない DST のファイルを削除し、空になったフォルダーも削除します。
  - 起動時に 1 回だけ実行します (監視中のファイル変更ごとには実行しません)。
  - ターミナルで実行すると、削除候補を表示し `[y/N]` で確認します (既定は No)。ターミナルでない場合 (cron、CI、パイプ入力など) は削除せず、警告を表示します。
  - `--ext` / `--pattern` の指定に関係なく、SRC 配下のすべてのファイルを対象として判定します。隠しファイル/フォルダー、`node_modules`、`__pycache__` は両側でスキップされるため、削除されることはありません。
  - DST が SRC と同じフォルダー、SRC が DST の内部にある場合、または DST がファイルの場合は、エラーとして実行を拒否します。
- `--check-link`: SRC 配下の `.md` / `.html` ファイル内の http(s) リンクを確認します (コードブロック内のリンクも対象です)。
  - リダイレクトを辿り、最終的なステータスで判定します。200 以外 (エラーやタイムアウトを含む) は `[check-link] <ファイル>: <URL> → <ステータス>` の警告として表示します。
  - 警告のみで、コマンドの終了コードは 0 のままです。
  - 起動時に各ファイルを確認し、`--watch` 中はファイルが変更されるたびに確認します。
- 両方を指定した場合は、先に `--sync-dst` を実行し、その後 `--check-link` を実行します。

##### モード: scorm

このモードは、Markdown で書いた小テスト（単一選択式）を、LMS（Moodle など）にコース教材として登録できる SCORM 1.2 パッケージ（`.zip`）へ変換します。
受講者が回答すると自動で採点し、結果を SCORM 1.2 API で LMS へ送信します（[採点](#採点) を参照）。

| オプション   | 既定値               | 説明                                                                                                                                |
| ------------ | -------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `--src PATH` | `.`                  | 小テストの Markdown ファイル、またはフォルダー（直下の `--pattern` に合うファイルが対象）。1 回のみ                                 |
| `--dst PATH` | `--src` のフォルダー | 出力フォルダー（存在しなければ作成）。`<ファイル名>_scorm12.zip` で出力。`--src` がファイルのときは `.zip` のパスも指定可。1 回のみ |
| `--pattern`  | `*.md`               | `--src` がフォルダーのときの変換対象ファイル名。繰り返し指定可（例: `"*_quiz.md"`）                                                 |
| `--watch`    | オフ                 | 終了せずに監視を続け、小テストのファイルが更新されるたびにパッケージを作り直す（Ctrl+C で停止）                                     |

```bash
# 1 ファイル -> quiz_scorm12.zip（1 回だけ実行して終了）
ml_writing_helper --mode scorm --src quiz.md --dst quiz_scorm12.zip

# quiz/*_quiz.md -> scorm_out/<ファイル名>_scorm12.zip。更新されるたびに作り直す
ml_writing_helper --mode scorm --src quiz --dst scorm_out --pattern "*_quiz.md" --watch
```

json タスクのキー（`"type": "scorm"`）: `src`（必須）、`dst`（既定: `src` のフォルダー）、`pattern`（文字列 / リスト、既定 `"*.md"`）、`diff_sec`（整数、既定 `10`）。

```json
{"monitor": true, "tasks": [{"type": "scorm", "src": "quiz", "dst": "scorm_out", "pattern": "*_quiz.md"}]}
```

小テストの書き方:

- `# タイトル`（任意。最初の問題より前）: 小テストのタイトル。無ければファイル名を使います。
- `## 問題の見出し`: 問題の開始。その下の行（選択肢まで）が問題文です（`**太字**`、`*斜体*`、`` `コード` `` に対応）。
- `- [ ] A. 選択肢`: 英大文字のラベル付き選択肢。正解は `[x]` にします。
- 1 問につき選択肢は 2 つ以上、正解は 1 つだけ必要です。1 問の中でラベルは重複できません。
- `## 問題の見出し [5点]`（`[5pt]`、`[5 points]`、全角の `［5点］` も可）: その問題の配点（正の数。小数も可）。省略すると 1 点です。この部分は見出しには表示されません。
- フロントマター（任意。ファイルの先頭に `---` で囲んで `キー: 値` の形式で書く）:

| キー                                          | 既定値 | 説明                                                                                                    |
| --------------------------------------------- | ------ | ------------------------------------------------------------------------------------------------------- |
| `passing_score`（別名 `pass_score`、`mastery_score`、`合格点`） | なし   | 合格点（0〜100、100 点満点換算）。指定すると結果は `passed` / `failed` になり、マニフェストに `adlcp:masteryscore` として書き込みます |
| `show_answers`（別名 `正解表示`）                     | `true` | 回答後、不正解の問題に正解を表示するか（`true` / `false`）。正誤は常に表示します                             |

```markdown
---
passing_score: 60
show_answers: true
---
# Python 基礎

## 変数とは？ [2点]
値を **保存** する仕組みです。
- [ ] A. 関数
- [x] B. 名前付きの領域

## 型とは？
- [x] A. データの種類
- [ ] B. ファイル
```

- 書式に合わないファイルはエラーをログに出してスキップします（他のファイルは変換されます）。
- 起動時は、小テストがパッケージより `--diff-sec` 秒を超えて新しいときだけ作り直します。監視中（`--watch`）は、小テストの方が新しければ作り直します。

###### 採点

- すべての問題に回答すると提出できます。得点 = 獲得点 / 満点 × 100（小数第 2 位で四捨五入）。上の例（2 + 1 = 3 点満点）で 1 問目だけ正解すると 66.67 点です。
- 提出後は各問に正誤（`show_answers` が `true` なら正解も）を表示し、得点・獲得点・合否を表示します。回答はそれ以上変更できません。
- LMS へ送信するデータ（SCORM 1.2）:

| 要素                                                           | 値                                                                                      |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `cmi.core.score.raw` / `score.min` / `score.max`               | 得点（0〜100）/ `0` / `100`                                                             |
| `cmi.core.lesson_status`                                       | 開いた時点で `incomplete`。提出後は `passing_score` があれば `passed` / `failed`、無ければ `completed` |
| `cmi.interactions.N.*`                                         | 各問の `id`、`time`、`type`（`choice`）、`correct_responses.0.pattern`、`weighting`（配点）、`student_response`、`result`（`correct` / `wrong`）、`latency` |
| `cmi.suspend_data`                                             | 提出した回答。同じ受験（attempt）を再度開くと、新しい問題ではなく結果を表示します         |
| `cmi.core.session_time`、`cmi.core.exit`                       | ページを閉じるときに送信し、`LMSFinish` を呼びます                                      |

- Moodle では、SCORM 活動の最高評点は 100 のまま、「評定方法」は「最高評点」にしてください（得点は 100 点満点で送信されます）。再受験させる場合は活動の設定で受験回数を指定してください。新しい受験は未回答の状態から始まります。
- LMS 無しで（`index.html` をブラウザで直接開いて）も採点して結果を表示しますが、保存はされません。


### 単一ファイル変換 (レガシーサブコマンド)

これらのレガシーサブコマンドは引き続き使えますが、`--help` には表示されません。`--mode` を使ってください。

- `ml_writing_helper convert src_path dst_dir to_fmt [--gray] [--no-crop]`
- サブコマンド名は省略可能: `ml_writing_helper src_path dst_dir to_fmt` (かつての `convert4ml` と同じ)
- `ml_writing_helper monitor src_dir dst_dir to_fmt` は 1 つのフォルダーを監視し、`--watch` なしで監視を継続します

## インストール


必要条件をインストールしてください。
1. LibreOffice
    1. Windows 10 以降: `winget install LibreOffice`
    2. MacOS: `brew install --cask libreoffice`
    3. Linux: `sudo apt-get install libreoffice`
    4. 手動インストール...
2. poppler (pdf2image で使用): `brew install poppler` / `sudo apt-get install poppler-utils`
3. このパッケージ (pipx 推奨):
    1. ローカルチェックアウトから: `pipx install .` (更新: `pipx install --force .`)
    2. ビルド済み wheel から: `pipx install dist/ml_writing_helper-<ver>-<tag>.whl`
    3. GitHub から: `pipx install git+https://github.com/HirotsuguMINOWA/ml_writing_helper.git`


## 使い方

![usage instruction gif](attachment/usage70.gif)

### 準備

- サポート用のルールファイルを作成します。
  - このコードを、例えば `start_watcher.py` として保存してください。
1. `python [以下のコード]`
    ```python
    from ml_writing_helper import Monitor
    from pathlib import Path
    manu_path = Path(__file__).resolve().parent # manuscript_path as hiro_watcher
    o=Monitor()

    # Convert .pptx in fig_src dir TO fig_gen dir.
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
    
### ターミナルからの使用例
1. このパッケージをインストールします。
2. `python start_watcher.py`
  
### Visual Studio SCode(VSC) からの使用例
1. セットアップ
    1. VSC にプラグイン "CodeRunner(`formulahendry.code-runner`)" をインストールします。
2. 設定
    1. `.vscode/settings.json` で python インタープリターパスを設定
       - `.vscode/settings.json`
         ```json
         {
           "code-runner.executorMap": {
             "python": "/Users/YOUR_USER_ID/pyenv/ml_writing_helper/bin/python",
           }
         }
         ```
3. ルールファイル `start_watcher.py` を実行
    1. 'Cmd(Ctrl)+Opt(Alt)+N' で `start_watcher.py` を実行
    2. または `philfontaine.autolaunch` と組み合わせれば自動実行?

# トラブルシューティング / ヒント

## LaTeX では pdf より eps を優先

- 理由: 適切なサイズで表示されるため
- pdf では `\linewidth` が (複数カラムの) 幅に正しく収まらないことがあります。おそらく pdf のサイズが正しく取得できていないためです。
  - png と比べると、eps や .xbb はサイズを指定するために bounding box が不要なため使いやすいです。
  - IEICE テンプレートでは、上記のサイズ取得失敗が原因で、画像が通常は画像として出力されるべきところをテキストに埋もれてしまうことがあるようです。

## **切り抜き (白余白の除去) が失敗した**

### 原因

1. 対象画像に見えない枠がある

## スライドから画像への変換が失敗した

### 原因

1. 形式として `pdf` を使っている場合は、**`.png`** に変更してください。
    1. 現行バージョンでは pdf ファイルの切り抜きが失敗します。

### EPS 変換

画像から EPSへ変換する際、EPS が直接保存できない RGBA、グレースケール＋アルファ、パレットなどの Pillow モードは RGB または L に正規化されます。透過部分は白色で合成されます。

## PowerPoint ファイルから画像 (PDF 含む) への変換で画質が低い

1. MacOS: LibreOfficeVanilla が検証されていない?
    1. このエディションでは変換機能が削除されています。
2. その .pttx を LibreOffice で開いたときに画質が低下していないか?
    1. PowerPoint では画質が低下していても、LibreOffice で開いたときに画質が低下する可能性があります。ドキュメントを作り直すことで解決できることがあります。
    2. PowerPoint ファイルは、PowerPoint 上で PNG に変換してから、このスクリプトで eps に変換できます。
3. MacOS: LibreOffice アプリケーションの検証が完了していない?
    1. Homebrew からインストールした後、アプリケーションの検証を完了せずに LibreOffice を使用すると、画質が低くなります。

